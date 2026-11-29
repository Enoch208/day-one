import argparse
import hashlib
import io
import json
import sqlite3
import subprocess
import zipfile
from contextlib import closing
from pathlib import Path

from app.handoff import studio
from app.orchestrator import fixture
from app.verifier import packet, replay

UNVERIFIED = {
    "G1": "Fly Sprite execution and a native connector response tied to the run.",
    "G2/G3": "Live reset canaries, runtime and boundary qualification.",
    "G4": "Live model-driven repair and provider cost evidence.",
    "G6/G7": "Dedicated live Studio takeover and an external scheduled wake.",
    "G8/G11": "Official sponsor runs and qualified provider comparisons.",
    "T14": "Public demo URL, five-beat recording, tagged post and submission receipt.",
}


class AuditError(ValueError):
    pass


def read_snapshot(path, key):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        row = db.execute(
            """SELECT r.*,a.plan AS approved,e.receipt FROM owner_requests o JOIN requests r ON r.request_key=o.request_id
               LEFT JOIN approvals a ON a.owner=o.owner AND a.revision=r.revision
               LEFT JOIN fixture_experiments e ON e.request_id=o.request_id WHERE o.request_id=?""", (key,),
        ).fetchone()
        if row is None:
            raise AuditError("request_unavailable")
        if row["guide"] != "incomplete" or row["state"] != "FAILED" or row["plan"] != row["approved"]:
            raise AuditError("approved_owned_failure_required")
        if row["receipt"] is None:
            has_dispatches = db.execute("SELECT 1 FROM sqlite_schema WHERE name='connector_dispatches'").fetchone()
            if has_dispatches and db.execute("SELECT 1 FROM connector_dispatches WHERE request_id=?", (key,)).fetchone():
                raise AuditError("connector_dispatch_without_receipt")
            raise AuditError("verified_experiment_missing")
        plan, proof = json.loads(row["plan"]), json.loads(row["receipt"])
        if fixture.revision(plan) != row["revision"] or plan != fixture.preview("incomplete"):
            raise AuditError("approved_input_mismatch")
        events = db.execute(
            "SELECT kind,payload FROM events WHERE request_key=? AND attempt=? ORDER BY seq", (key, row["attempt"]),
        ).fetchall()
        steps = [json.loads(e["payload"]) for e in events if e["kind"] == "step"]
        if (len(steps) != 1 or steps[0]["step"] != "calculate" or steps[0]["exit_code"] == 0
                or steps[0].get("diagnostic") != fixture.MISSING_SDK or events[-1]["kind"] != "finished"
                or json.loads(events[-1]["payload"]) != {"oracle": plan["oracle"], "matched": False}):
            raise AuditError("baseline_failure_unproven")
        if proof.get("verdict") != "VERIFIED_REPAIR" or not proof.get("packet_sha256"):
            raise AuditError("verified_packet_missing")
        starts = [json.loads(e["payload"]) for e in events if e["kind"] == "started"]
        if len(starts) != 1 or events[0]["kind"] != "started" or starts[0].get("profile") != plan["profile"]:
            raise AuditError("baseline_reservation_unproven")
        baseline = db.execute(
            """SELECT 1 FROM rookie_reservations WHERE request_key=? AND worker=? AND fence=?
               AND phase='baseline' AND state='CLOSED' AND ended IS NOT NULL""",
            (key, starts[0].get("worker"), starts[0].get("fence")),
        ).fetchone()
        if not baseline:
            raise AuditError("baseline_reservation_unproven")
        holder = db.execute(
            """SELECT 1 FROM rookie_reservations WHERE request_key=? AND worker=? AND fence=?
               AND phase='experiment' AND mode=? AND state='CLOSED' AND ended IS NOT NULL""",
            (key, proof["rookie"]["worker"], proof["rookie"]["fence"], proof["repair_mode"]),
        ).fetchone()
        if not holder:
            raise AuditError("experiment_reservation_unproven")
        if proof["repair_mode"] == "fly-ollama":
            call = proof.get("connector") or {}
            if "comparison_controls" in call or "native_receipt_sha256" in proof:
                unsealed = {name: value for name, value in proof.items() if name != "native_receipt_sha256"}
                if proof.get("native_receipt_sha256") != fixture.revision({"request_id": key, "receipt": unsealed}):
                    raise AuditError("native_receipt_checksum_mismatch")
            dispatch = db.execute("SELECT started_at FROM connector_dispatches WHERE request_id=?", (key,)).fetchone()
            if (not dispatch or not dispatch["started_at"] or call.get("provider") != "fly-ollama"
                    or call.get("outcome") != "accepted" or not 200 <= call.get("http_status", 0) < 300
                    or call.get("decision") != {"action": "insert_before", "anchor": "calculate", "step": "install-sdk"}
                    or not call.get("model") or not call.get("response_sha256") or not call.get("input_sha256")):
                raise AuditError("native_dispatch_unproven")
        if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='studio_builds'").fetchone():
            return plan, proof, {"state": None, "build": "UNRECORDED"}
        handoff = db.execute(
            """SELECT h.state,h.generation,h.receipt,b.state AS build,b.ended_at FROM local_handoffs h
               LEFT JOIN studio_builds b ON h.generation=b.generation AND h.request_id=b.request_id
               WHERE h.request_id=?""", (key,),
        ).fetchone()
        if handoff is None:
            handoff = db.execute(
                """SELECT NULL AS state,state AS build FROM studio_builds WHERE request_id=?
                   ORDER BY generation DESC LIMIT 1""", (key,),
            ).fetchone()
        return plan, proof, dict(handoff) if handoff else None


def verify_starter(plan, receipt):
    data = studio.starter_archive(plan, receipt)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sorted(archive.namelist()) != ["day_one_calc.py", "example.py", "manifest.json"]:
            raise AuditError("starter_inventory_mismatch")
        manifest = json.loads(archive.read("manifest.json"))
        if (manifest["run"] != ["python3", "-E", "-s", "-S", "-B", "example.py"]
                or manifest["environment"] != plan["profile"] or manifest["python"] != plan["python"]
                or manifest["oracle"] != plan["oracle"] or manifest["revision"] != fixture.revision(plan)):
            raise AuditError("starter_manifest_mismatch")
        files = {name: archive.read(name) for name in ("day_one_calc.py", "example.py")}
    digests = {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
    if digests != manifest["sha256"] or digests != receipt["sha256"]:
        raise AuditError("starter_checksum_mismatch")
    exported = {**plan, "sdk": files["day_one_calc.py"].decode(), "example": files["example.py"].decode()}
    if exported != plan or not fixture.check_result(plan, list(fixture.execute(exported))):
        raise AuditError("starter_oracle_mismatch")
    return hashlib.sha256(data).hexdigest()


def audit(path, key, packet_path=None):
    result = {"scope": "private-owned-calculator", "candidate": "INCOMPLETE", "checks": {},
              "release_evidence_outside_this_audit": UNVERIFIED}
    checks = result["checks"]
    try:
        plan, proof, handoff = read_snapshot(path, key)
        checks["approved_baseline"] = "REPRODUCED_MISSING_SDK"
        expected = proof["packet_sha256"]
        body = packet.content(key, plan, proof)
        if fixture.revision(body) != expected:
            raise AuditError("stored_packet_checksum_mismatch")
        document = {**body, "sha256": expected}
        if packet_path:
            with packet_path.open("rb") as source:
                raw = source.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                raise AuditError("supplied_packet_exceeds_limit")
            document = json.loads(raw)
        check = replay.replay(document, expected)
        checks["packet_sha256"] = expected
        checks["fresh_arms"] = {name: arm["status"] for name, arm in check["arms"].items()}
        if check["verdict"] != "VERIFIED_REPAIR":
            raise AuditError("fresh_proof_failed")
        source = body["patch"]["source"]
        if (body["repair_mode"], source) not in {("fixture", "owned-calculator-rule-v1"), ("fly-ollama", "fly-ollama")}:
            raise AuditError("unknown_repair_source")
        result["recorded_repair_source"] = source
        if handoff is None:
            raise AuditError("studio_handoff_missing")
        if handoff["state"] is None:
            reason = {"BUILDING": "studio_build_unfinished", "INTERRUPTED": "studio_build_interrupted",
                      "FAILED": "studio_build_failed", "UNRECORDED": "studio_build_evidence_unavailable"}.get(handoff["build"], "studio_handoff_missing")
            raise AuditError(reason)
        patched = packet.patched_plan(plan, body["patch"]["operation"])
        receipt = json.loads(handoff["receipt"])
        observed = receipt["observations"]
        if (handoff["build"] != "VERIFIED" or not handoff["ended_at"] or receipt["revision"] != fixture.revision(patched)
                or receipt["steps"] != patched["steps"] or receipt["oracle"] != patched["oracle"]
                or [step["step"] for step in observed] != patched["steps"] or not fixture.check_result(patched, observed)
                or observed[-1].get("runner") != body["arms"]["B"]["steps"][-1].get("runner")
                or receipt["work_absorbed"] != studio.work_absorbed(observed, proof)):
            raise AuditError("independent_studio_evidence_mismatch")
        checks["studio_replay"] = "PASS"
        checks["studio_generation"] = handoff["generation"]
        checks["starter_sha256"] = verify_starter(patched, receipt)
        checks["starter_oracle"] = "PASS"
        if handoff["state"] not in {"OWNED", "RELEASED"}:
            raise AuditError("owner_claim_pending")
        checks["owner_claim"] = handoff["state"]
        result["candidate"] = "VERIFIED_LOCAL_CANDIDATE"
    except AuditError as error:
        result["reason"] = str(error)
    except packet.PacketUnavailable:
        result["reason"] = "packet_integrity_or_replay_failed"
    except studio.StudioConflict:
        result["reason"] = "starter_evidence_mismatch"
    except sqlite3.Error:
        result["reason"] = "database_unavailable_or_incompatible"
    except (AttributeError, IndexError, KeyError, OSError, RecursionError, subprocess.TimeoutExpired, TypeError, ValueError, zipfile.BadZipFile):
        result["reason"] = "missing_or_invalid_evidence"
    return result


def main():
    parser = argparse.ArgumentParser(description="Audit a private local calculator demonstration")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--request", required=True)
    parser.add_argument("--packet", type=Path, help="Verify an exported repair-packet JSON against the private receipt")
    args = parser.parse_args()
    result = audit(args.db, args.request, args.packet)
    print(json.dumps(result, indent=2))
    return 0 if result["candidate"] == "VERIFIED_LOCAL_CANDIDATE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
