"""One process owns ephemeral visitor inputs. SQLite retains only private receipts and quota counters."""
import fcntl
import hashlib
import json
import secrets
import threading
import time
from collections import deque
from dataclasses import replace
from contextlib import closing

from app.auth import TooManyRequests
from app.docs_ingestion.fetch import ReviewError
from app import visitor_fly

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
        self.execute = execute
        self.lock = threading.Condition()
        self.pending = deque()
        self.previews = {}
        self.downloads = {}
        self.active = None
        self.stage = ""
        self.events = []
        self.started = 0.0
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
        for items in (self.previews, self.downloads):
            for key in list(items):
                if items[key][0] < now:
                    del items[key]

    def preview(self, session, blocks, digest, setup=None):
        with self.lock:
            self.prune()
            if len(self.previews) >= 64 and session not in self.previews:
                raise TooManyRequests()
            self.previews[session] = (time.monotonic()+TTL, blocks, digest, setup)

    def submit(self, session, peer, digest, anchors):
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
                example=replace(example,packages=tuple(dict.fromkeys([*setup["packages"],*example.packages])),
                                baseline_source=setup["source"],extras=tuple(setup["extras"]))
            token = secrets.token_urlsafe(18)
            with closing(self.store.connect()) as db, db:
                db.execute("BEGIN IMMEDIATE")
                recent = db.execute("SELECT COUNT(*) FROM visitor_receipts WHERE started>? AND (session=? OR peer=?)",
                                    (now-3600,session,peer)).fetchone()[0]
                today, total = db.execute("SELECT COUNT(CASE WHEN started>=? THEN 1 END),COUNT(*) FROM visitor_receipts",
                                          (midnight,)).fetchone()
                if recent >= HOURLY or today >= DAILY:
                    raise TooManyRequests()
                if total >= CAMPAIGN:
                    raise ReviewError("The visitor run budget has been used")
                db.execute("INSERT INTO visitor_receipts VALUES(?,?,?,?,NULL)", (token,session,peer,now))
            self.pending.append((token,session,example))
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
                token,session,example = self.pending.popleft()
                self.active, self.stage = token, "Waiting for the Rookie"
                self.events=[]
                self.started=time.monotonic()
            archive = None
            try:
                with self.store.lock_worker():
                    if self.execute is None:
                        midnight = (int(time.time())+3600)//86400*86400-3600
                        with closing(self.store.connect()) as db:
                            today = db.execute("SELECT count(*) FROM visitor_receipts WHERE started>=?",(midnight,)).fetchone()[0]
                        result,archive = visitor_fly.execute(example,self.status,reserved_dollars=today*.05)
                    else:
                        result,archive = self.execute(example,self.status)
            except ReviewError as error:
                result = {"label":"BLOCKED","reason":str(error)}
            except Exception:
                result = {"label":"INCONCLUSIVE","reason":"Run deadline or worker qualification could not be confirmed"}
            with self.lock:
                result["events"]=self.events.copy()
                if archive:
                    self.downloads[(session,token)] = (time.monotonic()+TTL,archive)
                with closing(self.store.connect()) as db,db:
                    db.execute("UPDATE visitor_receipts SET receipt=? WHERE id=?", (json.dumps(result),token))
                    db.execute("UPDATE visitor_receipts SET peer='' WHERE started<? AND peer!=''", (int(time.time())-3600,))
                self.active = None
            del example,archive,result

    def close(self):
        with self.lock:
            self.closing=True
            self.lock.notify_all()
        self.thread.join()
        self.guard.close()
