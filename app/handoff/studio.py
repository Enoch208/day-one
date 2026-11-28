import hashlib
import io
import json
import shutil
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

from app.orchestrator.fixture import check_result, encode, execute_in, preview, revision
from app.orchestrator.requests import RequestStore

STUDIO_SCHEMA = """
CREATE TABLE IF NOT EXISTS local_handoffs (
    generation INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL UNIQUE REFERENCES owner_requests(request_id),
    directory TEXT NOT NULL UNIQUE,
    state TEXT NOT NULL CHECK(state IN ('READY','OWNED','RELEASED')),
    receipt TEXT NOT NULL
);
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


def prepare(store: RequestStore, request_id: str) -> dict:
    directory = None
    try:
        with closing(store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM local_handoffs WHERE request_id=?", (request_id,)).fetchone()
            if current:
                return describe(current)
            active = db.execute("SELECT 1 FROM local_handoffs WHERE state IN ('READY','OWNED')").fetchone()
            if active:
                raise StudioConflict("The local Studio is reserved")
            request = db.execute("SELECT * FROM requests WHERE request_key=?", (request_id,)).fetchone()
            if request is None or request["state"] not in {"PASSED", "FAILED"}:
                raise StudioConflict("A passing request is required")
            plan = json.loads(request["plan"])
            if revision(plan) != request["revision"] or plan != preview(request["guide"]):
                raise StudioConflict("The approved fixture or runtime has changed")
            if request["state"] == "FAILED":
                experiment = db.execute("SELECT receipt FROM fixture_experiments WHERE request_id=?", (request_id,)).fetchone()
                if experiment is None:
                    raise StudioConflict("A verified repair is required")
                proof = json.loads(experiment["receipt"])
                if proof["verdict"] != "VERIFIED_REPAIR" or proof["original_revision"] != request["revision"]:
                    raise StudioConflict("A verified repair is required")
                plan = {**plan, "steps": proof["proposal"]["steps"]}
                if revision(plan) != proof["arms"]["B"]["revision"]:
                    raise StudioConflict("Verified plan revision mismatch")
            root = store.path.with_name(store.path.name + ".studios")
            root.mkdir(mode=0o700, exist_ok=True)
            directory = Path(tempfile.mkdtemp(dir=root, prefix="studio-"))
            observations = list(execute_in(plan, directory))
            if not check_result(plan, observations):
                raise StudioConflict("Independent Studio check failed")
            receipt = {
                "revision": revision(plan),
                "steps": plan["steps"],
                "oracle": plan["oracle"],
                "observations": observations,
                "sha256": {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in sorted(directory.iterdir())},
            }
            row = db.execute(
                """INSERT INTO local_handoffs(request_id,directory,state,receipt)
                   VALUES (?,?,'READY',?) RETURNING *""",
                (request_id, str(directory), encode(receipt)),
            ).fetchone()
            result = describe(row)
        return result
    except Exception:
        if directory is not None:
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
    plan, receipt = json.loads(row["plan"]), json.loads(row["receipt"])
    plan["steps"] = receipt.get("steps", plan["steps"])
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
