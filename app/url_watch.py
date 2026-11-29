import asyncio
import hmac
import json
import os
import re
import uuid
from contextlib import closing
from dataclasses import dataclass, replace
from typing import Literal

import aiohttp
from starlette.concurrency import run_in_threadpool

from app import watch
from app.docs_ingestion import fetch, review
from app.orchestrator import rookies
from app.orchestrator.fixture import encode, revision

SCHEMA = """
CREATE TABLE IF NOT EXISTS url_watches (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES owners(id), target TEXT NOT NULL,
    approval TEXT NOT NULL, generation INTEGER NOT NULL DEFAULT 1, enabled INTEGER NOT NULL DEFAULT 1,
    UNIQUE(owner,target), FOREIGN KEY(owner,approval) REFERENCES url_approvals(owner,digest)
);
CREATE TABLE IF NOT EXISTS url_watch_wakes (
    nonce TEXT PRIMARY KEY, watch_id TEXT NOT NULL REFERENCES url_watches(id), generation INTEGER NOT NULL,
    stamp INTEGER NOT NULL, attempted INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL,
    source_sha256 TEXT, review_id INTEGER REFERENCES url_reviews(sequence)
);
CREATE INDEX IF NOT EXISTS url_wakes_by_watch ON url_watch_wakes(watch_id,stamp);
CREATE TABLE IF NOT EXISTS url_watch_retries (
    original_nonce TEXT PRIMARY KEY REFERENCES url_watch_wakes(nonce),
    retry_nonce TEXT NOT NULL UNIQUE REFERENCES url_watch_wakes(nonce)
);
CREATE TABLE IF NOT EXISTS url_watch_apify (
    watch_id TEXT NOT NULL REFERENCES url_watches(id), generation INTEGER NOT NULL, binding TEXT NOT NULL,
    PRIMARY KEY(watch_id,generation)
);
CREATE TABLE IF NOT EXISTS url_watch_alerts (
    id INTEGER PRIMARY KEY, watch_id TEXT NOT NULL REFERENCES url_watches(id), generation INTEGER NOT NULL,
    review_id INTEGER NOT NULL REFERENCES url_reviews(sequence), kind TEXT NOT NULL, changes TEXT NOT NULL,
    UNIQUE(watch_id,generation,review_id,kind)
);
"""

FETCH_LEASE = 60
MIN_FETCH_INTERVAL = 300
DAILY_FETCHES = 4
OWNER_HOURLY_FETCHES = 12


class SourceWake(watch.Wake):
    kind: Literal["source_change"]


@dataclass(frozen=True)
class ApifySource:
    connection: str
    dataset: str
    owner: str
    url: str

    @classmethod
    def configured(cls, owner, url):
        if (os.environ.get("DAY_ONE_APIFY_WATCH_OWNER"), os.environ.get("DAY_ONE_APIFY_WATCH_URL")) != (owner, url):
            return None
        connection = os.environ.get("DAY_ONE_APIFY_WATCH_CONNECTION_ID", "")
        dataset = os.environ.get("DAY_ONE_APIFY_WATCH_DATASET_ID", "")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", connection) or not re.fullmatch(r"[a-zA-Z0-9]{1,64}", dataset):
            return None
        return cls(connection, dataset, owner, url)

    @property
    def binding(self):
        return revision([self.owner, self.url, self.connection, self.dataset])

    async def fetch(self):
        endpoint = f"https://api.sprites.dev/v1/gateway/custom_api/{self.connection}/v2/datasets/{self.dataset}/items"
        try:
            async with asyncio.timeout(18), aiohttp.ClientSession(
                trust_env=False, auto_decompress=False, cookie_jar=aiohttp.DummyCookieJar(),
                headers={"Accept": "application/json", "Accept-Encoding": "identity"},
            ) as session:
                async with session.get(endpoint, allow_redirects=False, params={
                    "limit": "1", "desc": "1", "fields": "url,markdown",
                }) as response:
                    if response.status != 200 or response.content_type != "application/json":
                        raise fetch.ReviewError("Apify snapshot unavailable")
                    rows = json.loads((await fetch.read_body(response, fetch.MAX_BYTES)).decode("utf-8"))
        except (aiohttp.ClientError, OSError, TimeoutError, RecursionError) as error:
            raise fetch.ReviewError("Apify snapshot fetch failed") from error
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
            raise fetch.ReviewError("Expected one Apify snapshot")
        row = rows[0]
        markdown = row.get("markdown")
        if set(row) != {"url", "markdown"} or row["url"] != self.url or not isinstance(markdown, str) or not markdown.strip():
            raise fetch.ReviewError("Invalid Apify snapshot for the approved source")
        return fetch.Snapshot((self.url,), "text/markdown", markdown.encode("utf-8"))


@dataclass(frozen=True)
class Refresh:
    owner: str
    generation: int
    review_id: int
    plan: dict
    policy: dict
    apify: ApifySource | None = None


def apify_binding(db, target):
    row = db.execute("SELECT binding FROM url_watch_apify WHERE watch_id=? AND generation=?",
                     (target["id"], target["generation"])).fetchone()
    return row["binding"] if row else None


def owned(conn, owner, key):
    row = conn.execute("SELECT * FROM url_watches WHERE id=? AND owner=?", (key, owner)).fetchone()
    if row is None:
        raise watch.WatchMissing()
    return row


def reconcile_fetches(db, key, generation, stamp):
    expires_before = stamp - FETCH_LEASE
    db.execute(
        """UPDATE url_watch_wakes SET state=CASE WHEN stamp<=? THEN 'INTERRUPTED' ELSE 'SUPERSEDED' END
           WHERE watch_id=? AND state='FETCHING' AND (stamp<=? OR generation!=?)""",
        (expires_before, key, expires_before, generation),
    )


def subscribe(store, owner, digest, transport=None):
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return subscribe_in(db, owner, digest, transport)


def subscribe_in(db, owner, digest, transport=None):
    approval = review.approval_record(db, owner, digest)
    if approval is None:
        raise watch.WatchMissing()
    target = approval["target"]
    head = review.head(db, owner, target)
    if approval["current_digest"] != digest or head["sequence"] != approval["sequence"]:
        raise watch.WatchConflict("Review and approve the current URL revision before enrollment")
    prior = db.execute("SELECT * FROM url_watches WHERE owner=? AND target=?", (owner, target)).fetchone()
    previous_binding = apify_binding(db, prior) if prior else None
    binding = None
    if transport == "apify" or (transport is None and previous_binding):
        source = ApifySource.configured(owner, json.loads(head["plan"])["source_url"])
        if source is None or (transport is None and source.binding != previous_binding):
            raise watch.WatchUnavailable("Configure and explicitly enroll the approved Apify dataset")
        binding = source.binding
    row = db.execute(
        """INSERT INTO url_watches(id,owner,target,approval) VALUES (?,?,?,?)
           ON CONFLICT(owner,target) DO UPDATE SET enabled=1,approval=excluded.approval,
           generation=generation+(enabled=0 OR approval!=excluded.approval OR ?) RETURNING id,generation""",
        (str(uuid.uuid4()), owner, target, digest, binding != previous_binding),
    ).fetchone()
    if binding:
        db.execute("INSERT OR IGNORE INTO url_watch_apify VALUES (?,?,?)", (row["id"], row["generation"], binding))
    reconcile_fetches(db, row["id"], row["generation"], int(rookies.now().timestamp()))
    return {"watch_id": row["id"], "revision": digest, "generation": row["generation"], "enabled": True,
            "transport": "apify" if binding else "direct"}


def pause(store, owner, key):
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        target = owned(db, owner, key)
        generation = db.execute(
            "UPDATE url_watches SET generation=generation+enabled,enabled=0 WHERE id=? RETURNING generation", (key,),
        ).fetchone()[0]
        if generation != target["generation"]:
            db.execute("""INSERT INTO url_watch_apify SELECT watch_id,?,binding FROM url_watch_apify
                          WHERE watch_id=? AND generation=?""", (generation, key, target["generation"]))
        reconcile_fetches(db, key, generation, int(rookies.now().timestamp()))
        return {"watch_id": key, "enabled": False}


def status(store, owner, key, *, review_only=False):
    with closing(store.connect()) as db:
        db.execute("BEGIN")
        target = owned(db, owner, key)
        if review_only:
            current = review.head(db, owner, target["target"])
            return {"review_id": current["sequence"], "revision": current["digest"], "plan": json.loads(current["plan"])}
        wakes = db.execute(
            """SELECT w.nonce AS event_id,w.stamp,w.source_sha256,w.review_id,r.original_nonce AS retry_of,
                      CASE WHEN a.binding IS NULL THEN 'direct' ELSE 'apify' END AS transport,
                      CASE WHEN w.state='FETCHING' AND w.stamp<=? THEN 'INTERRUPTED' ELSE w.state END AS state
               FROM url_watch_wakes w LEFT JOIN url_watch_retries r ON w.nonce=r.retry_nonce
               LEFT JOIN url_watch_apify a ON a.watch_id=w.watch_id AND a.generation=w.generation
               WHERE w.watch_id=? ORDER BY w.rowid DESC LIMIT 30""", (int(rookies.now().timestamp()) - FETCH_LEASE, key),
        )
        alerts = db.execute(
            """SELECT a.id,a.kind,a.review_id,a.changes,a.generation,d.delivered_at FROM url_watch_alerts a
               LEFT JOIN watch_deliveries d ON d.collection='url-watch' AND d.alert_id=a.id
               WHERE a.watch_id=? ORDER BY a.id DESC LIMIT 30""",
            (key,),
        )
        return {"watch_id": key, "revision": target["approval"], "enabled": bool(target["enabled"]),
                "generation": target["generation"], "transport": "apify" if apify_binding(db, target) else "direct",
                "wakes": [dict(row) for row in wakes],
                "alerts": [{**dict(row), "changes": json.loads(row["changes"])} for row in alerts]}


def alert(db, target, review_id, kind, changes):
    db.execute(
        """INSERT OR IGNORE INTO url_watch_alerts(watch_id,generation,review_id,kind,changes) VALUES (?,?,?,?,?)""",
        (target["id"], target["generation"], review_id, kind, encode(changes)),
    )


def current(db, target):
    owner = target["owner"]
    head = review.head(db, owner, target["target"])
    approval = review.approval_record(db, owner, target["approval"])
    if approval["sequence"] != head["sequence"] or target["approval"] != approval["current_digest"]:
        has_alert = db.execute(
            "SELECT 1 FROM url_watch_alerts WHERE watch_id=? AND generation=? AND review_id=?",
            (target["id"], target["generation"], head["sequence"]),
        ).fetchone()
        if not has_alert:
            alert(db, target, head["sequence"], "review_superseded", [])
        return None
    return Refresh(owner, target["generation"], head["sequence"],
                   json.loads(head["plan"]), json.loads(approval["policy"]))


def describe_wake(key, body, row):
    return {"watch_id": key, "kind": body.kind, "event_id": body.event_id, "state": row["state"],
            "source_sha256": row["source_sha256"], "review_id": row["review_id"]}


def receipt(db, key, body, state, source_sha256=None, review_id=None):
    row = db.execute(
        """UPDATE url_watch_wakes SET state=?,source_sha256=?,review_id=?
           WHERE watch_id=? AND nonce=? AND state IN ('RECEIVED','FETCHING') RETURNING state,source_sha256,review_id""",
        (state, source_sha256, review_id, key, body.event_id),
    ).fetchone()
    if row is None:
        raise watch.WatchConflict("URL Watch reservation is no longer active")
    return describe_wake(key, body, row)


def reserve(store, key, body, signature):
    if not hmac.compare_digest(watch.signature_for(key, body, "url-watch").encode(), signature.encode()):
        raise watch.InvalidSignature()
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        now = rookies.now()
        stamp = int(now.timestamp())
        if abs(stamp - body.timestamp) > 300:
            raise watch.InvalidSignature()
        target = db.execute("SELECT * FROM url_watches WHERE id=?", (key,)).fetchone()
        if target is None:
            raise watch.WatchMissing()
        if db.execute("SELECT 1 FROM url_watch_wakes WHERE nonce=?", (body.event_id,)).fetchone():
            raise watch.WatchConflict("Scheduler nonce already consumed")
        accepted = db.execute(
            "SELECT count(*) FROM url_watch_wakes WHERE watch_id=? AND stamp>?", (key, stamp - 3600),
        ).fetchone()[0]
        if accepted >= watch.HOURLY_WAKES:
            raise watch.WatchConflict("Hourly documentation wake limit reached")
        db.execute(
            "INSERT INTO url_watch_wakes(nonce,watch_id,generation,stamp,state) VALUES (?,?,?,?,?)",
            (body.event_id, key, target["generation"], stamp, "RECEIVED"),
        )
        reconcile_fetches(db, key, target["generation"], stamp)
        if not target["enabled"]:
            return receipt(db, key, body, "PAUSED")
        refresh = current(db, target)
        if refresh is None:
            head = review.head(db, target["owner"], target["target"])
            return receipt(db, key, body, "AWAITING_APPROVAL", review_id=head["sequence"])
        binding = apify_binding(db, target)
        if binding:
            source = ApifySource.configured(target["owner"], refresh.plan["source_url"])
            if source is None or source.binding != binding:
                return receipt(db, key, body, "APIFY_UNAVAILABLE")
            refresh = replace(refresh, apify=source)
        previous = db.execute(
            """SELECT w.nonce,w.state,w.stamp,r.original_nonce AS retry_of FROM url_watch_wakes w
               LEFT JOIN url_watch_retries r ON r.retry_nonce=w.nonce WHERE w.watch_id=? AND w.generation=?
               AND w.attempted=1 ORDER BY w.rowid DESC LIMIT 1""", (key, target["generation"]),
        ).fetchone()
        retry_of = None
        if previous and previous["state"] == "INTERRUPTED" and previous["retry_of"] is None:
            retry_of = previous["nonce"]
        elif previous and previous["stamp"] > stamp - MIN_FETCH_INTERVAL:
            state = "DEFERRED" if previous["state"] == "INTERRUPTED" else "COALESCED"
            return receipt(db, key, body, state)
        midnight = now.astimezone(rookies.WAT).replace(hour=0, minute=0, second=0, microsecond=0)
        daily = db.execute(
            "SELECT count(*) FROM url_watch_wakes WHERE watch_id=? AND attempted=1 AND stamp>=?",
            (key, int(midnight.timestamp())),
        ).fetchone()[0]
        hourly = db.execute(
            """SELECT count(*) FROM url_watch_wakes s JOIN url_watches w ON w.id=s.watch_id
               WHERE w.owner=? AND s.attempted=1 AND s.stamp>?""", (target["owner"], stamp - 3600),
        ).fetchone()[0]
        if daily >= DAILY_FETCHES or hourly >= OWNER_HOURLY_FETCHES:
            return receipt(db, key, body, "DEFERRED")
        if retry_of:
            db.execute("INSERT INTO url_watch_retries(original_nonce,retry_nonce) VALUES (?,?)", (retry_of, body.event_id))
        db.execute("UPDATE url_watch_wakes SET attempted=1,state='FETCHING' WHERE nonce=?", (body.event_id,))
        return refresh


def finish(store, key, body, refresh, snapshot, plan, redirect_blocked):
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        target = owned(db, refresh.owner, key)
        request = db.execute(
            """SELECT state,stamp,source_sha256,review_id FROM url_watch_wakes
               WHERE watch_id=? AND generation=? AND nonce=?""", (key, refresh.generation, body.event_id),
        ).fetchone()
        if request is None:
            raise watch.WatchConflict("Unknown URL Watch reservation")
        if request["state"] != "FETCHING":
            return describe_wake(key, body, request)
        if int(rookies.now().timestamp()) - request["stamp"] >= FETCH_LEASE:
            return receipt(db, key, body, "INTERRUPTED")
        if not target["enabled"] or target["generation"] != refresh.generation:
            return receipt(db, key, body, "SUPERSEDED")
        if current(db, target) is None:
            return receipt(db, key, body, "SUPERSEDED")
        if redirect_blocked:
            alert(db, target, refresh.review_id, "redirect_review_required", ["redirect_scope"])
            return receipt(db, key, body, "REDIRECT_REVIEW_REQUIRED", review_id=refresh.review_id)
        if snapshot is None:
            return receipt(db, key, body, "FETCH_FAILED")
        digest = plan["source_sha256"]
        old = refresh.plan
        same_route = plan["redirect_chain"] == old["redirect_chain"] and plan["media_type"] == old["media_type"]
        if same_route and digest == old["source_sha256"]:
            return receipt(db, key, body, "UNCHANGED", digest, refresh.review_id)
        if same_route:
            old_bytes = db.execute("SELECT source FROM url_reviews WHERE sequence=?", (refresh.review_id,)).fetchone()[0]
            if normalized(snapshot.data) == normalized(old_bytes):
                return receipt(db, key, body, "COSMETIC", digest, refresh.review_id)
        changes = [name for name in ("redirect_chain", "media_type", "referenced_hosts", "candidate_package_hosts",
                                     "credential_names_mentioned", "examples") if old[name] != plan[name]]
        new = review.record_in(db, refresh.owner, plan, snapshot, refresh.review_id)
        alert(db, target, new["review_id"], "source_changed", changes or ["document_text"])
        return receipt(db, key, body, "AWAITING_APPROVAL", digest, new["review_id"])


def normalized(data):
    return data.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")


async def wake(store, key, body, signature):
    refresh = await run_in_threadpool(reserve, store, key, body, signature)
    if not isinstance(refresh, Refresh):
        return refresh
    old = refresh.plan
    redirect_blocked = False
    try:
        snapshot = (await refresh.apify.fetch() if refresh.apify else
                    await fetch.fetch(old["source_url"], old["redirect_hosts"]))
        candidate = review.Candidate(url=old["source_url"], goal=old["goal"], redirect_hosts=old["redirect_hosts"],
                                     execution_hosts=refresh.policy["execution_hosts"], effects=refresh.policy["effects"])
        plan = await run_in_threadpool(review.make_plan, candidate, old["goal"], snapshot)
    except fetch.RedirectScopeError:
        redirect_blocked = True
        snapshot, plan = None, None
    except (ValueError, OSError, TimeoutError):
        snapshot, plan = None, None
    return await run_in_threadpool(finish, store, key, body, refresh, snapshot, plan, redirect_blocked)
