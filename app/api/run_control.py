import json
from contextlib import closing
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Response

from app.api.owner import DB, OwnedRequest
from app.orchestrator.fixture import encode

router = APIRouter(prefix="/api")
PAGE_BYTES = 64 * 1024
PAYLOAD_BYTES = 16 * 1024


@router.post("/requests/{request_id}/cancel")
def cancel(key: OwnedRequest, db: DB):
    return db.cancel_baseline(key)


@router.get("/runs/{request_id}/events", response_class=Response)
def history(key: OwnedRequest, db: DB, last_event_id: Annotated[str, Header()] = "0",
            limit: Annotated[int, Query(ge=1, le=100)] = 50):
    if not last_event_id.isascii() or not last_event_id.isdigit() or len(last_event_id) > 19:
        raise HTTPException(422, "Invalid Last-Event-ID")
    cursor = int(last_event_id)
    if cursor > (1 << 63) - 1:
        raise HTTPException(422, "Invalid Last-Event-ID")
    with closing(db.connect()) as conn:
        conn.execute("BEGIN")
        state = conn.execute("SELECT state FROM requests WHERE request_key=?", (key,)).fetchone()["state"]
        rows = conn.execute(
            """SELECT seq,substr(kind,1,64) AS kind,attempt,substr(occurred_at,1,64) AS occurred_at,
               CASE WHEN length(CAST(payload AS BLOB))<=? THEN payload END AS payload
               FROM events WHERE request_key=? AND seq>? ORDER BY seq LIMIT ?""", (PAYLOAD_BYTES, key, cursor, limit + 1),
        ).fetchall()
    frames = []
    size = 0
    for row in rows[:limit]:
        event = dict(row)
        event["payload"] = json.loads(row["payload"]) if row["payload"] is not None else {"omitted": "event_size_limit"}
        data = encode(event)
        if len(data) > PAGE_BYTES - 64:
            event["payload"] = {"omitted": "event_size_limit"}
            data = encode(event)
        frame = f"id: {row['seq']}\nevent: run\ndata: {data}\n\n".encode("ascii")
        if size + len(frame) > PAGE_BYTES:
            break
        frames.append(frame)
        size += len(frame)
        cursor = row["seq"]
    headers = {"X-Last-Event-ID": str(cursor), "X-More-Events": str(len(rows) > len(frames)).lower(),
               "X-Run-State": state, "Cache-Control": "no-store"}
    if not frames and state not in {"QUEUED", "RUNNING"}:
        return Response(status_code=204, headers=headers)
    return Response(b"".join(frames) or b"retry: 2000\n\n", media_type="text/event-stream", headers=headers)
