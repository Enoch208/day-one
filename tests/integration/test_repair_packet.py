import copy
import json
import subprocess
import sys
from contextlib import closing

import pytest

from app.auth import OwnerStore
from app.orchestrator.fixture import preview, revision
from app.verifier import experiment, packet
from app.verifier.replay import replay


@pytest.fixture
def completed(tmp_path):
    store = OwnerStore(tmp_path / "evidence.sqlite")
    store.create_owner("owner")
    plan = preview("incomplete")
    store.approve("trial", "incomplete", revision(plan))
    with closing(store.connect()) as db, db:
        db.execute("INSERT INTO owner_requests VALUES ('owner','fixture','trial')")
    assert store.run("trial")["state"] == "FAILED"
    receipt = experiment.run_experiment(store, "trial")
    return store, receipt


def test_packet_matches_receipt_and_replays_frozen_patch(completed, tmp_path):
    store, receipt = completed
    document = packet.repair_packet(OwnerStore(store.path), "trial")
    assert document["sha256"] == receipt["packet_sha256"]
    assert document["patch"]["operation"]["source_sha256"] == document["source"]["sha256"]
    assert document["patch"]["operation"]["pointer"] == "/steps/0"
    assert document["patch"]["diff"].splitlines()[-2:] == ["+install-sdk", " calculate"]
    assert document["original"]["steps"] == ["calculate"] and document["patch"]["steps"] == ["install-sdk", "calculate"]
    assert set(document["implementation"]["file_sha256"]) >= {"app/orchestrator/fixture.py", "app/verifier/experiment.py"}
    assert document["arms"]["B"]["steps"][-1]["runner"]["initial_workspace"] == "empty"
    assert experiment.run_experiment(store, "trial") == receipt
    before = store.report("trial")
    exported = tmp_path / "private-packet.json"
    exported.write_text(json.dumps(document))
    result = subprocess.run(
        [sys.executable, "-m", "app.verifier.replay", str(exported), "--expect-sha256", document["sha256"]],
        capture_output=True, timeout=15, text=True,
    )
    assert result.returncode == 0, result.stderr
    new = json.loads(result.stdout)
    assert new["mode"] == "local-frozen-patch-replay" and new["verdict"] == "VERIFIED_REPAIR"
    assert new["packet_sha256"] == document["sha256"]
    assert {a["arm_id"] for a in document["arms"].values()}.isdisjoint(a["arm_id"] for a in new["arms"].values())
    assert new["arms"]["B"]["steps"] == document["arms"]["B"]["steps"]
    assert store.report("trial") == before


def test_packet_unavailable_before_proof_legacy_receipt_or_corruption(completed):
    store, proof = completed
    with pytest.raises(packet.PacketUnavailable, match="Complete"):
        packet.repair_packet(store, "absent")
    for corrupted, reason in [
        ({k: v for k, v in proof.items() if k != "packet_sha256"}, "no verified"),
        ({**proof, "rookie": {"worker": "different", "fence": 1}}, "checksum"),
        ({**proof, "verdict": "CONDITIONAL_REPAIR"}, "no verified"),
    ]:
        with closing(store.connect()) as db, db:
            db.execute("UPDATE fixture_experiments SET receipt=?", (json.dumps(corrupted),))
        with pytest.raises(packet.PacketUnavailable, match=reason):
            packet.repair_packet(store, "trial")


@pytest.mark.parametrize("change,reason", [
    ("oracle", "frozen input"), ("source", "frozen input"), ("step", "anchor"), ("patch", "source operation"),
    ("hidden", "controls"), ("duplicate", "controls"), ("failure", "matching baseline"), ("checksum", "checksum"),
])
def test_invalid_packets_cannot_start_replay(completed, monkeypatch, change, reason):
    from app.verifier import replay as module

    store, _ = completed
    doc = packet.repair_packet(store, "trial")
    if change == "oracle":
        doc["original"]["oracle"]["stdout"] = "21\n"
    elif change == "source":
        doc["source"]["snapshot"] = "modified"
    elif change == "step":
        doc["patch"]["operation"]["step"] = "skip"
    elif change == "patch":
        doc["patch"]["steps"] = ["calculate"]
    elif change == "hidden":
        doc["arms"]["B"]["steps"].insert(0, {"step": "install-sdk", "exit_code": 0})
    elif change == "duplicate":
        doc["arms"]["B"]["arm_id"] = doc["arms"]["X"]["arm_id"]
    elif change == "failure":
        doc["arms"]["A"]["steps"][0]["diagnostic"] = "different"
    if change == "checksum":
        doc["sha256"] = "c" * 64
    else:
        doc["sha256"] = revision({k: v for k, v in doc.items() if k != "sha256"})
    monkeypatch.setattr(module, "observe", lambda *args: pytest.fail("invalid evidence reached execution"))
    with pytest.raises(packet.PacketUnavailable, match=reason):
        replay(doc)


@pytest.mark.parametrize("fault,expected", [
    ("different_controls", "CONDITIONAL_REPAIR"), ("lost_controls", "INCONCLUSIVE"),
    ("hidden_step", "UNRESOLVED"), ("infrastructure", "INCONCLUSIVE"), ("wrong_output", "UNRESOLVED"),
])
def test_clean_b_requires_same_controls_and_frozen_oracle(monkeypatch, fault, expected):
    observe = experiment.observe
    seen = []

    def observe_arm(plan, check):
        arm = observe(plan, check)
        seen.append(arm["arm_id"])
        if len(seen) == 4:
            if fault == "different_controls":
                arm["steps"][-1]["runner"]["system"] = "changed"
            elif fault == "lost_controls":
                del arm["steps"][-1]["runner"]
            elif fault == "hidden_step":
                arm["steps"].insert(0, copy.copy(arm["steps"][0]))
            elif fault == "infrastructure":
                arm["status"] = "ERROR"
            else:
                arm["steps"][-1]["stdout"] = "21\n"
        return arm

    monkeypatch.setattr(experiment, "observe", observe_arm)
    assert experiment.compare(preview("incomplete"))["verdict"] == expected
