import argparse
import asyncio
import getpass
import json
import math
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import httpx

from app.api.owner import COOKIE
from app.auth import database_path
from app.orchestrator import fixture
from app.qualify_connector import expected_baseline
from app.verifier import audit, judgment, judgment_jev, packet, replay


class Unqualified(ValueError):
    pass


def requirement(condition, reason):
    if not condition:
        raise Unqualified(reason)


def checked_proof(path, key, proof):
    plan, saved, _ = audit.read_snapshot(path, key)
    requirement(saved == proof and proof["repair_mode"] == "fixture"
                and proof["proposal"]["source"] == "owned-calculator-rule-v1", "fixture_proof_mismatch")
    document = {**packet.content(key, plan, proof), "sha256": proof["packet_sha256"]}
    replay.validate(document, proof["packet_sha256"])
    state = judgment.observed_state(plan, proof)
    requirement(state["oracle"] == "PASS" and state["has_deterministic_oracle"]
                and state["reproduced"] and state["comparable"], "controlled_oracle_unconfirmed")
    requirement(state["system"] == "Linux" and judgment_jev.applicable_questions(state) == judgment_jev.QUESTIONS,
                "five_applicable_linux_questions_required")
    return state


def check_answers(answers):
    requirement(set(answers) == set(judgment_jev.QUESTIONS), "typed_questions_incomplete")
    fault = answers["fault"]
    probabilities = judgment_jev.distribution(fault["probabilities"], judgment_jev.FAULTS)
    judgment_jev.number(fault["confidence"])
    requirement(set(fault) == {"probabilities", "confidence", "choice"}
                and probabilities[fault["choice"]] == max(probabilities.values()), "invalid_fault_answer")
    score = answers["severity"]
    levels = judgment_jev.distribution(score["probabilities"], [str(i + 1) for i in range(len(judgment_jev.LEVELS))])
    judgment_jev.number(score["confidence"])
    severity = judgment_jev.number(score["score"], upper=len(levels))
    requirement(set(score) == {"probabilities", "confidence", "score"} and severity >= 1
                and math.isclose(severity, sum(int(i) * p for i, p in levels.items()), abs_tol=0.02), "invalid_severity_answer")
    for name in ("newcomer", "success", "hand_hold"):
        requirement(set(answers[name]) == {"p_yes"}, "invalid_noul_answer")
        judgment_jev.number(answers[name]["p_yes"])


def checked_result(path, key, proof, state, outcome):
    proof_hash = fixture.revision(proof)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute(
            """SELECT j.proof_sha256,j.result,j.reserved_at,e.receipt FROM jev_assessments j
               JOIN fixture_experiments e ON e.request_id=j.request_id WHERE j.request_id=?""", (key,),
        ).fetchone()
    requirement(row and row[0] == proof_hash and row[1] and row[2] and json.loads(row[3]) == proof,
                "stored_judgment_or_proof_mismatch")
    provider = json.loads(row[1])
    requirement(outcome["source"] == "JEV" and outcome["provider"] == provider and outcome["proof_sha256"] == proof_hash
                and outcome["experiment_verdict"] == "VERIFIED_REPAIR" and outcome["scope"] == "private-owned-calculator"
                and outcome["policy_version"] == judgment.POLICY_VERSION and outcome["thresholds"] == judgment.THRESHOLDS
                and outcome["inapplicable_questions"] == [], "judgment_binding_mismatch")
    unsigned = {k: v for k, v in provider.items() if k != "receipt_sha256"}
    requirement(provider.get("receipt_sha256") == fixture.revision({"request_id": key, "proof_sha256": proof_hash, "provider": unsigned}),
                "judgment_checksum_mismatch")
    safe_input = {k: v for k, v in state.items() if k not in {"oracle", "has_deterministic_oracle"}}
    expected_input = fixture.revision({"state": safe_input, "model": judgment_jev.MODEL, "questions": judgment_jev.QUESTIONS})
    requirement(provider["transport"] == "fly-typesafe" and provider["status"] == "ACCEPTED"
                and type(provider["http_status"]) is int and 200 <= provider["http_status"] < 300
                and provider["requested_model"] == judgment_jev.MODEL and re.fullmatch(r"jev-[A-Za-z0-9._-]{1,60}", provider["model"])
                and provider["questions"] == list(judgment_jev.QUESTIONS) and provider["input_sha256"] == expected_input
                and re.fullmatch(r"[0-9a-f]{64}", provider["response_sha256"]), "fly_provider_evidence_mismatch")
    requirement(set(provider["usage"]) == {"input_tokens", "output_tokens"}
                and all(type(v) is int and v >= 0 for v in provider["usage"].values())
                and type(provider["duration_ms"]) is int and provider["duration_ms"] >= 0, "invalid_provider_measurements")
    check_answers(provider["answers"])
    requirement(outcome["assessment"] == judgment.assess_policy(state, provider["answers"])
                and outcome["assessment"]["success"] == "ORACLE_PASS", "deterministic_oracle_mismatch")
    return {"proof_sha256": proof_hash, "packet_sha256": proof["packet_sha256"], "provider_receipt_sha256": provider["receipt_sha256"],
            "transport": provider["transport"], "model": provider["model"], "questions": provider["questions"],
            "answers": provider["answers"], "usage": provider["usage"], "http_status": provider["http_status"],
            "input_sha256": expected_input, "response_sha256": provider["response_sha256"], "duration_ms": provider["duration_ms"],
            "assessment": outcome["assessment"], "oracle": state["oracle"]}


async def qualify(client, credential, request_key, *, allow_jev_call=False, db_path=None):
    result = {"verdict": "INCONCLUSIVE", "scope": "private-owned-calculator"}
    headers = None
    try:
        requirement(allow_jev_call is True, "explicit_jev_consent_required")
        login = await client.post("/api/session", headers={"Authorization": f"Bearer {credential}"})
        login.raise_for_status()
        headers = {"Cookie": f"{COOKIE}={login.cookies[COOKIE]}"}

        async def api(method, route, body=None):
            response = await client.request(method, route, headers=headers, json=body)
            response.raise_for_status()
            return response.json()

        draft = await api("POST", "/api/preflight", {"guide": "incomplete"})
        plan = fixture.preview("incomplete")
        requirement(draft["plan"] == plan and draft["revision"] == fixture.revision(plan), "unexpected_preflight")
        await api("POST", "/api/approvals", {"guide": "incomplete", "revision": draft["revision"]})
        request = await api("POST", "/api/requests", {"revision": draft["revision"], "idempotency_key": request_key})
        key = result["request_id"] = request["request_id"]
        route = "/api/requests/" + key
        report = await api("GET", route)
        if report["state"] in {"QUEUED", "RUNNING"}:
            report = await api("POST", route + "/run")
        requirement(expected_baseline(report, key, plan), "expected_baseline_missing")
        proof = await api("POST", route + "/experiment", {"repair_mode": "fixture", "allow_fixture_install": True})
        path = database_path() if db_path is None else db_path
        state = checked_proof(path, key, proof)
        consent = {"allow_jev_call": True, "require_fly_gateway": True}
        endpoint = route + "/judgment"
        previous = await api("GET", endpoint)
        requirement(previous["proof_sha256"] == fixture.revision(proof), "judgment_binding_mismatch")
        if previous["provider"]["status"] == "NOT_REQUESTED":
            try:
                outcome = await api("POST", endpoint, consent)
            except httpx.TransportError:
                outcome = await api("GET", endpoint)
        else:
            outcome = previous
        status = outcome["provider"]["status"]
        if status != "ACCEPTED":
            http_status = outcome["provider"].get("http_status")
            if type(http_status) is int and 100 <= http_status <= 599:
                result["provider_http_status"] = http_status
            if status == "PROVIDER_UNAVAILABLE" and http_status == 402:
                raise Unqualified("provider_payment_required")
            known = {"NOT_REQUESTED", "NOT_CONFIGURED", "INVALID_CONFIGURATION", "PENDING_OR_INTERRUPTED",
                     "TIMEOUT", "PROVIDER_UNAVAILABLE", "INVALID_REPLY", "NATIVE_GATEWAY_REQUIRED"}
            raise Unqualified(status.lower() if status in known else "provider_unavailable")
        verified = checked_result(path, key, proof, state, outcome)
        repeated = await api("POST", endpoint, consent)
        reread = await api("GET", endpoint)
        requirement(outcome == repeated == reread, "saved_judgment_changed_on_reuse")
        requirement(checked_result(path, key, proof, state, reread) == verified, "stored_judgment_changed_on_reuse")
        result.update(verdict="VERIFIED_FLY_JEV_JUDGMENT", **verified, repeated_post_and_get_match=True)
    except (Unqualified, audit.AuditError) as error:
        result["reason"] = str(error)
    except httpx.HTTPStatusError as error:
        result.update(reason="owner_api_rejected_request", http_status=error.response.status_code)
    except (httpx.TransportError, sqlite3.Error, OSError, KeyError, IndexError, TypeError, AttributeError, ValueError, RecursionError):
        result["reason"] = "missing_or_invalid_qualification_evidence"
    finally:
        if headers is not None:
            try:
                await client.delete("/api/session", headers=headers)
            except httpx.TransportError:
                result["session_cleanup"] = "unconfirmed"
    return {**result, "sha256": fixture.revision(result)}


async def main():
    parser = argparse.ArgumentParser(description="Qualify one authenticated Fly Jev judgment on the owned Linux calculator fixture")
    parser.add_argument("--request-key", required=True)
    parser.add_argument("--allow-jev-call", action="store_true", required=True, help="Authorize one Fly Jev call for this owner request")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=database_path())
    args = parser.parse_args()
    origin = f"http://127.0.0.1:{args.port}"
    credential = os.environ.get("DAY_ONE_OWNER_CREDENTIAL") or getpass.getpass("Day One owner credential: ")
    async with httpx.AsyncClient(base_url=origin, headers={"Origin": origin}, timeout=100, trust_env=False) as client:
        result = await qualify(client, credential, args.request_key, allow_jev_call=args.allow_jev_call, db_path=args.db)
    print(json.dumps(result, indent=2))
    return 0 if result["verdict"] == "VERIFIED_FLY_JEV_JUDGMENT" else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
