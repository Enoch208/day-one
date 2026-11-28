import json
import subprocess
import sys
from contextlib import closing

import httpx
import pytest

from app.auth import OwnerStore
from app.orchestrator.fixture import preview, revision
from app.verifier import experiment, model_comparison


@pytest.fixture
def pair(tmp_path, monkeypatch):
    store = OwnerStore(tmp_path / "models.db")
    store.create_owner("owner")
    monkeypatch.setenv("DAY_ONE_OLLAMA_CONNECTION_ID", "test-connection")

    def reply(transport, request):
        model = json.loads(request.content)["model"]
        decision = {"action": "stop"} if model == "test-small" else {"action": "insert_before", "anchor": "calculate", "step": "install-sdk"}
        return httpx.Response(200, json={"model": model + "-snapshot", "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(decision)}}]})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", reply)
    for key in ("small", "large", "rule"):
        store.approve(key, "incomplete", revision(preview("incomplete")))
        with closing(store.connect()) as db, db:
            db.execute("INSERT INTO owner_requests VALUES ('owner',?,?)", (key, key))
        store.run(key)
        monkeypatch.setenv("DAY_ONE_OLLAMA_MODEL", "test-" + key)
        experiment.run_experiment(store, key, "fixture" if key == "rule" else "fly-ollama")
    return store


def test_reads_two_separately_reserved_patches_and_keeps_abstention(pair, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("The reporter must not access a connector")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)
    report = model_comparison.compare(pair.path, "small", "large")
    assert report["recorded_pairs"] == 1 and report["live_qualified_pairs"] == report["blind_assisted_pairs"] == 0
    left, right = report["slots"]["small"], report["slots"]["large"]
    assert left["outcome"] == "ABSTAINED" and right["outcome"] == "PROPOSED_PATCH"
    assert left["served_model"] == "test-small-snapshot" and right["arm_status"]["B"] == "PASS"
    assert left["controls_sha256"] == right["controls_sha256"]
    assert left["receipt_sha256"] != right["receipt_sha256"] and left["worker"]["fence"] != right["worker"]["fence"]
    result = subprocess.run([sys.executable, "-m", "app.verifier.model_comparison", "--db", str(pair.path),
                             "--small-request", "small", "--large-request", "large"], capture_output=True, text=True)
    assert result.returncode == 0 and json.loads(result.stdout) == report


@pytest.mark.parametrize("change,expected", [
    ("same", "same model twice"), ("limits", "Different connector"), ("context", "Different connector"),
    ("legacy", "digest is absent"), ("integrity", "digest is absent"), ("served", "identity or response"),
    ("timeout", "No accepted typed"), ("confounded", "conditions or outcome"), ("owner", "same owner"),
])
def test_refuses_unqualified_or_confounded_pairs(pair, change, expected):
    with closing(pair.connect()) as db, db:
        proof = json.loads(db.execute("SELECT receipt FROM fixture_experiments WHERE request_id='large'").fetchone()[0])
        call = proof["connector"]
        proof.pop("native_receipt_sha256")
        if change == "same":
            call["served_model"] = "test-small-snapshot"
        elif change == "limits":
            call["comparison_controls"]["limits"]["model_calls"] = 2
        elif change == "context":
            call["comparison_controls"]["messages_sha256"] = "b" * 64
        elif change == "served":
            del call["served_model"]
        elif change == "timeout":
            call["outcome"] = "timeout"
        elif change == "confounded":
            proof["verdict"] = "CONDITIONAL_REPAIR"
        elif change == "owner":
            pair.create_owner("other")
            db.execute("UPDATE owner_requests SET owner='other' WHERE request_id='large'")
        if change != "legacy":
            proof["native_receipt_sha256"] = "a" * 64 if change == "integrity" else revision({"request_id": "large", "receipt": proof})
        db.execute("UPDATE fixture_experiments SET receipt=? WHERE request_id='large'", (json.dumps(proof),))
    if change == "owner":
        with pytest.raises(ValueError, match=expected):
            model_comparison.compare(pair.path, "small", "large")
    else:
        report = model_comparison.compare(pair.path, "small", "large")
        assert report["status"] == "EXCLUDED" and report["recorded_pairs"] == 0
        assert expected in str(report["mismatches"] + report["slots"]["large"]["exclusions"])


def test_missing_or_fixture_mode_is_preserved_as_excluded(pair, tmp_path):
    missing = model_comparison.compare(pair.path, "small", "absent")
    assert missing["status"] == "EXCLUDED" and missing["slots"]["large"]["outcome"] == "MISSING"
    wrong = model_comparison.compare(pair.path, "rule", "large")
    assert wrong["status"] == "EXCLUDED" and "Fixture-rule" in wrong["slots"]["small"]["exclusions"][0]
    assert model_comparison.compare(pair.path, "small", "small")["status"] == "EXCLUDED"
    path = tmp_path / "absent.db"
    result = subprocess.run([sys.executable, "-m", "app.verifier.model_comparison", "--db", str(path),
                             "--small-request", "small", "--large-request", "large"], capture_output=True)
    assert result.returncode == 2 and not path.exists()
