"""One process owns ephemeral visitor inputs. SQLite retains only private receipts and quota counters."""
import fcntl
import hashlib
import json
import os
import secrets
import threading
import time
from collections import deque
from contextlib import closing

from app.auth import TooManyRequests
from app.docs_ingestion.fetch import ReviewError
from app.visitor_transport import failure_reason
from app import visitor_fly
from app import visitor_catalog

SCHEMA = """
CREATE TABLE IF NOT EXISTS visitor_receipts(
 id TEXT PRIMARY KEY, session TEXT NOT NULL, peer TEXT NOT NULL, started INTEGER NOT NULL, receipt TEXT
);
CREATE INDEX IF NOT EXISTS visitor_receipts_time ON visitor_receipts(started);
"""
TTL = 900
DAILY = 40
HOURLY = 3
# Reserve $1.50 of the authorized $5 for qualification and cleanup. Count every
# admitted run, including interruptions, conservatively at its five-cent ceiling.
CAMPAIGN = 70


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


class VisitorQueue:
    def __init__(self, store, execute=None):
        self.store = store
        self.judge_reserve = int(os.getenv("DAY_ONE_VISITOR_JUDGE_RESERVE") or 0)
        if not 0 <= self.judge_reserve <= min(DAILY, CAMPAIGN):
            raise ValueError("Invalid judging reservation")
        self.guide_keys = {(row["source"], row["snapshot"], tuple(row["blocks"])):row["key"]
                           for row in json.loads(visitor_catalog.CATALOG.read_text())}
        self.execute = execute
        self.lock = threading.Condition()
        self.pending = deque()
        self.previews = {}
        self.downloads = {}
        self.active = None
        self.stage = ""
        self.events = []
        self.started = 0.0
        self.next_quota_cleanup = 0.0
        self.closing = False
        self.guard = store.path.with_suffix(".visitor-service.lock").open("a")
        try:
            fcntl.flock(self.guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.guard.close()
            raise RuntimeError("Visitor mode requires a single service process") from None
        with closing(store.connect()) as db, db:
            db.executescript(SCHEMA)
            db.execute("UPDATE visitor_receipts SET receipt=? WHERE receipt IS NULL",
                       (json.dumps({"label":"INTERRUPTED","reason":"Service restarted"}),))
        self.thread = threading.Thread(target=self.work, name="visitor-quickstarts", daemon=True)
        self.thread.start()

    def prune(self):
        now = time.monotonic()
        if now >= self.next_quota_cleanup:
            wall_time = int(time.time())
            with closing(self.store.connect()) as db, db:
                db.execute("UPDATE visitor_receipts SET peer='' WHERE started<=? AND peer!=''", (wall_time-3600,))
                db.execute("DELETE FROM rate_limits WHERE bucket LIKE 'visitor-fetch:%' AND until<=?", (wall_time,))
            self.next_quota_cleanup = now + 60
        for items in (self.previews, self.downloads):
            for key in list(items):
                if items[key][0] < now:
                    del items[key]

    def preview(self, session, blocks, digest, setup=None, source_url=""):
        with self.lock:
            self.prune()
            if len(self.previews) >= 64 and session not in self.previews:
                raise TooManyRequests()
            self.previews[session] = (time.monotonic()+TTL, blocks, digest, setup, source_url)

    def submit(self, session, peer, digest, anchors, *, judge_invite=False):
        from app.visitor_plan import select
        now = int(time.time())
        midnight = (now + 3600)//86400*86400-3600
        with self.lock:
            self.prune()
            preview = self.previews.get(session)
            if not preview or preview[2] != digest:
                raise ReviewError("Inspect this page again to refresh the snapshot")
            example = select(preview[1], anchors, digest)
            if setup := preview[3]:
                example = example.with_setup(setup, preview[4])
            token = secrets.token_urlsafe(18)
            with closing(self.store.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                recent = db.execute("SELECT COUNT(*) FROM visitor_receipts WHERE started>? AND (session=? OR peer=?)",
                                    (now-3600,session,peer)).fetchone()[0]
                today, total = db.execute("SELECT COUNT(CASE WHEN started>=? THEN 1 END),COUNT(*) FROM visitor_receipts",
                                          (midnight,)).fetchone()
                reserve = 0 if judge_invite else self.judge_reserve
                if recent >= HOURLY or today >= DAILY - reserve:
                    raise TooManyRequests()
                if total >= CAMPAIGN - reserve:
                    raise ReviewError("The visitor run budget has been used")
                db.execute("INSERT INTO visitor_receipts VALUES(?,?,?,?,NULL)", (token,session,peer,now))
            self.pending.append((token,session,example,judge_invite))
            del self.previews[session]
            self.lock.notify_all()
            return token

    def receipt(self, token, session):
        with self.lock:
            self.prune()
            with closing(self.store.connect()) as db:
                row = db.execute("SELECT receipt FROM visitor_receipts WHERE id=? AND session=?", (token,session)).fetchone()
            if row is None:
                return None
            if row[0]:
                return {**json.loads(row[0]), "download": (session,token) in self.downloads}
            if self.active == token:
                return {"label":self.stage,"position":0,"events":self.events.copy()}
            position = next((i for i,(key,*_) in enumerate(self.pending,1) if key==token), None)
            return {"label":"Queued","position":position}

    def history(self, session):
        with closing(self.store.connect()) as db:
            rows = db.execute(
                "SELECT id, started, receipt FROM visitor_receipts WHERE session=? AND receipt IS NOT NULL "
                "ORDER BY started DESC, rowid DESC LIMIT 5", (session,),
            ).fetchall()
        return [(token, started, json.loads(receipt)) for token, started, receipt in rows]

    def download(self, token, session):
        with self.lock:
            self.prune()
            record = self.downloads.get((session,token))
            return record[1] if record else None

    def status(self, label):
        with self.lock:
            self.stage = label
            self.events.append({"seconds":round(time.monotonic()-self.started,1),"stage":label})

    def work(self):
        while True:
            with self.lock:
                self.prune()
                if self.closing:
                    return
                if not self.pending:
                    self.lock.wait(15)
                    continue
                token,session,example,judge_invite = self.pending[0]
            archive = None
            try:
                # A different site workflow can hold the worker. Keep the visitor
                # in the FIFO until dispatch so lock contention is queue time.
                with self.store.lock_worker():
                    with self.lock:
                        if self.closing:
                            return
                        self.pending.popleft()
                        self.active = token
                        self.events = []
                        self.started = time.monotonic()
                        self.status("Acquired the site worker")
                    if self.execute is None:
                        midnight = (int(time.time())+3600)//86400*86400-3600
                        with closing(self.store.connect()) as db:
                            today = db.execute("SELECT count(*) FROM visitor_receipts WHERE started>=?",(midnight,)).fetchone()[0]
                        result,archive = visitor_fly.execute(example,self.status,reserved_dollars=today*.05)
                    elif judge_invite:
                        result,archive = self.execute(example,self.status,judge_invite=True)
                    else:
                        result,archive = self.execute(example,self.status)
            except ReviewError as error:
                result = {"label":"BLOCKED","reason":str(error)}
            except Exception as error:
                result = {"label":"INCONCLUSIVE","reason":failure_reason("The visitor run could not be confirmed", error)}
            with self.lock:
                guide_key = self.guide_keys.get((example.source_url, example.snapshot, example.anchors))
                if guide_key and result.get("snapshot") == example.snapshot:
                    result["guide_key"] = guide_key
                if self.pending and self.pending[0][0] == token:
                    # Lock acquisition failed before the run started.
                    self.pending.popleft()
                    result["events"] = []
                else:
                    result["events"] = self.events.copy()
                if archive:
                    self.downloads[(session,token)] = (time.monotonic()+TTL,archive)
                with closing(self.store.connect()) as db,db:
                    db.execute("UPDATE visitor_receipts SET receipt=? WHERE id=?", (json.dumps(result),token))
                self.active = None
            del example,archive,result

    def close(self):
        with self.lock:
            self.closing=True
            self.lock.notify_all()
        self.thread.join()
        self.guard.close()
