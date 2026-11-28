import hashlib
import json
import math
import re
import time

import httpx

from app.orchestrator.fixture import encode

MODEL = "jev-latest"
ENDPOINT = "https://api.typesafe.ai/v1/systemone"
FAULTS = (
    "DOCS_MISSING_STEP", "DOCS_WRONG_COMMAND", "DOCS_STALE", "ENVIRONMENT_MISMATCH",
    "MISSING_AUTH", "UPSTREAM_OR_NETWORK", "AGENT_ERROR", "POLICY_BLOCK", "UNKNOWN",
)
LEVELS = ["Cosmetic", "Minor workaround", "Substantial friction", "Severe blocker with possible workaround", "Cannot continue"]
QUESTIONS = {
    "fault": {"type": "choice", "instructions": "What best explains this observed failure under the recorded environment and instructions?",
              "criteria": {label: label.replace("_", " ").lower() for label in FAULTS}},
    "newcomer": {"type": "noul", "instructions": "Would a competent first-time developer using this exact Linux profile and following this page encounter the same failure?"},
    "severity": {"type": "score", "instructions": "How much does this observed failure obstruct the stated first-operation goal?", "criteria": LEVELS},
    "success": {"type": "noul", "instructions": "Does the sanitized final output support that the stated goal was reached?"},
    "hand_hold": {"type": "noul", "instructions": "Does this instruction require a human action outside the permitted terminal or a separately authorized credential?"},
}


def number(value, upper=1):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= upper:
        raise ValueError("Invalid numeric judgment")
    return value


def distribution(values, keys):
    if not isinstance(values, dict) or set(values) != set(keys):
        raise ValueError("Missing distribution")
    result = {key: number(values[key]) for key in keys}
    if not math.isclose(sum(result.values()), 1, abs_tol=0.002):
        raise ValueError("Invalid probability mass")
    return result


def parse_reply(raw):
    envelope = json.loads(raw)
    answers = envelope["answers"]
    model = envelope["model"]
    if not isinstance(model, str) or not re.fullmatch(r"jev-[a-zA-Z0-9._-]{1,60}", model):
        raise ValueError("Invalid Jev model identifier")
    if set(answers) != set(QUESTIONS) or any(answers[k]["type"] != q["type"] for k, q in QUESTIONS.items()):
        raise ValueError("Incomplete typed judgments")
    fault = answers["fault"]
    probs = distribution(fault["probabilities"], FAULTS)
    if fault["choice"] not in probs or probs[fault["choice"]] < max(probs.values()):
        raise ValueError("Invalid fault selection")
    severity = answers["severity"]
    score = number(severity["score"], upper=len(LEVELS) - 1)
    levels = distribution(severity["probabilities"], [str(i) for i in range(len(LEVELS))])
    judgments = {
        "fault": {"choice": fault["choice"], "probabilities": probs},
        "severity": {"score": score + 1, "probabilities": {str(i + 1): levels[str(i)] for i in range(len(LEVELS))}},
    }
    for key in ("success", "hand_hold", "newcomer"):
        judgments[key] = {"p_yes": number(answers[key]["noul"])}
    return model, judgments


def assess(state, api_key):
    body = {"state": state, "model": MODEL, "questions": QUESTIONS}
    result = {"requested_model": MODEL, "input_sha256": hashlib.sha256(encode(body).encode()).hexdigest()}
    started = time.monotonic()
    try:
        with httpx.Client(timeout=httpx.Timeout(15, connect=4), trust_env=False, follow_redirects=False) as client:
            with client.stream("POST", ENDPOINT, json=body, headers={"Authorization": f"Bearer {api_key}",
                                                                    "Accept-Encoding": "identity"}) as response:
                result["http_status"] = response.status_code
                response.raise_for_status()
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise ValueError("Unexpected content encoding")
                raw = bytearray()
                for chunk in response.iter_bytes():
                    if len(raw) + len(chunk) > 65536 or time.monotonic() - started > 20:
                        raise ValueError("Oversized or late Jev reply")
                    raw.extend(chunk)
        result["response_sha256"] = hashlib.sha256(raw).hexdigest()
        model, judgments = parse_reply(raw)
        result.update(status="ACCEPTED", model=model, answers=judgments)
    except httpx.TimeoutException:
        result["status"] = "TIMEOUT"
    except httpx.HTTPError:
        result["status"] = "PROVIDER_UNAVAILABLE"
    except (KeyError, IndexError, TypeError, ValueError, RecursionError, OverflowError):
        result["status"] = "INVALID_REPLY"
    result["duration_ms"] = round((time.monotonic() - started) * 1000)
    return result
