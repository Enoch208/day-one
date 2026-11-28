import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from app.auth import OwnerStore
from app.handoff import studio
from app.orchestrator import fixture
from app.verifier import audit, experiment, packet


def measured_request(tmp_path):
    store = OwnerStore(tmp_path / "private.sqlite3")
    key = "private-request-key"
    store.create_owner("private-owner")
    plan = fixture.preview("incomplete")
    digest = fixture.revision(plan)
    store.approve(key, "incomplete", digest)
    with closing(store.connect()) as db, db:
        db.execute("INSERT INTO approvals VALUES (?,?,?,?)", ("private-owner", digest, "incomplete", fixture.encode(plan)))
        db.execute("INSERT INTO owner_requests VALUES (?,?,?)", ("private-owner", "trial", key))
    assert store.run(key)["state"] == "FAILED"
    proof = experiment.run_experiment(store, key)
    assert proof["verdict"] == "VERIFIED_REPAIR"
    return store, key, proof


def tables(path):
    with closing(sqlite3.connect(path)) as db:
        return list(db.iterdump())


def test_demo_audit_replays_preserves_readonly_state_and_checks_takeover(tmp_path):
    store, key, proof = measured_request(tmp_path)
    before = tables(store.path)
    result = audit.audit(store.path, key)
    assert result["reason"] == "studio_handoff_missing"
    assert result["checks"]["fresh_arms"] == {"A": "FAIL", "A-prime": "FAIL", "X": "PASS", "B": "PASS"}
    assert tables(store.path) == before
    ready = studio.prepare(store, key)
    assert audit.audit(store.path, key)["reason"] == "owner_claim_pending"
    owned = studio.transition(store, key, ready["generation"], "OWNED")
    workspace = Path(owned["workspace"])
    (workspace / "example.py").write_text("sensitive live user changes")
    (workspace / "untracked-owner-file").write_text("my-private-content")
    supplied = tmp_path / "packet.json"
    supplied.write_text(json.dumps(packet.repair_packet(store, key)))
    before = tables(store.path)
    run = subprocess.run([sys.executable, "-m", "app.verifier.audit", "--db", str(store.path), "--request", key,
                          "--packet", str(supplied)], capture_output=True, text=True, timeout=10)
    assert run.returncode == 0
    result = json.loads(run.stdout)
    assert result["candidate"] == "VERIFIED_LOCAL_CANDIDATE"
    assert result["recorded_repair_source"] == "owned-calculator-rule-v1"
    assert result["checks"]["packet_sha256"] == proof["packet_sha256"]
    assert result["checks"]["owner_claim"] == "OWNED" and result["checks"]["starter_oracle"] == "PASS"
    assert {"G1", "G2/G3", "G6/G7", "T14"}.issubset(result["release_evidence_outside_this_audit"])
    assert all(private not in run.stdout for private in [str(workspace), key, "private-owner", "sensitive", "my-private-content"])
    assert (workspace / "untracked-owner-file").read_text() == "my-private-content"
    assert (workspace / "example.py").read_text() == "sensitive live user changes"
    assert tables(store.path) == before
    studio.transition(store, key, ready["generation"], "RELEASED")
    assert audit.audit(store.path, key)["checks"]["owner_claim"] == "RELEASED"


def test_audit_does_not_create_missing_database_or_upgrade_schema(tmp_path):
    path = tmp_path / "missing.sqlite3"
    assert audit.audit(path, "missing")["reason"] == "database_unavailable_or_incompatible"
    assert not path.exists()
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE original(value)")
    before = tables(path)
    assert audit.audit(path, "missing")["candidate"] == "INCOMPLETE"
    assert tables(path) == before


def test_audit_rejects_changed_packet_starter_and_new_control_mismatch(tmp_path, monkeypatch):
    store, key, proof = measured_request(tmp_path)
    ready = studio.prepare(store, key)
    studio.transition(store, key, ready["generation"], "OWNED")
    doc = packet.repair_packet(store, key)
    doc["original"]["oracle"]["stdout"] = "7\n"
    doc["sha256"] = fixture.revision({k: v for k, v in doc.items() if k != "sha256"})
    path = tmp_path / "different-packet.json"
    path.write_text(json.dumps(doc))
    assert audit.audit(store.path, key, path)["reason"] == "packet_integrity_or_replay_failed"

    with monkeypatch.context() as patches:
        real_observe = audit.replay.observe

        def changed(plan, before_step=None):
            observed = real_observe(plan, before_step)
            if observed["status"] == "PASS":
                observed["status"] = "FAIL"
            return observed

        patches.setattr(audit.replay, "observe", changed)
        assert audit.audit(store.path, key)["reason"] == "fresh_proof_failed"
    receipt = ready["receipt"]
    receipt["sha256"]["example.py"] = "f" * 64
    with closing(store.connect()) as db, db:
        db.execute("UPDATE local_handoffs SET receipt=?", (fixture.encode(receipt),))
    assert audit.audit(store.path, key)["reason"] == "starter_evidence_mismatch"
    proof["rookie"]["fence"] += 9
    with closing(store.connect()) as db, db:
        db.execute("UPDATE fixture_experiments SET receipt=?", (fixture.encode(proof),))
    assert audit.audit(store.path, key)["reason"] == "experiment_reservation_unproven"


@pytest.mark.parametrize("alteration", ["tamper", "remove_checksum", "legacy"])
def test_studio_requires_intact_modern_packet_and_preserves_historic_repairs(tmp_path, alteration):
    store, key, proof = measured_request(tmp_path)
    if alteration == "tamper":
        proof["implementation"]["checkout_commit"] = "broken"
    else:
        del proof["packet_sha256"]
        if alteration == "legacy":
            del proof["implementation"]
            del proof["proposal"]["operation"]
            del proof["proposal"]["diff"]
    with closing(store.connect()) as db, db:
        db.execute("UPDATE fixture_experiments SET receipt=?", (fixture.encode(proof),))
    if alteration == "legacy":
        assert studio.prepare(store, key)["state"] == "READY"
        assert audit.audit(store.path, key)["reason"] == "verified_packet_missing"
    else:
        with pytest.raises(studio.StudioConflict, match="checksum"):
            studio.prepare(store, key)
        with closing(store.connect()) as db:
            assert db.execute("SELECT count(*) FROM studio_builds").fetchone()[0] == 0
