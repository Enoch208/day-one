import json
import uuid
from contextlib import closing
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app import board, guest_trial, url_watch, watch
from app.api.owner import COOKIE, DB, OwnedRequest, Owner
from app.reviewed_evidence import matches_pyyaml_example
from app.api.watch import call
from app.docs_ingestion.review import SEEDS
from app.handoff import fly_studio, studio
from app.orchestrator.fixture import GUIDES

router = APIRouter(prefix="/app")
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@router.get("", response_class=HTMLResponse)
def workspace(request: Request, db: DB, before: Annotated[int | None, Query(gt=0, le=(1 << 63) - 1)] = None):
    identity = db.session_owner(request.cookies.get(COOKIE, ""))
    rows = []
    if identity:
        with closing(db.connect()) as conn:
            rows = conn.execute(
                """SELECT o.rowid AS sequence,o.request_id,r.guide,r.state,h.state AS studio,
                          json_extract(r.plan,'$.goal') AS goal, json_extract(r.plan,'$.source_url') AS source_url,
                          (SELECT MAX(e.occurred_at) FROM events e WHERE e.request_key=r.request_key) AS updated
                   FROM owner_requests o JOIN requests r ON r.request_key=o.request_id
                   LEFT JOIN local_handoffs h ON h.request_id=o.request_id
                   WHERE o.owner=? AND (? IS NULL OR o.rowid<?) ORDER BY o.rowid DESC LIMIT 26""",
                (identity, before, before),
            ).fetchall()
    return templates.TemplateResponse(request, "workspace.html", {
        "page": "workspace", "trial": guest_trial.enabled(), "identity": identity, "guest": guest_trial.is_guest(identity), "requests": rows[:25],
        "next_page": rows[24]["sequence"] if len(rows) > 25 else None,
    })


@router.get("/targets", response_class=HTMLResponse)
def partner_goals(request: Request, identity: Owner, db: DB):
    return templates.TemplateResponse(request, "targets.html", {"page": "workspace", "board": board.board(db, identity)})


@router.get("/requests/new", response_class=HTMLResponse)
def new_request(request: Request, db: DB, target: str | None = None):
    if target is not None and target not in SEEDS:
        raise HTTPException(404, "Unknown quickstart")
    identity = db.session_owner(request.cookies.get(COOKIE, ""))
    return templates.TemplateResponse(request, "request.html", {"page": "request", "trial": guest_trial.enabled(), "identity": identity, "guest": guest_trial.is_guest(identity),
                                                         "seed": None if guest_trial.is_guest(identity) else SEEDS.get(target)})


@router.get("/requests/{request_id}", response_class=HTMLResponse)
def detail(request: Request, key: OwnedRequest, identity: Owner, db: DB):
    report = db.report(key)
    with closing(db.connect()) as conn:
        result = conn.execute("SELECT receipt FROM fixture_experiments WHERE request_id=?", (key,)).fetchone()
        fixture = report["guide"] in GUIDES
        subscription = conn.execute(
            """SELECT w.id,w.enabled FROM watch_targets w JOIN owner_requests o ON o.owner=w.owner
               WHERE o.request_id=? AND w.guide=?""", (key, report["guide"]),
        ).fetchone() if fixture else conn.execute(
            """SELECT w.id,w.enabled,w.approval FROM url_watches w JOIN owner_requests o ON o.owner=w.owner
               WHERE o.request_id=? AND w.target=?""", (key, report["guide"]),
        ).fetchone()
        handoff = conn.execute("SELECT state,generation,receipt FROM local_handoffs WHERE request_id=?", (key,)).fetchone()
        pyyaml_match = not fixture and matches_pyyaml_example(report["plan"])
        studio_available = False
        if pyyaml_match and not handoff:
            try:
                if fly_studio.configured():
                    studio.approved_pyyaml(conn, key)
                    studio_available = True
            except (fly_studio.FlyStudioError, studio.StudioConflict):
                pass
    return templates.TemplateResponse(request, "run.html", {
        "page": "workspace", "report": report, "fixture": fixture, "guest": guest_trial.is_guest(identity), "watch_base": "/api/watch" if fixture else "/api/url-watch",
        "pyyaml_match": pyyaml_match, "pyyaml_studio_available": studio_available,
        "proof": json.loads(result["receipt"]) if result else None, "subscription": subscription,
        "handoff": {**dict(handoff), "receipt": json.loads(handoff["receipt"])} if handoff else None,
    })

@router.get("/watches/{kind}/{watch_id}", response_class=HTMLResponse)
def watch_activity(request: Request, kind: Literal["source", "fixture"], watch_id: uuid.UUID, identity: Owner, db: DB):
    guest_trial.forbid(identity)
    key = str(watch_id)
    source = kind == "source"
    history = call(url_watch.status if source else watch.status, db, identity, key)
    current = call(url_watch.status, db, identity, key, review_only=True) if source else None
    pending = bool(current and history["enabled"] and any(
        alert["review_id"] == current["review_id"] and alert["generation"] == history["generation"]
        for alert in history["alerts"]
    ))
    return templates.TemplateResponse(request, "watch_activity.html", {
        "history": history, "source": source, "current": current, "pending": pending,
        "pyyaml_match": source and matches_pyyaml_example(current["plan"]),
    }, headers={"Cache-Control": "private, no-store"})
