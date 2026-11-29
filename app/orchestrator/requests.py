import fcntl
import json
import os
import sqlite3
import subprocess
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path

from app import watch
from app.orchestrator import fly_rookie, rookies
from app.orchestrator.fixture import check_result, encode, execute, preview, revision
from app.orchestrator.rookies import PRIORITIES
from app.verifier.experiment import ExperimentConflict, run_locked_experiment

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    request_key TEXT PRIMARY KEY,
    guide TEXT NOT NULL,
    revision TEXT NOT NULL,
    plan TEXT NOT NULL,
    state TEXT NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 0,
    priority INTEGER NOT NULL DEFAULT 0,
    cancel_requested INTEGER NOT NULL DEFAULT 0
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


class BaselineCancelled(Exception):
    pass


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
            db.executescript(SCHEMA + rookies.SCHEMA)
            with db:
                db.execute("BEGIN IMMEDIATE")
                columns = {row["name"] for row in db.execute("PRAGMA table_info(requests)")}
                if "priority" not in columns:
                    db.execute("ALTER TABLE requests ADD COLUMN priority INTEGER NOT NULL DEFAULT 0")
                if "cancel_requested" not in columns:
                    db.execute("ALTER TABLE requests ADD COLUMN cancel_requested INTEGER NOT NULL DEFAULT 0")
                db.execute("CREATE INDEX IF NOT EXISTS events_by_request ON events(request_key,seq)")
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

    def finish_cancelled(self, db, key, attempt):
        db.execute("UPDATE requests SET state='CANCELLED' WHERE request_key=?", (key,))
        self.event(db, key, attempt, "finished", {"reason": "owner_cancelled"})
        watch.completed(db, key)

    def cancel_baseline(self, key):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state,attempt,cancel_requested FROM requests WHERE request_key=?", (key,)).fetchone()
            state = row["state"]
            requested = bool(row["cancel_requested"])
            if state in {"QUEUED", "RUNNING"} and not requested:
                db.execute("UPDATE requests SET cancel_requested=1 WHERE request_key=?", (key,))
                self.event(db, key, row["attempt"], "cancel_requested", {})
                requested = True
                if state == "QUEUED":
                    self.finish_cancelled(db, key, row["attempt"])
                    state = "CANCELLED"
            return {"request_id": key, "state": state, "cancel_requested": requested}

    @contextmanager
    def lock_worker(self, key=None, worker=None):
        with closing(self.connect()) as db:
            if worker is None:
                bound = db.execute("SELECT worker FROM rookie_bindings WHERE request_key=?", (key,)).fetchone()
                worker = bound["worker"] if bound else rookies.PRIMARY
            if worker not in {rookies.PRIMARY, rookies.SECONDARY} or not db.execute(
                "SELECT 1 FROM rookie_capacity WHERE worker=?", (worker,)
            ).fetchone():
                raise rookies.ReservationConflict("Rookie is not enabled")
            suffix = ".worker.lock" if worker == rookies.PRIMARY else ".worker-2.lock"
            with ExitStack() as locks:
                if os.getenv("DAY_ONE_VISITOR_MODE") in {"staging", "controller"}:
                    site = locks.enter_context(self.path.with_name(self.path.name+".site-worker.lock").open("a"))
                    fcntl.flock(site, fcntl.LOCK_EX)
                handle = locks.enter_context(self.path.with_name(self.path.name + suffix).open("a"))
                fcntl.flock(handle, fcntl.LOCK_EX)

                def interrupt_unfinished():
                    with db:
                        db.execute(
                            """UPDATE rookie_reservations SET state='INTERRUPTED',ended=?
                               WHERE worker=? AND state='ACTIVE'""", (rookies.now().isoformat(), worker),
                        )

                        cancelled = db.execute(
                            """SELECT r.request_key,r.attempt FROM requests r LEFT JOIN rookie_bindings b USING(request_key)
                               WHERE r.state='RUNNING' AND r.cancel_requested=1 AND coalesce(b.worker,?)=?""",
                            (rookies.PRIMARY, worker),
                        ).fetchall()
                        for row in cancelled:
                            self.finish_cancelled(db, row["request_key"], row["attempt"])

                interrupt_unfinished()
                try:
                    yield db, worker
                except BaseException:
                    interrupt_unfinished()
                    raise

    def run(self, key: str) -> dict:
        with self.lock_worker(key) as (db, worker):
            reservation = rookies.acquire(db, worker, key)
            return self.run_reserved(reservation) if reservation else self.report(key)

    def run_next(self, worker=rookies.PRIMARY) -> dict | None:
        with self.lock_worker(worker=worker) as (db, worker):
            while True:
                reservation = rookies.acquire(db, worker)
                if not isinstance(reservation, rookies.InterruptedExperiment):
                    return self.run_reserved(reservation, scheduled=True) if reservation else None
                try:
                    receipt = run_locked_experiment(self, db, worker, reservation.key, reservation.mode)
                except rookies.ScheduleConflict:
                    continue
                except ExperimentConflict as error:
                    with db:
                        db.execute("UPDATE pending_experiments SET recoverable=0 WHERE request_key=?", (reservation.key,))
                    return {"request_key": reservation.key, "state": "BLOCKED", "phase": "experiment", "reason": str(error)}
                return {"request_key": reservation.key, "state": receipt["verdict"], "phase": "experiment", "receipt": receipt}

    def run_reserved(self, reservation: rookies.Reservation, scheduled: bool = False) -> dict:
        key = reservation.key
        record = self.report(key)
        plan = record["plan"]
        drift = revision(plan) != record["revision"] or preview(record["guide"]) != plan
        message = "Fixture or runtime changed. Preview and approve a new request."
        attempt = None
        with reservation.transaction() as db:
            current = db.execute(
                "SELECT state,attempt,cancel_requested FROM requests WHERE request_key=?", (key,),
            ).fetchone()
            if current["cancel_requested"] or current["state"] == "CANCELLED":
                if current["state"] != "CANCELLED":
                    self.finish_cancelled(db, key, current["attempt"])
                reservation.close(db)
            elif drift:
                db.execute("UPDATE requests SET state='BLOCKED' WHERE request_key=?", (key,))
                self.event(db, key, current["attempt"], "blocked", {"reason": message})
                reservation.close(db)
            else:
                if current["state"] == "RUNNING":
                    self.event(db, key, current["attempt"], "interrupted", {})
                if current["attempt"] >= 2:
                    db.execute("UPDATE requests SET state='INCONCLUSIVE' WHERE request_key=?", (key,))
                    self.event(db, key, current["attempt"], "finished", {"reason": "restart_budget_exhausted"})
                    watch.completed(db, key)
                    reservation.close(db)
                else:
                    attempt = current["attempt"] + 1
                    db.execute("UPDATE requests SET state='RUNNING',attempt=? WHERE request_key=?", (attempt, key))
                    self.event(db, key, attempt, "started", {
                        "profile": plan["profile"], "worker": reservation.worker, "fence": reservation.fence,
                    })
        if attempt is None:
            report = self.report(key)
            if report["state"] == "BLOCKED" and not scheduled:
                raise ValueError(message)
            return report

        def before_step():
            with reservation.transaction() as db:
                if db.execute("SELECT cancel_requested FROM requests WHERE request_key=?", (key,)).fetchone()[0]:
                    raise BaselineCancelled()

        observations = []
        try:
            for observation in fly_rookie.dispatch(plan, reservation, before_step, execute):
                with reservation.transaction() as db:
                    self.event(db, key, attempt, "step", observation)
                observations.append(observation)
            passed = check_result(plan, observations)
            state = "PASSED" if passed else "FAILED"
            receipt = {"oracle": plan["oracle"], "matched": passed}
        except BaselineCancelled:
            state = "CANCELLED"
            receipt = {"reason": "owner_cancelled"}
        except (OSError, subprocess.TimeoutExpired) as error:
            state = "FAILED_INTERNAL"
            receipt = {"error": type(error).__name__}
        with reservation.transaction() as db:
            requested = db.execute("SELECT cancel_requested FROM requests WHERE request_key=?", (key,)).fetchone()[0]
            if requested:
                self.finish_cancelled(db, key, attempt)
            else:
                db.execute("UPDATE requests SET state=? WHERE request_key=?", (state, key))
                self.event(db, key, attempt, "finished", receipt)
                watch.completed(db, key)
            reservation.close(db)
        return self.report(key)
