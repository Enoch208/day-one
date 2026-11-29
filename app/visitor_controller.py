"""Authenticated private service that executes a verified URL selection on a pinned Rookie."""
import asyncio
import base64
import hmac
import json
import os
import re
import sqlite3
import subprocess
import time
from contextlib import closing, contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import visitor_fly
from app.docs_ingestion.fetch import ReviewError, fetch
from app.orchestrator.fly_rookie import FlyRookieBoundaryError
from app.visitor_plan import inspect, select
from app.visitor_project import baseline, documentation_url
from app.visitor_queue import CAMPAIGN, DAILY
from app.visitor_transport import access_key, failure_reason, plan_digest

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    request_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    url: str = Field(min_length=1, max_length=2048)
    snapshot: str = Field(pattern=r"^[a-f0-9]{64}$")
    plan: str = Field(pattern=r"^[a-f0-9]{64}$")
    blocks: list[int] = Field(min_length=1, max_length=12)
    expires: int
    judge_invite: bool = False


@contextmanager
def reservation(path, job):
    """Only opaque admission IDs and accounting timestamps survive this call."""
    now = int(time.time())
    if not now < job.expires <= now + 91:
        raise ReviewError("This run request expired")
    end = os.getenv("DAY_ONE_VISITOR_END")
    if end and job.expires + 20 >= int(end):
        raise ReviewError("The judging window has closed")
    limit = min(CAMPAIGN, int(os.getenv("DAY_ONE_VISITOR_CAMPAIGN_LIMIT", str(CAMPAIGN))))
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS admissions (id TEXT PRIMARY KEY, started INTEGER, lease INTEGER)")
        with db:
            db.execute("BEGIN IMMEDIATE")
            midnight = (now + 3600) // 86400 * 86400 - 3600
            total, today, lease = db.execute(
                "SELECT count(*), count(CASE WHEN started >= ? THEN 1 END), max(lease) FROM admissions",
                (midnight,),
            ).fetchone()
            if lease and lease > now:
                raise ReviewError("The private controller is busy")
            if total >= limit or today >= DAILY:
                raise ReviewError("The controller run budget has been used")
            reserve = int(os.getenv("DAY_ONE_VISITOR_JUDGE_RESERVE") or 0)
            if not 0 <= reserve <= limit:
                raise ReviewError("Judging capacity configuration is unavailable")
            if not job.judge_invite and total >= limit - reserve:
                raise ReviewError("Public run capacity is full. The recorded repair is available.")
            try:
                # Leave time for mandatory connector cleanup if the controller restarts.
                db.execute("INSERT INTO admissions VALUES (?, ?, ?)", (job.request_id, now, job.expires + 20))
            except sqlite3.IntegrityError as error:
                raise ReviewError("This run request was already accepted") from error
        try:
            # The dedicated judging timer is billed outside the Sprites meter.
            timer_cents = int(os.getenv("DAY_ONE_VISITOR_TIMER_RESERVE_CENTS", "0"))
            if not 0 <= timer_cents <= 500:
                raise ReviewError("Invalid timer budget reservation")
            yield (total + 1) * .05 + timer_cents / 100
        finally:
            with db:
                db.execute("UPDATE admissions SET lease=0 WHERE id=?", (job.request_id,))


def run_reviewed(job, update):
    db = Path(os.environ["DAY_ONE_VISITOR_CONTROLLER_DB"])
    if not db.is_absolute():
        raise ValueError("Use a durable absolute path for controller accounting")
    with reservation(db, job) as reserved:
        update("Checking the reviewed snapshot on the private controller")
        hosts = tuple(filter(None, os.getenv("DAY_ONE_VISITOR_DOCS_HOSTS", "").split(",")))
        url, hosts = documentation_url(job.url, hosts)
        snapshot = asyncio.run(fetch(url, []))
        blocks, digest = inspect(snapshot, hosts)
        if not hmac.compare_digest(digest, job.snapshot):
            raise ReviewError("The guide changed since review. Inspect it again.")
        example = select(blocks, job.blocks, digest).with_setup(baseline(snapshot.urls[-1], blocks), url)
        if not hmac.compare_digest(plan_digest(example), job.plan):
            raise ReviewError("The selected example or its setup changed. Inspect it again.")
        if time.time() >= job.expires:
            raise ReviewError("Run time limit reached during source review")
        return visitor_fly.execute(example, update, deadline=job.expires, reserved_dollars=reserved)


def authenticate(request):
    supplied = request.headers.get("X-Day-One-Authorization", request.headers.get("Authorization", "")).encode()
    if not hmac.compare_digest(supplied, ("Bearer " + access_key()).encode()):
        raise HTTPException(403, "Controller access denied")


@app.get("/health")
def health():
    return {"status": "ok"}


def fly_diagnostic(error):
    cause = error.__cause__
    if isinstance(cause, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
        command = cause.cmd
        if isinstance(command, list) and len(command) > 1 and command[1] in {"api", "restore", "exec"}:
            operation = {"api": "control check", "restore": "checkpoint restore", "exec": "worker command"}[command[1]]
            outcome = "timed out" if isinstance(cause, subprocess.TimeoutExpired) else "did not complete"
            return f"The Fly {operation} {outcome}"
    return "Fly could not confirm the private worker boundary"


@app.get("/run")
def ready(request: Request):
    authenticate(request)
    request_id = request.headers.get("X-Day-One-Request", "")
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(422, "Invalid request ID")
    with closing(sqlite3.connect(os.environ["DAY_ONE_VISITOR_CONTROLLER_DB"])) as db:
        initialized = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='admissions'").fetchone()
        admitted = initialized and db.execute("SELECT 1 FROM admissions WHERE id=?", (request_id,)).fetchone()
    return JSONResponse({"admitted": bool(admitted)}, headers={"Cache-Control": "no-store"})


@app.post("/run")
async def run(request: Request):
    authenticate(request)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 4096:
            raise HTTPException(413, "Run selection exceeds its limit")
        raw.extend(chunk)
    try:
        job = RunRequest.model_validate_json(bytes(raw))
    except ValidationError:
        raise HTTPException(422, "Invalid run selection") from None
    loop = asyncio.get_running_loop()
    messages = asyncio.Queue()

    def produce():
        def send(frame):
            loop.call_soon_threadsafe(messages.put_nowait, frame)
        try:
            receipt, archive = run_reviewed(job, lambda text: send({"stage": text}))
        except ReviewError as error:
            receipt, archive = {"label": "BLOCKED", "reason": str(error)}, None
        except FlyRookieBoundaryError as error:
            receipt, archive = {"label": "INCONCLUSIVE", "reason": failure_reason(fly_diagnostic(error), error)}, None
        except Exception as error:
            receipt, archive = {"label": "INCONCLUSIVE", "reason": failure_reason("The private run could not be confirmed", error)}, None
        send({"receipt": receipt, "starter": base64.b64encode(archive or b"").decode()})

    async def stream():
        # A disconnected visitor cannot interrupt connector revocation or release the global lease early.
        task = loop.run_in_executor(None, produce)
        try:
            while True:
                frame = await messages.get()
                yield json.dumps(frame, separators=(",", ":")) + "\n"
                if "receipt" in frame:
                    return
        finally:
            await asyncio.shield(task)

    return StreamingResponse(stream(), media_type="application/x-ndjson", headers={"Cache-Control":"no-store"})
