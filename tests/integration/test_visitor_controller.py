import dataclasses
import json
import secrets
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app import visitor_controller as controller
from app import visitor_fly
from app.api import visitor
from app.docs_ingestion.fetch import ReviewError, Snapshot
from app.main import app
from app.visitor_transport import ControllerClient, plan_digest


@contextmanager
def private_service(monkeypatch, tmp_path):
    monkeypatch.setenv("DAY_ONE_VISITOR_CONTROLLER_DB", str(tmp_path / "accounting.sqlite"))
    monkeypatch.setenv("DAY_ONE_VISITOR_CONTROLLER_KEY", secrets.token_urlsafe(32))
    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        path = Path(directory) / "run.sock"
        monkeypatch.setenv("DAY_ONE_VISITOR_CONTROLLER_SOCKET", str(path))
        server = uvicorn.Server(uvicorn.Config(controller.app, uds=str(path), log_level="error"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.01)
            assert server.started
            yield path
        finally:
            server.should_exit = True
            thread.join(5)
            assert not thread.is_alive()


def test_browser_job_crosses_private_controller_and_returns_progress(tmp_path, monkeypatch):
    url = "https://docs.python.org/3/library/example.html"
    good_page = Snapshot((url,), "text/markdown", b"```pycon\n>>> 3 + 4\n7\n```")
    calls = []
    executing = threading.Event()
    finish = threading.Event()

    async def public_fetch(url, hosts):
        calls.append("public")
        return good_page

    async def private_fetch(url, hosts):
        assert hosts == []
        calls.append("private")
        return good_page

    def fly_run(example, update, *, deadline, reserved_dollars):
        assert example.steps[0].expected == "7\n"
        assert 0 < deadline - time.time() <= 90
        assert reserved_dollars == .05
        update("Restored the Rookie")
        executing.set()
        assert finish.wait(5)
        return {"label": "PASS"}, b"private starter"

    monkeypatch.setattr(visitor, "fetch", public_fetch)
    monkeypatch.setattr(controller, "fetch", private_fetch)
    monkeypatch.setattr(visitor_fly, "execute", fly_run)
    monkeypatch.setenv("DAY_ONE_VISITOR_MODE", "controller")
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "site.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", "https://site")
    with private_service(monkeypatch, tmp_path), TestClient(app, base_url="https://site") as client:
        client.headers["origin"] = "https://site"
        assert client.get("/quickstart").status_code == 200
        snap = client.post("/quickstart/inspect", json={"url": url}).raise_for_status().json()
        key = client.post("/quickstart/run", json={"snapshot": snap["snapshot"], "blocks": [1]}).json()["id"]
        path = "/quickstart/run/" + key
        try:
            assert executing.wait(3)
            for _ in range(100):
                if client.get(path).json()["label"] == "Restored the Rookie":
                    break
                time.sleep(.01)
            assert client.get(path).json()["label"] == "Restored the Rookie"
        finally:
            finish.set()
        for _ in range(100):
            if client.get(path).json().get("download"):
                break
            time.sleep(.01)
        assert client.get(path + "/starter.zip").content == b"private starter"
        assert calls == ["public", "private"]


def test_controller_refuses_unreviewed_inputs_and_changed_source(tmp_path, monkeypatch):
    from app.visitor_plan import inspect, select

    url = "https://docs.python.org/q"
    page = Snapshot((url,), "text/markdown", b"```pycon\n>>> 1 + 2\n3\n```")
    blocks, digest = inspect(page)
    ex = select(blocks, [1], digest).with_setup({"packages": [], "source": "Python standard library", "extras": []}, url)
    async def changed(url, hosts):
        return dataclasses.replace(page, data=page.data.replace(b"1 +", b"2 +"))
    monkeypatch.setattr(controller, "fetch", changed)
    with private_service(monkeypatch, tmp_path) as path:
        cfg = ControllerClient.from_environment()
        with httpx.Client(transport=httpx.HTTPTransport(uds=str(path)), base_url="http://controller") as c:
            assert c.post("/run", json={}).status_code == 403
            c.headers["Authorization"] = "Bearer " + cfg.key
            assert c.post("/run", content=b"x"*4097).status_code == 413
            job = dict(url=url, plan=plan_digest(ex), snapshot=digest, blocks=[1],
                       request_id=secrets.token_hex(16), expires=int(time.time()) + 90)
            assert c.post("/run", json={**job, "code":"print(3)"}).status_code == 422
            ready_headers = {"X-Day-One-Request": job["request_id"]}
            assert c.get("/run", headers=ready_headers).json() == {"admitted": False}
            frames = [json.loads(line) for line in c.post("/run", json=job).text.splitlines()]
            assert c.get("/run", headers=ready_headers).json() == {"admitted": True}
            assert "guide changed" in frames[-1]["receipt"]["reason"]
            repeat = c.post("/run", json=job).json()
            assert "already accepted" in repeat["receipt"]["reason"]
            async def original(url, hosts):
                return page
            monkeypatch.setattr(controller, "fetch", original)
            changed_plan = {**job, "request_id": secrets.token_hex(16), "plan": "f"*64}
            frames = [json.loads(line) for line in c.post("/run", json=changed_plan).text.splitlines()]
            assert "setup changed" in frames[-1]["receipt"]["reason"]


def test_private_controller_budget_and_single_active_run_survive_restart(tmp_path, monkeypatch):
    path = tmp_path / "admissions.db"
    def job():
        return controller.RunRequest(request_id=secrets.token_hex(16), url="https://docs.python.org/q",
            snapshot="d"*64, plan="b"*64, blocks=[1], expires=int(time.time())+90)
    monkeypatch.setattr(controller, "CAMPAIGN", 2)
    with controller.reservation(path, job()) as reserved:
        assert reserved == .05
        with pytest.raises(ReviewError, match="busy"), controller.reservation(path, job()):
            pytest.fail("Second controller acquired an active lease")
    with controller.reservation(path, job()) as reserved:
        assert reserved == .1
    with pytest.raises(ReviewError, match="budget"), controller.reservation(path, job()):
        pytest.fail("Exceeded the budget")


def test_model_grant_reconciles_ambiguous_revocation_and_preserves_other_grants(monkeypatch):
    policy = {"sprite_name_prefix": "our-model"}
    state = dict(policy)
    def revoke(*args, **kwargs):
        state.clear()
        raise OSError("No confirmation")
    monkeypatch.setattr(visitor_fly.fly_rookie, "command", revoke)
    visitor_fly.clear_grant(lambda: state.copy(), policy, [])
    with pytest.raises(RuntimeError, match="cleanup"):
        visitor_fly.clear_grant(lambda: {"sprite_name_prefix":"other"}, policy, [])


def test_fly_control_read_retries_transient_cli_failure_and_validates_reply(monkeypatch):
    from app.orchestrator import fly_rookie
    rookie = fly_rookie.FlyRookie("org", "rookie", "id", "python", "v1", "digest")
    attempts = []
    def read(args):
        attempts.append(args)
        if len(attempts) == 1:
            raise fly_rookie.FlyRookieBoundaryError("Transport unavailable")
        return '{"status":"available"}'
    monkeypatch.setattr(fly_rookie, "command", read)
    assert rookie.read("/usage") == {"status": "available"}
    assert len(attempts) == 2 and attempts[0] == attempts[1]


def test_controller_deadline_includes_time_between_progress_events(monkeypatch):
    import asyncio
    from app import visitor_transport
    from app.visitor_plan import select

    class SlowUpdates(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:
                yield b'{"stage":"Working"}\n'
                await asyncio.sleep(.01)

    monkeypatch.setattr(visitor_transport, "RUN_SECONDS", .06)
    stream = httpx.MockTransport(lambda request: httpx.Response(200, stream=SlowUpdates()))
    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **kwargs: stream)
    ex = select([">>> 1 + 1\n2"], [1], "a"*64)
    events = []
    receipt, archive = ControllerClient("http://controller", "/test", "key").run(ex, events.append)
    assert events and receipt["label"] == "INCONCLUSIVE" and archive is None


def test_hosted_transport_uses_only_configured_gateway(monkeypatch):
    monkeypatch.setenv("DAY_ONE_VISITOR_CONTROLLER_CONNECTOR", "judging-ingress")
    monkeypatch.setenv("DAY_ONE_VISITOR_CONTROLLER_KEY", secrets.token_urlsafe(32))
    client = ControllerClient.from_environment()
    assert client.origin == "https://api.sprites.dev/v1/gateway/custom_api/judging-ingress"
    monkeypatch.setenv("DAY_ONE_VISITOR_CONTROLLER_CONNECTOR", "../other")
    with pytest.raises(ValueError):
        ControllerClient.from_environment()


def test_hosted_admission_honors_total_cap_and_expiration(tmp_path, monkeypatch):
    now = int(time.time())
    def job():
        return controller.RunRequest(request_id=secrets.token_hex(16), url="https://docs.python.org/q",
            snapshot="a"*64, plan="b"*64, blocks=[1], expires=now+90)
    monkeypatch.setenv("DAY_ONE_VISITOR_CAMPAIGN_LIMIT", "1")
    db = tmp_path / "budget.sqlite"
    with controller.reservation(db, job()):
        pass
    with pytest.raises(ReviewError, match="budget"):
        with controller.reservation(db, job()):
            pass
    monkeypatch.setenv("DAY_ONE_VISITOR_END", str(now+100))
    with pytest.raises(ReviewError, match="closed"):
        with controller.reservation(db, job()):
            pass


@pytest.mark.parametrize("already_admitted", [True, False])
def test_hosted_lost_ack_checks_durable_admission_before_retry(monkeypatch, already_admitted):
    import asyncio
    from app.visitor_plan import select
    from app import visitor_transport

    ids, operations = [], []
    def serve(request):
        operations.append(request.method)
        if request.method == "GET":
            ids.append(request.headers["X-Day-One-Request"])
            if operations == ["GET"]:
                return httpx.Response(503)
            return httpx.Response(200, json={"admitted": already_admitted and "POST" in operations[:-1]})
        ids.append(json.loads(request.content)["request_id"])
        if operations.count("POST") == 1:
            raise httpx.RemoteProtocolError("private transport details")
        return httpx.Response(200, content=b'{"receipt":{"label":"PASS"},"starter":""}\n')

    transport = httpx.MockTransport(serve)
    actual = httpx.AsyncClient
    monkeypatch.setattr(visitor_transport.httpx, "AsyncClient",
                        lambda **kw: actual(**{**kw, "transport":transport}))
    cfg = ControllerClient("https://api.sprites.dev/v1/gateway/custom_api/test", None, secrets.token_urlsafe(32))
    example = select([">>> 1 + 1\n2"], [1], "f"*64)
    if already_admitted:
        with pytest.raises(httpx.RemoteProtocolError) as error:
            asyncio.run(cfg.receive(example, lambda _: None))
        reason = visitor_transport.failure_reason("Hosted connection", error.value)
        assert "RemoteProtocolError" in reason and "private transport details" not in reason
        assert operations.count("POST") == 1
    else:
        assert asyncio.run(cfg.receive(example, lambda _: None))[0]["label"] == "PASS"
        assert operations.count("POST") == 2
    assert len(set(ids)) == 1


def test_last_four_admissions_remain_reserved_and_stay_under_total_cap(tmp_path, monkeypatch):
    import secrets
    from app.docs_ingestion.fetch import ReviewError

    path = tmp_path / "judging.db"
    monkeypatch.setenv("DAY_ONE_VISITOR_CAMPAIGN_LIMIT", "5")
    monkeypatch.setenv("DAY_ONE_VISITOR_JUDGE_RESERVE", "4")
    def job(invited):
        return controller.RunRequest(url="https://docs.python.org/q", snapshot="a"*64, plan="b"*64,
                                     blocks=[1], request_id=secrets.token_hex(16), expires=int(time.time())+90,
                                     judge_invite=invited)
    with controller.reservation(path, job(False)):
        pass
    with pytest.raises(ReviewError, match="Public run capacity"):
        with controller.reservation(path, job(False)):
            pass
    for i in range(4):
        with controller.reservation(path, job(True)):
            pass
    with pytest.raises(ReviewError, match="budget"):
        with controller.reservation(path, job(True)):
            pass
