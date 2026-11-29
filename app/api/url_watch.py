import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header

from app import url_watch
from app import guest_trial
from app.api.owner import DB, Owner
from app.api.watch import Subscription, call, watch_errors

router = APIRouter(prefix="/api/url-watch")


class SourceSubscription(Subscription):
    transport: Literal["direct", "apify"] | None = None


@router.post("")
def subscribe(body: SourceSubscription, identity: Owner, db: DB):
    guest_trial.forbid(identity)
    return call(url_watch.subscribe, db, identity, body.revision, body.transport)


@router.get("/{watch_id}")
def status(watch_id: uuid.UUID, identity: Owner, db: DB):
    return call(url_watch.status, db, identity, str(watch_id))


@router.get("/{watch_id}/review")
def current_review(watch_id: uuid.UUID, identity: Owner, db: DB):
    return call(url_watch.status, db, identity, str(watch_id), review_only=True)


@router.delete("/{watch_id}")
def pause(watch_id: uuid.UUID, identity: Owner, db: DB):
    return call(url_watch.pause, db, identity, str(watch_id))


@router.post("/{watch_id}/wake")
async def wake(watch_id: uuid.UUID, body: url_watch.SourceWake, db: DB,
               signature: Annotated[str, Header(alias="X-Day-One-Signature")] = ""):
    with watch_errors():
        return await url_watch.wake(db, str(watch_id), body, signature)
