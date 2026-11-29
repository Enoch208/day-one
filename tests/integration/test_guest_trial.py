import json
from contextlib import closing
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app import guest_trial
from app.api.owner import COOKIE
from app.main import app

ORIGIN = "https://dayone.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def service(tmp_path, monkeypatch, anyio_backend):
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "fixture.sqlite3"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", ORIGIN)
    monkeypatch.setenv("DAY_ONE_GUEST_TRIAL", "1")
    async with app.router.lifespan_context(app):
        yield app.state.owners


def client(peer="203.0.113.7"):
    transport = httpx.ASGITransport(app=app, client=(peer, 40000))
    return httpx.AsyncClient(transport=transport, base_url=ORIGIN, headers={"Origin": ORIGIN})


async def start_trial(http):
    response = await http.post("/try")
    assert response.status_code == 303 and response.headers["location"] == "/app/requests/new"
    cookie = response.headers["set-cookie"].lower()
    assert all(flag in cookie for flag in ["secure", "httponly", "samesite=strict"])
    return response


async def guest_run(http, guide="incomplete", key="trial"):
    draft = (await http.post("/api/preflight", json={"guide": guide})).json()
    assert (await http.post("/api/approvals", json={"guide": guide, "revision": draft["revision"]})).status_code == 200
    submitted = await http.post("/api/requests", json={"revision": draft["revision"], "idempotency_key": key})
    assert submitted.status_code == 202
    path = "/api/requests/" + submitted.json()["request_id"]
    run = await http.post(path + "/run")
    assert run.status_code == 200
    return path, run.json(), draft["revision"]


@pytest.mark.anyio
async def test_trial_is_off_unless_enabled(service, monkeypatch):
    monkeypatch.delenv("DAY_ONE_GUEST_TRIAL")
    async with client() as http:
        assert (await http.post("/try")).status_code == 404
        for path in ("/", "/app", "/app/requests/new"):
            assert 'action="/try"' not in (await http.get(path)).text


@pytest.mark.anyio
async def test_trial_requires_the_trusted_origin(service):
    async with client() as http:
        assert (await http.post("/try", headers={"Origin": "https://evil.test"})).status_code == 403
        assert COOKIE not in http.cookies


@pytest.mark.anyio
async def test_guest_runs_the_owned_repair_and_claims_studio(service):
    async with client() as http:
        home = await http.get("/")
        assert 'action="/try"' in home.text and home.headers["referrer-policy"] == "same-origin"
        for path in ("/app", "/app/requests/new"):
            assert 'action="/try"' in (await http.get(path)).text
        await start_trial(http)
        page = (await http.get("/app/requests/new")).text
        assert "Public trial" in page and 'value="url"' not in page
        path, baseline, _ = await guest_run(http)
        assert baseline["state"] == "FAILED"
        denied = await http.post("/api/requests", json={"watch_source": True, "revision": baseline["revision"],
                                                      "idempotency_key": "guest-watch"})
        assert denied.status_code == 403
        proof = (await http.post(path + "/experiment", json={"allow_fixture_install": True})).json()
        assert proof["verdict"] == "VERIFIED_REPAIR"
        ready = (await http.post(path + "/handoff")).json()
        key = path.rsplit("/", 1)[1]
        claim = await http.post(f"/api/handoffs/{key}/claim", json={"generation": ready["generation"]})
        assert claim.status_code == 200 and claim.json()["state"] == "OWNED"
        detail = (await http.get(f"/app/requests/{key}")).text
        assert "Public trial" in detail and 'data-action="watch"' not in detail and "Public replay" not in detail
        starter = await http.get(f"/api/handoffs/{key}/starter")
        assert starter.status_code == 200 and starter.headers["content-type"] == "application/zip"


@pytest.mark.anyio
async def test_guest_cannot_reach_urls_watch_publication_or_paid_calls(service):
    async with client() as http:
        await start_trial(http)
        candidate = {"url": "https://example.com/quickstart", "goal": "Print 42"}
        assert (await http.post("/api/preflight", json=candidate)).status_code == 403
        assert (await http.post("/api/preflight", json={"target_id": "ollama"})).status_code == 403
        path, _, revision = await guest_run(http)
        assert (await http.post("/api/watch", json={"revision": revision})).status_code == 403
        assert (await http.post("/api/url-watch", json={"revision": revision})).status_code == 403
        assert (await http.post(path + "/publication-preview")).status_code == 403
        paid = {"allow_fixture_install": True, "repair_mode": "fly-ollama"}
        assert (await http.post(path + "/experiment", json=paid)).status_code == 403
        assert (await http.post(path + "/judgment", json={"allow_jev_call": True})).status_code == 403


@pytest.mark.anyio
async def test_guests_are_isolated_from_each_other(service):
    async with client() as first, client() as second:
        await start_trial(first)
        await start_trial(second)
        path, _, _ = await guest_run(first)
        assert (await second.get(path)).status_code == 404


@pytest.mark.anyio
async def test_trial_starts_are_rate_limited_per_visitor(service):
    async with client("198.51.100.4") as http:
        for _ in range(6):
            await start_trial(http)
        assert (await http.post("/try")).status_code == 429
    async with client("198.51.100.5") as other:
        await start_trial(other)


@pytest.mark.anyio
async def test_idle_guest_studio_is_released_but_owner_studio_is_kept(service):
    async with client() as http:
        await start_trial(http)
        path, _, _ = await guest_run(http)
        await http.post(path + "/experiment", json={"allow_fixture_install": True})
        ready = (await http.post(path + "/handoff")).json()
    later = datetime.now(UTC) + timedelta(minutes=guest_trial.STUDIO_MINUTES + 1)
    assert guest_trial.release_idle_studio(service, datetime.now(UTC)) is False
    assert guest_trial.release_idle_studio(service, later) is True
    with closing(service.connect()) as db:
        state = db.execute("SELECT state FROM local_handoffs WHERE generation=?", (ready["generation"],)).fetchone()
        assert state["state"] == "RELEASED"

    credential = service.create_owner("owner")
    async with client("192.0.2.9") as owner:
        assert (await owner.post("/api/session", headers={"Authorization": f"Bearer {credential}"})).status_code == 204
        draft = (await owner.post("/api/preflight", json={"guide": "complete"})).json()
        await owner.post("/api/approvals", json={"guide": "complete", "revision": draft["revision"]})
        submitted = (await owner.post("/api/requests", json={"revision": draft["revision"], "idempotency_key": "k"})).json()
        route = "/api/requests/" + submitted["request_id"]
        assert (await owner.post(route + "/run")).json()["state"] == "PASSED"
        assert (await owner.post(route + "/handoff")).status_code == 200
    assert guest_trial.release_idle_studio(service, later + timedelta(hours=1)) is False
    with closing(service.connect()) as db:
        receipt = db.execute("SELECT receipt FROM local_handoffs WHERE state='READY'").fetchone()
        assert json.loads(receipt["receipt"])["verified_at"]
