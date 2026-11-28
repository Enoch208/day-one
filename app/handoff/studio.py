import fcntl
import hashlib
import io
import json
import shutil
import tempfile
import zipfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app.orchestrator.fixture import check_result, encode, execute_in, preview, revision
from app.orchestrator.requests import RequestStore
from app.verifier import packet

STUDIO_SCHEMA = """
CREATE TABLE IF NOT EXISTS local_handoffs (
    generation INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL UNIQUE REFERENCES owner_requests(request_id),
    directory TEXT NOT NULL UNIQUE,
    state TEXT NOT NULL CHECK(state IN ('READY','OWNED','RELEASED')),
    receipt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS studio_builds (
    generation INTEGER PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES owner_requests(request_id),
    state TEXT NOT NULL CHECK(state IN ('BUILDING','VERIFIED','FAILED','INTERRUPTED')),
    started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    ended_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_local_studio_build ON studio_builds ((1)) WHERE state='BUILDING';
CREATE UNIQUE INDEX IF NOT EXISTS one_active_local_studio
    ON local_handoffs ((1)) WHERE state IN ('READY','OWNED');
"""


class StudioConflict(ValueError):
    pass


def describe(row) -> dict:
    result = {
        "generation": row["generation"],
        "request_id": row["request_id"],
        "state": row["state"],
        "environment": "local-owned-fixture",
        "receipt": json.loads(row["receipt"]),
    }
    if row["state"] == "OWNED":
        result["workspace"] = row["directory"]
    return result


def verified_plan(db, request_id):
    request = db.execute("SELECT * FROM requests WHERE request_key=?", (request_id,)).fetchone()
    if request is None or request["state"] not in {"PASSED", "FAILED"}:
        raise StudioConflict("A passing request is required")
    plan = json.loads(request["plan"])
    if revision(plan) != request["revision"] or plan != preview(request["guide"]):
        raise StudioConflict("The approved fixture or runtime has changed")
    if request["state"] == "PASSED":
        return plan, None
    experiment = db.execute("SELECT receipt FROM fixture_experiments WHERE request_id=?", (request_id,)).fetchone()
    if experiment is None:
        raise StudioConflict("A verified repair is required")
    proof = json.loads(experiment["receipt"])
    if proof["verdict"] != "VERIFIED_REPAIR" or proof["original_revision"] != request["revision"]:
        raise StudioConflict("A verified repair is required")
    if "packet_sha256" in proof or "implementation" in proof or "operation" in (proof.get("proposal") or {}):
        try:
            body = packet.content(request_id, plan, proof)
            if revision(body) != proof.get("packet_sha256"):
                raise StudioConflict("The repair packet failed its evidence checksum")
        except (packet.PacketUnavailable, AttributeError, KeyError, TypeError) as error:
            raise StudioConflict("The repair packet is incomplete") from error
    plan = {**plan, "steps": proof["proposal"]["steps"]}
    if revision(plan) != proof["arms"]["B"]["revision"]:
        raise StudioConflict("Verified plan revision mismatch")
    return plan, proof


def work_absorbed(observations, proof):
    setup = {row["step"]: i for i, row in enumerate(observations)
             if row["step"] == "install-sdk" and row["exit_code"] == 0}
    interventions, dead_ends = [], []
    if proof and "install-sdk" in setup:
        original, repeated = (proof["arms"][arm] for arm in ("A", "A-prime"))
        if original["status"] == repeated["status"] == "FAIL" and proof["arms"]["B"]["status"] == "PASS":
            interventions.append({"action": "install-sdk", "source": proof["proposal"]["source"],
                                  "studio_observation": setup["install-sdk"]})
            dead_ends.append({"reproduced_in": [original["arm_id"], repeated["arm_id"]],
                              "verified_in": proof["arms"]["B"]["arm_id"]})
    return {"attempted_actions": len(observations), "successful_setup_actions": len(setup),
            "setup_observations": list(setup.values()), "resolved_interventions": interventions,
            "verified_dead_ends": dead_ends}


def prepare(store: RequestStore, request_id: str) -> dict:
    lock = store.path.with_name(store.path.name + ".studio.lock")
    with lock.open("a") as handle, closing(store.connect()) as db:
        fcntl.flock(handle, fcntl.LOCK_EX)
        with db:
            db.execute("UPDATE studio_builds SET state='INTERRUPTED',ended_at=CURRENT_TIMESTAMP WHERE state='BUILDING'")
        with db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM local_handoffs WHERE request_id=?", (request_id,)).fetchone()
            if current:
                return describe(current)
            if db.execute("SELECT 1 FROM local_handoffs WHERE state IN ('READY','OWNED')").fetchone():
                raise StudioConflict("The local Studio is reserved")
            plan, proof = verified_plan(db, request_id)
            generation = db.execute(
                """INSERT INTO studio_builds(generation,request_id,state)
                   SELECT 1 + COALESCE(MAX(generation),0),?,'BUILDING'
                   FROM (SELECT generation FROM local_handoffs UNION ALL SELECT generation FROM studio_builds)
                   RETURNING generation""", (request_id,),
            ).fetchone()[0]
        root = store.path.with_name(store.path.name + ".studios")
        directory = None
        try:
            root.mkdir(mode=0o700, exist_ok=True)
            directory = Path(tempfile.mkdtemp(dir=root, prefix=f"studio-{generation}-"))
            observations = list(execute_in(plan, directory))
            if not check_result(plan, observations):
                raise StudioConflict("Independent Studio check failed")
            receipt = {
                "revision": revision(plan), "steps": plan["steps"], "oracle": plan["oracle"],
                "observations": observations, "verified_at": datetime.now(UTC).isoformat(),
                "work_absorbed": work_absorbed(observations, proof),
                "sha256": {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                           for name in ("day_one_calc.py", "example.py")},
            }
            with db:
                db.execute("BEGIN IMMEDIATE")
                changed = db.execute(
                    """UPDATE studio_builds SET state='VERIFIED',ended_at=CURRENT_TIMESTAMP
                       WHERE generation=? AND state='BUILDING'""", (generation,),
                )
                if not changed.rowcount:
                    raise StudioConflict("The Studio build generation changed")
                row = db.execute(
                    """INSERT INTO local_handoffs(generation,request_id,directory,state,receipt)
                       VALUES (?,?,?,'READY',?) RETURNING *""",
                    (generation, request_id, str(directory), encode(receipt)),
                ).fetchone()
                return describe(row)
        except BaseException:
            with db:
                failed = db.execute("""UPDATE studio_builds SET state='FAILED',ended_at=CURRENT_TIMESTAMP
                              WHERE generation=? AND state='BUILDING'""", (generation,))
            if failed.rowcount and directory is not None:
                shutil.rmtree(directory, ignore_errors=True)
            raise


def transition(store: RequestStore, request_id: str, generation: int, target: str) -> dict:
    source = {"OWNED": "READY", "RELEASED": "OWNED"}[target]
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM local_handoffs WHERE request_id=?", (request_id,)).fetchone()
        if row is None or row["generation"] != generation:
            raise StudioConflict("Unknown Studio generation")
        if row["state"] == target:
            return describe(row)
        if row["state"] != source:
            raise StudioConflict("Studio is unavailable for this operation")
        updated = db.execute(
            "UPDATE local_handoffs SET state=? WHERE generation=? AND state=? RETURNING *",
            (target, generation, source),
        ).fetchone()
        return describe(updated)


def starter(store: RequestStore, request_id: str) -> bytes:
    with closing(store.connect()) as db:
        row = db.execute(
            """SELECT r.plan,h.receipt FROM local_handoffs h
               JOIN requests r ON r.request_key=h.request_id WHERE h.request_id=?""",
            (request_id,),
        ).fetchone()
    if row is None:
        raise StudioConflict("Prepare the local Studio first")
    return starter_archive(json.loads(row["plan"]), json.loads(row["receipt"]))


def starter_archive(plan, receipt) -> bytes:
    plan = {**plan, "steps": receipt.get("steps", plan["steps"])}
    files = {"day_one_calc.py": plan["sdk"], "example.py": plan["example"]}
    hashes = {key: hashlib.sha256(value.encode()).hexdigest() for key, value in files.items()}
    if revision(plan) != receipt["revision"] or hashes != receipt["sha256"]:
        raise StudioConflict("Starter files do not match the verified receipt")
    files["manifest.json"] = json.dumps({
        "environment": plan["profile"], "python": plan["python"], "revision": receipt["revision"],
        "oracle": receipt["oracle"], "sha256": hashes,
        "run": ["python3", "-E", "-s", "-S", "-B", "example.py"],
    }, indent=2) + "\n"
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name), data.encode())
    return output.getvalue()
