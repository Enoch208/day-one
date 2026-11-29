import json
import subprocess
import time
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from app.connectors.ollama import ConnectorConfigError, OllamaRepair
from app.orchestrator import fly_rookie, rookies
from app.orchestrator.fixture import check_result, encode, execute, preview, revision
from app.verifier import packet

if TYPE_CHECKING:
    from app.orchestrator.requests import RequestStore

EXPERIMENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS connector_dispatches (
    request_id TEXT PRIMARY KEY REFERENCES owner_requests(request_id),
    started_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fixture_experiments (
    request_id TEXT PRIMARY KEY REFERENCES owner_requests(request_id),
    receipt TEXT NOT NULL
);
"""


class ExperimentConflict(ValueError):
    pass


def observe(plan, before_step=None):
    return observe_execution(plan, execute(plan, before_step=before_step))


def observe_execution(plan, execution):
    start = time.monotonic()
    record = {
        "arm_id": str(uuid.uuid4()),
        "started_at": datetime.now(UTC).isoformat(),
        "revision": revision(plan),
    }
    try:
        steps = list(execution)
    except (OSError, subprocess.TimeoutExpired) as error:
        return {**record, "status": "ERROR", "diagnostic": type(error).__name__}
    return {
        **record,
        "duration_ms": round((time.monotonic() - start) * 1000),
        "status": "PASS" if check_result(plan, steps) else "FAIL",
        "steps": steps,
    }


def repair_evidence(plan):
    return {
        "target": "owned-calculator", "steps": plan["steps"], "failed_step": "calculate",
        "observed": "The fixture SDK module could not be imported on two independent runs.",
        "approved_operations": {"install-sdk": "Install the bundled fixture SDK", "calculate": "Run the SDK example"},
    }


def compare(plan: dict, connector: OllamaRepair | None = None, before_dispatch=None, reservation=None) -> dict:
    def run_arm(arm_plan):
        if reservation and fly_rookie.requested():
            return observe_execution(arm_plan, fly_rookie.dispatch(arm_plan, reservation, reservation.check, execute))
        return observe(arm_plan, reservation.check if reservation else None)

    arms = {"A": run_arm(plan)}
    result = {
        "repair_mode": "fly-ollama" if connector else "fixture",
        "profile": plan["profile"],
        "original_revision": revision(plan),
        "oracle": plan["oracle"],
        "arms": arms,
        "proposal": None,
        "verdict": "INCONCLUSIVE",
    }
    if packet.verified_trace(plan, arms["A"]):
        return {**result, "verdict": "NOT_NEEDED"}
    if arms["A"]["status"] != "FAIL":
        return result
    arms["A-prime"] = run_arm(plan)
    if arms["A-prime"]["status"] == "ERROR":
        return result
    if arms["A-prime"]["status"] != "FAIL" or arms["A-prime"]["steps"] != arms["A"]["steps"]:
        return {**result, "verdict": "NOT_REPRODUCED"}
    if any(arms[label]["revision"] != revision(plan) for label in ("A", "A-prime")):
        return result
    if arms["A"]["arm_id"] == arms["A-prime"]["arm_id"]:
        return result
    if plan["steps"] != ["calculate"] or not packet.reproduced_failure(plan, arms):
        return {**result, "verdict": "UNRESOLVED"}
    source = "owned-calculator-rule-v1"
    decision = {"action": "insert_before", "anchor": "calculate", "step": "install-sdk"}
    if connector is not None:
        evidence = repair_evidence(plan)
        if before_dispatch is not None:
            before_dispatch()
        call = connector.propose(evidence)
        result["connector"] = call
        if call["outcome"] != "accepted":
            return result
        decision = call["decision"]
        if decision["action"] == "stop":
            return {**result, "verdict": "UNRESOLVED"}
        source = "fly-ollama"
    operation = packet.source_operation(plan, decision)
    patched = packet.patched_plan(plan, operation)
    result["proposal"] = {
        "source": source,
        "change": "Insert install-sdk before calculate",
        "operation": operation,
        "diff": packet.steps_diff(plan["steps"], patched["steps"]),
        "steps": patched["steps"],
        "revision": revision(patched),
    }
    arms["X"] = run_arm(patched)
    if arms["X"]["status"] == "ERROR":
        return result
    if not packet.verified_trace(patched, arms["X"]):
        return {**result, "verdict": "UNRESOLVED"}
    arms["B"] = run_arm(patched)
    result["verdict"] = packet.repaired_verdict(plan, patched, arms)
    return result


def run_experiment(store: "RequestStore", key: str, mode: str = "fixture") -> dict:
    with store.lock_worker(key) as (db, worker):
        return run_locked_experiment(store, db, worker, key, mode)


def run_locked_experiment(store, db, worker, key, mode):
    saved = db.execute("SELECT receipt FROM fixture_experiments WHERE request_id=?", (key,)).fetchone()
    if saved:
        receipt = json.loads(saved["receipt"])
        if receipt.get("repair_mode", "fixture") != mode:
            raise ExperimentConflict("This request has a different experiment mode. Submit a fresh request.")
        return receipt
    if db.execute("SELECT 1 FROM connector_dispatches WHERE request_id=?", (key,)).fetchone():
        raise ExperimentConflict("Previous connector dispatch has no final receipt. Review before submitting a fresh request.")
    if mode not in {"fixture", "fly-ollama"}:
        raise ExperimentConflict("Unknown experiment mode")
    request = store.report(key)
    if request["state"] not in {"PASSED", "FAILED"}:
        raise ExperimentConflict("Complete the baseline run before starting an experiment")
    plan = request["plan"]
    if revision(plan) != request["revision"] or preview(request["guide"]) != plan:
        raise ExperimentConflict("Fixture or runtime changed. Approve a new request.")
    interrupted = db.execute(
        """SELECT fence,mode FROM rookie_reservations WHERE request_key=? AND phase='experiment'
           AND state='INTERRUPTED' ORDER BY fence""", (key,),
    ).fetchall()
    if interrupted and interrupted[0]["mode"] != mode:
        raise ExperimentConflict("Resume the interrupted experiment in its approved mode")
    if len(interrupted) >= 2:
        receipt = {
            "repair_mode": mode, "verdict": "INCONCLUSIVE", "reason": "restart_budget_exhausted",
            "original_revision": request["revision"], "arms": {}, "proposal": None,
            "rookie": {"worker": worker, "fence": interrupted[-1]["fence"]},
        }
        with db:
            db.execute("INSERT INTO fixture_experiments VALUES (?,?)", (key, encode(receipt)))
            db.execute("DELETE FROM pending_experiments WHERE request_key=?", (key,))
        return receipt
    try:
        connector = OllamaRepair.configured(secondary=worker == rookies.SECONDARY) if mode == "fly-ollama" else None
    except ConnectorConfigError as error:
        raise ExperimentConflict(str(error)) from error

    reservation = rookies.acquire(db, worker, key, "experiment", mode)

    def reserve_call():
        with reservation.transaction() as conn:
            conn.execute("INSERT INTO connector_dispatches VALUES (?,?)", (key, datetime.now(UTC).isoformat()))
            conn.execute("UPDATE pending_experiments SET recoverable=0 WHERE request_key=?", (key,))

    receipt = compare(plan, connector, reserve_call, reservation)
    receipt["rookie"] = {"worker": worker, "fence": reservation.fence}
    if mode == "fly-ollama" or receipt["verdict"] == "VERIFIED_REPAIR":
        receipt["implementation"] = packet.implementation()
    if receipt["verdict"] == "VERIFIED_REPAIR":
        receipt["packet_sha256"] = revision(packet.content(key, plan, receipt))
    if mode == "fly-ollama":
        receipt["native_receipt_sha256"] = revision({"request_id": key, "receipt": receipt})
    with reservation.transaction() as conn:
        conn.execute("INSERT INTO fixture_experiments VALUES (?,?)", (key, encode(receipt)))
        conn.execute("DELETE FROM pending_experiments WHERE request_key=?", (key,))
        reservation.close(conn)
    return receipt
