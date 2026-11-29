"""Public trial sessions for the fixed owned-calculator demo.

A trial visitor becomes a separate owner whose identity starts with ``guest-``.
Trial owners can preview, approve and run the two shipped calculator guides,
verify the owned repair and claim the local Studio. They cannot submit a URL,
enable Watch, publish a replay or trigger a paid model or Jev call.
"""

import json
import os
from contextlib import closing
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException

PREFIX = "guest-"
STUDIO_MINUTES = 10


def enabled() -> bool:
    return os.getenv("DAY_ONE_GUEST_TRIAL") == "1"


def is_guest(identity: str | None) -> bool:
    return bool(identity) and identity.startswith(PREFIX)


def forbid(identity: str | None):
    if is_guest(identity):
        raise HTTPException(403, "Not available in the public trial")


def release_idle_studio(store, now: datetime | None = None) -> bool:
    """Free the single local Studio from a trial owner who has held it past the trial window."""
    now = now or datetime.now(UTC)
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """SELECT h.generation,h.receipt,o.owner FROM local_handoffs h
               JOIN owner_requests o ON o.request_id=h.request_id
               WHERE h.state IN ('READY','OWNED')""",
        ).fetchone()
        if row is None or not is_guest(row["owner"]):
            return False
        verified = datetime.fromisoformat(json.loads(row["receipt"])["verified_at"])
        if now - verified < timedelta(minutes=STUDIO_MINUTES):
            return False
        db.execute("UPDATE local_handoffs SET state='RELEASED' WHERE generation=? AND state IN ('READY','OWNED')",
                   (row["generation"],))
        return True
