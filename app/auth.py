import argparse
import hashlib
import os
import secrets
import time
from contextlib import closing
from pathlib import Path

from app import publication, url_watch, watch, watch_delivery
from app.orchestrator.requests import RequestStore
from app.docs_ingestion.review import SCHEMA as URL_SCHEMA
from app.handoff.studio import STUDIO_SCHEMA
from app.verifier.experiment import EXPERIMENT_SCHEMA
from app.verifier.judgment import JUDGMENT_SCHEMA

SESSION_SECONDS = 8 * 60 * 60
OWNER_SCHEMA = """
CREATE TABLE IF NOT EXISTS owners (
    id TEXT PRIMARY KEY,
    credential_hash TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES owners(id),
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS rate_limits (
    bucket TEXT PRIMARY KEY,
    count INTEGER NOT NULL,
    until INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS approvals (
    owner TEXT NOT NULL REFERENCES owners(id),
    revision TEXT NOT NULL,
    guide TEXT NOT NULL,
    plan TEXT NOT NULL,
    PRIMARY KEY(owner, revision)
);
CREATE TABLE IF NOT EXISTS owner_requests (
    owner TEXT NOT NULL REFERENCES owners(id),
    idempotency_key TEXT NOT NULL,
    request_id TEXT NOT NULL UNIQUE REFERENCES requests(request_key),
    PRIMARY KEY(owner, idempotency_key)
);
"""


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def database_path() -> Path:
    return Path(os.environ.get("DAY_ONE_DB", "private/fixture.sqlite3"))


class TooManyRequests(Exception):
    pass


class OwnerStore(RequestStore):
    def __init__(self, path: Path):
        super().__init__(path)
        with closing(self.connect()) as db:
            db.executescript(OWNER_SCHEMA + STUDIO_SCHEMA + EXPERIMENT_SCHEMA + URL_SCHEMA
                             + publication.SCHEMA + watch.SCHEMA + url_watch.SCHEMA + watch_delivery.SCHEMA
                             + JUDGMENT_SCHEMA)

    def create_owner(self, owner: str) -> str:
        token = secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            added = db.execute(
                "INSERT INTO owners VALUES (?,?) ON CONFLICT(id) DO NOTHING", (owner, digest(token))
            )
            if not added.rowcount:
                raise ValueError("Owner already exists")
        return token

    def limit(self, bucket: str, maximum: int, seconds: int):
        now = int(time.time())
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM rate_limits WHERE until <= ?", (now,))
            row = db.execute(
                """INSERT INTO rate_limits VALUES (?,1,?)
                ON CONFLICT(bucket) DO UPDATE SET count=count+1
                WHERE count < ? RETURNING count""", (bucket, now + seconds, maximum),
            ).fetchone()
            if row is None:
                raise TooManyRequests()

    def login(self, credential: str, peer: str) -> str | None:
        self.limit("login:" + peer, 20, 60)
        now = int(time.time())
        with closing(self.connect()) as db, db:
            owner = db.execute("SELECT id FROM owners WHERE credential_hash=?", (digest(credential),)).fetchone()
            if owner is None:
                return None
            token = secrets.token_urlsafe(32)
            db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
            db.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token), owner["id"], now + SESSION_SECONDS))
            return token

    def session_owner(self, token: str) -> str | None:
        with closing(self.connect()) as db:
            row = db.execute("SELECT owner FROM sessions WHERE token_hash=? AND expires>?",
                             (digest(token), int(time.time()))).fetchone()
            return row["owner"] if row else None

    def logout(self, token: str):
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (digest(token),))


def main():
    parser = argparse.ArgumentParser(description="Create a local Day One owner credential")
    parser.add_argument("owner")
    args = parser.parse_args()
    try:
        print(OwnerStore(database_path()).create_owner(args.owner))
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
