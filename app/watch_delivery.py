import logging
import os
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass, field
from time import time

import anyio
import httpx
from starlette.concurrency import run_in_threadpool

SCHEMA = """
CREATE TABLE IF NOT EXISTS watch_deliveries (
    collection TEXT NOT NULL CHECK(collection IN ('watch', 'url-watch')),
    alert_id INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    available_at INTEGER NOT NULL,
    lease TEXT,
    delivered_at INTEGER,
    PRIMARY KEY(collection,alert_id)
);
"""
LEASE_SECONDS = 60
ACK_HEADER = "X-Day-One-Delivery-ID"
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Destination:
    owner: str
    url: httpx.URL
    token: str = field(repr=False)

    @classmethod
    def configured(cls):
        owner = os.getenv("DAY_ONE_WATCH_ALERT_OWNER", "")
        address = os.getenv("DAY_ONE_WATCH_ALERT_URL", "")
        token = os.getenv("DAY_ONE_WATCH_ALERT_TOKEN", "")
        if not any((owner, address, token)):
            return None
        try:
            url = httpx.URL(address)
        except httpx.InvalidURL:
            raise ValueError("Configure a valid HTTPS Watch alert destination") from None
        if url.scheme != "https" or not url.host or url.userinfo or url.query or url.fragment:
            raise ValueError("Configure an HTTPS Watch alert destination without credentials, query or fragment")
        if not owner or len(token) < 32 or not token.isascii() or not token.isprintable() or " " in token:
            raise ValueError("Configure a Watch alert owner and a private destination token of at least 32 bytes")
        return cls(owner, url, token)


@dataclass(frozen=True)
class Delivery:
    collection: str
    alert_id: int
    watch_id: str
    kind: str
    lease: str
    attempts: int

    @property
    def key(self):
        return f"{self.collection}:{self.watch_id}:{self.alert_id}"


def claim(store, owner, now):
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """WITH alerts AS (
                   SELECT 'watch' AS collection,a.id AS alert_id,a.watch_id,a.kind FROM watch_outbox a
                   JOIN watch_targets t ON t.id=a.watch_id WHERE t.owner=? AND t.enabled=1 AND a.resolved_by IS NULL
                   UNION ALL
                   SELECT 'url-watch',a.id,a.watch_id,a.kind FROM url_watch_alerts a
                   JOIN url_watches t ON t.id=a.watch_id JOIN url_reviews r ON r.sequence=a.review_id
                   WHERE t.owner=? AND t.enabled=1 AND a.generation=t.generation
                     AND r.sequence=(SELECT max(sequence) FROM url_reviews
                                     WHERE owner=r.owner AND target=r.target)
               )
               SELECT alerts.*,coalesce(d.attempts,0) AS attempts FROM alerts
               LEFT JOIN watch_deliveries d USING(collection,alert_id)
               WHERE d.delivered_at IS NULL AND coalesce(d.available_at,0)<=?
               ORDER BY coalesce(d.available_at,0),collection,alert_id LIMIT 1""",
            (owner, owner, now),
        ).fetchone()
        if row is None:
            return None
        lease = uuid.uuid4().hex
        db.execute(
            """INSERT INTO watch_deliveries(collection,alert_id,attempts,available_at,lease) VALUES (?,?,1,?,?)
               ON CONFLICT(collection,alert_id) DO UPDATE SET
               attempts=attempts+1,available_at=excluded.available_at,lease=excluded.lease""",
            (row["collection"], row["alert_id"], now + LEASE_SECONDS, lease),
        )
        return Delivery(row["collection"], row["alert_id"], row["watch_id"], row["kind"], lease, row["attempts"] + 1)


def settle(store, delivery, acknowledged, now):
    backoff = min(300, 5 * 2 ** min(delivery.attempts - 1, 6))
    with closing(store.connect()) as db, db:
        db.execute(
            """UPDATE watch_deliveries SET lease=NULL,available_at=?,delivered_at=?
               WHERE collection=? AND alert_id=? AND lease=?""",
            (now + backoff, now if acknowledged else None, delivery.collection, delivery.alert_id, delivery.lease),
        )


async def dispatch(store, destination, client):
    delivery = await run_in_threadpool(claim, store, destination.owner, int(time()))
    if delivery is None:
        return False
    payload = {"delivery_id": delivery.key, "collection": delivery.collection, "watch_id": delivery.watch_id,
               "alert_id": delivery.alert_id, "kind": delivery.kind}
    headers = {"Idempotency-Key": delivery.key, "Authorization": "Bearer " + destination.token}
    acknowledged = False
    try:
        with anyio.fail_after(10):
            async with client.stream("POST", destination.url, json=payload, headers=headers) as response:
                acknowledged = response.is_success and response.headers.get(ACK_HEADER) == delivery.key
    except (httpx.HTTPError, TimeoutError):
        pass
    await run_in_threadpool(settle, store, delivery, acknowledged, int(time()))
    return True


async def serve(store, destination):
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=8) as client:
        while True:
            try:
                sent = await dispatch(store, destination, client)
            except sqlite3.Error:
                LOGGER.warning("Watch delivery database unavailable")
                sent = False
            await anyio.sleep(0.25 if sent else 2)
