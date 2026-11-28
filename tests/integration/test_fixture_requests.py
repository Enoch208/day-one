import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
from subprocess import run

import pytest

from app.orchestrator import fixture, rookies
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

def interrupted(plan, before_step):
    yield {"step": "install-sdk", "exit_code": 0}
    os._exit(17)

requests.execute = interrupted
requests.RequestStore(Path(sys.argv[1])).run("recover")
"""
    crash = run([sys.executable, "-c", script, str(path)], cwd=Path(fixture.__file__).resolve().parents[2])
    assert crash.returncode == 17
    assert store.report("recover")["state"] == "RUNNING"
    approve(store, "complete", "waiting")
    result = RequestStore(path).run_next()
    assert result["request_key"] == "recover"
    assert store.report("waiting")["state"] == "QUEUED"
    assert result["state"] == "PASSED"
    assert result["attempt"] == 2
    assert [(e["attempt"], e["kind"]) for e in result["events"]] == [
        (0, "approved"), (1, "started"), (1, "step"), (1, "interrupted"),
        (2, "started"), (2, "step"), (2, "step"), (2, "finished"),
    ]


def test_worker_priority_fifo_and_concurrent_claims(tmp_path, monkeypatch):
    monkeypatch.setattr(rookies, "now", lambda: datetime(2026, 11, 29, 12, tzinfo=rookies.WAT))
    store = RequestStore(tmp_path / "queue.db")
    approved = fixture.revision(fixture.preview("complete"))
    for key, priority in [("night", "background"), ("first", "owner"), ("second", "owner")]:
        store.approve(key, "complete", approved, priority)
    assert store.run_next()["request_key"] == "first"
    assert store.run_next()["request_key"] == "second"
    assert store.run_next() is None
    monkeypatch.setattr(rookies, "now", lambda: datetime(2026, 11, 29, 23, tzinfo=rookies.WAT))
    with ThreadPoolExecutor(max_workers=4) as executor:
        reports = list(executor.map(lambda _: store.run_next(), range(4)))
    completed = [report for report in reports if report]
    assert len(completed) == 1
    assert completed[0]["request_key"] == "night"
    assert completed[0]["attempt"] == 1


def test_stale_queued_approval_cannot_starve_next_request(tmp_path, monkeypatch):
    source = tmp_path / "calculator"
    shutil.copytree(fixture.FIXTURE, source)
    monkeypatch.setattr(fixture, "FIXTURE", source)
    store = RequestStore(tmp_path / "queue.db")
    approve(store, "complete", "stale")
    with (source / "complete.json").open("a") as guide:
        guide.write("\n")
    approve(store, "complete", "fresh")
    blocked = store.run_next()
    assert blocked["state"] == "BLOCKED"
    assert blocked["events"][-1]["kind"] == "blocked"
    assert store.run_next()["state"] == "PASSED"
    assert store.run_next() is None


def test_older_queued_requests_survive_upgrade(tmp_path):
    path = tmp_path / "existing.db"
    store = RequestStore(path)
    approve(store, "complete", "legacy")
    with closing(store.connect()) as db, db:
        db.execute("DROP INDEX requests_pending")
        db.execute("ALTER TABLE requests DROP COLUMN priority")
    migrated = RequestStore(path)
    receipt = migrated.run_next()
    assert receipt["request_key"] == "legacy"
    assert receipt["priority"] == 0
    assert receipt["state"] == "PASSED"
