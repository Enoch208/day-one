import os
import hmac
import re
import secrets
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from app.api.owner import DB, trusted_origin
from app import visitor_catalog, watch
from app.api.watch import watch_errors
from app.docs_ingestion.fetch import ReviewError, fetch
from app.visitor_plan import allowed_url, inspect, parse_block, suggested_blocks
from app.visitor_queue import sha
from app.visitor_project import baseline, documentation_url

router = APIRouter(prefix="/quickstart", include_in_schema=False)
views = Jinja2Templates(directory=Path(__file__).resolve().parents[1]/"templates")
COOKIE = "__Host-dayone-visitor"
HEADERS = {"Cache-Control":"private, no-store", "X-Robots-Tag":"noindex, nofollow, noarchive",
           "Referrer-Policy":"same-origin","X-Content-Type-Options":"nosniff"}


def service(request):
    queue = getattr(request.app.state,"visitor",None)
    if queue is None:
        raise HTTPException(404,"Not found")
    return queue


def session(request: Request):
    service(request)
    token = request.cookies.get(COOKIE,"")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):
        raise HTTPException(401,"Open the quickstart page to start a private session")
    return sha(token)


Visitor = Annotated[str, Depends(session)]


class URL(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(max_length=2048)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    snapshot: str = Field(pattern=r"^[a-f0-9]{64}$")
    blocks: list[int] = Field(min_length=1,max_length=12)


class Invitation(BaseModel):
    code: str = Field(min_length=43, max_length=96, pattern=r"^[A-Za-z0-9_-]+$")


def invitation_cookie(visitor):
    key = os.getenv("DAY_ONE_VISITOR_JUDGE_INVITE", "")
    return hmac.digest(key.encode(), visitor.encode(), "sha256").hex() if len(key) >= 43 else None


@router.post("/invitation", dependencies=[Depends(trusted_origin)])
def invitation(body: Invitation, visitor: Visitor):
    marker = invitation_cookie(visitor)
    if not marker or not secrets.compare_digest(body.code, os.environ["DAY_ONE_VISITOR_JUDGE_INVITE"]):
        raise HTTPException(403, "Invitation unavailable")
    response = Response(status_code=204)
    response.set_cookie("__Host-dayone-judge", marker, secure=True, httponly=True, samesite="strict")
    return response


def peer(request):
    return request.client.host if request.client else "local"


@router.get("")
def page(request: Request, db: DB):
    queue = service(request)
    examples = visitor_catalog.entries(db)
    token = request.cookies.get(COOKIE, "")
    known = bool(re.fullmatch(r"[A-Za-z0-9_-]{43}", token))
    recent = []
    if known:
        for run_id, _, receipt in queue.history(sha(token)):
            guide = visitor_catalog.receipt_guide(examples, receipt)
            recent.append({"id":run_id, "title":guide["title"] if guide else "Python quickstart",
                           "label":receipt["label"], "watch":guide.get("watch") if guide else None})
    response=views.TemplateResponse(request,"visitor.html",{"examples":examples,"recent":recent},headers=HEADERS)
    if not known:
        response.set_cookie(COOKIE,secrets.token_urlsafe(32),secure=True,httponly=True,samesite="strict")
    return response


@router.post("/inspect", dependencies=[Depends(trusted_origin)])
async def preview(body: URL, request: Request, visitor: Visitor, db: DB):
    db.limit("visitor-fetch:"+sha(peer(request)),10,3600)
    db.limit("visitor-fetch-all",120,3600)
    hosts = tuple(filter(None,os.getenv("DAY_ONE_VISITOR_DOCS_HOSTS","").split(",")))
    url,hosts = await run_in_threadpool(documentation_url,body.url,hosts)
    snapshot = await fetch(url,[])  # same approved host throughout every redirect
    return await run_in_threadpool(describe,service(request),visitor,snapshot,hosts)


def describe(queue,visitor,snapshot,hosts):
    blocks,digest = inspect(snapshot,hosts)
    rows=[]
    for i,text in enumerate(blocks,1):
        try:
            steps,packages = parse_block(text)
            reason = ""
        except ReviewError as error:
            reason=str(error)
            steps,packages=(),()
        rows.append({"id":i,"text":text.text,"reason":reason,"expected":any(s.expected is not None for s in steps),
                     "install":bool(packages)})
    suggested = suggested_blocks(blocks)
    if not any(not row["reason"] and not row["install"] for row in rows):
        reasons = list(dict.fromkeys(row["reason"] for row in rows if row["reason"]))
        return {"snapshot":digest,"source":snapshot.urls[-1],"blocks":rows,"suggested":[],
                "label":"BLOCKED","reason":" · ".join(reasons) or "No executable Python example on this page"}
    setup=baseline(snapshot.urls[-1],blocks)
    queue.preview(visitor,blocks,digest,setup,snapshot.urls[0])
    return {"snapshot":digest,"setup":setup,"source":snapshot.urls[-1],"blocks":rows,"suggested":suggested}


@router.post("/run", status_code=202, dependencies=[Depends(trusted_origin)])
def submit(selection: Selection, request: Request, visitor: Visitor):
    queue=service(request)
    marker = invitation_cookie(visitor)
    supplied = request.cookies.get("__Host-dayone-judge","")
    invited = bool(marker and secrets.compare_digest(marker.encode(), supplied.encode()))
    token=queue.submit(visitor,sha(peer(request)),selection.snapshot,selection.blocks,judge_invite=invited)
    return {"id":token,**queue.receipt(token,visitor)}


@router.get("/run/{token}")
def status(token:str, request:Request, visitor:Visitor, db:DB):
    receipt=service(request).receipt(token,visitor)
    if receipt is None:
        raise HTTPException(404,"Run unavailable")
    if receipt.get("snapshot"):
        guide = visitor_catalog.receipt_guide(visitor_catalog.entries(db), receipt)
        if guide:
            receipt["source_watch"] = {"title":guide["title"], "source":guide["source"], **(guide.get("watch") or {})}
    return receipt


@router.get("/run/{token}/starter.zip")
def download(token:str,request:Request,visitor:Visitor):
    archive=service(request).download(token,visitor)
    if archive is None:
        raise HTTPException(404,"Starter unavailable or expired")
    return Response(archive,media_type="application/zip",headers={"Content-Disposition":'attachment; filename="quickstart.zip"'})

watch_router=APIRouter(include_in_schema=False)


@watch_router.post("/api/visitor-watch/catalog/wake")
async def check_catalog(body:watch.Wake,request:Request,db:DB):
    service(request)
    with watch_errors():
        return await visitor_catalog.nightly(db,body,request.headers.get("X-Day-One-Signature",""))
