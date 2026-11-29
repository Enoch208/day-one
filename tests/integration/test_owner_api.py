import asyncio
import hashlib
import io
import json
import subprocess
import sys
import zipfile
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from app.api.owner import COOKIE
from app.auth import OwnerStore, digest
from app.handoff import fly_studio
from app.main import app
from app.orchestrator import fixture, fly_rookie, rookies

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


async def run_approved_calculator(http, guide):
    revision = await approve(http, guide)
    submitted = await http.post("/api/requests", json={"revision": revision, "idempotency_key": guide})
    assert submitted.status_code == 202
    path = "/api/requests/" + submitted.json()["request_id"]
    assert (await http.get(path + "/starter")).status_code == 409
    run = await http.post(path + "/run")
    assert run.status_code == 200
    assert run.json()["state"] == {"complete": "PASSED", "incomplete": "FAILED"}[guide]
    return path, run.json()


@pytest.mark.anyio
async def test_fly_rookie_dispatch_checks_scope_and_refuses_local_fallback(service, monkeypatch):
    settings = ("test-org", "dayone-test-rookie", "sprite-11111111-1111-1111-1111-111111111111",
                "/opt/rookie/bin/python3.12", "v1", "0" * 64)
    for name, value in zip(fly_rookie.SETTINGS, settings, strict=True):
        monkeypatch.setenv(name, value)
    calls = []
    policy = {}

    def simulated(args, *, body=None, timeout=16):
        calls.append(args[0])
        if args[0] == "restore":
            assert args[-1] == "v1"
            return "restored"
        if args[0] == "exec":
            job = json.loads(body)
            assert calls.count("restore") == calls.count("exec") and job["baseline_sha256"] == "0" * 64
            traces = list(fixture.execute(job["plan"]))
            traces[-1]["runner"].update(system="Linux", dispatch="fly-restricted-t0", uid=65534,
                                        socket_creation="denied", supervisor_state="inaccessible",
                                        capabilities="none", no_new_privileges=True)
            return json.dumps({"reset_marker": "verified", "revision": job["revision"],
                               "fence": job["fence"], "observations": traces})
        if args[3].endswith("/policy/network"):
            return json.dumps(fly_rookie.DENY_ALL)
        if args[3] == "/oauth/connections":
            return json.dumps({"connections": [{"id": "test-connector"}]})
        if args[3] == "/oauth/connections/test-connector":
            return json.dumps({"connection": {"access_policy": policy}})
        return json.dumps({"id": settings[2], "name": settings[1], "organization": settings[0],
                           "url_settings": {"auth": "sprite"}, "labels": ["role-rookie"]})

    monkeypatch.setattr(fly_rookie, "command", simulated)
    async with client() as owner:
        await login(owner, service, "rookie-owner")
        route, baseline = await run_approved_calculator(owner, "incomplete")
        checks = [event["payload"] for event in baseline["events"] if event["kind"] == "step"]
        assert checks[-1]["runner"]["dispatch"] == "fly-restricted-t0"
        result = (await owner.post(route + "/experiment", json={"allow_fixture_install": True})).json()
        assert result["verdict"] == "VERIFIED_REPAIR" and calls.count("restore") == calls.count("exec") == 5
        assert result["arms"]["B"]["steps"][-1]["stdout"] == "42\n"
        policy["allow_all"] = True
        digest = await approve(owner, "complete")
        key = (await owner.post("/api/requests", json={"revision": digest, "idempotency_key": "must-block"})).json()["request_id"]
        blocked = (await owner.post(f"/api/requests/{key}/run")).json()
        assert blocked["state"] == "FAILED_INTERNAL" and calls.count("restore") == calls.count("exec") == 5
        assert not any(event["kind"] == "step" for event in blocked["events"])


def saved_state(service):
    with closing(service.connect()) as db:
        return list(db.iterdump())


@pytest.mark.anyio
@pytest.mark.parametrize("guide", ["complete", "incomplete"])
async def test_request_starter_while_another_owner_holds_studio(service, tmp_path, guide):
    async with client() as holder, client() as owner, client() as anonymous:
        await login(holder, service, "studio-owner")
        await login(owner, service, "request-owner")
        held_path, held_run = await run_approved_calculator(holder, "complete")
        ready = (await holder.post(held_path + "/handoff")).json()
        claim_path = f"/api/handoffs/{held_run['request_key']}/claim"
        generation = {"generation": ready["generation"]}
        held = (await holder.post(claim_path, json=generation)).json()
        assert held["state"] == "OWNED"
        directory = Path(held["workspace"])
        (directory / "notes.txt").write_text("private notes")
        (directory / "example.py").write_text("unfinished owner changes")
        held_files = {p.name: p.read_bytes() for p in directory.iterdir()}

        path, run = await run_approved_calculator(owner, guide)
        assert (await owner.post(path + "/handoff")).status_code == 409
        if guide == "incomplete":
            assert (await owner.get(path + "/starter")).status_code == 409
            proof = (await owner.post(path + "/experiment", json={"allow_fixture_install": True})).json()
            assert proof["verdict"] == "VERIFIED_REPAIR"
            final_arm = proof["arms"]["B"]
            evidence = {"source": "repair-arm-B", "arm_id": final_arm["arm_id"]}
            expected_revision = final_arm["revision"]
        else:
            evidence = {"source": "baseline", "attempt": run["attempt"]}
            expected_revision = run["revision"]

        url = path + "/starter"
        before = saved_state(service)
        assert (await anonymous.get(url)).status_code == 401
        assert (await holder.get(url)).status_code == 404
        responses = await asyncio.gather(*(owner.get(url) for _ in range(8)))
        assert all(r.status_code == 200 for r in responses)
        assert len({r.content for r in responses}) == 1
        assert saved_state(service) == before
        assert (await holder.post(claim_path, json=generation)).json() == held
        assert {p.name: p.read_bytes() for p in directory.iterdir()} == held_files

        response = responses[0]
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["content-type"] == "application/zip"
        assert response.headers["content-disposition"] == 'attachment; filename="day-one-calculator.zip"'
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            assert sorted(archive.namelist()) == ["day_one_calc.py", "example.py", "manifest.json"]
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["verification"] == evidence and manifest["revision"] == expected_revision
            assert manifest["sha256"] == {
                name: hashlib.sha256(archive.read(name)).hexdigest() for name in ("day_one_calc.py", "example.py")
            }
            checkout = tmp_path / "download"
            archive.extractall(checkout)
        assert manifest["run"] == ["python3", "-E", "-s", "-S", "-B", "example.py"]
        replay = subprocess.run([sys.executable, *manifest["run"][1:]], cwd=checkout, env={},
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
        assert replay.returncode == manifest["oracle"]["exit_code"] == 0
        assert replay.stdout == manifest["oracle"]["stdout"] == "42\n"
        assert replay.stderr == ""


@pytest.mark.anyio
@pytest.mark.parametrize("change", ["missing_finish", "wrong_oracle", "wrong_output", "interrupted_reservation",
                                    "wrong_start_profile", "stripped_fence"])
async def test_request_starter_rejects_broken_baseline_evidence(service, change):
    async with client() as owner:
        await login(owner, service, "owner")
        path, run = await run_approved_calculator(owner, "complete")
        assert (await owner.get(path + "/starter")).status_code == 200
        key = run["request_key"]
        with closing(service.connect()) as db, db:
            if change == "missing_finish":
                db.execute("DELETE FROM events WHERE request_key=? AND kind='finished'", (key,))
            elif change in {"interrupted_reservation", "stripped_fence"}:
                db.execute("UPDATE rookie_reservations SET state='INTERRUPTED' WHERE request_key=?", (key,))
                if change == "stripped_fence":
                    db.execute("UPDATE events SET payload=? WHERE request_key=? AND kind='started'",
                               (json.dumps({"profile": run["plan"]["profile"]}), key))
            elif change == "wrong_start_profile":
                start = next(e for e in run["events"] if e["kind"] == "started")
                db.execute("UPDATE events SET payload=? WHERE seq=?",
                           (json.dumps({**start["payload"], "profile": "different-profile"}), start["seq"]))
            else:
                event = run["events"][-1 if change == "wrong_oracle" else -2]
                payload = event["payload"]
                if change == "wrong_oracle":
                    payload["oracle"]["stdout"] = "21\n"
                else:
                    payload["stdout"] = "21\n"
                db.execute("UPDATE events SET payload=? WHERE seq=?", (json.dumps(payload), event["seq"]))
        before = saved_state(service)
        denied = await owner.get(path + "/starter")
        assert denied.status_code == 409 and "content-disposition" not in denied.headers
        assert saved_state(service) == before


@pytest.mark.anyio
async def test_request_starter_reads_pre_reservation_baseline(service):
    async with client() as owner:
        await login(owner, service, "owner")
        path, run = await run_approved_calculator(owner, "complete")
        key = run["request_key"]
        with closing(service.connect()) as db, db:
            db.execute("DELETE FROM rookie_reservations WHERE request_key=?", (key,))
            db.execute("UPDATE events SET payload=? WHERE request_key=? AND kind='started'",
                       (json.dumps({"profile": run["plan"]["profile"]}), key))
        download = await owner.get(path + "/starter")
        assert download.status_code == 200
        with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
        assert manifest["verification"] == {"source": "baseline", "attempt": run["attempt"]}


@pytest.mark.anyio
@pytest.mark.parametrize("change", ["missing_receipt", "missing_checksum", "wrong_checksum", "wrong_final_output"])
async def test_request_starter_rejects_broken_repair_evidence(service, change):
    from app.orchestrator.fixture import revision
    from app.verifier import packet

    async with client() as owner:
        await login(owner, service, "owner")
        path, run = await run_approved_calculator(owner, "incomplete")
        proof = (await owner.post(path + "/experiment", json={"allow_fixture_install": True})).json()
        assert proof["verdict"] == "VERIFIED_REPAIR"
        assert (await owner.get(path + "/starter")).status_code == 200
        key = run["request_key"]
        with closing(service.connect()) as db, db:
            if change == "missing_receipt":
                db.execute("DELETE FROM fixture_experiments WHERE request_id=?", (key,))
            else:
                if change == "missing_checksum":
                    del proof["packet_sha256"]
                elif change == "wrong_checksum":
                    proof["packet_sha256"] = "0" * 64
                else:
                    proof["arms"]["B"]["steps"][-1]["stdout"] = "21\n"
                    proof["packet_sha256"] = revision(packet.content(key, run["plan"], proof))
                db.execute("UPDATE fixture_experiments SET receipt=? WHERE request_id=?", (json.dumps(proof), key))
        before = saved_state(service)
        denied = await owner.get(path + "/starter")
        assert denied.status_code == 409 and "content-disposition" not in denied.headers
        assert saved_state(service) == before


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
async def test_owner_request_obeys_window_and_replays_receipt(service, monkeypatch):
    at = datetime(2026, 11, 29, 12, tzinfo=rookies.WAT)
    monkeypatch.setattr(rookies, "now", lambda: at)
    async with client() as http:
        await login(http, service, "scheduler")
        revision = await approve(http, "incomplete")
        submission = {"idempotency_key": "trial", "revision": revision, "priority": "benchmark"}
        response = await http.post("/api/requests", json=submission)
        assert response.status_code == 202
        path = "/api/requests/" + response.json()["request_id"]
        changed = await http.post("/api/requests", json={**submission, "priority": "owner"})
        assert changed.status_code == 409
        unavailable = await http.post(path + "/run")
        assert unavailable.status_code == 409 and "window" in unavailable.json()["detail"]
        at = at.replace(hour=22)
        assert (await http.post(path + "/run")).json()["state"] == "FAILED"
        consent = {"allow_fixture_install": True}
        at = at.replace(hour=7)
        assert (await http.post(path + "/experiment", json=consent)).status_code == 409
        at = at.replace(hour=22)
        proof = (await http.post(path + "/experiment", json=consent)).json()
        assert proof["verdict"] == "VERIFIED_REPAIR"
        at = at.replace(hour=7)
        assert (await http.post(path + "/experiment", json=consent)).json() == proof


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
async def test_fly_studio_rebuild_claim_and_identity_fence(service, tmp_path, monkeypatch):
    studio_id = "sprite-11111111-1111-1111-1111-111111111111"
    studio = {"name": "dayone-test-studio", "id": studio_id, "organization": "test-org",
              "labels": ["role-studio"], "url_settings": {"auth": "sprite"}}
    monkeypatch.setenv("DAY_ONE_STUDIO_ORG", studio["organization"])
    monkeypatch.setenv("DAY_ONE_STUDIO_NAME", studio["name"])
    monkeypatch.setenv("DAY_ONE_STUDIO_ID", studio_id)
    monkeypatch.delenv("DAY_ONE_STUDIO_PYTHON", raising=False)
    guest_home = tmp_path / "guest"
    guest_home.mkdir()
    rebuilds = []
    expect_integrity_failure = True

    def simulated_cli(command, *, stdin=None, timeout):
        assert command[:4] in (["sprite", "api", "-o", "test-org"], ["sprite", "exec", "-o", "test-org"])
        if command[1] == "api":
            assert command[4] == "/sprites/dayone-test-studio"
            return studio
        assert command[4:8] == ["-s", studio["name"], "--stdin", "--no-port-forward"]
        child = subprocess.run([sys.executable, *command[-4:]], input=stdin, capture_output=True, text=True,
                               env={"HOME": str(guest_home)}, check=True, timeout=timeout)
        receipt = json.loads(child.stdout)
        receipt["observations"][-1]["runner"]["system"] = "Linux"
        rebuilds.append(receipt)
        if expect_integrity_failure:
            return {**receipt, "sha256": {"example.py": "0" * 64}}
        return receipt

    monkeypatch.setattr(fly_studio, "cli_json", simulated_cli)
    async with client() as owner, client() as other:
        await login(owner, service, "fly-owner")
        await login(other, service, "second-owner")
        route, run = await run_approved_calculator(owner, "incomplete")
        proof = await owner.post(route + "/experiment", json={"allow_fixture_install": True})
        assert proof.json()["verdict"] == "VERIFIED_REPAIR"
        assert (await owner.post(route + "/handoff")).status_code == 409
        expect_integrity_failure = False
        ready = (await owner.post(route + "/handoff")).json()
        assert ready["state"] == "READY" and ready["environment"] == "fly-owned-fixture"
        assert ready["generation"] == 2 and "workspace" not in ready and len(rebuilds) == 2
        assert ready["receipt"]["work_absorbed"]["resolved_interventions"][0]["action"] == "install-sdk"

        handoff = "/api/handoffs/" + run["request_key"]
        generation = {"generation": ready["generation"]}
        studio["id"] = "sprite-22222222-2222-2222-2222-222222222222"
        assert (await owner.post(handoff + "/claim", json=generation)).status_code == 409
        studio["id"] = studio_id
        assert (await other.post(handoff + "/claim", json=generation)).status_code == 404
        owned = (await owner.post(handoff + "/claim", json=generation)).json()
        assert owned["state"] == "OWNED" and owned["workspace"] == rebuilds[-1]["workspace"]
        marker = Path(owned["workspace"]) / "owner-note.txt"
        marker.write_text("keep my work")
        second_route, _ = await run_approved_calculator(other, "complete")
        assert (await other.post(second_route + "/handoff")).status_code == 409
        assert (await owner.post(route + "/handoff")).json() == owned and len(rebuilds) == 2
        starter = await owner.get(handoff + "/starter")
        with zipfile.ZipFile(io.BytesIO(starter.content)) as archive:
            assert set(archive.namelist()) == {"manifest.json", "day_one_calc.py", "example.py"}
            assert json.loads(archive.read("manifest.json"))["sha256"] == ready["receipt"]["sha256"]
        assert (await owner.post(handoff + "/release", json={**generation, "confirm_release": True})).json()["state"] == "RELEASED"
        successor = (await other.post(second_route + "/handoff")).json()
        assert successor["state"] == "READY" and successor["generation"] == 3
        assert marker.read_text() == "keep my work"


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


@pytest.mark.anyio
async def test_url_review_and_immutable_owner_approval(service, monkeypatch):
    from app.docs_ingestion import fetch

    source = b"<html><script>unrelated()</script><pre>pip install sample</pre></html>"
    calls = []

    async def download(url, hosts):
        calls.append(url)
        return fetch.Snapshot((url,), "text/html", source)

    monkeypatch.setattr(fetch, "fetch", download)
    async with client() as first, client() as second:
        url = "https://docs.example.com/guide"
        body = {
            "url": url, "goal": "Read one sandbox record", "effects": ["local_workspace", "read_sandbox"],
            "execution_hosts": ["api.example.com"], "credential_scope": {
                "host": "api.example.com", "access": "sandbox_read", "resource": "demo-record",
                "expires_at": "2099-01-01T00:00:00Z"},
        }
        assert (await first.post("/api/preflight", json=body)).status_code == 401
        assert not calls
        await login(first, service, "builder")
        await login(second, service, "another")
        draft = (await first.post("/api/preflight", json=body)).json()
        assert draft["plan"]["examples"] == [{"anchor": "block-1", "text": "pip install sample"}]
        assert "pypi.org" in draft["plan"]["candidate_package_hosts"]
        assert draft["plan"]["source_sha256"] == hashlib.sha256(source).hexdigest()
        raw = f"/api/preflights/{draft['review_id']}/source"
        response = await first.get(raw)
        assert response.content == source and response.headers["x-content-type-options"] == "nosniff"
        assert (await second.get(raw)).status_code == 404
        consent = {key: draft[key] for key in ["revision", "review_id"]}
        assert (await second.post("/api/approvals", json=consent)).status_code == 404
        for changes in [{"execution_hosts": ["other.example.com"]}, {"effects": ["download_dependencies"]},
                        {"credential_scope": {"access": "write"}}, {"effects": [], "allow_reviewed_credential": True},
                        {"execution_hosts": [], "allow_reviewed_credential": True}]:
            assert (await first.post("/api/approvals", json={**consent, **changes})).status_code == 422
        broad = (await first.post("/api/approvals", json={**consent, "allow_reviewed_credential": True})).json()
        assert broad["policy"]["credential_scope"]["resource"] == "demo-record"
        narrow = {**consent, "execution_hosts": [], "effects": []}
        results = await asyncio.gather(*(first.post("/api/approvals", json=narrow) for _ in range(3)))
        approval = results[0].json()
        assert all(r.json() == approval for r in results)
        assert approval["policy"]["credential_scope"] is None
        assert approval["revision"] != broad["revision"]
        old_scope = {"revision": broad["revision"], "idempotency_key": "superseded"}
        assert (await first.post("/api/requests", json=old_scope)).status_code == 409
        broad_retry = await first.post("/api/approvals", json={**consent, "allow_reviewed_credential": True})
        assert broad_retry.json()["current"] is False
        request = {"revision": approval["revision"], "idempotency_key": "reviewed"}
        assert (await second.post("/api/requests", json=request)).status_code == 404
        submitted = (await first.post("/api/requests", json=request)).json()
        path = "/api/requests/" + submitted["request_id"]
        assert (await first.post(path + "/run")).json()["state"] == "BLOCKED"
        assert service.run_next() is None
        source = b"<pre>different instructions</pre>"
        changed = (await first.post("/api/preflight", json=body)).json()
        assert changed["review_id"] != draft["review_id"] and changed["revision"] != draft["revision"]
        assert (await first.post("/api/approvals", json=consent)).status_code == 409
        assert (await first.post("/api/requests", json={**request, "idempotency_key": "stale"})).status_code == 409
        assert (await first.post("/api/requests", json=request)).json() == submitted
        registry = (await first.get("/api/targets")).json()
        assert len(registry["seeds"]) == 6 and all(not r["current"] for r in registry["approvals"])
        saved = "/api/approvals/" + approval["revision"]
        assert (await first.get(saved)).json()["plan"] == draft["plan"]
        assert (await second.get(saved)).status_code == 404
        assert (await second.get("/api/targets")).json()["approvals"] == []
        assert len(calls) == 2


@pytest.mark.anyio
async def test_seeded_preflight_and_invalid_inputs(service, monkeypatch):
    from app.docs_ingestion import fetch

    async def download(url, hosts):
        return fetch.Snapshot((url,), "text/markdown", b"# Setup\n\n1. Example\n\n   > ```py\n   > print('test')\n   > ```\n")

    monkeypatch.setattr(fetch, "fetch", download)
    async with client() as http:
        await login(http, service, "reviewer")
        for body in [{"url": "https://docs.example.com/"}, {"target_id": "ollama", "url": "https://docs.example.com/"},
                     {"target_id": "box", "effects": ["external_write"]},
                     {"target_id": "box", "credential_scope": {"token": "placeholder"}}]:
            assert (await http.post("/api/preflight", json=body)).status_code == 422
        seeds = (await http.get("/api/targets")).json()["seeds"]
        assert {s["id"] for s in seeds} == {"apify", "box", "fly", "ollama", "pinecone", "typesafe"}
        for seed in seeds:
            result = (await http.post("/api/preflight", json={"target_id": seed["id"]})).json()
            assert result["plan"]["source_url"] == seed["url"]
            assert result["plan"]["examples"] == [{"anchor": "block-1", "text": "print('test')\n"}]
        assert (await http.post("/api/preflight", json={"target_id": "unknown"})).status_code == 404


@pytest.mark.anyio
async def test_slow_fetch_cannot_replace_newer_review(service, monkeypatch):
    from app.docs_ingestion import fetch

    started, resume = asyncio.Event(), asyncio.Event()

    async def download(url, hosts):
        if not started.is_set():
            started.set()
            await resume.wait()
            return fetch.Snapshot((url,), "text/plain", b"older response")
        return fetch.Snapshot((url,), "text/plain", b"newer response")

    monkeypatch.setattr(fetch, "fetch", download)
    async with client() as http:
        await login(http, service, "concurrent")
        older = asyncio.create_task(http.post("/api/preflight", json={"target_id": "box"}))
        await asyncio.wait_for(started.wait(), 5)
        try:
            newer = await http.post("/api/preflight", json={"target_id": "box"})
        finally:
            resume.set()
        assert (await older).status_code == 409
        assert newer.status_code == 200
        current = newer.json()
        stale_digest = {"revision": "0" * 64, "review_id": current["review_id"]}
        assert (await http.post("/api/approvals", json=stale_digest)).status_code == 409
        assert (await http.post("/api/approvals", json={**stale_digest, "revision": current["revision"]})).status_code == 200


@pytest.mark.anyio
async def test_scope_expiry_requires_new_approval(service, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from app.docs_ingestion import fetch, review

    async def download(url, hosts):
        return fetch.Snapshot((url,), "text/plain", b"Review this example.")

    monkeypatch.setattr(fetch, "fetch", download)
    starts = datetime.now(UTC)
    expires = starts + timedelta(minutes=5)
    body = {"target_id": "box", "execution_hosts": ["api.box.com"], "effects": ["read_sandbox"],
            "credential_scope": {"host": "api.box.com", "resource": "sandbox-folder", "access": "sandbox_read",
                                 "expires_at": expires.isoformat()}}
    async with client() as http:
        await login(http, service, "expiry")
        draft = (await http.post("/api/preflight", json=body)).json()
        consent = {"review_id": draft["review_id"], "revision": draft["revision"], "allow_reviewed_credential": True}
        approval = (await http.post("/api/approvals", json=consent)).json()

        class Later(datetime):
            @classmethod
            def now(cls, tz=None):
                return expires + timedelta(seconds=1)

        monkeypatch.setattr(review, "datetime", Later)
        assert (await http.post("/api/approvals", json=consent)).status_code == 422
        assert (await http.post("/api/requests", json={
            "revision": approval["revision"], "idempotency_key": "expired"})).status_code == 409


@pytest.mark.anyio
async def test_optional_url_watch_saves_atomically_and_retries_preserve_pause(service, monkeypatch):
    from app import url_watch, watch
    from app.docs_ingestion import fetch

    async def download(url, hosts):
        return fetch.Snapshot((url,), "text/plain", b"Read an example.")

    monkeypatch.setattr(fetch, "fetch", download)
    async with client() as http:
        await login(http, service, "builder")
        draft = (await http.post("/api/preflight", json={
            "url": "https://docs.example.com/tutorial", "goal": "Read my first record",
        })).json()
        approved = (await http.post("/api/approvals", json={k: draft[k] for k in ("revision", "review_id")})).json()
        body = {"revision": approved["revision"], "idempotency_key": "watch-draft", "watch_source": True}
        enroll = url_watch.subscribe_in

        def interrupted(*args):
            enroll(*args)
            raise watch.WatchUnavailable("Enrollment interrupted")

        with monkeypatch.context() as m:
            m.setattr(url_watch, "subscribe_in", interrupted)
            assert (await http.post("/api/requests", json=body)).status_code == 503
        with closing(service.connect()) as db:
            for table in ("owner_requests", "requests", "url_watches", "events"):
                assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        requests = await asyncio.gather(*(http.post("/api/requests", json=body) for _ in range(2)))
        assert all(response.status_code == 202 for response in requests)
        assert requests[0].json() == requests[1].json()
        key = requests[0].json()["request_id"]
        events = (await http.get("/api/requests/" + key)).json()["events"]
        assert [event["kind"] for event in events] == ["blocked", "source_watch_enrolled"]
        watch_path = "/api/url-watch/" + events[-1]["payload"]["watch_id"]
        assert (await http.get(watch_path)).json()["enabled"]
        assert (await http.delete(watch_path)).status_code == 200
        assert (await http.post("/api/requests", json=body)).json() == requests[0].json()
        assert (await http.get(watch_path)).json()["enabled"] is False
        assert (await http.post("/api/requests", json={**body, "watch_source": False})).status_code == 409
        queue = (await http.get("/app")).text
        assert "Read my first record" in queue and draft["plan"]["source_url"] in queue
