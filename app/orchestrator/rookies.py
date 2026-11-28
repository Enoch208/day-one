import hashlib
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

PRIMARY = "dayone-rookie"
SECONDARY = "dayone-rookie-2"
WAT = ZoneInfo("Africa/Lagos")
Priority = Literal["owner", "background", "hero", "sponsor", "benchmark", "comparison", "watch"]
PRIORITIES = {"owner": 0, "background": 1, "hero": 2, "sponsor": 3, "benchmark": 4, "comparison": 5, "watch": 6}
SCHEMA = """
CREATE TABLE IF NOT EXISTS rookie_capacity (
    worker TEXT PRIMARY KEY,
    authorization TEXT NOT NULL
);
INSERT OR IGNORE INTO rookie_capacity VALUES ('dayone-rookie','default');
CREATE TABLE IF NOT EXISTS rookie_bindings (
    request_key TEXT PRIMARY KEY REFERENCES requests(request_key),
    worker TEXT NOT NULL REFERENCES rookie_capacity(worker)
);
CREATE TABLE IF NOT EXISTS pending_experiments (
    request_key TEXT PRIMARY KEY REFERENCES rookie_bindings(request_key),
    mode TEXT NOT NULL,
    recoverable INTEGER NOT NULL CHECK(recoverable IN (0,1))
);
CREATE TABLE IF NOT EXISTS rookie_reservations (
    fence INTEGER PRIMARY KEY AUTOINCREMENT,
    worker TEXT NOT NULL REFERENCES rookie_capacity(worker),
    request_key TEXT NOT NULL REFERENCES requests(request_key),
    phase TEXT NOT NULL,
    mode TEXT,
    state TEXT NOT NULL CHECK(state IN ('ACTIVE','INTERRUPTED','CLOSED')),
    started TEXT NOT NULL,
    ended TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS rookie_active_worker ON rookie_reservations(worker) WHERE state='ACTIVE';
CREATE UNIQUE INDEX IF NOT EXISTS rookie_active_job ON rookie_reservations(request_key) WHERE state='ACTIVE';
CREATE INDEX IF NOT EXISTS rookie_history ON rookie_reservations(request_key,phase,fence);
"""


class ReservationConflict(ValueError):
    pass


class ScheduleConflict(ReservationConflict):
    pass


def now():
    return datetime.now(WAT)


def lanes(at):
    hour = at.astimezone(WAT).hour
    interactive = [PRIORITIES[name] for name in ("owner", "hero", "sponsor")]
    if 7 <= hour < 22:
        return interactive
    night = [PRIORITIES[name] for name in ("benchmark", "comparison", "background")]
    return night + interactive + ([PRIORITIES["watch"]] if hour == 2 else [])


def next_job(db, worker, order):
    ranks = ",".join("(?,?)" for _ in order)
    params = [value for pair in enumerate(order) for value in pair]
    return db.execute(
        f"""WITH lanes(rank,priority) AS (VALUES {ranks}),
        pending(request_key,phase,mode,recovery) AS (
            SELECT request_key,'baseline',NULL,state='RUNNING' FROM requests WHERE state IN ('RUNNING','QUEUED')
            UNION ALL
            SELECT request_key,'experiment',mode,1 FROM pending_experiments WHERE recoverable=1
        )
        SELECT r.request_key,r.priority,r.rowid AS submitted,p.phase,p.mode,p.recovery FROM pending p JOIN requests r USING(request_key)
        JOIN lanes ON lanes.priority=r.priority LEFT JOIN rookie_bindings b USING(request_key)
        WHERE b.worker IS NULL OR b.worker=?
        ORDER BY lanes.rank,p.recovery DESC,r.rowid LIMIT 1""",
        (*params, worker),
    ).fetchone()


def reviewed_receipt(path: Path, worker: str, gate: str):
    raw = path.read_bytes()
    data = json.loads(raw)
    expected = {"worker": worker, "gate": gate, "status": "PASS"}
    if not isinstance(data, dict) or any(data.get(k) != v for k, v in expected.items()):
        raise ValueError(f"A passing {gate} receipt for {worker} is required")
    evidence = data.get("evidence")
    if not isinstance(evidence, str) or not evidence.strip():
        raise ValueError(f"Missing {gate} evidence file")
    with (path.parent / evidence).open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if data.get("evidence_sha256") != digest:
        raise ValueError(f"{gate} evidence checksum mismatch")
    return {"receipt_sha256": hashlib.sha256(raw).hexdigest(), "evidence_sha256": digest}


def authorize_secondary(db, cap: Decimal, g2: Path, g3: Path):
    if not cap.is_finite() or cap <= 0:
        raise ValueError("A positive approved monthly USD cap is required")
    authorization = json.dumps({
        "monthly_cap_usd": str(cap.normalize()), "g2": reviewed_receipt(g2, SECONDARY, "G2"),
        "g3": reviewed_receipt(g3, SECONDARY, "G3"),
    }, sort_keys=True)
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO rookie_capacity VALUES (?,?)", (SECONDARY, authorization))
        stored = db.execute("SELECT authorization FROM rookie_capacity WHERE worker=?", (SECONDARY,)).fetchone()
        if stored[0] != authorization:
            raise ReservationConflict("Secondary Rookie already has a different authorization")


@dataclass(frozen=True)
class InterruptedExperiment:
    key: str
    mode: str


@dataclass(frozen=True)
class Reservation:
    db: sqlite3.Connection
    worker: str
    key: str
    fence: int

    @contextmanager
    def transaction(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute(
                """SELECT 1 FROM rookie_reservations WHERE fence=? AND worker=? AND request_key=? AND state='ACTIVE'""",
                (self.fence, self.worker, self.key),
            ).fetchone()
            if not row:
                raise ReservationConflict("Rookie reservation is no longer current")
            yield self.db

    def check(self):
        with self.transaction():
            pass

    def close(self, db):
        changed = db.execute(
            """UPDATE rookie_reservations SET state='CLOSED',ended=?
               WHERE fence=? AND worker=? AND request_key=? AND state='ACTIVE'""",
            (now().isoformat(), self.fence, self.worker, self.key),
        )
        if not changed.rowcount:
            raise ReservationConflict("Rookie reservation is no longer current")


def acquire(db, worker, key=None, phase="baseline", mode=None):
    with db:
        db.execute("BEGIN IMMEDIATE")
        at = now()
        order = lanes(at)
        first = next_job(db, worker, order)
        if key is None:
            if first is None:
                return None
            if first["phase"] == "experiment":
                return InterruptedExperiment(first["request_key"], first["mode"])
            key = first["request_key"]
        request = db.execute("SELECT state,priority,rowid AS submitted FROM requests WHERE request_key=?", (key,)).fetchone()
        if request is None:
            raise ValueError("Unknown request key")
        if phase == "baseline" and request["state"] not in {"QUEUED", "RUNNING"}:
            return None
        if request["priority"] not in order:
            raise ScheduleConflict("Job is outside its WAT scheduling window")
        if first and first["request_key"] != key:
            first_rank = order.index(first["priority"])
            rank = order.index(request["priority"])
            earlier = first["recovery"] or first["submitted"] < request["submitted"]
            if phase == "baseline" or first_rank < rank or (first_rank == rank and earlier):
                raise ScheduleConflict("Another eligible job has scheduling priority")
        db.execute("INSERT OR IGNORE INTO rookie_bindings VALUES (?,?)", (key, worker))
        bound = db.execute("SELECT worker FROM rookie_bindings WHERE request_key=?", (key,)).fetchone()
        if bound["worker"] != worker:
            raise ReservationConflict("Request is assigned to another Rookie")
        if phase == "experiment":
            db.execute(
                """INSERT INTO pending_experiments VALUES (?,?,1)
                   ON CONFLICT(request_key) DO UPDATE SET recoverable=1""", (key, mode),
            )
        cursor = db.execute(
            """INSERT INTO rookie_reservations(worker,request_key,phase,mode,state,started)
               VALUES (?,?,?,?,'ACTIVE',?)""", (worker, key, phase, mode, at.isoformat()),
        )
        return Reservation(db, worker, key, cursor.lastrowid)
