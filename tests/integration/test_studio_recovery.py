import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from app.auth import OwnerStore
from app.handoff import studio
from app.orchestrator.fixture import preview, revision
from app.verifier.experiment import run_experiment


def trial(store, key, guide):
    store.approve(key, guide, revision(preview(guide)))
    with closing(store.connect()) as db, db:
        db.execute("INSERT INTO owner_requests VALUES ('owner',?,?)", (key, key))
    return store.run(key)


@pytest.mark.parametrize("guide", ["complete", "incomplete"])
def test_studio_metrics_reference_measured_actions_and_arms(tmp_path, guide):
    store = OwnerStore(tmp_path / "test.db")
    store.create_owner("owner")
    trial(store, "trial", guide)
    experiment = run_experiment(store, "trial")
    ready = studio.prepare(store, "trial")
    receipt = ready["receipt"]
    measured = receipt["work_absorbed"]
    assert measured["attempted_actions"] == len(receipt["observations"]) == 2
    assert measured["successful_setup_actions"] == 1
    assert [receipt["observations"][index]["step"] for index in measured["setup_observations"]] == ["install-sdk"]
    if guide == "complete":
        assert measured["resolved_interventions"] == measured["verified_dead_ends"] == []
    else:
        assert len(measured["resolved_interventions"]) == 1 and len(measured["verified_dead_ends"]) == 1
        dead_end = measured["verified_dead_ends"][0]
        assert dead_end["reproduced_in"] == [experiment["arms"][k]["arm_id"] for k in ("A", "A-prime")]
        assert dead_end["verified_in"] == experiment["arms"]["B"]["arm_id"]
    assert studio.prepare(OwnerStore(store.path), "trial") == ready


def test_process_death_during_studio_build_preserves_generation_and_partial_files(tmp_path):
    store = OwnerStore(tmp_path / "test.db")
    store.create_owner("owner")
    trial(store, "trial", "complete")
    script = """
import os, sys
from pathlib import Path
from app.auth import OwnerStore
from app.handoff import studio

def stop(plan, directory):
    (directory / 'partial').write_text('unfinished')
    os._exit(17)

studio.execute_in = stop
studio.prepare(OwnerStore(Path(sys.argv[1])), 'trial')
"""
    proc = subprocess.run([sys.executable, "-c", script, str(store.path)], timeout=10)
    assert proc.returncode == 17
    with closing(store.connect()) as db:
        assert db.execute("SELECT state FROM studio_builds").fetchone()[0] == "BUILDING"
    with pytest.raises(studio.StudioConflict):
        studio.starter(store, "trial")
    ready = studio.prepare(OwnerStore(store.path), "trial")
    owned = studio.transition(store, "trial", ready["generation"], "OWNED")
    assert ready["generation"] == 2 and not (Path(owned["workspace"]) / "partial").exists()
    assert len(list(Path(owned["workspace"]).parent.glob("studio-1-*/partial"))) == 1
    with closing(store.connect()) as db:
        assert [r[0] for r in db.execute("SELECT state FROM studio_builds ORDER BY generation")] == [
            "INTERRUPTED", "VERIFIED"]
