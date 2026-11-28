import asyncio
import time
from contextlib import closing

import httpx
import pytest

from app.api.owner import COOKIE
from app.auth import OwnerStore, digest
from app.main import app

ORIGIN = "https://dayone.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def service(tmp_path, monkeypatch, anyio_backend):
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "fixture.sqlite3"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", ORIGIN)
    async with app.router.lifespan_context(app):
        yield app.state.owners


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN})


async def login(http, service, name):
    credential = service.create_owner(name)
    response = await http.post("/api/session", headers={"Authorization": f"Bearer {credential}"})
    assert response.status_code == 204
    assert all(flag in response.headers["set-cookie"].lower() for flag in ["secure", "httponly", "samesite=strict"])
    return credential


async def approve(http, guide):
    body = {"guide": guide}
    draft = await http.post("/api/preflight", json=body)
    assert draft.status_code == 200
    body["revision"] = draft.json()["revision"]
    response = await http.post("/api/approvals", json=body)
    assert response.status_code == 200
    return body["revision"]


@pytest.mark.anyio
async def test_owned_execution_and_isolation(service):
    async with client() as first, client() as second:
        await login(first, service, "owner-a")
        await login(second, service, "owner-b")
        complete = await approve(first, "complete")
        submission = {"revision": complete, "idempotency_key": "trial"}
        assert (await second.post("/api/requests", json=submission)).status_code == 404
        results = await asyncio.gather(*(first.post("/api/requests", json=submission) for _ in range(6)))
        assert all(response.status_code == 202 for response in results)
        ids = {response.json()["request_id"] for response in results}
        assert len(ids) == 1
        route = "/api/requests/" + ids.pop()
        assert (await second.get(route)).status_code == 404
        assert (await second.post(route + "/run")).status_code == 404
        assert (await first.get(route)).json()["state"] == "QUEUED"
        assert (await first.post(route + "/run")).json()["state"] == "PASSED"
        report = await first.get(route)
        assert report.headers["cache-control"] == "no-store"
        assert report.json()["events"][-2]["payload"]["stdout"] == "42\n"
        assert (await first.post(route + "/run")).json() == report.json()
        incomplete = await approve(first, "incomplete")
        assert (await first.post("/api/requests", json={**submission, "revision": incomplete})).status_code == 409
        await approve(second, "incomplete")
        other = await second.post("/api/requests", json={**submission, "revision": incomplete})
        other_route = "/api/requests/" + other.json()["request_id"]
        assert (await second.post(other_route + "/run")).json()["state"] == "FAILED"
        assert (await first.get(other_route)).status_code == 404


@pytest.mark.anyio
async def test_session_controls_and_revision_validation(service):
    async with client() as http:
        assert (await http.post("/api/preflight", json={"guide": "complete"})).status_code == 401
        credential = await login(http, service, "owner")
        token = http.cookies[COOKIE]
        with closing(service.connect()) as db:
            assert db.execute("SELECT credential_hash FROM owners").fetchone()[0] == digest(credential)
            assert db.execute("SELECT token_hash FROM sessions").fetchone()[0] == digest(token)
        rebuilt = OwnerStore(service.path)
        assert rebuilt.session_owner(token) == "owner"
        assert (await http.post("/api/preflight", headers={"Origin": "https://elsewhere.test"},
                                json={"guide": "complete"})).status_code == 403
        assert (await http.post("/api/approvals", json={"guide": "complete", "revision": "0" * 64})).status_code == 409
        assert (await http.post("/api/preflight", json={"guide": "complete", "owner": "someone"})).status_code == 422
        assert (await http.delete("/api/session")).status_code == 204
        assert rebuilt.session_owner(token) is None
        expired = rebuilt.login(credential, "local")
        with closing(rebuilt.connect()) as db, db:
            db.execute("UPDATE sessions SET expires=?", (int(time.time()) - 1,))
        assert rebuilt.session_owner(expired) is None


@pytest.mark.anyio
async def test_login_rate_limit_and_expiry(service):
    async with client() as http:
        for _ in range(20):
            denied = await http.post("/api/session", headers={"Authorization": "Bearer invalid"})
            assert denied.status_code == 401
        limited = await http.post("/api/session", headers={"Authorization": "Bearer invalid"})
        assert limited.status_code == 429
        with closing(service.connect()) as db, db:
            db.execute("UPDATE rate_limits SET until=0")
        assert (await http.post("/api/session", headers={"Authorization": "Bearer invalid"})).status_code == 401
