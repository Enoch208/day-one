import json
import subprocess
import time
import uuid
from datetime import UTC, datetime

from app.orchestrator.fixture import check_result, encode, execute, preview, revision
from app.orchestrator.requests import RequestStore

EXPERIMENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS fixture_experiments (
    request_id TEXT PRIMARY KEY REFERENCES owner_requests(request_id),
    receipt TEXT NOT NULL
);
"""


class ExperimentConflict(ValueError):
    pass


def observe(plan):
    start = time.monotonic()
    record = {
        "arm_id": str(uuid.uuid4()),
        "started_at": datetime.now(UTC).isoformat(),
        "revision": revision(plan),
    }
    try:
        steps = list(execute(plan))
    except (OSError, subprocess.TimeoutExpired) as error:
        return {**record, "status": "ERROR", "diagnostic": type(error).__name__}
    return {
        **record,
        "duration_ms": round((time.monotonic() - start) * 1000),
        "status": "PASS" if check_result(plan, steps) else "FAIL",
        "steps": steps,
    }


def compare(plan: dict) -> dict:
    arms = {"A": observe(plan)}
    result = {
        "profile": plan["profile"],
        "original_revision": revision(plan),
        "oracle": plan["oracle"],
        "arms": arms,
        "proposal": None,
        "verdict": "INCONCLUSIVE",
    }
    if arms["A"]["status"] == "PASS":
        return {**result, "verdict": "NOT_NEEDED"}
    if arms["A"]["status"] != "FAIL":
        return result
    arms["A-prime"] = observe(plan)
    if arms["A-prime"]["status"] != "FAIL" or arms["A-prime"]["steps"] != arms["A"]["steps"]:
        return {**result, "verdict": "NOT_REPRODUCED"}
    last = arms["A"]["steps"][-1]
    if plan["steps"] != ["calculate"] or last.get("diagnostic") != "ModuleNotFoundError: No module named 'day_one_calc'":
        return {**result, "verdict": "UNRESOLVED"}
    patched = {**plan, "steps": ["install-sdk", "calculate"]}
    result["proposal"] = {
        "source": "owned-calculator-rule-v1",
        "change": "Insert install-sdk before calculate",
        "steps": patched["steps"],
        "revision": revision(patched),
    }
    arms["X"] = observe(patched)
    if arms["X"]["status"] != "PASS":
        return {**result, "verdict": "UNRESOLVED"}
    arms["B"] = observe(patched)
    if arms["B"]["status"] == "PASS":
        result["verdict"] = "VERIFIED_REPAIR"
    return result


def run_experiment(store: RequestStore, key: str) -> dict:
    with store.reserve_worker() as db:
        saved = db.execute("SELECT receipt FROM fixture_experiments WHERE request_id=?", (key,)).fetchone()
        if saved:
            return json.loads(saved["receipt"])
        request = store.report(key)
        if request["state"] not in {"PASSED", "FAILED"}:
            raise ExperimentConflict("Complete the baseline run before starting an experiment")
        plan = request["plan"]
        if revision(plan) != request["revision"] or preview(request["guide"]) != plan:
            raise ExperimentConflict("Fixture or runtime changed. Approve a new request.")
        receipt = compare(plan)
        with db:
            db.execute("INSERT INTO fixture_experiments VALUES (?,?)", (key, encode(receipt)))
        return receipt
