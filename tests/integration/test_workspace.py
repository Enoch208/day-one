from contextlib import AsyncExitStack

import httpx
import pytest

from app.main import app


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_workspace_controls_private_receipts_and_cached_pages(tmp_path, monkeypatch, anyio_backend):
    origin = "https://workspace.test"
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "workspace.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", origin)
    monkeypatch.delenv("DAY_ONE_JEV_API_KEY", raising=False)
    async with app.router.lifespan_context(app), AsyncExitStack() as stack:
        clients = [await stack.enter_async_context(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=origin, headers={"Origin": origin},
        )) for _ in range(3)]
        first, other, visitor = clients
        for http, owner in [(first, "first"), (other, "other")]:
            token = app.state.owners.create_owner(owner)
            assert (await http.post("/api/session", headers={"Authorization": "Bearer " + token})).status_code == 204
        sign_in = (await visitor.get("/app")).text
        assert 'method="post" action="/api/session"' in sign_in and 'name="credential"' not in sign_in
        assert (await visitor.get("/app/targets")).status_code == 401
        targets = (await first.get("/app/targets")).text
        assert "0 goals executed from your queue" in targets
        assert "6 of 6 passed live on Fly" in targets
        assert (await first.get("/app/requests/new", params={"target": "other"})).status_code == 404
        seed_page = await first.get("/app/requests/new", params={"target": "box"})
        assert 'data-target="box"' in seed_page.text and "Box · official quickstart" in seed_page.text
        assert "Preview plan" in (await first.get("/app/requests/new")).text
        draft = (await first.post("/api/preflight", json={"guide": "incomplete"})).json()
        approved = (await first.post("/api/approvals", json={"guide": "incomplete", "revision": draft["revision"]})).json()
        job = (await first.post("/api/requests", json={**approved, "idempotency_key": "browser"})).json()
        key = job["request_id"]
        path, api = "/app/requests/" + key, "/api/requests/" + key
        assert (await first.get("/app", params={"before": 1 << 63})).status_code == 422
        queue = await first.get("/app")
        assert queue.headers["cache-control"] == "no-store" and path in queue.text
        assert path not in (await other.get("/app")).text
        for http, status in [(other, 404), (visitor, 401)]:
            for route in [path, api + "/repair-packet", api + "/judgment"]:
                assert (await http.get(route)).status_code == status
        page = await first.get(path)
        assert page.headers["cache-control"] == "no-store" and "Run approved fixture" in page.text
        assert (await first.get(api + "/repair-packet")).status_code == 409
        assert (await first.post(api + "/run")).json()["state"] == "FAILED"
        proof = (await first.post(api + "/experiment", json={"allow_fixture_install": True})).json()
        assert (await first.get(api + "/repair-packet")).json()["sha256"] == proof["packet_sha256"]
        assert (await first.get(api + "/judgment")).json()["source"] == "UNSCORED_RULE"
        for body in ({}, {"allow_jev_call": 1}, {"allow_jev_call": "true"}):
            assert (await first.post(api + "/judgment", json=body)).status_code == 422
        assert "Prepare Studio" in (await first.get(path)).text
        ready = (await first.post(api + "/handoff")).json()
        assert ready["receipt"]["work_absorbed"]["successful_setup_actions"] == 1
        assert "Download verified starter" in (await first.get(path)).text
        assert (await first.delete("/api/session")).status_code == 204
        assert key not in (await first.get("/app")).text and (await first.get(path)).status_code == 401
