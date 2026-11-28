import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import run

import pytest

from app.orchestrator import fixture
from app.orchestrator.requests import RequestStore


def approve(store, guide, key):
    plan = fixture.preview(guide)
    store.approve(key, guide, fixture.revision(plan))
    return plan


def test_independent_workdirs_and_persisted_receipts(tmp_path):
    path = tmp_path / "requests.db"
    store = RequestStore(path)
    for guide, state in [("complete", "PASSED"), ("incomplete", "FAILED")]:
        plan = approve(store, guide, guide)
        result = RequestStore(path).run(guide)
        assert result["state"] == state
        assert result["plan"] == plan
        assert fixture.revision(plan) == result["revision"]
        steps = [event["payload"] for event in result["events"] if event["kind"] == "step"]
        assert [row["step"] for row in steps] == plan["steps"]
        if guide == "complete":
            assert steps[-1]["stdout"] == "42\n"
        else:
            assert steps[-1]["diagnostic"] == "ModuleNotFoundError: No module named 'day_one_calc'"
        assert RequestStore(path).report(guide) == result
        assert RequestStore(path).run(guide) == result


def test_revision_drift_and_wrong_output(tmp_path, monkeypatch):
    source = tmp_path / "calculator"
    shutil.copytree(fixture.FIXTURE, source)
    monkeypatch.setattr(fixture, "FIXTURE", source)
    store = RequestStore(tmp_path / "requests.db")
    original = approve(store, "complete", "first")
    (source / "day_one_calc.py").write_text("def double(value):\n    return value\n")
    with pytest.raises(ValueError, match="Fixture or runtime changed"):
        store.run("first")
    with pytest.raises(ValueError, match="approve its exact revision"):
        store.approve("second", "complete", fixture.revision(original))
    changed = approve(store, "complete", "second")
    with pytest.raises(ValueError, match="different approval"):
        store.approve("first", "complete", fixture.revision(changed))
    record = store.run("second")
    assert record["state"] == "FAILED"
    observation = record["events"][-2]["payload"]
    assert observation["exit_code"] == 0
    assert observation["stdout"] == "21\n"
    assert record["events"][-1]["payload"]["matched"] is False


def test_concurrent_retries_produce_one_attempt(tmp_path):
    path = tmp_path / "requests.db"
    store = RequestStore(path)

    def retry(_):
        approve(store, "complete", "same-key")
        return store.run("same-key")

    with ThreadPoolExecutor(max_workers=6) as executor:
        reports = list(executor.map(retry, range(12)))
    assert all(report == reports[0] for report in reports)
    assert reports[0]["attempt"] == 1
    assert [event["kind"] for event in reports[0]["events"]] == [
        "approved", "started", "step", "step", "finished",
    ]


def test_worker_death_releases_reservation_and_preserves_history(tmp_path):
    path = tmp_path / "requests.db"
    store = RequestStore(path)
    approve(store, "complete", "recover")
    script = """
import os
import sys
from pathlib import Path
from app.orchestrator import requests

def interrupted(plan):
    yield {"step": "install-sdk", "exit_code": 0}
    os._exit(17)

requests.execute = interrupted
requests.RequestStore(Path(sys.argv[1])).run("recover")
"""
    crash = run([sys.executable, "-c", script, str(path)], cwd=Path(fixture.__file__).resolve().parents[2])
    assert crash.returncode == 17
    assert store.report("recover")["state"] == "RUNNING"
    result = RequestStore(path).run("recover")
    assert result["state"] == "PASSED"
    assert result["attempt"] == 2
    assert [(e["attempt"], e["kind"]) for e in result["events"]] == [
        (0, "approved"), (1, "started"), (1, "step"), (1, "interrupted"),
        (2, "started"), (2, "step"), (2, "step"), (2, "finished"),
    ]
