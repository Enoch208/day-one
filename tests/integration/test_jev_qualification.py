import json
import shutil
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from app import qualify_jev
from app.main import app
from app.orchestrator import fixture
from app.verifier import judgment_jev
from scripts import mentor_bundle

ORIGIN = "https://jev-qualification.test"


def test_qualification_entry_point_runs_with_only_release_files(tmp_path):
    root = Path(mentor_bundle.__file__).resolve().parents[1]
    for name in (*mentor_bundle.RELEASE_FILES, *mentor_bundle.URL_WATCH_FILES):
        dest = tmp_path / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, dest)
    result = subprocess.run([sys.executable, "-m", "app.qualify_jev", "--help"], cwd=tmp_path,
                            capture_output=True, text=True, timeout=10, check=True, env={})
    assert "--allow-jev-call" in result.stdout and "--request-key" in result.stdout


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def mentor(tmp_path, monkeypatch, anyio_backend):
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "mentor.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", ORIGIN)
    monkeypatch.setenv("DAY_ONE_JEV_CONNECTION_ID", "simulated")
    monkeypatch.delenv("DAY_ONE_JEV_API_KEY", raising=False)
    monkeypatch.setattr(fixture.platform, "system", lambda: "Linux")
    calls = []
    routes = []
    envelope = {"model": "jev-simulated", "usage": {"input_tokens": 30, "output_tokens": 12}, "answers": {
        "fault": {"type": "choice", "choice": "UNKNOWN", "confidence": 1,
                  "probabilities": {name: int(name == "UNKNOWN") for name in judgment_jev.FAULTS}},
        "severity": {"type": "score", "score": 1, "confidence": .5,
                     "legend": {str(i): value for i, value in enumerate(judgment_jev.LEVELS)},
                     "probabilities": {str(i): int(i == 1) for i in range(5)}},
        "success": {"type": "noul", "noul": .01}, "newcomer": {"type": "noul", "noul": .95},
        "hand_hold": {"type": "noul", "noul": .05},
    }}

    def reply(transport, request):
        calls.append(request)
        assert request.url.host == "api.sprites.dev" and "Authorization" not in request.headers
        return httpx.Response(200, json=envelope)

    async def capture_route(request):
        routes.append((request.method, request.url.path))

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", reply)
    async with app.router.lifespan_context(app):
        store = app.state.owners
        credential = store.create_owner("jev-owner")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN,
                                     headers={"Origin": ORIGIN}, event_hooks={"request": [capture_route]}) as http:
            async def run(**kwargs):
                return await qualify_jev.qualify(http, credential, "jev-test", **{"allow_jev_call": True, **kwargs})
            yield run, store, calls, routes, envelope


@pytest.mark.anyio
async def test_qualification_reuses_one_native_call_and_preserves_independent_oracle(mentor):
    run, store, calls, routes, _ = mentor
    result = await run()
    assert result["verdict"] == "VERIFIED_FLY_JEV_JUDGMENT" and result["transport"] == "fly-typesafe"
    assert result["oracle"] == "PASS" and result["assessment"]["success"] == "ORACLE_PASS"
    assert result["answers"]["success"] == {"p_yes": .01} and set(result["answers"]) == set(judgment_jev.QUESTIONS)
    assert result["sha256"] == fixture.revision({k: v for k, v in result.items() if k != "sha256"})
    assert result["repeated_post_and_get_match"]
    assert [method for method, path in routes if path.endswith("/judgment")] == ["GET", "POST", "POST", "GET"]
    routes.clear()
    async with app.router.lifespan_context(app):
        assert await run() == result
    assert len(calls) == 1 and not any(path.endswith("/run") for _, path in routes)
    assert result["input_sha256"] == fixture.revision(json.loads(calls[0].content))
    with closing(store.connect()) as db:
        assert db.execute("SELECT count(*) FROM jev_assessments").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM connector_dispatches").fetchone()[0] == 0


@pytest.mark.anyio
async def test_consent_required_before_owner_api(mentor):
    run, _, calls, routes, _ = mentor
    assert (await run(allow_jev_call=False))["reason"] == "explicit_jev_consent_required"
    assert calls == routes == []


@pytest.mark.anyio
async def test_gateway_payment_required_stays_inconclusive_across_retries(mentor, monkeypatch):
    run, store, _, _, _ = mentor
    attempts = []

    def no_credit(transport, request):
        attempts.append(request)
        return httpx.Response(402)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", no_credit)
    first = await run()
    assert first["verdict"] == "INCONCLUSIVE" and first["reason"] == "provider_payment_required" and first["provider_http_status"] == 402
    assert await run() == first and len(attempts) == 1
    with closing(store.connect()) as db:
        provider = json.loads(db.execute("SELECT result FROM jev_assessments").fetchone()[0])
    assert provider["http_status"] == 402 and "answers" not in provider


@pytest.mark.anyio
async def test_lost_owner_response_recovers_only_the_persisted_judgment(mentor, monkeypatch):
    run, _, calls, _, _ = mentor
    original = httpx.AsyncClient.request
    lost = []

    async def drop_first_response(client, method, url, **kwargs):
        response = await original(client, method, url, **kwargs)
        if method == "POST" and url.endswith("/judgment") and not lost:
            lost.append(response.status_code)
            raise httpx.ReadTimeout("simulated lost response")
        return response

    monkeypatch.setattr(httpx.AsyncClient, "request", drop_first_response)
    assert (await run())["verdict"] == "VERIFIED_FLY_JEV_JUDGMENT"
    assert lost == [200] and len(calls) == 1


@pytest.mark.anyio
async def test_missing_db_prevents_judgment_dispatch(mentor, tmp_path):
    run, _, calls, routes, _ = mentor
    missing = tmp_path / "missing.db"
    assert (await run(db_path=missing))["verdict"] == "INCONCLUSIVE" and not missing.exists()
    assert not calls and not any(path.endswith("/judgment") for _, path in routes)


@pytest.mark.anyio
async def test_fewer_applicable_darwin_questions_prevent_dispatch(mentor, monkeypatch):
    run, _, calls, routes, _ = mentor
    monkeypatch.setattr(fixture.platform, "system", lambda: "Darwin")
    assert (await run())["reason"] == "five_applicable_linux_questions_required"
    assert not calls and not any(path.endswith("/judgment") for _, path in routes)


@pytest.mark.anyio
@pytest.mark.parametrize("state", ["direct_only", "invalid_reply", "missing", "interrupted", "unsealed", "wrong_type", "changed_proof"])
async def test_incomplete_or_changed_judgment_never_qualifies(mentor, state, monkeypatch):
    run, store, calls, _, envelope = mentor
    if state in {"direct_only", "missing"}:
        monkeypatch.delenv("DAY_ONE_JEV_CONNECTION_ID")
        if state == "direct_only":
            monkeypatch.setenv("DAY_ONE_JEV_API_KEY", "unused")
    elif state == "invalid_reply":
        del envelope["answers"]["newcomer"]
    else:
        initial = await run()
        assert initial["verdict"] == "VERIFIED_FLY_JEV_JUDGMENT"
        with closing(store.connect()) as db, db:
            if state == "interrupted":
                db.execute("UPDATE jev_assessments SET result=NULL")
            elif state == "changed_proof":
                db.execute("UPDATE jev_assessments SET proof_sha256=?", ("0" * 64,))
            else:
                provider = json.loads(db.execute("SELECT result FROM jev_assessments").fetchone()[0])
                provider.pop("receipt_sha256")
                if state == "wrong_type":
                    provider["answers"]["success"]["p_yes"] = True
                    provider["receipt_sha256"] = fixture.revision({
                        "request_id": initial["request_id"], "proof_sha256": initial["proof_sha256"], "provider": provider})
                db.execute("UPDATE jev_assessments SET result=?", (json.dumps(provider),))
    result = await run()
    assert result["verdict"] == "INCONCLUSIVE"
    assert len(calls) == (0 if state in {"direct_only", "missing"} else 1)
    assert "answers" not in result
