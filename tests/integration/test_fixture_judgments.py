import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event

import httpx
import pytest

from app.auth import OwnerStore
from app.orchestrator.fixture import preview, revision
from app.verifier import experiment, judgment, judgment_jev


@pytest.fixture
def assessed(tmp_path, monkeypatch):
    store = OwnerStore(tmp_path / "jev.db")
    with closing(store.connect()) as db:
        db.executescript(judgment.JUDGMENT_SCHEMA)
    store.create_owner("person")
    plan = preview("incomplete")
    store.approve("trial", "incomplete", revision(plan))
    with closing(store.connect()) as db, db:
        db.execute("INSERT INTO owner_requests VALUES ('person','fixture','trial')")
    store.run("trial")
    experiment.run_experiment(store, "trial")
    monkeypatch.delenv("DAY_ONE_JEV_API_KEY", raising=False)
    return store


def provider_reply():
    probabilities = {label: 0 for label in judgment_jev.FAULTS}
    probabilities.update(DOCS_MISSING_STEP=0.85, UNKNOWN=0.15)
    return {"model": "jev-1.14.0", "answers": {
        "fault": {"type": "choice", "choice": "DOCS_MISSING_STEP", "probabilities": probabilities},
        "severity": {"type": "score", "score": 3.25, "probabilities": {"0": 0, "1": 0, "2": 0, "3": 0.75, "4": 0.25}},
        "newcomer": {"type": "noul", "noul": 0.8}, "success": {"type": "noul", "noul": 0.91},
        "hand_hold": {"type": "noul", "noul": 0.8},
    }}


def test_fallback_never_calls_provider_or_invents_confidence(assessed, monkeypatch):
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda *args: pytest.fail("Unexpected native call"))
    with pytest.raises(judgment.JudgmentUnavailable):
        judgment.judged_outcome(assessed, "absent")
    for use, status in [(False, "NOT_REQUESTED"), (True, "NOT_CONFIGURED")]:
        result = judgment.judged_outcome(assessed, "trial", use_jev=use)
        assert result["source"] == "UNSCORED_RULE" and result["provider"] == {"status": status}
        assert result["assessment"] == {"attribution": "ABSTAIN", "success": "ORACLE_PASS", "human_step": "UNSCORED",
                                        "rule_hypothesis": "MISSING_PREREQUISITE"}
    with closing(assessed.connect()) as db:
        assert db.execute("SELECT count(*) FROM jev_assessments").fetchone()[0] == 0


def test_opt_in_sends_bounded_facts_once_and_keeps_final_oracle(assessed, monkeypatch):
    entered, leave = Event(), Event()
    calls = []
    monkeypatch.setenv("DAY_ONE_JEV_API_KEY", "test-key")

    def reply(transport, request):
        calls.append(request)
        assert request.method == "POST" and str(request.url) == "https://api.typesafe.ai/v1/systemone"
        assert request.headers["Authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert set(body["questions"]) == {"fault", "newcomer", "severity", "success", "hand_hold"}
        assert body["state"]["signal"] == "BUNDLED_SDK_MISSING" and body["state"]["reproduced"]
        assert not any(item in request.content for item in [b"test-key", b"42", b"sqlite", b"oracle", b"trial"])
        entered.set()
        assert leave.wait(5)
        return httpx.Response(200, json=provider_reply())

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", reply)
    with ThreadPoolExecutor() as pool:
        job = pool.submit(judgment.judged_outcome, assessed, "trial", use_jev=True)
        try:
            assert entered.wait(5)
            interim = judgment.judged_outcome(assessed, "trial", use_jev=True)
            assert interim["provider"]["status"] == "PENDING_OR_INTERRUPTED"
        finally:
            leave.set()
        result = job.result()
    assert result["source"] == "JEV" and result["provider"]["model"] == "jev-1.14.0"
    assert result["provider"]["answers"]["severity"]["score"] == 4.25
    assert result["assessment"]["success"] == "ORACLE_PASS"
    assert result["assessment"]["human_step"] == "REVIEW_CANDIDATE"
    assert judgment.judged_outcome(OwnerStore(assessed.path), "trial") == result
    assert judgment.judged_outcome(assessed, "trial", use_jev=True) == result and len(calls) == 1


@pytest.mark.parametrize("mode,status", [
    ("oversize", "INVALID_REPLY"), ("invalid", "INVALID_REPLY"), ("missing", "INVALID_REPLY"),
    ("wrong_winner", "INVALID_REPLY"), ("infinite", "INVALID_REPLY"), ("bool", "INVALID_REPLY"),
    ("distribution", "INVALID_REPLY"), ("redirect", "PROVIDER_UNAVAILABLE"), ("timeout", "TIMEOUT"),
])
def test_jev_adapter_abstains_on_bad_reply(monkeypatch, mode, status):
    def mock(transport, request):
        if mode == "timeout":
            raise httpx.ReadTimeout("provider detail")
        if mode == "redirect":
            return httpx.Response(302, headers={"Location": "https://example.test"})
        if mode in {"oversize", "invalid"}:
            return httpx.Response(200, content=b"x" * (70000 if mode == "oversize" else 12))
        envelope = provider_reply()
        if mode == "missing":
            del envelope["answers"]["hand_hold"]
        elif mode == "wrong_winner":
            envelope["answers"]["fault"]["choice"] = "UNKNOWN"
        elif mode == "infinite":
            envelope["answers"]["newcomer"]["noul"] = float("inf")
        elif mode == "bool":
            envelope["answers"]["hand_hold"]["noul"] = True
        else:
            envelope["answers"]["fault"]["probabilities"]["UNKNOWN"] = 1
        return httpx.Response(200, content=json.dumps(envelope).encode())

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", mock)
    receipt = judgment_jev.assess({"target": "owned-calculator"}, "test")
    assert receipt["status"] == status and "answers" not in receipt
    assert "provider detail" not in str(receipt)


@pytest.mark.parametrize("docs,newcomer,reproduced,matched,system,expected", [
    (0.85, 0.80, True, True, "Linux", "AWAITING_OWNER_REVIEW"),
    (0.849, 0.80, True, True, "Linux", "NEEDS_REVIEW"),
    (0.50, 0.80, True, True, "Linux", "NEEDS_REVIEW"),
    (0.49, 0.80, True, True, "Linux", "ABSTAIN"),
    (0.85, 0.799, True, True, "Linux", "NEEDS_REVIEW"),
    (0.85, 0.80, False, True, "Linux", "SEEN_ONCE"),
    (0.85, 0.80, True, False, "Linux", "NEEDS_REVIEW"),
    (0.85, 0.80, True, True, "Darwin", "NEEDS_REVIEW"),
])
def test_fault_candidate_requires_all_thresholds_and_evidence(docs, newcomer, reproduced, matched, system, expected):
    _, answers = judgment_jev.parse_reply(json.dumps(provider_reply()))
    answers["fault"]["probabilities"]["DOCS_MISSING_STEP"] = docs
    answers["newcomer"]["p_yes"] = newcomer
    state = {"baseline": "FAIL", "signal": "BUNDLED_SDK_MISSING", "reproduced": reproduced,
             "comparable": matched, "system": system, "oracle": "FAIL"}
    outcome = judgment.assess_policy(state, answers)
    assert outcome["attribution"] == expected and outcome["success"] == "ORACLE_FAIL"


def test_network_evidence_and_judged_success_never_certify():
    _, answers = judgment_jev.parse_reply(json.dumps(provider_reply()))
    state = {"baseline": "ERROR", "signal": "POSSIBLE_NETWORK_FAILURE", "reproduced": False,
             "comparable": False, "system": "Linux", "oracle": "UNAVAILABLE"}
    answers["fault"] = {"choice": "UPSTREAM_OR_NETWORK", "probabilities": {"UPSTREAM_OR_NETWORK": 0.5}}
    answers["success"]["p_yes"] = 0.9
    assert judgment.assess_policy(state, answers)["success"] == "JUDGED_OBSERVATION"
    assert judgment.assess_policy(state, answers)["retry_after_seconds"] == 600
    answers["success"]["p_yes"] = 0.899
    answers["hand_hold"]["p_yes"] = 0.799
    below = judgment.assess_policy(state, answers)
    assert below["success"] == "UNDETERMINED" and below["human_step"] == "BELOW_THRESHOLD"
    state["signal"] = "UPSTREAM_OR_NETWORK"
    assert judgment.assess_policy(state, None)["attribution"] == "INCONCLUSIVE"
