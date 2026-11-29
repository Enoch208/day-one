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

from app.docs_ingestion import review
from app.handoff import fly_studio
from app.reviewed_evidence import matched_pyyaml_hero, PYYAML_OFFLINE_SHA256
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
    receipt = json.loads(row["receipt"])
    result = {
        "generation": row["generation"],
        "request_id": row["request_id"],
        "state": row["state"],
        "environment": ("fly-pyyaml" if receipt.get("sdk") == "pyyaml" else
                        "fly-owned-fixture" if "studio" in receipt else "local-owned-fixture"),
        "receipt": receipt,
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


def approved_pyyaml(db, request_id):
    row = db.execute("""SELECT o.owner,r.revision,r.plan FROM requests r
                        JOIN owner_requests o ON o.request_id=r.request_key WHERE r.request_key=?""",
                     (request_id,)).fetchone()
    approval = review.approval_record(db, row["owner"], row["revision"]) if row else None
    if not approval or approval["current_digest"] != row["revision"]:
        raise StudioConflict("Approve the current PyYAML source before preparing the tutorial")
    plan = json.loads(approval["plan"])
    policy = json.loads(approval["policy"])
    hero = matched_pyyaml_hero(plan)
    if (not hero or "local_workspace" not in policy["effects"]
            or review.head(db, row["owner"], approval["target"])["sequence"] != approval["sequence"]
            or json.loads(row["plan"]) != {**plan, "policy": policy}):
        raise StudioConflict("The reviewed tutorial and current workspace approval are required")
    return hero


def prepare(store: RequestStore, request_id: str, *, pyyaml=False) -> dict:
    lock = store.path.with_name(store.path.name + ".studio.lock")
    with lock.open("a") as handle, closing(store.connect()) as db:
        fcntl.flock(handle, fcntl.LOCK_EX)
        with db:
            db.execute("UPDATE studio_builds SET state='INTERRUPTED',ended_at=CURRENT_TIMESTAMP WHERE state='BUILDING'")
        with db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM local_handoffs WHERE request_id=?", (request_id,)).fetchone()
            if current:
                if pyyaml and json.loads(current["receipt"]).get("sdk") != "pyyaml":
                    raise StudioConflict("This request already has a different Studio handoff")
                return describe(current)
            if db.execute("SELECT 1 FROM local_handoffs WHERE state IN ('READY','OWNED')").fetchone():
                raise StudioConflict("The local Studio is reserved")
            if pyyaml:
                hero = approved_pyyaml(db, request_id)
            else:
                plan, proof = verified_plan(db, request_id)
            try:
                remote = fly_studio.configured()
            except fly_studio.FlyStudioError as error:
                raise StudioConflict(str(error)) from None
            if pyyaml and not remote:
                raise StudioConflict("A private Fly Studio is required. The offline starter is available.")
            generation = db.execute(
                """INSERT INTO studio_builds(generation,request_id,state)
                   SELECT 1 + COALESCE(MAX(generation),0),?,'BUILDING'
                   FROM (SELECT generation FROM local_handoffs UNION ALL SELECT generation FROM studio_builds)
                   RETURNING generation""", (request_id,),
            ).fetchone()[0]
        root = store.path.with_name(store.path.name + ".studios")
        directory = None
        try:
            if pyyaml:
                workspace, receipt = remote.rebuild_pyyaml(hero, generation)
            else:
                if remote:
                    workspace, observations, hashes = remote.rebuild(plan, generation)
                else:
                    root.mkdir(mode=0o700, exist_ok=True)
                    directory = Path(tempfile.mkdtemp(dir=root, prefix=f"studio-{generation}-"))
                    observations = list(execute_in(plan, directory))
                    if not check_result(plan, observations):
                        raise StudioConflict("Independent Studio check failed")
                    workspace = str(directory)
                    hashes = {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                              for name in ("day_one_calc.py", "example.py")}
                receipt = {
                    "revision": revision(plan), "steps": plan["steps"], "oracle": plan["oracle"],
                    "observations": observations,
                    "work_absorbed": work_absorbed(observations, proof),
                    "sha256": hashes,
                }
            receipt["verified_at"] = datetime.now(UTC).isoformat()
            if remote:
                receipt["studio"] = remote.target()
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
                    (generation, request_id, workspace, encode(receipt)),
                ).fetchone()
                return describe(row)
        except BaseException as error:
            with db:
                failed = db.execute("""UPDATE studio_builds SET state='FAILED',ended_at=CURRENT_TIMESTAMP
                              WHERE generation=? AND state='BUILDING'""", (generation,))
            if failed.rowcount and directory is not None:
                shutil.rmtree(directory, ignore_errors=True)
            if isinstance(error, fly_studio.FlyStudioError):
                raise StudioConflict(str(error)) from None
            raise


def transition(store: RequestStore, request_id: str, generation: int, target: str) -> dict:
    source = {"OWNED": "READY", "RELEASED": "OWNED"}[target]
    with closing(store.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM local_handoffs WHERE request_id=?", (request_id,)).fetchone()
        if row is None or row["generation"] != generation:
            raise StudioConflict("Unknown Studio generation")
        if target == "OWNED" and row["state"] in (source, target):
            studio = json.loads(row["receipt"]).get("studio")
            if studio:
                try:
                    remote = fly_studio.configured()
                    if not remote or remote.target() != studio:
                        raise fly_studio.FlyStudioError("The prepared Fly Studio changed")
                    remote.check_identity()
                except fly_studio.FlyStudioError as error:
                    raise StudioConflict(str(error)) from None
        if row["state"] == target:
            return describe(row)
        if row["state"] != source:
            raise StudioConflict("Studio is unavailable for this operation")
        updated = db.execute(
            "UPDATE local_handoffs SET state=? WHERE generation=? AND state=? RETURNING *",
            (target, generation, source),
        ).fetchone()
        return describe(updated)


def starter_file(store: RequestStore, request_id: str) -> tuple[str, bytes]:
    with closing(store.connect()) as db:
        row = db.execute(
            """SELECT r.plan,h.receipt FROM local_handoffs h
               JOIN requests r ON r.request_key=h.request_id WHERE h.request_id=?""",
            (request_id,),
        ).fetchone()
    if row is None:
        raise StudioConflict("Prepare the local Studio first")
    receipt = json.loads(row["receipt"])
    if receipt.get("sdk") == "pyyaml":
        if receipt.get("archive_sha256") != PYYAML_OFFLINE_SHA256:
            raise StudioConflict("The Studio archive differs from the verified receipt")
        try:
            return "pyyaml-offline.zip", fly_studio.portable_pyyaml()
        except fly_studio.FlyStudioError as error:
            raise StudioConflict(str(error)) from None
    return "day-one-calculator.zip", starter_archive(json.loads(row["plan"]), receipt)


def starter(store: RequestStore, request_id: str) -> bytes:
    return starter_file(store, request_id)[1]


def starter_archive(plan, receipt) -> bytes:
    plan = {**plan, "steps": receipt.get("steps", plan["steps"])}
    manifest = packet.original_manifest(plan)
    if (manifest["revision"] != receipt["revision"] or manifest["files_sha256"] != receipt["sha256"]
            or manifest["oracle"] != receipt["oracle"]):
        raise StudioConflict("Starter files do not match the verified receipt")
    return pack_starter(plan, manifest)


def verify_baseline_events(db, request_id, attempt, plan):
    events = db.execute(
        "SELECT kind,payload FROM events WHERE request_key=? AND attempt=? ORDER BY seq",
        (request_id, attempt),
    ).fetchall()
    expected = ["started"] + ["step"] * len(plan["steps"]) + ["finished"]
    if [event["kind"] for event in events] != expected:
        raise StudioConflict("A completed baseline receipt is required")
    steps = [json.loads(event["payload"]) for event in events[1:-1]]
    if ([step["step"] for step in steps] != plan["steps"] or not check_result(plan, steps)
            or json.loads(events[-1]["payload"]) != {"oracle": plan["oracle"], "matched": True}):
        raise StudioConflict("The recorded baseline does not establish a passing run")
    start = json.loads(events[0]["payload"])
    if start.get("profile") != plan["profile"]:
        raise StudioConflict("The baseline profile differs from the approved plan")
    reservation = db.execute(
        """SELECT worker,fence,state,ended FROM rookie_reservations WHERE request_key=? AND phase='baseline'
           ORDER BY fence DESC LIMIT 1""", (request_id,),
    ).fetchone()
    if reservation is None:
        if "worker" in start or "fence" in start:
            raise StudioConflict("The recorded baseline reservation is missing")
    elif (start.get("worker") != reservation["worker"] or start.get("fence") != reservation["fence"]
          or reservation["state"] != "CLOSED" or not reservation["ended"]):
        raise StudioConflict("The baseline reservation was not completed")


def request_starter(store: RequestStore, request_id: str) -> bytes:
    with closing(store.connect()) as db:
        db.execute("BEGIN")
        approved = db.execute(
            """SELECT r.plan,r.attempt FROM requests r JOIN owner_requests o ON o.request_id=r.request_key
               JOIN approvals a ON a.owner=o.owner AND a.revision=r.revision AND a.plan=r.plan
               WHERE r.request_key=? AND r.guide IN ('complete','incomplete')""", (request_id,),
        ).fetchone()
        if approved is None:
            raise StudioConflict("An approved calculator request is required")
        try:
            plan, proof = verified_plan(db, request_id)
            if proof is None:
                verify_baseline_events(db, request_id, approved["attempt"], plan)
                evidence = {"source": "baseline", "attempt": approved["attempt"]}
            else:
                original = json.loads(approved["plan"])
                arms = proof["arms"]
                if ("operation" in proof["proposal"]
                        and packet.patched_plan(original, proof["proposal"]["operation"]) != plan):
                    raise StudioConflict("The repair operation differs from the final plan")
                if (plan["steps"] != ["install-sdk", "calculate"] or set(arms) != {"A", "A-prime", "X", "B"}
                        or not packet.reproduced_failure(original, arms)
                        or packet.repaired_verdict(original, plan, arms) != "VERIFIED_REPAIR"):
                    raise StudioConflict("The recorded repair lacks a verified final run")
                evidence = {"source": "repair-arm-B", "arm_id": arms["B"]["arm_id"]}
            return pack_starter(plan, packet.original_manifest(plan), evidence)
        except StudioConflict:
            raise
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
            raise StudioConflict("The saved run evidence is incomplete") from error


def pack_starter(plan, manifest, evidence=None) -> bytes:
    files = {"day_one_calc.py": plan["sdk"], "example.py": plan["example"]}
    details = {
        "environment": plan["profile"], "python": plan["python"], "revision": manifest["revision"],
        "oracle": plan["oracle"], "sha256": manifest["files_sha256"],
        "run": ["python3", "-E", "-s", "-S", "-B", "example.py"],
    }
    if evidence:
        details["verification"] = evidence
    files["manifest.json"] = json.dumps(details, indent=2) + "\n"
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name), data.encode())
    return output.getvalue()
