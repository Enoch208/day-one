import json
import os
from contextlib import closing
from datetime import UTC, datetime

from app.orchestrator.fixture import MISSING_SDK, encode, revision
from app.verifier import judgment_jev, packet

JUDGMENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS jev_assessments (
    request_id TEXT PRIMARY KEY REFERENCES owner_requests(request_id),
    proof_sha256 TEXT NOT NULL,
    reserved_at TEXT NOT NULL,
    result TEXT
);
"""
POLICY_VERSION = "jev-fixture-v2"
THRESHOLDS = {"docs": 0.85, "docs_review": 0.50, "newcomer": 0.80, "upstream": 0.50, "success": 0.90, "hand_hold": 0.80}


class JudgmentUnavailable(ValueError):
    pass


def observed_state(plan, proof):
    arms = proof["arms"]
    a = arms.get("A", {})
    step = (a.get("steps") or [{}])[-1]
    manifest = step.get("runner", {})
    system = manifest.get("system")
    system = system if system in {"Linux", "Darwin", "Windows"} else "unknown"
    reproduced = "A-prime" in arms and packet.reproduced_failure(plan, arms)
    comparable = bool(reproduced and manifest and manifest.get("profile") == plan["profile"] and
                      manifest.get("python") == plan["python"] and manifest.get("initial_workspace") == "empty")
    if step.get("diagnostic") == MISSING_SDK and step.get("step") == "calculate" and step.get("exit_code", 0) != 0:
        signal = "BUNDLED_SDK_MISSING"
    elif a.get("status") == "PASS":
        signal = "GOAL_PASSED"
    else:
        signal = "UNKNOWN"
    final = arms.get("B", a)
    observed = (final.get("steps") or [{}])[-1]
    recorded = final.get("status")
    expected = plan
    if "B" in arms:
        expected = {**plan, "steps": ["install-sdk", "calculate"]}
    oracle = "UNAVAILABLE"
    if recorded == "PASS" and packet.verified_trace(expected, final):
        oracle = "PASS"
    elif recorded == "FAIL" and final.get("revision") == revision(expected):
        oracle = "FAIL"
    baseline = a.get("status")
    baseline = baseline if baseline in {"PASS", "FAIL", "ERROR"} else "UNAVAILABLE"
    return {
        "target": "owned-calculator", "operation": "calculate", "verbatim": True, "system": system,
        "profile": "local-calculator-v1", "scope": "owned fixture in a fresh temporary directory",
        "signal": signal, "baseline": baseline, "exit_nonzero": step.get("exit_code", 0) != 0,
        "reproduced": reproduced, "comparable": comparable,
        "final_observation": "numeric output" if observed.get("stdout") in ("42\n", "21\n") else "no numeric output",
        "oracle": oracle, "has_deterministic_oracle": True,
    }


def assess_policy(state, answers):
    oracle = state["oracle"]
    result = {"attribution": "ABSTAIN", "success": f"ORACLE_{oracle}" if oracle != "UNAVAILABLE" else "UNDETERMINED",
              "human_step": "UNSCORED", "rule_hypothesis": "MISSING_PREREQUISITE" if state["signal"] == "BUNDLED_SDK_MISSING" else "UNKNOWN"}
    if answers:
        result["human_step"] = "REVIEW_CANDIDATE" if answers["hand_hold"]["p_yes"] >= THRESHOLDS["hand_hold"] else "BELOW_THRESHOLD"
        if (oracle == "UNAVAILABLE" and state.get("has_deterministic_oracle") is False
                and state.get("final_observation") == "numeric output" and answers["success"]["p_yes"] >= THRESHOLDS["success"]):
            result["success"] = "JUDGED_OBSERVATION"
    if state["baseline"] == "PASS":
        result["attribution"] = "NO_BASELINE_FAILURE"
    elif (state["signal"] == "UPSTREAM_OR_NETWORK" or
          (state["signal"] == "POSSIBLE_NETWORK_FAILURE" and answers and "fault" in answers and
           answers["fault"]["probabilities"]["UPSTREAM_OR_NETWORK"] >= THRESHOLDS["upstream"])):
        result.update(attribution="INCONCLUSIVE", retry_after_seconds=600)
    elif answers and "fault" in answers:
        fault = answers["fault"]
        selected = fault["choice"]
        probability = fault["probabilities"][selected]
        if selected in {"AGENT_ERROR", "POLICY_BLOCK", "MISSING_AUTH"}:
            result["attribution"] = "NEEDS_REVIEW"
        elif selected.startswith("DOCS_") and probability >= THRESHOLDS["docs_review"]:
            result["attribution"] = "NEEDS_REVIEW" if state["reproduced"] else "SEEN_ONCE"
            if (probability >= THRESHOLDS["docs"] and "newcomer" in answers and answers["newcomer"]["p_yes"] >= THRESHOLDS["newcomer"]
                    and state["reproduced"] and state["comparable"] and state["system"] == "Linux"):
                result["attribution"] = "AWAITING_OWNER_REVIEW"
    return result


def judged_outcome(store, key, *, use_jev=False, require_fly_gateway=False):
    with closing(store.connect()) as db:
        row = db.execute(
            """SELECT r.plan,e.receipt FROM requests r JOIN fixture_experiments e ON e.request_id=r.request_key
               WHERE r.request_key=?""", (key,),
        ).fetchone()
        if row is None:
            raise JudgmentUnavailable("Complete an owned fixture experiment before requesting a judgment")
        plan, proof = json.loads(row["plan"]), json.loads(row["receipt"])
        if plan.get("profile") != "local-calculator-v1" or plan.get("guide") not in {"complete", "incomplete"}:
            raise JudgmentUnavailable("Judgments currently cover the owned calculator fixtures")
        state = observed_state(plan, proof)
        proof_digest = revision(proof)
        result = {"policy_version": POLICY_VERSION, "thresholds": THRESHOLDS, "proof_sha256": proof_digest,
                  "experiment_verdict": proof["verdict"], "scope": "private-owned-calculator"}
        api_key = os.environ.get("DAY_ONE_JEV_API_KEY") if use_jev else None
        connection_id = (os.environ.get("DAY_ONE_JEV_CONNECTION_ID") or None) if use_jev else None
        invalid_connection = connection_id is not None and not judgment_jev.CONNECTION_ID.fullmatch(connection_id)
        missing_gateway = require_fly_gateway and not connection_id
        with db:
            if (api_key or connection_id) and not invalid_connection and not missing_gateway:
                reserved = db.execute(
                    """INSERT INTO jev_assessments(request_id,proof_sha256,reserved_at) VALUES (?,?,?)
                       ON CONFLICT(request_id) DO NOTHING""", (key, proof_digest, datetime.now(UTC).isoformat()),
                ).rowcount
            else:
                reserved = False
            saved = db.execute("SELECT proof_sha256,result FROM jev_assessments WHERE request_id=?", (key,)).fetchone()
        if saved and saved["proof_sha256"] != proof_digest:
            raise JudgmentUnavailable("The stored judgment refers to different experiment evidence")
        if reserved:
            safe_input = {k: v for k, v in state.items() if k not in {"oracle", "has_deterministic_oracle"}}
            call = judgment_jev.assess(safe_input, api_key, connection_id=connection_id)
            call["receipt_sha256"] = revision({"request_id": key, "proof_sha256": proof_digest, "provider": call})
            with db:
                db.execute("UPDATE jev_assessments SET result=? WHERE request_id=? AND proof_sha256=? AND result IS NULL",
                           (encode(call), key, proof_digest))
        elif saved:
            call = json.loads(saved["result"]) if saved["result"] else {"status": "PENDING_OR_INTERRUPTED"}
        elif invalid_connection:
            call = {"status": "INVALID_CONFIGURATION"}
        elif missing_gateway:
            call = {"status": "NATIVE_GATEWAY_REQUIRED"}
        else:
            call = {"status": "NOT_CONFIGURED" if use_jev else "NOT_REQUESTED"}
        applicable = judgment_jev.applicable_questions(state)
        if call.get("answers"):
            call = {**call, "answers": {k: v for k, v in call["answers"].items() if k in applicable}}
        result["inapplicable_questions"] = sorted(set(judgment_jev.QUESTIONS) - set(applicable))
        answers = call.get("answers")
        return {**result, "source": "JEV" if answers else "UNSCORED_RULE", "provider": call,
                "assessment": assess_policy(state, answers)}
