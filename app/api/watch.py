import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app import watch
from app.api.owner import DB, Owner

router = APIRouter(prefix="/api/watch")


class Subscription(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")


def call(operation, *args):
    try:
        return operation(*args)
    except watch.WatchMissing as error:
        raise HTTPException(404, "Watch or fixture approval unavailable") from error
    except watch.InvalidSignature as error:
        raise HTTPException(401, "Invalid scheduler signature or timestamp") from error
    except watch.WatchConflict as error:
        raise HTTPException(409, str(error)) from error
    except watch.WatchUnavailable as error:
        raise HTTPException(503, str(error)) from error


@router.post("")
def subscribe(body: Subscription, identity: Owner, db: DB):
    return call(watch.subscribe, db, identity, body.revision)


@router.get("/{watch_id}")
def status(watch_id: uuid.UUID, identity: Owner, db: DB):
    return call(watch.status, db, identity, str(watch_id))


@router.delete("/{watch_id}")
def pause(watch_id: uuid.UUID, identity: Owner, db: DB):
    return call(watch.pause, db, identity, str(watch_id))


@router.post("/{watch_id}/wake")
def wake(watch_id: uuid.UUID, body: watch.Wake, db: DB,
         signature: Annotated[str, Header(alias="X-Day-One-Signature")] = ""):
    return call(watch.wake, db, str(watch_id), body, signature)
