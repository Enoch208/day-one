import hashlib
import json
from contextlib import closing

import httpx
import pytest

from app import board
from app.auth import OwnerStore
from app.docs_ingestion import fetch, review
from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_official_evidence_board_is_owner_scoped_and_current(tmp_path, monkeypatch):
    origin = "https://dayone.test"
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "board.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", origin)
    payload = [b"<html><pre>sample owner-private-text</pre></html>"]
    async def source(url, hosts):
        return fetch.Snapshot((url,), "text/html", payload[0])
    monkeypatch.setattr(fetch, "fetch", source)

    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=origin, headers={"origin": origin},
    ) as client:
        store = app.state.owners
        assert (await client.get("/api/board")).status_code == 401
        tokens = {name: store.create_owner(name) for name in ["first", "second"]}
        async def login(name):
            assert (await client.post("/api/session", headers={"Authorization": "Bearer " + tokens[name]})).status_code == 204
        await login("first")
        initial = (await client.get("/api/board")).json()
        assert [row["id"] for row in initial["targets"]] == ["apify", "box", "fly", "ollama", "pinecone", "typesafe"]
        assert initial["summary"] == {"targets": 6, "sources_fetched": 0, "current_approvals": 0,
                                      "blocked_requests": 0, "executed_goals": 0}
        assert all(row["next_action"] == "PREFLIGHT_SOURCE" and row["qualification"] for row in initial["targets"])
        receipt_ids = []
        for seed in review.SEEDS.values():
            preflight = (await client.post("/api/preflight", json={"target_id": seed["id"]})).json()
            approval = (await client.post("/api/approvals", json={
                "review_id": preflight["review_id"], "revision": preflight["revision"],
            })).json()
            key = (await client.post("/api/requests", json={"revision": approval["revision"],
                                   "idempotency_key": seed["id"]})).json()["request_id"]
            receipt_ids.append(key)
        snapshot = await client.get("/api/board")
        assert snapshot.headers["cache-control"] == "no-store"
        assert "owner-private-text" not in snapshot.text
        full = snapshot.json()
        assert full["summary"] == {"targets": 6, "sources_fetched": 6, "current_approvals": 6,
                                   "blocked_requests": 6, "executed_goals": 0}
        for row, key in zip(full["targets"], receipt_ids, strict=True):
            assert row["source"]["sha256"] == hashlib.sha256(payload[0]).hexdigest()
            assert row["next_action"] == "QUALIFY_RUNNER_AND_GOAL"
            assert row["requests"]["latest_blocked"]["request_id"] == key
            assert row["goal_execution"] == {"state": "NOT_RUN", "receipt": None}
        assert board.board(OwnerStore(store.path), "first") == full
        await client.delete("/api/session")
        await login("second")
        assert (await client.get("/api/board")).json() == initial
        assert (await client.get("/api/requests/" + receipt_ids[0])).status_code == 404
        await client.delete("/api/session")
        await login("first")
        payload[0] = b"<html>second revision</html>"
        await client.post("/api/preflight", json={"target_id": "apify"})
        changed = (await client.get("/api/board")).json()
        assert changed["summary"]["current_approvals"] == 5
        assert changed["targets"][0]["next_action"] == "REVIEW_APPROVAL"
        assert changed["targets"][0]["requests"]["latest_blocked"]["request_id"] == receipt_ids[0]

        other_goal = (await client.post("/api/preflight", json={"target_id": "apify", "goal": "Another goal"})).json()
        custom = (await client.post("/api/approvals", json={
            "review_id": other_goal["review_id"], "revision": other_goal["revision"],
        })).json()
        await client.post("/api/requests", json={"revision": custom["revision"], "idempotency_key": "alternate"})
        latest = (await client.get("/api/board")).json()["targets"][0]
        assert latest["next_action"] == "PREFLIGHT_OFFICIAL_GOAL"
        assert latest["requests"]["blocked"] == 1 and latest["approval"] is None
        assert latest["source"]["matches_official_goal"] is False


@pytest.mark.anyio
async def test_blocked_receipt_requires_current_approval_and_unexpired_scope(tmp_path, monkeypatch):
    origin = "https://dayone.test"
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "board.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", origin)
    async def source(url, hosts):
        return fetch.Snapshot((url,), "text/html", b"<html>quickstart</html>")
    monkeypatch.setattr(fetch, "fetch", source)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=origin, headers={"origin": origin},
    ) as client:
        store = app.state.owners
        token = store.create_owner("owner")
        await client.post("/api/session", headers={"Authorization": "Bearer " + token})
        draft = (await client.post("/api/preflight", json={
            "target_id": "box", "execution_hosts": ["api.example.com"], "effects": ["read_sandbox"],
            "credential_scope": {"host": "api.example.com", "access": "sandbox_read", "resource": "private-folder",
                                 "expires_at": "2099-01-01T00:00:00Z"},
        })).json()
        consent = {"review_id": draft["review_id"], "revision": draft["revision"]}
        old = (await client.post("/api/approvals", json=consent)).json()
        await client.post("/api/requests", json={"revision": old["revision"], "idempotency_key": "old"})
        grant = (await client.post("/api/approvals", json={**consent, "allow_reviewed_credential": True})).json()
        current = (await client.get("/api/board")).json()["targets"][1]
        assert current["approval"]["revision"] == grant["revision"] and current["next_action"] == "RECORD_REQUEST"
        assert current["approval"]["credential_scope"] == "approved"
        assert "private-folder" not in json.dumps(current)
        with closing(store.connect()) as db, db:
            db.execute("""UPDATE url_approvals SET policy=json_set(policy,'$.credential_scope.expires_at',?)
                          WHERE owner=? AND digest=?""", ("2000-01-01T00:00:00Z", "owner", grant["revision"]))
        expired = (await client.get("/api/board")).json()
        assert expired["targets"][1]["next_action"] == "RENEW_SCOPE" and expired["summary"]["current_approvals"] == 0


def test_live_qualification_is_bound_to_the_registered_goal(tmp_path, monkeypatch):
    store = OwnerStore(tmp_path / "board.db")
    store.create_owner("owner")
    report = board.board(store, "owner")
    assert report["live_qualification"] == {"measured_on": "2026-11-29", "passed": 6}
    assert report["summary"]["executed_goals"] == 0
    evidence = {row["id"]: row["live_qualification"] for row in report["targets"]}
    assert {target for target, row in evidence.items() if row["state"] == "PASS"} == {
        "apify", "box", "fly", "ollama", "pinecone", "typesafe",
    }
    assert evidence["fly"]["revocation"] == {"kind": "test_key", "http_status": 401}
    for target in ("apify", "box", "ollama", "pinecone", "typesafe"):
        assert evidence[target]["revocation"] == {"kind": "connector_grant", "http_status": 403}
    apify = evidence["apify"]["checks"]
    assert apify["item_count"] == 1 and apify["dataset_read_http_status"] == 200
    assert apify["anonymous_read_http_status"] == apify["account_listing_http_status"] == 403
    assert apify["before_grant_http_status"] == apify["other_gateway_path_http_status"] == 403
    pinecone = evidence["pinecone"]["checks"]
    assert (pinecone["upserted"], pinecone["exact_source_matches"], pinecone["matched_score"]) == (2, 1, 1.0)
    assert pinecone["unrelated_source_matches"] == pinecone["empty_namespace_matches"] == 0
    assert pinecone["before_grant_http_status"] == pinecone["unapproved_gateway_path_http_status"] == 403
    box = evidence["box"]["checks"]
    assert box["folder_metadata_matched"] and box["readback_matched"] and box["upload_sha1_matched"]
    assert box["upload_http_status"] == 201 and box["archived_bytes"] == 75
    assert box["before_grant_http_status"] == box["unapproved_gateway_path_http_status"] == 403
    assert box["upload_after_withdrawal_http_status"] == box["download_after_withdrawal_http_status"] == 403
    assert box["developer_token_after_revocation_http_status"] == 401

    monkeypatch.setitem(review.SEEDS, "fly", {**review.SEEDS["fly"], "goal": "Run a different check."})
    changed = board.board(store, "owner")
    assert changed["live_qualification"]["passed"] == 5
    assert next(row for row in changed["targets"] if row["id"] == "fly")["live_qualification"] is None
