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


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_owner_can_follow_a_matching_snapshot_to_the_reviewed_example(tmp_path, monkeypatch):
    import hashlib
    import json

    from app import reviewed_evidence as proof
    from app.docs_ingestion import fetch

    origin = "https://workspace.test"
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "requests.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", origin)
    evidence = json.loads(proof.FILE.read_bytes())
    source = evidence["hero"]["source"]
    url = source["url"]
    body = b"<pre>yaml.load(document)</pre>"
    source["sha256"] = hashlib.sha256(body).hexdigest()
    manifest = tmp_path / "reviewed.json"
    manifest.write_text(json.dumps(evidence))
    monkeypatch.setattr(proof, "FILE", manifest)
    monkeypatch.setenv("DAY_ONE_PROOF_SHA256", hashlib.sha256(manifest.read_bytes()).hexdigest())

    async def snapshot(url, redirect_hosts):
        return fetch.Snapshot((url,), "text/html", body)

    monkeypatch.setattr(fetch, "fetch", snapshot)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=origin, headers={"Origin": origin},
    ) as client:
        token = app.state.owners.create_owner("owner")
        await client.post("/api/session", headers={"Authorization": "Bearer " + token})
        goal = "My separate goal has no qualified runner"
        draft = (await client.post("/api/preflight", json={"url": url, "goal": goal})).json()
        assert draft["reviewed_example"] == "pyyaml" and "reviewed_example" not in draft["plan"]
        for mismatch in ({"final_url": url + "/"}, {"media_type": "text/plain"}, {"profile": "bare"}):
            assert not proof.matches_pyyaml_example({**draft["plan"], **mismatch})
        approval = (await client.post("/api/approvals", json={
            "revision": draft["revision"], "review_id": draft["review_id"],
        })).json()
        revision = {"revision": approval["revision"]}
        job = (await client.post("/api/requests", json={**revision, "idempotency_key": "sdk"})).json()
        request_path = "/app/requests/" + job["request_id"]
        page = (await client.get(request_path)).text
        assert "Baseline blocked" in page and goal in page and "Replay the tutorial example" in page
        assert "/proof/quickstarts/pyyaml/starter.zip" in page
        watch = (await client.post("/api/url-watch", json=revision)).json()
        watch_path = "/app/watches/source/" + watch["watch_id"]
        assert "Replay the tutorial example" in (await client.get(watch_path)).text
        mirror = (await client.post("/api/preflight", json={"url": "https://example.com/copy", "goal": goal})).json()
        assert "reviewed_example" not in mirror
        body += b"<!-- revised -->"
        changed = (await client.post("/api/preflight", json={"url": url, "goal": goal})).json()
        assert "reviewed_example" not in changed
        monkeypatch.delenv("DAY_ONE_PROOF_SHA256")
        for path in (request_path, watch_path):
            assert "Replay the tutorial example" not in (await client.get(path)).text
