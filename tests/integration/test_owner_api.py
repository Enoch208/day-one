import asyncio
import hashlib
import io
import json
import subprocess
import sys
import zipfile
import time
from contextlib import closing
from pathlib import Path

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


@pytest.mark.anyio
async def test_studio_claim_release_and_preservation(service, tmp_path):
    async with client() as first, client() as second:
        requests = []
        for http, name in [(first, "first"), (second, "second")]:
            await login(http, service, name)
            approved = await approve(http, "complete")
            submitted = await http.post("/api/requests", json={"revision": approved, "idempotency_key": "sdk"})
            request_id = submitted.json()["request_id"]
            requests.append(request_id)
            route = f"/api/requests/{request_id}"
            assert (await http.post(route + "/handoff")).status_code == 409
            assert (await http.post(route + "/run")).json()["state"] == "PASSED"
        clients = [first, second]
        attempts = await asyncio.gather(*(http.post(f"/api/requests/{key}/handoff") for http, key in zip(clients, requests)))
        assert sorted(r.status_code for r in attempts) == [200, 409]
        idx = next(i for i, r in enumerate(attempts) if r.status_code == 200)
        ready = attempts[idx].json()
        assert ready["state"] == "READY" and "workspace" not in ready
        assert ready["receipt"]["observations"][-1]["stdout"] == "42\n"
        assert set(ready["receipt"]["sha256"]) == {"day_one_calc.py", "example.py"}
        winner, other = clients[idx], clients[1-idx]
        route = f"/api/handoffs/{requests[idx]}"
        generation = {"generation": ready["generation"]}
        assert (await other.post(route + "/claim", json=generation)).status_code == 404
        claims = await asyncio.gather(*(winner.post(route + "/claim", json=generation) for _ in range(3)))
        assert all(r.status_code == 200 and r.json() == claims[0].json() for r in claims)
        marker = Path(claims[0].json()["workspace"]) / "my-work.txt"
        marker.write_text("keep this work")
        next_build = f"/api/requests/{requests[1-idx]}/handoff"
        assert (await other.post(next_build)).status_code == 409
        assert (await winner.post(route + "/release", json=generation)).status_code == 422
        release = {**generation, "confirm_release": True}
        assert (await other.post(route + "/release", json=release)).status_code == 404
        assert (await winner.post(route + "/release", json=release)).json()["state"] == "RELEASED"
        next_ready = (await other.post(next_build)).json()
        assert next_ready["generation"] > ready["generation"]
        assert (await winner.post(route + "/claim", json=generation)).status_code == 409
        assert (await other.post(f"/api/handoffs/{requests[1-idx]}/claim", json=generation)).status_code == 409
        assert marker.read_text() == "keep this work"

        assert (await other.get(route + "/starter")).status_code == 404
        download = await winner.get(route + "/starter")
        assert download.status_code == 200
        assert download.content == (await winner.get(route + "/starter")).content
        with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
            assert set(archive.namelist()) == {"day_one_calc.py", "example.py", "manifest.json"}
            manifest = json.loads(archive.read("manifest.json"))
            for filename, expected in manifest["sha256"].items():
                assert hashlib.sha256(archive.read(filename)).hexdigest() == expected
            checkout = tmp_path / "checkout"
            archive.extractall(checkout)
        fresh = subprocess.run([sys.executable, *manifest["run"][1:]], cwd=checkout, capture_output=True, text=True)
        assert fresh.returncode == 0 and fresh.stdout == manifest["oracle"]["stdout"]


@pytest.mark.anyio
async def test_failed_independent_replay_leaves_studio_available(service, monkeypatch):
    from app.handoff import studio

    async with client() as http:
        await login(http, service, "replay")
        approved = await approve(http, "complete")
        response = await http.post("/api/requests", json={"revision": approved, "idempotency_key": "trial"})
        key = response.json()["request_id"]
        route = f"/api/requests/{key}"
        assert (await http.post(route + "/run")).json()["state"] == "PASSED"
        with monkeypatch.context() as patch:
            patch.setattr(studio, "execute_in", lambda plan, directory: iter([
                {"step": "calculate", "exit_code": 0, "stdout": "21\n"}
            ]))
            assert (await http.post(route + "/handoff")).status_code == 409
        assert (await http.get(f"/api/handoffs/{key}/starter")).status_code == 409
        ready = (await http.post(route + "/handoff")).json()
        reopened = OwnerStore(service.path)
        assert studio.prepare(reopened, key) == ready


@pytest.mark.anyio
@pytest.mark.parametrize("guide,verdict", [("complete", "NOT_NEEDED"), ("incomplete", "VERIFIED_REPAIR")])
async def test_experiment_through_handoff(service, guide, verdict):
    async with client() as http, client() as other:
        await login(http, service, "builder")
        await login(other, service, "observer")
        approved = await approve(http, guide)
        submitted = await http.post("/api/requests", json={"revision": approved, "idempotency_key": "experiment"})
        key = submitted.json()["request_id"]
        path = f"/api/requests/{key}"
        consent = {"allow_fixture_install": True}
        assert (await http.post(path + "/experiment", json=consent)).status_code == 409
        baseline = (await http.post(path + "/run")).json()
        assert (await http.post(path + "/experiment", json={})).status_code == 422
        assert (await other.post(path + "/experiment", json=consent)).status_code == 404
        proof = (await http.post(path + "/experiment", json=consent)).json()
        assert proof["verdict"] == verdict
        assert (await http.post(path + "/experiment", json=consent)).json() == proof
        arms = proof["arms"]
        if guide == "incomplete":
            assert arms["A"]["steps"] == arms["A-prime"]["steps"]
            assert len({arm["arm_id"] for arm in arms.values()}) == 4
            assert arms["A"]["steps"][-1]["exit_code"] != 0
            assert arms["X"]["status"] == arms["B"]["status"] == "PASS"
            assert proof["proposal"]["source"] == "owned-calculator-rule-v1"
            assert arms["B"]["revision"] != approved
            assert arms["B"]["steps"][-1]["stdout"] == proof["oracle"]["stdout"]
        else:
            assert list(arms) == ["A"]
            assert proof["proposal"] is None
        ready = (await http.post(path + "/handoff")).json()
        assert ready["state"] == "READY"
        assert ready["receipt"]["revision"] == arms.get("B", arms["A"])["revision"]
        assert (await http.get(f"/api/handoffs/{key}/starter")).status_code == 200
        assert (await http.get(path)).json() == baseline


@pytest.mark.anyio
async def test_native_connector_through_handoff(service, monkeypatch):
    monkeypatch.setenv("DAY_ONE_OLLAMA_CONNECTION_ID", "conn-demo")
    monkeypatch.setenv("DAY_ONE_OLLAMA_MODEL", "example-model")
    calls = []

    def reply(transport, request):
        calls.append(request)
        assert str(request.url) == "https://api.sprites.dev/v1/gateway/ollama/conn-demo/v1/chat/completions"
        assert "Authorization" not in request.headers
        body = json.loads(request.content)
        assert body["model"] == "example-model" and body["stream"] is False
        assert "42" not in str(body) and "stdout" not in str(body)
        action = {"action": "insert_before", "anchor": "calculate", "step": "install-sdk"}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(action)}}]})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", reply)
    async with client() as http:
        await login(http, service, "native-owner")
        approved = await approve(http, "incomplete")
        new = await http.post("/api/requests", json={"revision": approved, "idempotency_key": "native"})
        path = "/api/requests/" + new.json()["request_id"]
        assert (await http.post(path + "/run")).json()["state"] == "FAILED"
        consent = {"allow_fixture_install": True, "repair_mode": "fly-ollama"}
        outcomes = await asyncio.gather(*(http.post(path + "/experiment", json=consent) for _ in range(2)))
        first, second = (response.json() for response in outcomes)
        assert first == second and len(calls) == 1
        assert first["proposal"]["source"] == "fly-ollama"
        assert first["connector"]["http_status"] == 200 and first["connector"]["model"] == "example-model"
        assert first["verdict"] == "VERIFIED_REPAIR"
        assert first["arms"]["B"]["steps"][-1]["stdout"] == "42\n"
        assert (await http.post(path + "/handoff")).json()["state"] == "READY"
        assert (await http.post(path + "/experiment", json={"allow_fixture_install": True})).status_code == 409


@pytest.mark.anyio
async def test_native_configuration_and_interrupted_dispatch(service, monkeypatch):
    monkeypatch.delenv("DAY_ONE_OLLAMA_CONNECTION_ID", raising=False)
    async with client() as http:
        await login(http, service, "owner")
        approved = await approve(http, "incomplete")
        new = await http.post("/api/requests", json={"revision": approved, "idempotency_key": "crash"})
        key = new.json()["request_id"]
        path = f"/api/requests/{key}"
        await http.post(path + "/run")
        consent = {"allow_fixture_install": True, "repair_mode": "fly-ollama"}
        missing = await http.post(path + "/experiment", json=consent)
        assert missing.status_code == 409 and "CONNECTION_ID" in missing.json()["detail"]
        with closing(service.connect()) as db, db:
            db.execute("INSERT INTO connector_dispatches VALUES (?, CURRENT_TIMESTAMP)", (key,))
        for mode in ["fly-ollama", "fixture"]:
            denied = await http.post(path + "/experiment", json={**consent, "repair_mode": mode})
            assert denied.status_code == 409 and "Previous connector dispatch" in denied.json()["detail"]


@pytest.mark.anyio
async def test_qualification_command_reuses_owner_request(service, monkeypatch):
    from app.qualify_connector import qualify

    monkeypatch.setenv("DAY_ONE_OLLAMA_CONNECTION_ID", "adapter-check")
    monkeypatch.setenv("DAY_ONE_OLLAMA_MODEL", "test-model")
    calls = []

    def gateway(transport, request):
        calls.append(request)
        return httpx.Response(403)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", gateway)
    credential = service.create_owner("qualification")
    async with client() as http:
        first = await qualify(http, credential, "qualification-1")
        again = await qualify(http, credential, "qualification-1")
        assert first == again and len(calls) == 1
        assert first["experiment"]["connector"]["http_status"] == 403
        assert first["experiment"]["verdict"] == "INCONCLUSIVE"
        assert (await http.get("/api/requests/" + first["request_id"])).status_code == 401
