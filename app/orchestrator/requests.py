import fcntl
import json
import os
import sqlite3
import subprocess
from contextlib import closing, contextmanager
from pathlib import Path

from app.orchestrator.fixture import check_result, encode, execute, preview, revision

PRIORITIES = {"owner": 0, "background": 1}

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    request_key TEXT PRIMARY KEY,
    guide TEXT NOT NULL,
    revision TEXT NOT NULL,
    plan TEXT NOT NULL,
    state TEXT NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 0,
    priority INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY,
    request_key TEXT NOT NULL REFERENCES requests(request_key),
    attempt INTEGER NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
"""


class RequestStore:
    def __init__(self, path: Path):
        self.path = path.resolve()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            with db:
                db.execute("BEGIN IMMEDIATE")
                if "priority" not in {row["name"] for row in db.execute("PRAGMA table_info(requests)")}:
                    db.execute("ALTER TABLE requests ADD COLUMN priority INTEGER NOT NULL DEFAULT 0")
                db.execute("CREATE INDEX IF NOT EXISTS requests_pending ON requests(state,priority)")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def event(db, key, attempt, kind, payload):
        db.execute(
            "INSERT INTO events(request_key,attempt,kind,payload) VALUES (?,?,?,?)",
            (key, attempt, kind, encode(payload)),
        )

    def approve(self, key: str, guide: str, approved_revision: str, priority: str = "owner"):
        if not key.strip():
            raise ValueError("A request key is required")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self.enqueue(db, key, guide, approved_revision, priority)

    def enqueue(self, db, key: str, guide: str, approved_revision: str, priority: str = "owner"):
        if priority not in PRIORITIES:
            raise ValueError("Unknown queue priority")
        existing = db.execute("SELECT * FROM requests WHERE request_key=?", (key,)).fetchone()
        if existing:
            if (existing["guide"], existing["revision"]) != (guide, approved_revision):
                raise ValueError("Request key already identifies a different approval")
            if existing["priority"] != PRIORITIES[priority]:
                raise ValueError("Request key already has a different priority")
            return
        plan = preview(guide)
        if revision(plan) != approved_revision:
            raise ValueError("Preview the current plan and approve its exact revision")
        db.execute(
            "INSERT INTO requests(request_key,guide,revision,plan,state,priority) VALUES (?,?,?,?,'QUEUED',?)",
            (key, guide, approved_revision, encode(plan), PRIORITIES[priority]),
        )
        self.event(db, key, 0, "approved", {"revision": approved_revision})

    def report(self, key: str) -> dict:
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            row = db.execute("SELECT * FROM requests WHERE request_key=?", (key,)).fetchone()
            if not row:
                raise ValueError("Unknown request key")
            events = db.execute(
                "SELECT seq,attempt,kind,occurred_at,payload FROM events WHERE request_key=? ORDER BY seq",
                (key,),
            )
            return {
                **dict(row), "plan": json.loads(row["plan"]),
                "events": [{**dict(event), "payload": json.loads(event["payload"])} for event in events],
            }

    @contextmanager
    def reserve_worker(self):
        lock_path = self.path.with_name(self.path.name + ".worker.lock")
        with lock_path.open("a") as worker, closing(self.connect()) as db:
            fcntl.flock(worker, fcntl.LOCK_EX)
            yield db

    def run(self, key: str) -> dict:
        with self.reserve_worker() as db:
            return self.run_reserved(db, key)

    def run_next(self) -> dict | None:
        with self.reserve_worker() as db:
            row = db.execute(
                """SELECT request_key FROM requests WHERE state IN ('QUEUED','RUNNING')
                ORDER BY CASE state WHEN 'RUNNING' THEN 0 ELSE 1 END, priority, rowid LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            return self.run_reserved(db, row["request_key"], scheduled=True)

    def run_reserved(self, db, key: str, scheduled: bool = False) -> dict:
        record = self.report(key)
        if record["state"] in {"QUEUED", "RUNNING"}:
            attempt = record["attempt"] + 1
            plan = record["plan"]
            if revision(plan) != record["revision"] or preview(record["guide"]) != plan:
                message = "Fixture or runtime changed. Preview and approve a new request."
                with db:
                    db.execute("UPDATE requests SET state='BLOCKED' WHERE request_key=?", (key,))
                    self.event(db, key, record["attempt"], "blocked", {"reason": message})
                if scheduled:
                    return self.report(key)
                raise ValueError(message)
            with db:
                if record["state"] == "RUNNING":
                    self.event(db, key, record["attempt"], "interrupted", {})
                db.execute("UPDATE requests SET state='RUNNING',attempt=? WHERE request_key=?", (attempt, key))
                self.event(db, key, attempt, "started", {"profile": plan["profile"]})
            observations = []
            try:
                for observation in execute(plan):
                    with db:
                        self.event(db, key, attempt, "step", observation)
                    observations.append(observation)
                passed = check_result(plan, observations)
                state = "PASSED" if passed else "FAILED"
                receipt = {"oracle": plan["oracle"], "matched": passed}
            except (OSError, subprocess.TimeoutExpired) as error:
                state = "FAILED_INTERNAL"
                receipt = {"error": type(error).__name__}
            with db:
                db.execute("UPDATE requests SET state=? WHERE request_key=?", (state, key))
                self.event(db, key, attempt, "finished", receipt)
        return self.report(key)
