import fcntl
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest

from app.auth import OwnerStore
from app.connectors.ollama import ConnectorConfigError, OllamaRepair
from app.orchestrator import fixture, requests, rookies
from app.verifier import experiment


def enqueue(store, key, priority="owner", guide="complete"):
    store.approve(key, guide, fixture.revision(fixture.preview(guide)), priority)


def owned_experiment(path, priority="owner"):
    store = OwnerStore(path)
    store.create_owner("owner")
    enqueue(store, "trial", priority, "incomplete")
    with closing(store.connect()) as db, db:
        db.execute("INSERT INTO owner_requests VALUES ('owner','trial','trial')")
    return store


def history(store):
    with closing(store.connect()) as db:
        return [dict(row) for row in db.execute("SELECT * FROM rookie_reservations ORDER BY fence")]


def receipt(path, gate, worker=rookies.SECONDARY):
    evidence = path / f"{gate}.txt"
    evidence.write_text(f"Local test evidence for {worker} {gate}")
    file = path / f"{gate}.json"
    file.write_text(json.dumps({"worker": worker, "gate": gate, "status": "PASS", "evidence": evidence.name,
                                "evidence_sha256": hashlib.sha256(evidence.read_bytes()).hexdigest()}))
    return file


def cli(path, *args):
    return subprocess.run([sys.executable, "-m", "app.fixture_cli", "--db", str(path), *args],
                          text=True, capture_output=True, timeout=10)


def crash(store, code):
    script = "import os, sys\nfrom pathlib import Path\nfrom app.auth import OwnerStore\n" + code
    result = subprocess.run([sys.executable, "-c", script, str(store.path)], timeout=10)
    assert result.returncode == 17


@pytest.mark.parametrize(("utc", "eligible"), [
    ("00:59:59", ["benchmark", "comparison", "background", "owner", "hero", "sponsor"]),
    ("01:00:00", ["benchmark", "comparison", "background", "owner", "hero", "sponsor", "watch"]),
    ("01:59:59", ["benchmark", "comparison", "background", "owner", "hero", "sponsor", "watch"]),
    ("02:00:00", ["benchmark", "comparison", "background", "owner", "hero", "sponsor"]),
    ("05:59:59", ["benchmark", "comparison", "background", "owner", "hero", "sponsor"]),
    ("06:00:00", ["owner", "hero", "sponsor"]),
    ("20:59:59", ["owner", "hero", "sponsor"]),
    ("21:00:00", ["benchmark", "comparison", "background", "owner", "hero", "sponsor"]),
    ("23:00:00", ["benchmark", "comparison", "background", "owner", "hero", "sponsor"]),
])
def test_window_boundaries_use_lagos_time(tmp_path, monkeypatch, utc, eligible):
    store = requests.RequestStore(tmp_path / "queue.db")
    at = datetime.fromisoformat("2026-11-29T" + utc).replace(tzinfo=UTC)
    monkeypatch.setattr(rookies, "now", lambda: at)
    for priority in reversed(rookies.PRIORITIES):
        enqueue(store, priority, priority)
    assert [store.run_next()["request_key"] for _ in eligible] == eligible
    assert store.run_next() is None
    for priority in set(rookies.PRIORITIES) - set(eligible):
        with pytest.raises(rookies.ReservationConflict, match="window"):
            store.run(priority)
        assert store.report(priority)["attempt"] == 0


def test_worker_identity_capacity_and_receipt_validation(tmp_path, monkeypatch):
    store = requests.RequestStore(tmp_path / "queue.db")
    with pytest.raises(rookies.ReservationConflict, match="not enabled"):
        store.run_next(rookies.SECONDARY)
    with pytest.raises(rookies.ReservationConflict, match="not enabled"):
        store.run_next("dayone-studio")
    g2, g3 = receipt(tmp_path, "G2", worker=rookies.PRIMARY), receipt(tmp_path, "G3")
    args = ["enable-second", "--monthly-cap-usd", "20", "--g2-receipt", str(g2), "--g3-receipt", str(g3)]
    assert cli(store.path, *args).returncode == 2
    assert "passing G2" in cli(store.path, *args, "--approve-paid-capacity").stderr
    receipt(tmp_path, "G2")
    with closing(store.connect()) as db:
        for cap in ["0", "-2", "NaN", "Infinity"]:
            with pytest.raises(ValueError, match="positive"):
                rookies.authorize_secondary(db, Decimal(cap), g2, g3)
        with pytest.raises(ValueError, match="passing G3"):
            rookies.authorize_secondary(db, Decimal("20"), g2, g2)
        (tmp_path / "G3.txt").write_text("changed after review")
        with pytest.raises(ValueError, match="checksum mismatch"):
            rookies.authorize_secondary(db, Decimal("20"), g2, g3)
        assert db.execute("SELECT count(*) FROM rookie_capacity").fetchone()[0] == 1
    receipt(tmp_path, "G3")
    for _ in range(2):
        enabled = cli(store.path, *args, "--approve-paid-capacity")
        assert enabled.returncode == 0 and json.loads(enabled.stdout)["worker"] == rookies.SECONDARY
    with closing(store.connect()) as db, pytest.raises(rookies.ReservationConflict, match="different authorization"):
        rookies.authorize_secondary(db, Decimal("30"), g2, g3)
    monkeypatch.setenv("DAY_ONE_OLLAMA_MODEL", "example")
    monkeypatch.setenv("DAY_ONE_OLLAMA_CONNECTION_ID", "primary")
    monkeypatch.setenv("DAY_ONE_OLLAMA_SECOND_CONNECTION_ID", "primary")
    with pytest.raises(ConnectorConfigError, match="its own"):
        OllamaRepair.configured(secondary=True)
    monkeypatch.setenv("DAY_ONE_OLLAMA_SECOND_CONNECTION_ID", "secondary")
    assert OllamaRepair.configured(secondary=True).connection_id == "secondary"


@pytest.mark.parametrize("worker", [rookies.PRIMARY, rookies.SECONDARY])
def test_whole_experiment_keeps_its_worker_across_window_change(tmp_path, monkeypatch, worker):
    at = datetime(2026, 11, 29, 2, 59, tzinfo=rookies.WAT)
    monkeypatch.setattr(rookies, "now", lambda: at)
    store = owned_experiment(tmp_path / "queue.db", "watch")
    if worker == rookies.SECONDARY:
        with closing(store.connect()) as db:
            rookies.authorize_secondary(db, Decimal("20"), receipt(tmp_path, "G2"), receipt(tmp_path, "G3"))
    assert store.run_next(worker)["state"] == "FAILED"
    entered, proceed, waiting = Event(), Event(), Event()
    observed = []
    observe = experiment.observe

    def arm(plan, before_step):
        active = [r for r in history(store) if r["state"] == "ACTIVE"]
        assert len(active) == 1
        observed.append((active[0]["worker"], active[0]["fence"]))
        if len(observed) == 2:
            entered.set()
            assert proceed.wait(10)
        return observe(plan, before_step)

    def compete():
        waiting.set()
        return store.run_next(worker)

    monkeypatch.setattr(experiment, "observe", arm)
    with ThreadPoolExecutor(max_workers=2) as pool:
        run = pool.submit(experiment.run_experiment, store, "trial")
        try:
            assert entered.wait(10)
            suffix = ".worker.lock" if worker == rookies.PRIMARY else ".worker-2.lock"
            with Path(str(store.path) + suffix).open("a") as contender, pytest.raises(BlockingIOError):
                fcntl.flock(contender, fcntl.LOCK_EX | fcntl.LOCK_NB)
            at = at.replace(hour=3)
            enqueue(store, "waiting")
            competing = pool.submit(compete)
            assert waiting.wait(10)
            if worker == rookies.SECONDARY:
                assert store.run_next(rookies.PRIMARY)["request_key"] == "waiting"
            else:
                assert store.report("waiting")["state"] == "QUEUED"
        finally:
            proceed.set()
        proof = run.result(timeout=10)
        result = competing.result(timeout=10)
    assert proof["verdict"] == "VERIFIED_REPAIR" and set(proof["arms"]) == {"A", "A-prime", "X", "B"}
    assert observed == [(worker, proof["rookie"]["fence"])] * 4
    assert proof["rookie"]["worker"] == worker
    if worker == rookies.PRIMARY:
        assert result["request_key"] == "waiting" and history(store)[-1]["fence"] > proof["rookie"]["fence"]
    else:
        assert result is None
    assert experiment.run_experiment(store, "trial") == proof


def test_separate_worker_processes_race_for_one_job(tmp_path):
    store = requests.RequestStore(tmp_path / "queue.db")
    with closing(store.connect()) as db:
        rookies.authorize_secondary(db, Decimal("20"), receipt(tmp_path, "G2"), receipt(tmp_path, "G3"))
    enqueue(store, "only")
    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(lambda worker: cli(store.path, "work", "--worker", worker),
                                 [rookies.PRIMARY, rookies.SECONDARY] * 2))
    assert all(out.returncode == 0 for out in outcomes)
    assert sorted(json.loads(out.stdout)["state"] for out in outcomes) == ["IDLE", "IDLE", "IDLE", "PASSED"]
    assert len(history(store)) == store.report("only")["attempt"] == 1


def test_dead_baseline_cannot_commit_under_its_old_fence(tmp_path):
    store = requests.RequestStore(tmp_path / "queue.db")
    enqueue(store, "trial")
    code = """
from app.orchestrator import requests
requests.execute = lambda plan, before_step: os._exit(17)
requests.RequestStore(Path(sys.argv[1])).run_next()
"""
    crash(store, code)
    crash(store, code)
    first, second = history(store)
    assert first["state"] == "INTERRUPTED" and second["state"] == "ACTIVE"
    assert second["fence"] > first["fence"]
    with closing(store.connect()) as db, pytest.raises(rookies.ReservationConflict, match="no longer current"):
        old = rookies.Reservation(db, first["worker"], first["request_key"], first["fence"])
        with old.transaction() as tx:
            tx.execute("UPDATE requests SET state='PASSED' WHERE request_key='trial'")
    result = store.run_next()
    assert result["state"] == "INCONCLUSIVE" and result["attempt"] == 2
    assert result["events"][-1]["payload"]["reason"] == "restart_budget_exhausted"
    assert store.run_next() is None


@pytest.mark.parametrize("twice", [False, True])
def test_interrupted_experiment_restarts_from_a_at_most_once(tmp_path, twice):
    store = owned_experiment(tmp_path / "queue.db")
    assert store.run_next()["state"] == "FAILED"
    code = """
from app.verifier import experiment
observe = experiment.observe
def crash_after_a(plan, before_step):
    if getattr(crash_after_a, 'seen', False):
        os._exit(17)
    crash_after_a.seen = True
    return observe(plan, before_step)
experiment.observe = crash_after_a
experiment.run_experiment(OwnerStore(Path(sys.argv[1])), 'trial')
"""
    crash(store, code)
    with pytest.raises(experiment.ExperimentConflict, match="approved mode"):
        experiment.run_experiment(store, "trial", "fly-ollama")
    if twice:
        crash(store, code)
    worker_result = requests.RequestStore(store.path).run_next()
    assert worker_result["phase"] == "experiment" and worker_result["request_key"] == "trial"
    proof = worker_result["receipt"]
    assert store.run_next() is None
    rows = [r for r in history(store) if r["phase"] == "experiment"]
    assert len(rows) == 2 and rows[0]["state"] == "INTERRUPTED"
    assert rows[0]["fence"] < rows[1]["fence"] == proof["rookie"]["fence"]
    if twice:
        assert rows[1]["state"] == "INTERRUPTED"
        assert proof["verdict"] == "INCONCLUSIVE" and proof["arms"] == {}
    else:
        assert rows[1]["state"] == "CLOSED" and proof["verdict"] == "VERIFIED_REPAIR"
        assert set(proof["arms"]) == {"A", "A-prime", "X", "B"}
    assert experiment.run_experiment(store, "trial") == proof


def test_connector_dispatch_survives_process_death_without_replay(tmp_path):
    store = owned_experiment(tmp_path / "queue.db")
    store.run_next()
    crash(store, """
from app.verifier import experiment
os.environ.update(DAY_ONE_OLLAMA_CONNECTION_ID='local-test', DAY_ONE_OLLAMA_MODEL='test')
experiment.OllamaRepair.propose = lambda self, evidence: os._exit(17)
experiment.run_experiment(OwnerStore(Path(sys.argv[1])), 'trial', 'fly-ollama')
""")
    enqueue(store, "unrelated")
    assert store.run_next()["request_key"] == "unrelated"
    assert store.run_next() is None
    for mode in ["fly-ollama", "fixture"]:
        with pytest.raises(experiment.ExperimentConflict, match="Previous connector dispatch"):
            experiment.run_experiment(store, "trial", mode)
    assert [r["state"] for r in history(store)] == ["CLOSED", "INTERRUPTED", "CLOSED"]
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(*) FROM connector_dispatches").fetchone()[0] == 1


def test_worker_rechecks_priority_before_restarting_watch(tmp_path, monkeypatch):
    at = datetime(2026, 11, 29, 2, tzinfo=rookies.WAT)
    monkeypatch.setattr(rookies, "now", lambda: at)
    store = owned_experiment(tmp_path / "queue.db", "watch")
    store.run_next()
    with monkeypatch.context() as interrupted:
        def stop(plan, before_step):
            raise RuntimeError("worker stopped")
        interrupted.setattr(experiment, "observe", stop)
        with pytest.raises(RuntimeError, match="worker stopped"):
            experiment.run_experiment(store, "trial")
    at = at.replace(hour=3)
    assert store.run_next() is None
    at = at.replace(day=30, hour=2)
    report = store.report

    def new_owner_arrives(key):
        if key == "trial":
            enqueue(store, "urgent")
        return report(key)

    monkeypatch.setattr(store, "report", new_owner_arrives)
    assert store.run_next()["request_key"] == "urgent"
    assert store.run_next()["state"] == "VERIFIED_REPAIR"


def test_fixture_change_during_experiment_recovery_releases_worker(tmp_path, monkeypatch):
    store = owned_experiment(tmp_path / "queue.db")
    store.run_next()
    crash(store, """
from app.verifier import experiment
experiment.observe = lambda plan, before_step: os._exit(17)
experiment.run_experiment(OwnerStore(Path(sys.argv[1])), 'trial')
""")
    monkeypatch.setattr(experiment, "preview", lambda guide: {})
    enqueue(store, "next")
    outcome = store.run_next()
    assert outcome["request_key"] == "trial" and outcome["state"] == "BLOCKED"
    assert "changed" in outcome["reason"]
    assert store.run_next()["request_key"] == "next"
    assert store.run_next() is None
