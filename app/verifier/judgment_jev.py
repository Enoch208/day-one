import hashlib
import json
import math
import re
import time

import httpx

from app.orchestrator.fixture import encode

MODEL = "jev-latest"
ENDPOINT = "https://api.typesafe.ai/v1/systemone"
GATEWAY = "https://api.sprites.dev/v1/gateway/typesafe"
CONNECTION_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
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


def applicable_questions(state):
    keys = {"success", "hand_hold"}
    if state.get("baseline") == "FAIL":
        keys.update(("fault", "severity"))
        if state.get("system") == "Linux":
            keys.add("newcomer")
    return {key: question for key, question in QUESTIONS.items() if key in keys}


def parse_reply(raw, questions=QUESTIONS):
    envelope = json.loads(raw)
    answers = envelope["answers"]
    model = envelope["model"]
    if not isinstance(model, str) or not re.fullmatch(r"jev-[a-zA-Z0-9._-]{1,60}", model):
        raise ValueError("Invalid Jev model identifier")
    if set(answers) != set(questions) or any(answers[k]["type"] != q["type"] for k, q in questions.items()):
        raise ValueError("Incomplete typed judgments")
    judgments = {}
    for key in answers:
        answer = answers[key]
        if answer["type"] == "choice":
            probs = distribution(answer["probabilities"], FAULTS)
            if answer["choice"] not in probs or probs[answer["choice"]] < max(probs.values()):
                raise ValueError("Invalid fault selection")
            judgments[key] = {"choice": answer["choice"], "probabilities": probs, "confidence": number(answer["confidence"])}
        elif answer["type"] == "score":
            score = number(answer["score"], upper=len(LEVELS) - 1)
            legend = {str(i): name for i, name in enumerate(LEVELS)}
            levels = distribution(answer["probabilities"], legend)
            if answer["legend"] != legend or not math.isclose(score, sum(int(i) * p for i, p in levels.items()), abs_tol=0.02):
                raise ValueError("Severity rubric or weighted score mismatch")
            judgments[key] = {"score": score + 1, "confidence": number(answer["confidence"]),
                              "probabilities": {str(int(i) + 1): p for i, p in levels.items()}}
        else:
            judgments[key] = {"p_yes": number(answer["noul"])}
    usage = {key: envelope["usage"][key] for key in ("input_tokens", "output_tokens")}
    if any(type(value) is not int or value < 0 for value in usage.values()):
        raise ValueError("Invalid Jev token counts")
    return model, judgments, usage


def assess(state, api_key=None, *, connection_id=None):
    headers = {"Accept-Encoding": "identity"}
    if connection_id is not None:
        if not CONNECTION_ID.fullmatch(connection_id):
            raise ValueError("Invalid Jev connection ID")
        endpoint = f"{GATEWAY}/{connection_id}/v1/systemone"
        transport = "fly-typesafe"
    else:
        endpoint = ENDPOINT
        transport = "direct-typesafe"
        headers["Authorization"] = f"Bearer {api_key}"
    questions = applicable_questions(state)
    body = {"state": state, "model": MODEL, "questions": questions}
    result = {"requested_model": MODEL, "input_sha256": hashlib.sha256(encode(body).encode()).hexdigest(),
              "questions": list(questions), "transport": transport}
    started = time.monotonic()
    try:
        with httpx.Client(timeout=httpx.Timeout(15, connect=4), trust_env=False, follow_redirects=False) as client:
            with client.stream("POST", endpoint, json=body, headers=headers) as response:
                result["http_status"] = response.status_code
                response.raise_for_status()
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise ValueError("Unexpected content encoding")
                if not 0 <= int(response.headers.get("content-length", 0)) <= 65536:
                    raise ValueError("Oversized Jev reply")
                raw = bytearray()
                for chunk in response.iter_bytes(chunk_size=8192):
                    if len(raw) + len(chunk) > 65536 or time.monotonic() - started > 20:
                        raise ValueError("Oversized or late Jev reply")
                    raw.extend(chunk)
        result["response_sha256"] = hashlib.sha256(raw).hexdigest()
        model, judgments, usage = parse_reply(raw, questions)
        result.update(status="ACCEPTED", model=model, answers=judgments, usage=usage)
    except httpx.TimeoutException:
        result["status"] = "TIMEOUT"
    except httpx.HTTPError:
        result["status"] = "PROVIDER_UNAVAILABLE"
    except (KeyError, IndexError, TypeError, ValueError, RecursionError, OverflowError):
        result["status"] = "INVALID_REPLY"
    result["duration_ms"] = round((time.monotonic() - started) * 1000)
    return result
