import argparse
import json
import re
import time
from pathlib import Path

from app.connectors.ollama import COMPLETION_LIMITS, DECISION, request_body
from app.orchestrator.fixture import MISSING_SDK, preview, revision
from app.verifier import experiment, packet

STOCK = "stock-sprite-v1"
BLIND = "blind_assisted"
MEMORY = "memory_ablation"
LIMITS = {"wall_seconds": 120, "model_calls": 1, "actions": 1, "executions": 2, "max_input_bytes": 4096}


def completion_body(model, plan, lane, prior=None):
    if lane not in {BLIND, MEMORY} or (prior is not None and lane != MEMORY):
        raise ValueError("Memory is limited to the memory-ablation lane")
    evidence = {
        "source": json.loads(plan["source"]),
        "first_attempt": {"step": "calculate", "diagnostic": MISSING_SDK},
        "approved_operations": {"install-sdk": "Install the bundled fixture SDK", "calculate": "Run the SDK example"},
    }
    if prior is not None:
        packet.patched_plan(plan, prior)
        evidence["verified_prior_operation"] = {"step": prior["step"], "before": prior["expected"],
                                                "source_sha256": prior["source_sha256"]}
    body = request_body(model, evidence)
    body.update(seed=408, reasoning_effort="low")
    if len(json.dumps(body["messages"]).encode()) > LIMITS["max_input_bytes"]:
        raise ValueError("Model input exceeded the frozen size budget")
    return body


def missing_sdk(plan, arm):
    steps = arm.get("steps", [])
    return (arm["revision"] == revision(plan) and arm["status"] == "FAIL" and len(steps) == 1
            and steps[0]["step"] == "calculate" and steps[0]["exit_code"] != 0
            and steps[0]["diagnostic"] == MISSING_SDK)


def measure(plan, execute, complete, model, *, lane=BLIND, prior=None):
    body = completion_body(model, plan, lane, prior)
    start = time.monotonic()
    result = {"lane": lane, "profile": STOCK, "plan_sha256": revision(plan),
              "source_sha256": packet.sha256(plan["source"]), "oracle_sha256": revision(plan["oracle"]),
              "sdk_sha256": packet.sha256(plan["sdk"]), "example_sha256": packet.sha256(plan["example"]),
              "budgets": dict(LIMITS), "memory": prior, "model": model, "call": None,
              "initial": experiment.observe_execution(plan, execute(plan)), "retry": None}
    if missing_sdk(plan, result["initial"]):
        call = complete(body, lane)
        result["call"] = call
        if call["outcome"] == "accepted":
            decision = DECISION.validate_python(call["decision"]).model_dump()
            if decision["action"] == "insert_before":
                patched = packet.patched_plan(plan, packet.source_operation(plan, decision))
                result["retry"] = experiment.observe_execution(patched, execute(patched))
    result["elapsed_ms"] = round((time.monotonic() - start) * 1000)
    result["outcome"] = verify(plan, result)
    return result


def verify(plan, trial):
    model, lane = trial["model"], trial["lane"]
    body = completion_body(model, plan, lane, trial["memory"])
    if (trial["profile"] != STOCK or trial["budgets"] != LIMITS or trial["plan_sha256"] != revision(plan)
            or trial["source_sha256"] != packet.sha256(plan["source"]) or trial["oracle_sha256"] != revision(plan["oracle"])
            or trial["sdk_sha256"] != packet.sha256(plan["sdk"]) or trial["example_sha256"] != packet.sha256(plan["example"])
            or not 0 <= trial["elapsed_ms"] <= LIMITS["wall_seconds"] * 1000):
        raise ValueError("Trial controls or elapsed time did not match its frozen plan")
    initial, call, retry = trial["initial"], trial["call"], trial["retry"]
    if call is None and retry is None and packet.verified_trace(plan, initial):
        return "STRICT_PASS"
    if not missing_sdk(plan, initial) or call is None or call["outcome"] != "accepted":
        if retry is not None:
            raise ValueError("The retry had no accepted model decision")
        return "INCONCLUSIVE"
    controls = call["comparison_controls"]
    if (call["provider"] != "fly-ollama" or call["model"] != model or call["http_status"] != 200
            or not call.get("served_model") or controls["lane"] != lane
            or not re.fullmatch(r"[a-f0-9]{64}", call.get("response_sha256", ""))
            or controls["limits"] != COMPLETION_LIMITS
            or call["input_sha256"] != packet.sha256(json.dumps(body, sort_keys=True))
            or controls["messages_sha256"] != revision(body["messages"])
            or controls["action_schema_sha256"] != revision(DECISION.json_schema())
            or controls["parameters"] != {k: body[k] for k in ("stream", "temperature", "max_tokens", "seed", "reasoning_effort")}):
        raise ValueError("Model receipt did not match the frozen request")
    decision = DECISION.validate_python(call["decision"]).model_dump()
    if decision["action"] == "stop":
        if retry is not None:
            raise ValueError("An abstention cannot produce a retry")
        return "ABSTAINED"
    if retry is None or retry["arm_id"] == initial["arm_id"]:
        raise ValueError("An accepted insertion needs an independent retry")
    patched = packet.patched_plan(plan, packet.source_operation(plan, decision))
    if retry["revision"] != revision(patched):
        raise ValueError("Retry did not use the verified action")
    if retry["status"] == "ERROR":
        return "INCONCLUSIVE"
    if retry["steps"][-1]["runner"] != initial["steps"][-1]["runner"]:
        raise ValueError("The retry changed the execution conditions")
    return "PASS" if packet.verified_trace(patched, retry) else "FAIL"


def compare(plan, left, right):
    reports = (left, right)
    lane = left["lane"]
    outcomes = [verify(plan, report) for report in reports]
    if right["lane"] != lane or any(report["outcome"] != result for report, result in zip(reports, outcomes, strict=True)):
        raise ValueError("Recorded trial outcome or lane did not match")
    calls = [report["call"] for report in reports]
    if "INCONCLUSIVE" in outcomes or not all(call and call["outcome"] == "accepted" for call in calls):
        return {"lane": lane, "comparable": False, "outcomes": outcomes}
    manifests = [report["initial"]["steps"][-1]["runner"] for report in reports]
    arms = [report[key]["arm_id"] for report in reports for key in ("initial", "retry") if report[key] is not None]
    required = {"dispatch": "fly-restricted-t0", "uid": 65534, "capabilities": "none", "socket_creation": "denied",
                "initial_workspace": "empty", "process_group": "cleared", "system": "Linux"}
    if (manifests[0] != manifests[1] or len(arms) != len(set(arms))
            or any(manifests[0].get(k) != v for k, v in required.items())):
        raise ValueError("Pair reused an arm or changed its restricted execution conditions")
    configs = [{k: v for k, v in call["comparison_controls"].items() if k != "messages_sha256"} for call in calls]
    if configs[0] != configs[1]:
        raise ValueError("The model budgets or action schemas do not match")
    if lane == BLIND:
        if (left["model"] == right["model"] or calls[0]["served_model"] == calls[1]["served_model"]
                or calls[0]["comparison_controls"]["messages_sha256"] != calls[1]["comparison_controls"]["messages_sha256"]):
            raise ValueError("Blind trials need distinct models and the same context")
    elif lane == MEMORY:
        if (left["model"] != right["model"] or calls[0]["served_model"] != calls[1]["served_model"]
                or left["memory"] is not None or right["memory"] is None):
            raise ValueError("Memory trials need the same model and one verified hint")
    return {"lane": lane, "comparable": True, "outcomes": outcomes}


def main():
    parser = argparse.ArgumentParser(description="Verify two saved assisted calculator trials")
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    try:
        left, right = (json.loads(path.read_bytes()) for path in (args.first, args.second))
        result = compare(preview("incomplete"), left, right)
    except (OSError, AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError) as error:
        parser.exit(2, f"Comparison could not be verified: {error}\n")
    print(json.dumps(result, indent=2))
    return 0 if result["comparable"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
