import os
import uuid
from contextlib import closing
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app import guest_trial, url_watch, watch
from app.reviewed_evidence import matches_pyyaml_example
from app.auth import SESSION_SECONDS, OwnerStore
from app.docs_ingestion import fetch as documents, review
from app.handoff import studio
from app.verifier.experiment import run_experiment
from app.verifier.judgment import JudgmentUnavailable, judged_outcome
from app.verifier.packet import PacketUnavailable, repair_packet
from app.orchestrator.rookies import PRIORITIES, Priority
from app.orchestrator.fixture import encode, preview, revision

router = APIRouter(prefix="/api")
COOKIE = "__Host-dayone"
bearer = HTTPBearer(auto_error=False)


def require_consent(value):
    if value is not True:
        raise ValueError("Explicit approval is required")
    return value


ConsentFlag = Annotated[Literal[True], BeforeValidator(require_consent)]


class Guide(BaseModel):
    model_config = ConfigDict(extra="forbid")
    guide: Literal["complete", "incomplete"]


class Approval(Guide):
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")


class Submission(BaseModel):
    watch_source: bool = Field(default=False, strict=True)
    model_config = ConfigDict(extra="forbid")
    priority: Priority = "owner"
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    idempotency_key: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9._-]+$")


def store(request: Request) -> OwnerStore:
    return request.app.state.owners


DB = Annotated[OwnerStore, Depends(store)]


def trusted_origin(request: Request):
    origin = os.getenv("DAY_ONE_ORIGIN", "http://127.0.0.1:8000")
    parsed = urlsplit(origin)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    ):
        raise HTTPException(503, "Configure an HTTPS owner origin")
    if request.headers.get("origin") != origin or str(request.base_url).rstrip("/") != origin:
        raise HTTPException(403, "Unrecognized origin")


def owner(request: Request, db: DB) -> str:
    identity = db.session_owner(request.cookies.get(COOKIE, ""))
    if identity is None:
        raise HTTPException(401, "Sign in to access this request")
    if request.method != "GET":
        trusted_origin(request)
        db.limit("write:" + identity, 120, 60)
    return identity


Owner = Annotated[str, Depends(owner)]


@router.post("/session", status_code=204, dependencies=[Depends(trusted_origin)])
def sign_in(request: Request, response: Response, db: DB,
            credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if not credential:
        raise HTTPException(401, "Owner credential required")
    token = db.login(credential.credentials, request.client.host if request.client else "local")
    if token is None:
        raise HTTPException(401, "Invalid owner credential")
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, secure=True, httponly=True, samesite="strict")


@router.delete("/session", status_code=204)
def sign_out(request: Request, response: Response, db: DB, identity: Owner):
    db.logout(request.cookies[COOKIE])
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")


@router.post("/preflight")
async def preflight(body: Guide | review.Candidate, identity: Owner, db: DB):
    if isinstance(body, review.Candidate):
        guest_trial.forbid(identity)
        await run_in_threadpool(db.limit, "preflight:" + identity, 12, 60)
        source, goal = await run_in_threadpool(review.resolve, db, identity, body)
        sequence = await run_in_threadpool(review.current_sequence, db, identity, source)
        snapshot = await documents.fetch(source, body.redirect_hosts)
        plan = await run_in_threadpool(review.make_plan, body, goal, snapshot)
        saved = await run_in_threadpool(review.record, db, identity, plan, snapshot, sequence)
        if await run_in_threadpool(matches_pyyaml_example, plan):
            saved["reviewed_example"] = "pyyaml"
        return saved
    plan = preview(body.guide)
    return {"revision": revision(plan), "plan": plan}


@router.post("/approvals")
def approve(body: Approval | review.Consent, identity: Owner, db: DB):
    if isinstance(body, review.Consent):
        guest_trial.forbid(identity)
        return review.approve(db, identity, body)
    plan = preview(body.guide)
    if body.revision != revision(plan):
        raise HTTPException(409, "Preview the current revision")
    with closing(db.connect()) as conn, conn:
        conn.execute("INSERT INTO approvals VALUES (?,?,?,?) ON CONFLICT(owner,revision) DO NOTHING",
                     (identity, body.revision, body.guide, encode(plan)))
    return {"revision": body.revision}


@router.post("/requests", status_code=202)
def submit(body: Submission, identity: Owner, db: DB):
    if body.watch_source:
        guest_trial.forbid(identity)
    with closing(db.connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        approval = conn.execute("SELECT guide FROM approvals WHERE owner=? AND revision=?",
                                (identity, body.revision)).fetchone()
        existing = conn.execute(
            "SELECT request_id FROM owner_requests WHERE owner=? AND idempotency_key=?",
            (identity, body.idempotency_key),
        ).fetchone()
        request_id = existing["request_id"] if existing else str(uuid.uuid4())
        try:
            if approval is None:
                review.enqueue(conn, db, identity, request_id, body.revision, existing, PRIORITIES[body.priority])
                if existing:
                    watched = conn.execute("SELECT 1 FROM events WHERE request_key=? AND kind='source_watch_enrolled'",
                                           (request_id,)).fetchone()
                    if bool(watched) != body.watch_source:
                        raise HTTPException(409, "This request key was used with a different Watch preference")
                elif body.watch_source:
                    subscription = url_watch.subscribe_in(conn, identity, body.revision)
                    db.event(conn, request_id, 0, "source_watch_enrolled", subscription)
            else:
                if body.watch_source:
                    raise HTTPException(422, "Source Watch requires a documentation URL")
                db.enqueue(conn, request_id, approval["guide"], body.revision, body.priority)
        except watch.WatchUnavailable as error:
            raise HTTPException(503, str(error)) from error
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        if not existing:
            conn.execute("INSERT INTO owner_requests VALUES (?,?,?)", (identity, body.idempotency_key, request_id))
    return {"request_id": request_id}


def own_request(request_id: uuid.UUID, identity: Owner, db: DB) -> str:
    with closing(db.connect()) as conn:
        row = conn.execute("SELECT request_id FROM owner_requests WHERE owner=? AND request_id=?",
                           (identity, str(request_id))).fetchone()
    if row is None:
        raise HTTPException(404, "Request unavailable")
    return row["request_id"]


OwnedRequest = Annotated[str, Depends(own_request)]


@router.get("/requests/{request_id}")
def report(key: OwnedRequest, db: DB):
    return db.report(key)


@router.post("/requests/{request_id}/run")
def run(key: OwnedRequest, db: DB):
    try:
        return db.run(key)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


class Generation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation: int = Field(gt=0)


class Release(Generation):
    confirm_release: ConsentFlag


@router.post("/requests/{request_id}/handoff")
def prepare_handoff(key: OwnedRequest, db: DB):
    if guest_trial.enabled():
        guest_trial.release_idle_studio(db)
    return studio.prepare(db, key)


@router.post("/requests/{request_id}/pyyaml-handoff")
def prepare_pyyaml(key: OwnedRequest, identity: Owner, db: DB):
    guest_trial.forbid(identity)
    return studio.prepare(db, key, pyyaml=True)


@router.post("/handoffs/{request_id}/claim")
def claim_handoff(body: Generation, key: OwnedRequest, db: DB):
    return studio.transition(db, key, body.generation, "OWNED")


@router.post("/handoffs/{request_id}/release")
def release_handoff(body: Release, key: OwnedRequest, db: DB):
    return studio.transition(db, key, body.generation, "RELEASED")


def starter_download(data: bytes, filename="day-one-calculator.zip"):
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/handoffs/{request_id}/starter")
def download_starter(key: OwnedRequest, db: DB):
    filename, data = studio.starter_file(db, key)
    return starter_download(data, filename)


@router.get("/requests/{request_id}/starter")
def download_run_starter(key: OwnedRequest, db: DB):
    return starter_download(studio.request_starter(db, key))


class ExperimentConsent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allow_fixture_install: ConsentFlag
    repair_mode: Literal["fixture", "fly-ollama"] = "fixture"


@router.post("/requests/{request_id}/experiment")
def experiment(body: ExperimentConsent, key: OwnedRequest, identity: Owner, db: DB):
    if body.repair_mode != "fixture":
        guest_trial.forbid(identity)
    return run_experiment(db, key, body.repair_mode)


class JudgmentConsent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allow_jev_call: ConsentFlag
    require_fly_gateway: bool = Field(default=False, strict=True)


@router.get("/requests/{request_id}/judgment")
def inspect_judgment(key: OwnedRequest, db: DB):
    try:
        return judged_outcome(db, key)
    except JudgmentUnavailable as error:
        raise HTTPException(409, str(error)) from error


@router.post("/requests/{request_id}/judgment")
def assess_experiment(body: JudgmentConsent, key: OwnedRequest, identity: Owner, db: DB):
    guest_trial.forbid(identity)
    try:
        return judged_outcome(db, key, use_jev=True, require_fly_gateway=body.require_fly_gateway)
    except JudgmentUnavailable as error:
        raise HTTPException(409, str(error)) from error


@router.get("/requests/{request_id}/repair-packet")
def export_repair_packet(key: OwnedRequest, db: DB):
    try:
        return repair_packet(db, key)
    except PacketUnavailable as error:
        raise HTTPException(409, str(error)) from error


@router.get("/targets")
def targets(identity: Owner, db: DB):
    return review.registry(db, identity)


@router.get("/approvals/{digest}")
def inspect_approval(digest: review.Digest, identity: Owner, db: DB):
    return review.snapshot_review(db, identity, digest)


@router.get("/preflights/{review_id}/source")
def source_snapshot(review_id: int, identity: Owner, db: DB):
    with closing(db.connect()) as conn:
        row = conn.execute("SELECT source FROM url_reviews WHERE owner=? AND sequence=?",
                           (identity, review_id)).fetchone()
    if row is None:
        raise review.MissingReview()
    return Response(row["source"], media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="documentation.txt"',
                             "X-Content-Type-Options": "nosniff"})
