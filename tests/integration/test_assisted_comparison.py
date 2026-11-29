import json

import httpx
import pytest

from app.connectors.ollama import OllamaRepair
from app.orchestrator import fixture
from app.verifier import assisted_comparison as comparison, packet


@pytest.fixture
def campaign(monkeypatch):
    bodies = []
    decision = {"action": "insert_before", "anchor": "calculate", "step": "install-sdk"}

    def completion(transport, request):
        body = json.loads(request.content)
        bodies.append(body)
        return httpx.Response(200, json={
            "model": body["model"],
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(decision)}}],
            "usage": {"prompt_tokens": 200, "completion_tokens": 20, "total_tokens": 220, "opaque": "discarded"},
        })

    def execute(plan):
        rows = list(fixture.execute(plan))
        rows[-1]["runner"].update(dispatch="fly-restricted-t0", uid=65534, capabilities="none",
                                  socket_creation="denied", system="Linux")
        return rows

    def measure(model, **kwargs):
        return comparison.measure(plan, execute, OllamaRepair("example", model).complete, model, **kwargs)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", completion)
    plan = fixture.preview("incomplete")
    return plan, measure, bodies, decision


def test_blind_pair_matches_controls_and_verifies_the_independent_output(campaign):
    plan, measure, bodies, _ = campaign
    first, second = measure("small"), measure("large")
    assert comparison.compare(plan, first, second) == {
        "lane": comparison.BLIND, "comparable": True, "outcomes": ["PASS", "PASS"],
    }
    assert [body["model"] for body in bodies] == ["small", "large"]
    assert [{k: v for k, v in body.items() if k != "model"} for body in bodies][0] == {
        k: v for k, v in bodies[1].items() if k != "model"}
    assert "verified_prior_operation" not in bodies[0]["messages"][1]["content"]
    assert first["call"]["usage"] == {"prompt_tokens": 200, "completion_tokens": 20, "total_tokens": 220}
    second["retry"]["steps"][-1]["stdout"] = "21\n"
    with pytest.raises(ValueError, match="outcome"):
        comparison.compare(plan, first, second)


def test_memory_ablation_uses_only_a_source_matched_hint(campaign):
    plan, measure, bodies, decision = campaign
    hint = packet.source_operation(plan, decision)
    with pytest.raises(ValueError, match="Memory"):
        measure("small", prior=hint)
    with pytest.raises(packet.PacketUnavailable):
        measure("small", lane=comparison.MEMORY, prior={**hint, "source_sha256": "0" * 64})
    off = measure("small", lane=comparison.MEMORY)
    on = measure("small", lane=comparison.MEMORY, prior=hint)
    assert comparison.compare(plan, off, on)["comparable"]
    off_prompt, on_prompt = [json.loads(body["messages"][1]["content"]) for body in bodies]
    assert on_prompt.pop("verified_prior_operation")["source_sha256"] == hint["source_sha256"]
    assert off_prompt == on_prompt
    with pytest.raises(ValueError, match="same model and one verified hint"):
        comparison.compare(plan, on, off)


def test_unavailable_execution_preserves_the_other_result(campaign):
    plan, measure, _, _ = campaign
    passed = measure("small")

    def blocked(plan):
        raise OSError("Unavailable")
        yield

    unavailable = comparison.measure(plan, blocked, None, "large")
    assert comparison.compare(plan, passed, unavailable) == {
        "lane": comparison.BLIND, "comparable": False, "outcomes": ["PASS", "INCONCLUSIVE"],
    }
