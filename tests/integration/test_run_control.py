import asyncio
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from threading import Event

import httpx
import pytest

from app.auth import OwnerStore
from app.main import app
from app.orchestrator import fixture, requests, rookies
from app.orchestrator.requests import RequestStore
from app.verifier import experiment


def queue(store, key="trial", priority="owner"):
    store.approve(key, "complete", fixture.revision(fixture.preview("complete")), priority)


def test_cancel_between_claim_and_start_preserves_queued_cancellation(tmp_path):
    store = RequestStore(tmp_path / "cancel.db")
    queue(store)
    with store.lock_worker("trial") as (db, worker):
        claim = rookies.acquire(db, worker, "trial")
        cancelled = store.cancel_baseline("trial")
        assert cancelled["state"] == "CANCELLED"
        report = store.run_reserved(claim)
        assert report["state"] == "CANCELLED" and report["attempt"] == 0
        assert [e["kind"] for e in report["events"]] == ["approved", "cancel_requested", "finished"]
        assert db.execute("SELECT state FROM rookie_reservations").fetchone()[0] == "CLOSED"
    assert store.run_next() is None
    assert store.cancel_baseline("trial") == cancelled


@pytest.mark.parametrize("when", ["between_steps", "during_final_step"])
def test_active_cancel_finishes_once_and_wins_before_outcome_commit(tmp_path, monkeypatch, when):
    store = RequestStore(tmp_path / "cancel.db")
    queue(store)
    entered, resume = Event(), Event()
    real_execute = requests.execute
    executed = []

    def execute(plan, before_step):
        for observation in real_execute(plan, before_step=before_step):
            executed.append(observation["step"])
            yield observation
            if ((when == "between_steps" and len(executed) == 1)
                    or (when == "during_final_step" and len(executed) == 2)):
                entered.set()
                assert resume.wait(5)

    monkeypatch.setattr(requests, "execute", execute)
    with ThreadPoolExecutor(max_workers=1) as pool:
        run = pool.submit(store.run, "trial")
        try:
            assert entered.wait(5)
            cancelled = store.cancel_baseline("trial")
            assert cancelled == {"state": "RUNNING", "cancel_requested": True, "request_id": "trial"}
            assert store.cancel_baseline("trial") == cancelled
        finally:
            resume.set()
        report = run.result(timeout=5)
    assert report["state"] == "CANCELLED" and report["attempt"] == 1
    assert [e["kind"] for e in report["events"]].count("finished") == 1
    assert [e["kind"] for e in report["events"]].count("cancel_requested") == 1
    assert report["events"][-1]["payload"] == {"reason": "owner_cancelled"}
    assert len(executed) == (1 if when == "between_steps" else 2)


def test_worker_restart_reconciles_cancel_outside_scheduling_window(tmp_path, monkeypatch):
    path = tmp_path / "cancel.db"
    store = RequestStore(path)
    queue(store, priority="watch")
    script = """
import os, sys
from datetime import datetime
from pathlib import Path
from app.orchestrator import requests, rookies
rookies.now = lambda: datetime(2026, 11, 29, 2, tzinfo=rookies.WAT)
store = requests.RequestStore(Path(sys.argv[1]))
def interrupted(plan, before_step):
    store.cancel_baseline('trial')
    os._exit(19)
requests.execute = interrupted
store.run_next()
"""
    assert subprocess.run([sys.executable, "-c", script, str(path)], timeout=10).returncode == 19
    interrupted = store.report("trial")
    assert interrupted["state"] == "RUNNING" and interrupted["cancel_requested"]
    monkeypatch.setattr(rookies, "now", lambda: datetime(2026, 11, 29, 12, tzinfo=rookies.WAT))
    queue(store, "urgent")
    assert RequestStore(path).run_next()["request_key"] == "urgent"
    cancelled = store.report("trial")
    assert cancelled["state"] == "CANCELLED" and cancelled["attempt"] == 1
    assert cancelled["events"][-1]["payload"] == {"reason": "owner_cancelled"}


def test_baseline_cancel_leaves_active_experiment_on_its_reservation(tmp_path, monkeypatch):
    store = OwnerStore(tmp_path / "experiment.db")
    store.create_owner("owner")
    store.approve("trial", "incomplete", fixture.revision(fixture.preview("incomplete")))
    with closing(store.connect()) as db, db:
        db.execute("INSERT INTO owner_requests VALUES ('owner','trial','trial')")
    baseline = store.run("trial")
    entered, proceed = Event(), Event()
    real_observe = experiment.observe

    def observe(plan, before_step):
        entered.set()
        assert proceed.wait(5)
        return real_observe(plan, before_step)

    monkeypatch.setattr(experiment, "observe", observe)
    with ThreadPoolExecutor(max_workers=1) as pool:
        run = pool.submit(experiment.run_experiment, store, "trial")
        try:
            assert entered.wait(5)
            assert store.cancel_baseline("trial") == {"request_id": "trial", "state": "FAILED", "cancel_requested": False}
        finally:
            proceed.set()
        assert run.result(timeout=5)["verdict"] == "VERIFIED_REPAIR"
    assert store.report("trial") == baseline


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_private_event_resume_cancel_idempotency_and_terminal_state(tmp_path, monkeypatch):
    origin = "https://dayone.test"
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "owner.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", origin)

    def client():
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=origin, headers={"Origin": origin})

    async with app.router.lifespan_context(app), client() as owner, client() as other, client() as visitor:
        for name, http in [("builder", owner), ("second", other)]:
            credential = app.state.owners.create_owner(name)
            assert (await http.post("/api/session", headers={"Authorization": "Bearer " + credential})).status_code == 204
        body = {"guide": "complete"}
        body["revision"] = (await owner.post("/api/preflight", json=body)).json()["revision"]
        await owner.post("/api/approvals", json=body)
        jobs = []
        for idempotency in ["queued", "successful"]:
            job = await owner.post("/api/requests", json={"revision": body["revision"], "idempotency_key": idempotency})
            jobs.append(job.json()["request_id"])
        first, second = jobs
        cancel = "/api/requests/" + first + "/cancel"
        events = "/api/runs/" + first + "/events"
        assert (await visitor.get(events)).status_code == (await visitor.post(cancel)).status_code == 401
        assert (await other.get(events)).status_code == (await other.post(cancel)).status_code == 404
        assert (await owner.post(cancel, headers={"Origin": "https://elsewhere.test"})).status_code == 403
        page = await owner.get(events, params={"limit": 1})
        assert page.headers["content-type"].startswith("text/event-stream")
        assert page.headers["x-more-events"] == "false" and page.headers["x-run-state"] == "QUEUED"
        assert page.headers["cache-control"] == "no-store"
        since = {"Last-Event-ID": page.headers["x-last-event-id"]}
        waiting = await owner.get(events, headers=since)
        assert waiting.status_code == 200 and "retry:" in waiting.text
        cancelled = await asyncio.gather(*(owner.post(cancel) for _ in range(4)))
        assert all(response.json() == {"request_id": first, "state": "CANCELLED", "cancel_requested": True}
                   for response in cancelled)
        step = await owner.get(events, params={"limit": 1}, headers=since)
        assert step.headers["x-more-events"] == "true" and step.headers["x-run-state"] == "CANCELLED"
        assert json.loads(step.text.split("data: ")[1])["kind"] == "cancel_requested"
        last = await owner.get(events, headers={"Last-Event-ID": step.headers["x-last-event-id"]})
        assert last.headers["x-more-events"] == "false"
        assert json.loads(last.text.split("data: ")[1])["kind"] == "finished"
        assert (await owner.get(events, headers={"Last-Event-ID": last.headers["x-last-event-id"]})).status_code == 204
        for cursor in ["-1", "1e3", "9" * 40, "9223372036854775808"]:
            assert (await owner.get(events, headers={"Last-Event-ID": cursor})).status_code == 422
        assert (await owner.get(events, params={"limit": 101})).status_code == 422
        successful = "/api/requests/" + second
        completed = (await owner.post(successful + "/run")).json()
        assert completed["state"] == "PASSED"
        outcome = (await owner.post(successful + "/cancel")).json()
        assert outcome == {"request_id": second, "state": "PASSED", "cancel_requested": False}
        assert (await owner.get(successful)).json() == completed
        with closing(app.state.owners.connect()) as db, db:
            for _ in range(9):
                app.state.owners.event(db, first, 0, "log", {"batch": "x" * 16000})
            app.state.owners.event(db, first, 0, "log", {"too_large": "y" * 18000})
        cursor = last.headers["x-last-event-id"]
        row_count = 0
        while True:
            history = await owner.get(events, headers={"Last-Event-ID": cursor})
            assert len(history.content) <= 64 * 1024
            cursor = history.headers["x-last-event-id"]
            row_count += history.text.count("event: run")
            if history.headers["x-more-events"] == "false":
                break
        assert row_count == 10 and "event_size_limit" in history.text and "too_large" not in history.text
