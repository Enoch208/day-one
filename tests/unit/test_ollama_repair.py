import json

import httpx
import pytest

from app.connectors.ollama import OllamaRepair
from app.orchestrator.fixture import preview
from app.verifier.experiment import compare


@pytest.mark.parametrize("case,outcome,verdict", [
    ("timeout", "timeout", "INCONCLUSIVE"),
    ("denied", "gateway_error", "INCONCLUSIVE"),
    ("rate_limited", "gateway_error", "INCONCLUSIVE"),
    ("redirect", "gateway_error", "INCONCLUSIVE"),
    ("malformed", "invalid_reply", "INCONCLUSIVE"),
    ("oversize", "invalid_reply", "INCONCLUSIVE"),
    ("extra_key", "invalid_reply", "INCONCLUSIVE"),
    ("unknown_step", "invalid_reply", "INCONCLUSIVE"),
    ("truncated", "invalid_reply", "INCONCLUSIVE"),
    ("abstain", "accepted", "UNRESOLVED"),
])
def test_connector_never_substitutes_local_repair(monkeypatch, case, outcome, verdict):
    calls = []

    def gateway(transport, request):
        calls.append(request)
        if case == "timeout":
            raise httpx.ReadTimeout("timeout")
        if case in {"denied", "rate_limited", "redirect"}:
            return httpx.Response({"denied": 403, "rate_limited": 429, "redirect": 307}[case],
                                  headers={"Location": "https://invalid.test"}, text="private provider detail")
        if case in {"malformed", "oversize"}:
            return httpx.Response(200, content=b"x" * (70000 if case == "oversize" else 10))
        decision = {"action": "stop"}
        if case == "extra_key":
            decision["unapproved"] = True
        if case == "unknown_step":
            decision = {"action": "insert_before", "anchor": "calculate", "step": "replace-oracle"}
        return httpx.Response(200, json={"choices": [{
            "finish_reason": "length" if case == "truncated" else "stop",
            "message": {"content": json.dumps(decision)},
        }]})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", gateway)
    receipt = compare(preview("incomplete"), OllamaRepair("connection", "model"))
    assert receipt["connector"]["outcome"] == outcome
    assert receipt["verdict"] == verdict
    assert receipt["proposal"] is None
    assert set(receipt["arms"]) == {"A", "A-prime"}
    assert len(calls) == 1
    assert "private provider detail" not in str(receipt)


def test_clean_guide_does_not_call_connector(monkeypatch):
    def unexpected(*args):
        pytest.fail("A passing baseline must not call the gateway")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", unexpected)
    receipt = compare(preview("complete"), OllamaRepair("connection", "model"))
    assert receipt["verdict"] == "NOT_NEEDED" and "connector" not in receipt
