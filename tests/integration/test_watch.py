import hashlib
import hmac
import json
import shutil
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app import watch
from app.auth import OwnerStore
from app.main import app
from app.orchestrator import fixture, rookies


SECRET = "test-only-scheduler-key-with-at-least-32-bytes"


def approve(store, owner, guide="complete"):
    plan = fixture.preview(guide)
    revision = fixture.revision(plan)
    with closing(store.connect()) as db, db:
        db.execute("INSERT OR IGNORE INTO approvals VALUES (?,?,?,?)", (owner, revision, guide, fixture.encode(plan)))
    return revision


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / "calculator"
    shutil.copytree(fixture.FIXTURE, root)
    monkeypatch.setattr(fixture, "FIXTURE", root)
    monkeypatch.setenv("DAY_ONE_WATCH_SECRET", SECRET)
    now = [datetime(2026, 11, 29, 2, tzinfo=rookies.WAT)]
    monkeypatch.setattr(rookies, "now", lambda: now[0])
    store = OwnerStore(tmp_path / "state.db")
    store.create_owner("owner")
    current = approve(store, "owner")
    return store, watch.subscribe(store, "owner", current)["watch_id"], now


def sign(target, body):
    return hmac.new(SECRET.encode(), watch.signing_payload(target, body), hashlib.sha256).hexdigest()


def incoming(target, at, kind="nightly", nonce=None):
    body = watch.Wake(kind=kind, event_id=nonce or uuid.uuid4().hex, timestamp=int(at.timestamp()))
    return body, sign(target, body)


def trigger(store, target, at, kind="nightly"):
    return watch.wake(store, target, *incoming(target, at, kind))


def test_signed_wake_binds_event_time_method_body_path_and_nonce(setup, monkeypatch):
    store, target, clock = setup
    now = clock[0]
    body, signature = incoming(target, now)
    tokens = watch.signing_payload(target, body).decode().splitlines()
    assert tokens == [str(body.timestamp), body.event_id, "POST", f"/api/watch/{target}/wake",
                      fixture.encode(body.model_dump())]
    with pytest.raises(watch.InvalidSignature):
        watch.wake(store, target, body, "")
    with pytest.raises(watch.InvalidSignature):
        watch.wake(store, target, body.model_copy(update={"kind": "source_change"}), signature)
    with pytest.raises(watch.InvalidSignature):
        watch.wake(store, str(uuid.uuid4()), body, signature)
    for other in [now - timedelta(seconds=301), now + timedelta(seconds=301)]:
        with pytest.raises(watch.InvalidSignature):
            watch.wake(store, target, *incoming(target, other))
    assert watch.status(store, "owner", target)["wakes"] == []
    assert watch.wake(store, target, body, signature)["state"] == "QUEUED"
    with pytest.raises(watch.WatchConflict, match="nonce"):
        watch.wake(OwnerStore(store.path), target, body, signature)
    monkeypatch.delenv("DAY_ONE_WATCH_SECRET")
    with pytest.raises(watch.WatchUnavailable):
        watch.wake(store, target, body, signature)


def test_concurrent_wakes_coalesce_across_day_restart_and_window(setup):
    store, target, clock = setup
    clock[0] = clock[0].replace(hour=13)
    with ThreadPoolExecutor(max_workers=6) as pool:
        receipts = list(pool.map(lambda _: trigger(store, target, clock[0]), range(10)))
    assert [row["state"] for row in receipts].count("QUEUED") == 1
    assert len({row["request_id"] for row in receipts}) == 1
    key = receipts[0]["request_id"]
    assert store.report(key)["priority"] == rookies.PRIORITIES["watch"]
    assert store.run_next() is None
    clock[0] += timedelta(hours=13)
    reopened = OwnerStore(store.path)
    assert trigger(reopened, target, clock[0])["request_id"] == key
    assert reopened.run_next()["state"] == "PASSED"
    assert trigger(reopened, target, clock[0])["request_id"] == key
    assert trigger(reopened, target, clock[0], "source_change")["state"] == "UNCHANGED"
    assert reopened.run_next() is None
    assert len(watch.status(reopened, "owner", target)["runs"]) == 1


def test_approval_drift_cosmetic_source_and_pending_cancellation(setup):
    store, target, clock = setup
    original = trigger(store, target, clock[0])
    path = fixture.FIXTURE / "complete.json"
    source = json.loads(path.read_text())
    path.write_text(json.dumps(source))
    cosmetic = trigger(store, target, clock[0], "source_change")
    assert cosmetic["state"] == "COSMETIC" and cosmetic["plan_sha256"] == original["plan_sha256"]
    assert cosmetic["source_sha256"] != original["source_sha256"]
    assert watch.status(store, "owner", target)["outbox"] == []
    source["requires"] = {"hosts": ["example.invalid"]}
    path.write_text(json.dumps(source))
    for _ in range(3):
        assert trigger(store, target, clock[0], "source_change")["state"] == "AWAITING_APPROVAL"
    snapshot = watch.status(store, "owner", target)
    assert len(snapshot["outbox"]) == 1 and snapshot["outbox"][0]["kind"] == "approval"
    assert len(snapshot["runs"]) == 1
    updated = approve(store, "owner")
    assert watch.subscribe(store, "owner", updated)["watch_id"] == target
    assert store.report(original["request_id"])["state"] == "CANCELLED"
    changed = trigger(store, target, clock[0], "source_change")
    assert changed["state"] == "QUEUED" and changed["approved_revision"] == updated
    assert trigger(store, target, clock[0])["request_id"] == changed["request_id"]
    assert watch.status(store, "owner", target)["outbox"][0]["resolved_by"] == updated
    assert store.run_next()["state"] == "PASSED"
    source["edition"] = 3
    path.write_text(json.dumps(source))
    watch.subscribe(store, "owner", approve(store, "owner"))
    assert trigger(store, target, clock[0], "source_change")["state"] == "DEFERRED"
    clock[0] += timedelta(days=1)
    assert trigger(store, target, clock[0], "source_change")["state"] == "QUEUED"


def test_matching_regressions_open_one_outbox_entry_and_pass_closes_it(setup):
    store, target, clock = setup
    good = trigger(store, target, clock[0])["request_id"]
    assert store.run_next()["state"] == "PASSED"
    path = fixture.FIXTURE / "day_one_calc.py"
    source = path.read_text()
    path.write_text("def double(value):\n    return value\n")
    watch.subscribe(store, "owner", approve(store, "owner"))
    failures = []
    for index in range(3):
        clock[0] += timedelta(days=1)
        key = trigger(store, target, clock[0])["request_id"]
        assert store.run_next()["state"] == "FAILED"
        failures.append(key)
        alerts = watch.status(store, "owner", target)["outbox"]
        assert len(alerts) == int(index >= 1)
    evidence = alerts[0]["evidence"]
    assert [evidence["last_good"], evidence["first_failure"], evidence["confirmation"]] == [good, *failures[:2]]
    assert alerts[0]["kind"] == "regression" and alerts[0]["resolved_by"] is None
    clock[0] += timedelta(days=1)
    path.write_text(source)
    watch.subscribe(store, "owner", approve(store, "owner"))
    recovery = trigger(store, target, clock[0])["request_id"]
    assert store.run_next()["state"] == "PASSED"
    assert watch.status(OwnerStore(store.path), "owner", target)["outbox"][0]["resolved_by"] == recovery


def test_generic_redacted_output_cannot_confirm_a_matching_regression(setup):
    store, target, clock = setup
    trigger(store, target, clock[0])
    assert store.run_next()["state"] == "PASSED"
    sdk = fixture.FIXTURE / "day_one_calc.py"
    sdk.write_text("def double(value):\n    return 17\n")
    watch.subscribe(store, "owner", approve(store, "owner"))
    for _ in range(2):
        clock[0] += timedelta(days=1)
        trigger(store, target, clock[0])
        failed = store.run_next()
        assert failed["state"] == "FAILED"
        assert failed["events"][-2]["payload"]["stdout"] == "[output withheld]"
    assert watch.status(store, "owner", target)["outbox"] == []


def test_pause_cancels_queued_only_and_bounds_wakes(setup):
    store, target, clock = setup
    first = trigger(store, target, clock[0])
    with pytest.raises(watch.WatchMissing):
        watch.pause(store, "stranger", target)
    watch.pause(store, "owner", target)
    assert store.report(first["request_id"])["state"] == "CANCELLED"
    assert trigger(store, target, clock[0])["state"] == "PAUSED"
    watch.subscribe(store, "owner", first["approved_revision"])
    resumed = trigger(store, target, clock[0])
    assert resumed["state"] == "QUEUED" and resumed["request_id"] != first["request_id"]
    for _ in range(watch.HOURLY_WAKES - 3):
        trigger(store, target, clock[0], "source_change")
    with pytest.raises(watch.WatchConflict, match="Hourly"):
        trigger(store, target, clock[0])
    clock[0] += timedelta(hours=1)
    assert trigger(store, target, clock[0])["state"] == "COALESCED"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_private_api_and_signed_scheduler_wake(tmp_path, monkeypatch):
    origin = "https://dayone.test"
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "api.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", origin)
    monkeypatch.setenv("DAY_ONE_WATCH_SECRET", SECRET)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        base_url=origin, transport=httpx.ASGITransport(app=app), headers={"origin": origin}
    ) as client:
        store = app.state.owners
        owner = store.create_owner("owner")
        other = store.create_owner("other")
        revision = approve(store, "owner")
        body = {"revision": revision}
        assert (await client.post("/api/watch", json=body)).status_code == 401
        await client.post("/api/session", headers={"Authorization": f"Bearer {owner}"})
        subscribed = await client.post("/api/watch", json=body)
        assert subscribed.status_code == 200
        target = subscribed.json()["watch_id"]
        route = f"/api/watch/{target}"
        auth, signature = incoming(target, rookies.now())
        await client.delete("/api/session")
        assert (await client.get(route)).status_code == 401
        assert (await client.post(route + "/wake", json=auth.model_dump())).status_code == 401
        triggered = await client.post(route + "/wake", json=auth.model_dump(), headers={"X-Day-One-Signature": signature})
        assert triggered.status_code == 200
        key = triggered.json()["request_id"]
        replay = await client.post(route + "/wake", json=auth.model_dump(), headers={"X-Day-One-Signature": signature})
        assert replay.status_code == 409
        await client.post("/api/session", headers={"Authorization": f"Bearer {other}"})
        assert (await client.post("/api/watch", json=body)).status_code == 404
        assert (await client.get(route)).status_code == 404
        assert (await client.delete(route)).status_code == 404
        assert (await client.get("/api/requests/" + key)).status_code == 404
        await client.delete("/api/session")
        await client.post("/api/session", headers={"Authorization": f"Bearer {owner}"})
        assert (await client.get(route)).json()["runs"][0]["request_id"] == key
        assert (await client.get("/api/requests/" + key)).json()["request_key"] == key
        assert (await client.delete(route)).json()["enabled"] is False


def test_operator_sender_signs_each_wake_for_the_configured_origin(monkeypatch):
    from app import watch_wake

    monkeypatch.setenv("DAY_ONE_WATCH_SECRET", SECRET)
    monkeypatch.setenv("DAY_ONE_ORIGIN", "https://mentor.example")
    target = str(uuid.uuid4())
    nonces = []

    def mentor(request):
        assert str(request.url) == f"https://mentor.example/api/watch/{target}/wake"
        body = watch.Wake.model_validate_json(request.content)
        assert request.headers["X-Day-One-Signature"] == sign(target, body)
        assert SECRET not in str(request.headers) and SECRET.encode() not in request.content
        nonces.append(body.event_id)
        return httpx.Response(200, json={**body.model_dump(), "watch_id": target, "state": "UNCHANGED"})

    with httpx.Client(base_url=watch_wake.mentor_origin(), transport=httpx.MockTransport(mentor)) as client:
        assert watch_wake.send(client, target, "source_change")["state"] == "UNCHANGED"
        watch_wake.send(client, target, "nightly")
        assert nonces[0] != nonces[1]
    for origin in ["http://mentor.example", "https://user@mentor.example", "https://mentor.example/path",
                   "https://mentor.example?query=1", "https://mentor.example/#fragment"]:
        monkeypatch.setenv("DAY_ONE_ORIGIN", origin)
        with pytest.raises(ValueError):
            watch_wake.mentor_origin()


@pytest.mark.anyio
async def test_alert_retry_survives_restart_with_one_receiver_record(setup, monkeypatch):
    from app import watch_delivery

    store, target, clock = setup
    path = fixture.FIXTURE / "complete.json"
    source = json.loads(path.read_text())
    source["requires"] = {"hosts": ["example.invalid"]}
    path.write_text(json.dumps(source))
    for _ in range(4):
        assert trigger(store, target, clock[0], "source_change")["state"] == "AWAITING_APPROVAL"
    now = [int(clock[0].timestamp())]
    monkeypatch.setattr(watch_delivery, "time", lambda: now[0])
    owner = "owner"
    token = "delivery-token-for-this-fixture-only"
    destination = watch_delivery.Destination(owner, httpx.URL("https://receiver.example/watch"), token)
    captured = {}
    attempts = []

    async def receiver(request):
        assert request.headers["Authorization"] == "Bearer " + token
        payload = json.loads(request.content)
        key = request.headers["Idempotency-Key"]
        assert payload == {"delivery_id": key, "collection": "watch", "watch_id": target,
                           "kind": "approval", "alert_id": 1}
        assert captured.setdefault(key, payload) == payload
        attempts.append(key)
        if len(attempts) == 1:
            return httpx.Response(204)
        return httpx.Response(204, headers={watch_delivery.ACK_HEADER: key})

    async with httpx.AsyncClient(transport=httpx.MockTransport(receiver)) as client:
        assert watch_delivery.claim(store, "different-owner", now[0]) is None
        interrupted = watch_delivery.claim(store, owner, now[0])
        reopened = OwnerStore(store.path)
        assert not await watch_delivery.dispatch(reopened, destination, client)
        now[0] += watch_delivery.LEASE_SECONDS
        assert await watch_delivery.dispatch(reopened, destination, client)
        watch_delivery.settle(store, interrupted, True, now[0])
        assert watch.status(store, owner, target)["outbox"][0]["delivered_at"] is None
        assert not await watch_delivery.dispatch(store, destination, client)
        now[0] += 10
        assert await watch_delivery.dispatch(store, destination, client)
        assert not await watch_delivery.dispatch(reopened, destination, client)
    assert attempts == [interrupted.key, interrupted.key]
    assert len(captured) == 1
    assert watch.status(reopened, owner, target)["outbox"][0]["delivered_at"] == now[0]


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_owner_follows_a_changed_guide_through_watch_repair_and_studio(tmp_path, monkeypatch, anyio_backend):
    origin = "https://watch.test"
    local = tmp_path / "calculator"
    shutil.copytree(fixture.FIXTURE, local)
    missing_step = (local / "incomplete.json").read_bytes()
    (local / "incomplete.json").write_bytes((local / "complete.json").read_bytes())
    monkeypatch.setattr(fixture, "FIXTURE", local)
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "watch.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", origin)
    monkeypatch.setenv("DAY_ONE_WATCH_SECRET", SECRET)
    now = [datetime(2026, 11, 29, 2, tzinfo=rookies.WAT)]
    monkeypatch.setattr(rookies, "now", lambda: now[0])

    async with app.router.lifespan_context(app), httpx.AsyncClient(
        base_url=origin, transport=httpx.ASGITransport(app=app), headers={"origin": origin}
    ) as client:
        store = app.state.owners
        token = store.create_owner("maintainer")
        assert (await client.post("/api/session", headers={"Authorization": "Bearer " + token})).status_code == 204

        async def approve_current_guide():
            preview = (await client.post("/api/preflight", json={"guide": "incomplete"})).json()
            approval = await client.post("/api/approvals", json={"guide": "incomplete", "revision": preview["revision"]})
            assert approval.is_success
            response = await client.post("/api/watch", json={"revision": preview["revision"]})
            assert response.is_success
            return response.json()["watch_id"]

        target = await approve_current_guide()
        timeline = "/app/watches/fixture/" + target
        good = trigger(store, target, now[0])["request_id"]
        assert store.run_next()["state"] == "PASSED"
        (local / "incomplete.json").write_bytes(missing_step)
        assert trigger(store, target, now[0], "source_change")["state"] == "AWAITING_APPROVAL"
        assert await approve_current_guide() == target
        failed = []
        for _ in range(2):
            now[0] += timedelta(days=1)
            failed.append(trigger(store, target, now[0])["request_id"])
            assert store.run_next()["state"] == "FAILED"
        activity = await client.get(timeline)
        assert activity.is_success and "no-store" in activity.headers["cache-control"]
        for key in [good, *failed]:
            assert f'/app/requests/{key}' in activity.text
        route = "/api/requests/" + failed[-1]
        experiment = await client.post(route + "/experiment", json={"allow_fixture_install": True})
        assert experiment.json()["verdict"] == "VERIFIED_REPAIR"
        handoff = (await client.post(route + "/handoff")).json()
        claim = (await client.post("/api/handoffs/" + failed[-1] + "/claim",
                                   json={"generation": handoff["generation"]})).json()
        directory = Path(claim["workspace"])
        (directory / "next.py").write_text("from day_one_calc import double\nprint(double(32))\n")
        now[0] += timedelta(days=1)
        trigger(store, target, now[0])
        assert store.run_next()["state"] == "FAILED"
        result = subprocess.check_output([sys.executable, "-S", "next.py"], cwd=directory, text=True)
        assert result.strip() == "64"
        assert (await client.get("/app/requests/" + failed[-1])).status_code == 200
        await client.delete("/api/session")
        assert (await client.get(timeline)).status_code == 401
        token = store.create_owner("different-maintainer")
        await client.post("/api/session", headers={"Authorization": "Bearer " + token})
        assert (await client.get(timeline)).status_code == 404
