import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from app.orchestrator.fixture import check_result, revision
from app.verifier import packet


def read_arm(db, key, tables):
    row = db.execute(
        """SELECT o.owner,r.revision,r.plan FROM owner_requests o JOIN requests r ON r.request_key=o.request_id
           WHERE o.request_id=?""", (key,),
    ).fetchone()
    if row:
        row = {**row, "receipt": None, "dispatched": None}
        if "fixture_experiments" in tables:
            receipt = db.execute("SELECT receipt FROM fixture_experiments WHERE request_id=?", (key,)).fetchone()
            row["receipt"] = receipt[0] if receipt else None
        if "connector_dispatches" in tables:
            dispatch = db.execute("SELECT started_at FROM connector_dispatches WHERE request_id=?", (key,)).fetchone()
            row["dispatched"] = dispatch[0] if dispatch else None
    arm = {"request_id": key, "outcome": "MISSING", "exclusions": []}
    if row is None or row["receipt"] is None:
        if row and row["dispatched"]:
            arm["outcome"] = "DISPATCH_WITHOUT_RECEIPT"
        arm["exclusions"].append("No completed native receipt")
        return arm, row["owner"] if row else None, None
    try:
        controls = recorded_arm(db, key, row, arm, tables)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError):
        arm = {"request_id": key, "outcome": "INVALID_RECEIPT",
               "exclusions": ["Stored evidence is incomplete or malformed"]}
        controls = None
    return arm, row["owner"], controls


def recorded_arm(db, key, row, arm, tables):
    proof, plan = json.loads(row["receipt"]), json.loads(row["plan"])
    if proof.get("repair_mode", "fixture") == "fixture":
        arm["outcome"] = "FIXTURE_RULE"
        arm["exclusions"].append("Fixture-rule experiments cannot enter a model pair")
        return None
    if proof["repair_mode"] != "fly-ollama":
        raise ValueError("Unknown repair mode")
    arms, call = proof.get("arms", {}), proof.get("connector", {})
    digest = proof.pop("native_receipt_sha256", None)
    arm.update(receipt_sha256=digest, outcome=call.get("outcome", "NO_MODEL_CALL"), model=call.get("model"),
               served_model=call.get("served_model"), experiment_verdict=proof.get("verdict"),
               decision=call.get("decision", {}).get("action"), http_status=call.get("http_status"),
               connector_duration_ms=call.get("duration_ms"), model_started_at=call.get("started_at"),
               response_sha256=call.get("response_sha256"), worker=proof.get("rookie"),
               arm_ids={label: receipt["arm_id"] for label, receipt in arms.items()},
               arm_status={label: receipt["status"] for label, receipt in arms.items()},
               arm_duration_ms={label: receipt.get("duration_ms") for label, receipt in arms.items()})
    reasons = arm["exclusions"]
    if digest != revision({"request_id": key, "receipt": proof}):
        reasons.append("Native receipt digest is absent or inconsistent")
    if proof.get("verdict") in {"CONDITIONAL_REPAIR", "INCONCLUSIVE"}:
        reasons.append("Experiment conditions or outcome are inconclusive")
    status = call.get("http_status")
    if (not row["dispatched"] or call.get("provider") != "fly-ollama" or call.get("outcome") != "accepted"
            or not isinstance(status, int) or not 200 <= status < 300):
        reasons.append("No accepted typed native response")
    if not call.get("model") or not call.get("served_model") or not call.get("response_sha256"):
        reasons.append("Model identity or response digest is missing")
    if not all(k in arms for k in ("A", "A-prime")) or not packet.reproduced_failure(plan, arms):
        reasons.append("Missing independent matching failures")
    if revision(plan) != row["revision"] or proof["original_revision"] != row["revision"] or plan["guide"] != "incomplete":
        reasons.append("Original plan or owned fixture does not match")
    rookie = proof.get("rookie", {})
    worker, fence = rookie.get("worker"), rookie.get("fence")
    if not isinstance(worker, str) or type(fence) is not int or not 0 < fence < 2**63:
        raise ValueError("Invalid native reservation identity")
    reserved = db.execute(
        """SELECT 1 FROM rookie_reservations WHERE request_key=? AND phase='experiment' AND mode='fly-ollama'
           AND worker=? AND fence=? AND state='CLOSED' AND ended IS NOT NULL""", (key, worker, fence),
    ).fetchone() if "rookie_reservations" in tables else None
    if not reserved:
        reasons.append("Native reservation does not match the receipt")
    configuration = call.get("comparison_controls", {})
    if configuration.get("lane") != "repair_after_reproduction" or not all(
        configuration.get(k) for k in ("parameters", "limits", "messages_sha256", "action_schema_sha256")
    ):
        reasons.append("Comparison controls were not recorded")
    run_ids = {a["arm_id"] for a in arms.values()}
    if len(run_ids) != len(arms):
        reasons.append("Execution arms share an identity")
    manifests = [a["steps"][-1].get("runner") for a in arms.values() if a.get("steps")]
    if not manifests or not all(m and m == manifests[0] for m in manifests):
        reasons.append("Runner conditions are missing or inconsistent")
    impl = proof.get("implementation", {}).get("file_sha256")
    if not impl:
        reasons.append("Implementation provenance is missing")
    controls = {"original_revision": row["revision"], "source_sha256": packet.sha256(plan["source"]),
                "oracle_sha256": revision(plan["oracle"]), "profile": plan["profile"], "runner": manifests[0] if manifests else None,
                "connector": configuration, "implementation": impl}
    arm["controls_sha256"] = revision(controls)
    if call.get("outcome") == "accepted":
        decision = call.get("decision")
        if decision == {"action": "stop"}:
            arm["outcome"] = "ABSTAINED"
            if proof.get("verdict") != "UNRESOLVED" or set(arms) != {"A", "A-prime"} or proof.get("proposal") is not None:
                reasons.append("The abstention conflicts with the recorded experiment")
        elif decision == {"action": "insert_before", "anchor": "calculate", "step": "install-sdk"}:
            arm["outcome"] = "PROPOSED_PATCH"
            if not patch_outcome_matches(key, plan, proof):
                reasons.append("The patch decision has incomplete or inconsistent execution evidence")
        else:
            reasons.append("No recognized typed repair decision")
    return controls


def patch_outcome_matches(key, plan, proof):
    arms = proof["arms"]
    if "X" not in arms:
        return False
    patched = packet.patched_plan(plan, proof["proposal"]["operation"])
    if proof["proposal"]["revision"] != revision(patched) or proof["proposal"]["steps"] != patched["steps"]:
        return False
    if proof["verdict"] == "VERIFIED_REPAIR":
        return (set(arms) == {"A", "A-prime", "X", "B"} and packet.repaired_verdict(plan, patched, arms) == "VERIFIED_REPAIR"
                and revision(packet.content(key, plan, proof)) == proof.get("packet_sha256"))
    if proof["verdict"] != "UNRESOLVED":
        return False
    failed = arms.get("B", arms["X"])
    observations = failed.get("steps", [])
    if (failed["status"] != "FAIL" or failed["revision"] != revision(patched)
            or [row["step"] for row in observations] != patched["steps"] or check_result(patched, observations)):
        return False
    if "B" not in arms:
        return set(arms) == {"A", "A-prime", "X"}
    return set(arms) == {"A", "A-prime", "X", "B"} and packet.verified_trace(patched, arms["X"])


def compare(db_path, small, large):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        tables = {row["name"] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        left, left_owner, lhs = read_arm(db, small, tables)
        right, right_owner, rhs = read_arm(db, large, tables)
    mismatch = []
    if small == large:
        mismatch.append("Two separately consented requests are required")
    if left_owner and right_owner and left_owner != right_owner:
        raise ValueError("Both requests must belong to the same owner")
    if left.get("model") and left.get("model") == right.get("model"):
        mismatch.append("The same model was requested twice")
    if left.get("served_model") and left.get("served_model") == right.get("served_model"):
        mismatch.append("The gateway reported the same model twice")
    if set(left.get("arm_ids", {}).values()) & set(right.get("arm_ids", {}).values()):
        mismatch.append("The requests reuse execution arm IDs")
    if lhs and rhs:
        mismatch.extend(f"Different {key}" for key in lhs if lhs[key] != rhs[key])
    eligible = not mismatch and not left["exclusions"] and not right["exclusions"]
    return {
        "lane": "native repair after reproduction", "status": "COMPARABLE" if eligible else "EXCLUDED",
        "recorded_pairs": int(eligible), "live_qualified_pairs": 0, "blind_assisted_pairs": 0,
        "slots": {"small": left, "large": right}, "mismatches": mismatch,
    }


def main():
    parser = argparse.ArgumentParser(description="Compare two existing owned native repair receipts")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--small-request", required=True)
    parser.add_argument("--large-request", required=True)
    args = parser.parse_args()
    try:
        result = compare(args.db, args.small_request, args.large_request)
    except (OSError, ValueError, sqlite3.Error, KeyError, TypeError, IndexError) as error:
        parser.exit(2, f"Comparison unavailable: {error}\n")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "COMPARABLE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
