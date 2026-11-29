import asyncio
import json
from contextlib import closing

import httpx
import pytest

from app import qualify_connector as operator
from app.main import app
from app.orchestrator import fixture
from app.verifier import packet, replay

ORIGIN = "https://qualification.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def mentor(tmp_path, monkeypatch, anyio_backend):
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "mentor.sqlite3"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", ORIGIN)
    monkeypatch.setenv("DAY_ONE_OLLAMA_CONNECTION_ID", "simulated")
    monkeypatch.setenv("DAY_ONE_OLLAMA_MODEL", "simulated-model")
    calls = []
    routes = []

    def simulated_gateway(transport, request):
        calls.append(request)
        decision = {"action": "insert_before", "anchor": "calculate", "step": "install-sdk"}
        return httpx.Response(200, json={"model": "simulated-model", "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(decision)}}
        ]})

    async def record_route(request):
        routes.append((request.method, request.url.path))

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", simulated_gateway)
    async with app.router.lifespan_context(app):
        store = app.state.owners
        credential = store.create_owner("connector-qualification")
        def client():
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN},
                                     event_hooks={"request": [record_route]})
        yield store, credential, client, routes, calls


@pytest.mark.anyio
async def test_concurrent_operator_then_restart_reuses_baseline_and_dispatch(mentor, monkeypatch):
    store, credential, client, routes, calls = mentor
    fresh_runs = []
    real_replay = replay.replay

    def record_replay(document, digest):
        evidence = real_replay(document, digest)
        assert {arm["arm_id"] for arm in evidence["arms"].values()}.isdisjoint(
            arm["arm_id"] for arm in document["arms"].values())
        fresh_runs.append(evidence["verdict"])
        return evidence

    monkeypatch.setattr(replay, "replay", record_replay)
    async with client() as first, client() as second:
        a, b = await asyncio.gather(operator.qualify(first, credential, "race"), operator.qualify(second, credential, "race"))
    assert a == b and a["qualification"]["verdict"] == "VERIFIED_NATIVE_REPAIR"
    assert a["qualification"]["replay_arms"] == {"A": "FAIL", "A-prime": "FAIL", "X": "PASS", "B": "PASS"}
    key = a["request_id"]
    with closing(store.connect()) as db:
        assert db.execute("SELECT attempt FROM requests WHERE request_key=?", (key,)).fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM connector_dispatches WHERE request_id=?", (key,)).fetchone()[0] == 1
    routes.clear()
    async with app.router.lifespan_context(app), client() as restarted:
        assert await operator.qualify(restarted, credential, "race") == a
    assert all(not path.endswith(("/run", "/experiment")) for _, path in routes)
    assert len(calls) == 1 and fresh_runs == ["VERIFIED_REPAIR"] * 3


@pytest.mark.anyio
@pytest.mark.parametrize("gap,reason", [
    ("dispatch", "native_dispatch_unproven"), ("seal", "native_receipt_checksum_mismatch"),
    ("fixture", "saved_experiment_is_not_native"), ("stop", "native_dispatch_unproven"),
    ("source", "native_provider_evidence_mismatch"), ("input", "native_provider_evidence_mismatch"),
    ("schema", "native_provider_evidence_mismatch"), ("packet", "packet_integrity_or_replay_failed"),
    ("reservation", "experiment_reservation_unproven"), ("interrupted", "connector_dispatch_without_receipt"),
])
async def test_saved_results_require_matching_native_evidence(mentor, gap, reason):
    store, credential, client, routes, calls = mentor
    async with client() as http:
        first = await operator.qualify(http, credential, "saved")
        key, proof = first["request_id"], first["experiment"]
        with closing(store.connect()) as db, db:
            if gap == "interrupted":
                db.execute("DELETE FROM fixture_experiments WHERE request_id=?", (key,))
            elif gap == "dispatch":
                db.execute("DELETE FROM connector_dispatches WHERE request_id=?", (key,))
            elif gap == "reservation":
                db.execute("UPDATE rookie_reservations SET state='INTERRUPTED' WHERE request_key=? AND phase='experiment'", (key,))
            else:
                proof.pop("native_receipt_sha256")
                if gap == "fixture":
                    proof["repair_mode"] = "fixture"
                elif gap == "source":
                    proof["proposal"]["source"] = "owned-calculator-rule-v1"
                elif gap == "input":
                    proof["connector"]["input_sha256"] = "1" * 64
                elif gap == "schema":
                    proof["connector"]["comparison_controls"]["action_schema_sha256"] = "2" * 64
                elif gap == "stop":
                    proof["connector"]["decision"] = {"action": "stop"}
                proof["packet_sha256"] = fixture.revision(packet.content(key, fixture.preview("incomplete"), proof))
                if gap == "packet":
                    proof["packet_sha256"] = "3" * 64
                proof["native_receipt_sha256"] = "4" * 64 if gap == "seal" else fixture.revision({"request_id": key, "receipt": proof})
                db.execute("UPDATE fixture_experiments SET receipt=? WHERE request_id=?", (json.dumps(proof), key))
        routes.clear()
        result = await operator.qualify(http, credential, "saved")
    assert result["qualification"]["verdict"] == "INCONCLUSIVE" and result["qualification"]["reason"] == reason
    assert not any(path.endswith("/run") for _, path in routes) and len(calls) == 1


@pytest.mark.anyio
async def test_missing_evidence_database_prevents_provider_call_and_file_creation(mentor, tmp_path):
    _, credential, client, routes, calls = mentor
    missing = tmp_path / "unknown.sqlite3"
    async with client() as http:
        result = await operator.qualify(http, credential, "missing", db_path=missing)
    assert result["qualification"] == {"verdict": "INCONCLUSIVE", "reason": "evidence_database_unavailable"}
    assert not missing.exists() and not calls and not any(path.endswith("/experiment") for _, path in routes)


@pytest.mark.anyio
async def test_recorded_failure_without_approved_diagnostic_cannot_dispatch(mentor, tmp_path):
    store, credential, client, routes, calls = mentor
    async with client() as http:
        baseline = await operator.qualify(http, credential, "baseline", db_path=tmp_path / "missing.db")
        key = baseline["request_id"]
        with closing(store.connect()) as db, db:
            step = json.loads(db.execute("SELECT payload FROM events WHERE request_key=? AND kind='step'", (key,)).fetchone()[0])
            step["diagnostic"] = "different failure"
            db.execute("UPDATE events SET payload=? WHERE request_key=? AND kind='step'", (json.dumps(step), key))
        routes.clear()
        result = await operator.qualify(http, credential, "baseline")
    assert result["qualification"] == {"verdict": "INCONCLUSIVE", "reason": "expected_baseline_missing"}
    assert not calls and not any(path.endswith(("/experiment", "/run")) for _, path in routes)


@pytest.mark.anyio
async def test_stale_receipt_returned_for_different_request_is_excluded(mentor):
    store, credential, client, _, _ = mentor
    async with client() as http:
        first = await operator.qualify(http, credential, "first")
        second = await operator.qualify(http, credential, "second")
    result = operator.verify_native(store.path, second["request_id"], first["experiment"])
    assert result == {"verdict": "INCONCLUSIVE", "reason": "returned_receipt_differs_from_database"}


@pytest.mark.anyio
async def test_failed_independent_replay_overrides_recorded_verdict(mentor, monkeypatch):
    _, credential, client, _, calls = mentor
    monkeypatch.setattr(replay, "replay", lambda *args: {"verdict": "CONDITIONAL_REPAIR"})
    async with client() as http:
        result = await operator.qualify(http, credential, "replay")
    assert result["experiment"]["verdict"] == "VERIFIED_REPAIR" and len(calls) == 1
    assert result["qualification"] == {"verdict": "INCONCLUSIVE", "reason": "independent_replay_failed"}


@pytest.mark.anyio
@pytest.mark.parametrize("completed", [True, False])
async def test_lost_response_uses_only_durable_result(mentor, monkeypatch, completed):
    _, credential, client, _, calls = mentor
    async with client() as http:
        real_post = http.post
        submissions = []

        async def lose_response(path, **kwargs):
            if path.endswith("/experiment"):
                submissions.append(path)
                if completed:
                    await real_post(path, **kwargs)
                raise httpx.ReadTimeout("lost response")
            return await real_post(path, **kwargs)

        monkeypatch.setattr(http, "post", lose_response)
        result = await operator.qualify(http, credential, "timeout")
        assert len(submissions) == 1 and len(calls) == int(completed)
        if completed:
            assert result["qualification"]["verdict"] == "VERIFIED_NATIVE_REPAIR"
        else:
            assert result["qualification"] == {"verdict": "INCONCLUSIVE", "reason": "experiment_response_unavailable"}
        monkeypatch.setattr(http, "post", real_post)
        assert (await operator.qualify(http, credential, "timeout"))["qualification"]["verdict"] == "VERIFIED_NATIVE_REPAIR"
        assert len(calls) == 1
