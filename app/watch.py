import hashlib
import hmac
import json
import os
import uuid
from contextlib import closing
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.orchestrator import fixture, rookies

SCHEMA = """
CREATE TABLE IF NOT EXISTS watch_targets (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    guide TEXT NOT NULL,
    revision TEXT NOT NULL,
    checked_plan TEXT NOT NULL,
    raw_digest TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    UNIQUE(owner, guide),
    FOREIGN KEY(owner,revision) REFERENCES approvals(owner,revision)
);
CREATE TABLE IF NOT EXISTS watch_runs (
    request_id TEXT PRIMARY KEY REFERENCES owner_requests(request_id),
    watch_id TEXT NOT NULL REFERENCES watch_targets(id),
    revision TEXT NOT NULL,
    day TEXT NOT NULL,
    series TEXT NOT NULL,
    outcome TEXT,
    signature TEXT,
    finished_seq INTEGER
);
CREATE TABLE IF NOT EXISTS watch_days (
    watch_id TEXT NOT NULL REFERENCES watch_targets(id),
    revision TEXT NOT NULL,
    day TEXT NOT NULL,
    request_id TEXT NOT NULL REFERENCES watch_runs(request_id),
    PRIMARY KEY(watch_id,revision,day)
);
CREATE TABLE IF NOT EXISTS watch_wakes (
    nonce TEXT PRIMARY KEY,
    watch_id TEXT NOT NULL REFERENCES watch_targets(id),
    stamp INTEGER NOT NULL,
    receipt TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS watch_wake_time ON watch_wakes(watch_id,stamp);
CREATE TABLE IF NOT EXISTS watch_outbox (
    id INTEGER PRIMARY KEY,
    watch_id TEXT NOT NULL REFERENCES watch_targets(id),
    kind TEXT NOT NULL,
    signature TEXT NOT NULL,
    series TEXT NOT NULL,
    evidence TEXT NOT NULL,
    resolved_by TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS watch_open_incident
    ON watch_outbox(watch_id,kind,series,signature) WHERE resolved_by IS NULL;
"""

DAILY_RUNS = 2
HOURLY_WAKES = 24


class WatchMissing(Exception):
    pass


class WatchConflict(ValueError):
    pass


class InvalidSignature(Exception):
    pass


class WatchUnavailable(Exception):
    pass


class Wake(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["nightly", "source_change"]
    event_id: str = Field(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_.-]+$")
    timestamp: int = Field(ge=0, le=9999999999)


def signing_payload(watch_id, body, collection="watch"):
    return "\n".join((str(body.timestamp), body.event_id, "POST", f"/api/{collection}/{watch_id}/wake",
                      fixture.encode(body.model_dump()))).encode()


def signature_for(watch_id, body, collection="watch"):
    variable = "DAY_ONE_VISITOR_WATCH_SECRET" if collection == "visitor-watch" else "DAY_ONE_WATCH_SECRET"
    secret = os.environ.get(variable, "").encode()
    if len(secret) < 32:
        raise WatchUnavailable("Configure the scheduler signing secret")
    return hmac.digest(secret, signing_payload(watch_id, body, collection), "sha256").hex()


def source_digests(plan):
    normalized = {**plan, "source": json.loads(plan["source"])}
    return hashlib.sha256(plan["source"].encode()).hexdigest(), fixture.revision(normalized)


def owner_watch(db, owner, watch_id):
    target = db.execute("SELECT * FROM watch_targets WHERE owner=? AND id=?", (owner, watch_id)).fetchone()
    if target is None:
        raise WatchMissing()
    return target


def cancel_queued(store, db, watch_id, reason):
    queued = db.execute(
        """UPDATE requests SET state='CANCELLED' WHERE state='QUEUED' AND request_key IN
           (SELECT request_id FROM watch_runs WHERE watch_id=?) RETURNING request_key""", (watch_id,),
    ).fetchall()
    for row in queued:
        store.event(db, row["request_key"], 0, "cancelled", {"reason": reason})


def subscribe(store, owner, revision):
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        approved = db.execute(
            "SELECT guide,plan FROM approvals WHERE owner=? AND revision=?", (owner, revision),
        ).fetchone()
        if approved is None or approved["guide"] not in fixture.GUIDES:
            raise WatchMissing()
        try:
            plan = fixture.preview(approved["guide"])
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise WatchConflict("The owned fixture cannot produce a current Watch plan") from error
        if fixture.revision(plan) != revision or json.loads(approved["plan"]) != plan:
            raise WatchConflict("Approve the current fixture revision before enabling Watch")
        raw, normalized = source_digests(plan)
        existing = db.execute(
            "SELECT id,revision FROM watch_targets WHERE owner=? AND guide=?", (owner, approved["guide"]),
        ).fetchone()
        if existing is None:
            watch_id = str(uuid.uuid4())
            db.execute(
                """INSERT INTO watch_targets(id,owner,guide,revision,checked_plan,raw_digest)
                   VALUES (?,?,?,?,?,?)""", (watch_id, owner, approved["guide"], revision, normalized, raw),
            )
        else:
            watch_id = existing["id"]
            if existing["revision"] != revision:
                cancel_queued(store, db, watch_id, "watch_revision_replaced")
            db.execute("UPDATE watch_targets SET revision=?,enabled=1 WHERE id=?", (revision, watch_id))
            db.execute(
                """UPDATE watch_outbox SET resolved_by=? WHERE watch_id=? AND kind='approval'
                   AND signature=? AND resolved_by IS NULL""", (revision, watch_id, revision),
            )
        return {"watch_id": watch_id, "revision": revision, "enabled": True}


def pause(store, owner, watch_id):
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        owner_watch(db, owner, watch_id)
        db.execute("UPDATE watch_targets SET enabled=0 WHERE id=?", (watch_id,))
        cancel_queued(store, db, watch_id, "watch_paused")
        return {"watch_id": watch_id, "enabled": False}


def status(store, owner, watch_id):
    with closing(store.connect()) as db:
        db.execute("BEGIN")
        target = owner_watch(db, owner, watch_id)
        wakes = db.execute(
            "SELECT receipt FROM watch_wakes WHERE watch_id=? ORDER BY rowid DESC LIMIT 30", (watch_id,),
        )
        alerts = db.execute(
            """SELECT a.id,a.kind,a.evidence,a.resolved_by,d.delivered_at FROM watch_outbox a
               LEFT JOIN watch_deliveries d ON d.collection='watch' AND d.alert_id=a.id
               WHERE a.watch_id=? ORDER BY a.id DESC LIMIT 30""", (watch_id,),
        )
        runs = db.execute(
            """SELECT w.request_id,w.revision,w.day,r.state FROM watch_runs w
               JOIN requests r ON r.request_key=w.request_id WHERE w.watch_id=? ORDER BY w.rowid DESC LIMIT 30""",
            (watch_id,),
        )
        return {"watch_id": watch_id, "guide": target["guide"], "enabled": bool(target["enabled"]),
                "revision": target["revision"], "wakes": [json.loads(r[0]) for r in wakes],
                "runs": [dict(r) for r in runs],
                "outbox": [{**dict(r), "evidence": json.loads(r["evidence"])} for r in alerts]}


def add_alert(db, watch_id, kind, signature, series, evidence):
    db.execute(
        """INSERT OR IGNORE INTO watch_outbox(watch_id,kind,signature,series,evidence) VALUES (?,?,?,?,?)""",
        (watch_id, kind, signature, series, fixture.encode(evidence)),
    )


def completed(db, key):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='watch_runs'").fetchone():
        return
    run = db.execute(
        """SELECT w.*,r.state FROM watch_runs w JOIN requests r ON r.request_key=w.request_id
           WHERE w.request_id=? AND w.outcome IS NULL""", (key,),
    ).fetchone()
    if run is None:
        return
    watch_id, series = run["watch_id"], run["series"]
    last = db.execute(
        "SELECT payload FROM events WHERE request_key=? AND kind='step' ORDER BY seq DESC LIMIT 1", (key,),
    ).fetchone()
    signature = None
    if last and run["state"] == "FAILED":
        step = json.loads(last["payload"])
        known_failure = step.get("diagnostic") == fixture.MISSING_SDK or (
            step.get("exit_code") == 0 and step.get("stdout") == "21\n"
        )
        if step.get("step") == "calculate" and known_failure:
            signature = fixture.revision({k: step.get(k) for k in ("step", "exit_code", "stdout", "diagnostic")})
    prior = db.execute(
        """SELECT request_id,outcome,signature,revision FROM watch_runs WHERE watch_id=? AND series=?
           AND finished_seq IS NOT NULL ORDER BY finished_seq DESC LIMIT 1""", (watch_id, series),
    ).fetchone()
    db.execute(
        """UPDATE watch_runs SET outcome=?,signature=?,finished_seq=(
            SELECT MAX(seq) FROM events WHERE request_key=? AND kind='finished') WHERE request_id=?""",
        (run["state"], signature, key, key),
    )
    if run["state"] == "PASSED":
        db.execute(
            """UPDATE watch_outbox SET resolved_by=? WHERE watch_id=? AND series=?
               AND kind='regression' AND resolved_by IS NULL""", (key, watch_id, series),
        )
    elif signature and prior and prior["signature"] == signature and prior["revision"] == run["revision"]:
        good = db.execute(
            """SELECT request_id FROM watch_runs WHERE watch_id=? AND series=? AND outcome='PASSED'
               ORDER BY finished_seq DESC LIMIT 1""", (watch_id, series),
        ).fetchone()
        if good:
            add_alert(db, watch_id, "regression", signature, series, {
                "last_good": good["request_id"], "first_failure": prior["request_id"], "confirmation": key,
                "action": "Review the two matching failed fixture runs against the last passing run.",
            })


def schedule(store, db, target, body, day):
    watch_id = target["id"]
    result = {"watch_id": watch_id, "kind": body.kind, "event_id": body.event_id,
              "timestamp": body.timestamp, "approved_revision": target["revision"]}
    if not target["enabled"]:
        return {**result, "state": "PAUSED"}
    try:
        plan = fixture.preview(target["guide"])
        raw, normalized = source_digests(plan)
    except OSError:
        return {**result, "state": "BLOCKED", "reason": "Owned fixture preview unavailable"}
    except (KeyError, TypeError, ValueError):
        return {**result, "state": "AWAITING_APPROVAL", "reason": "Changed fixture cannot produce an approved plan"}
    current = fixture.revision(plan)
    db.execute(
        """UPDATE watch_outbox SET resolved_by=? WHERE watch_id=? AND kind='approval'
           AND signature!=? AND resolved_by IS NULL""", (current, watch_id, current),
    )
    result.update(observed_revision=current, source_sha256=raw, plan_sha256=normalized)
    raw_changed = raw != target["raw_digest"]
    changed = normalized != target["checked_plan"]
    db.execute("UPDATE watch_targets SET raw_digest=? WHERE id=?", (raw, watch_id))
    if body.kind == "source_change" and not changed:
        return {**result, "state": "COSMETIC" if raw_changed else "UNCHANGED"}
    if current != target["revision"]:
        if changed:
            add_alert(db, watch_id, "approval", current, "", {
                "approved_revision": target["revision"], "observed_revision": current,
                "action": "Preflight and approve the changed fixture, then update this watch.",
            })
        return {**result, "state": "AWAITING_APPROVAL"}
    existing = db.execute(
        """SELECT w.request_id FROM watch_runs w JOIN requests r ON w.request_id=r.request_key
           WHERE w.watch_id=? AND w.revision=? AND r.state!='CANCELLED'
           AND (r.state IN ('QUEUED','RUNNING') OR EXISTS
             (SELECT 1 FROM watch_days d WHERE d.request_id=w.request_id AND d.day=?))
           ORDER BY w.rowid DESC LIMIT 1""", (watch_id, current, day),
    ).fetchone()
    if existing:
        key = existing["request_id"]
        db.execute("INSERT OR REPLACE INTO watch_days VALUES (?,?,?,?)", (watch_id, current, day, key))
        return {**result, "state": "COALESCED", "request_id": key}
    today = db.execute("SELECT count(*) FROM watch_runs WHERE watch_id=? AND day=?", (watch_id, day)).fetchone()[0]
    if today >= DAILY_RUNS:
        return {**result, "state": "DEFERRED", "reason": "Daily fixture run limit reached"}
    key = str(uuid.uuid4())
    try:
        store.enqueue(db, key, target["guide"], current, "watch")
    except ValueError as error:
        raise WatchConflict("Fixture changed while scheduling. Retry the source check.") from error
    db.execute("INSERT INTO owner_requests VALUES (?,?,?)", (target["owner"], f"watch/{key}", key))
    goal = json.loads(plan["source"]).get("goal")
    series = fixture.revision({"profile": plan["profile"], "runtime": plan["python"], "goal": goal, "oracle": plan["oracle"]})
    db.execute(
        "INSERT INTO watch_runs(request_id,watch_id,revision,day,series) VALUES (?,?,?,?,?)",
        (key, watch_id, current, day, series),
    )
    db.execute("INSERT OR REPLACE INTO watch_days VALUES (?,?,?,?)", (watch_id, current, day, key))
    db.execute("UPDATE watch_targets SET checked_plan=? WHERE id=?", (normalized, watch_id))
    return {**result, "state": "QUEUED", "request_id": key}


def wake(store, watch_id, body: Wake, signature: str):
    expected = signature_for(watch_id, body)
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise InvalidSignature()
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        now = rookies.now()
        if abs(now.timestamp() - body.timestamp) > 300:
            raise InvalidSignature()
        target = db.execute("SELECT * FROM watch_targets WHERE id=?", (watch_id,)).fetchone()
        if target is None:
            raise WatchMissing()
        if db.execute("SELECT 1 FROM watch_wakes WHERE nonce=?", (body.event_id,)).fetchone():
            raise WatchConflict("Scheduler nonce already consumed")
        frequency = db.execute(
            "SELECT count(*) FROM watch_wakes WHERE watch_id=? AND stamp>?", (watch_id, int(now.timestamp()) - 3600),
        ).fetchone()[0]
        if frequency >= HOURLY_WAKES:
            raise WatchConflict("Hourly Watch wake limit reached")
        result = schedule(store, db, target, body, now.astimezone(rookies.WAT).date().isoformat())
        db.execute("INSERT INTO watch_wakes VALUES (?,?,?,?)",
                   (body.event_id, watch_id, int(now.timestamp()), fixture.encode(result)))
        return result
