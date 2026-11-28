import asyncio
import base64
import json
from contextlib import closing

import httpx
import pytest

from app.main import app
from app.orchestrator.fixture import encode, revision

ORIGIN = "https://dayone.test"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def clients(tmp_path, monkeypatch, anyio_backend):
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "owner.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", ORIGIN)

    def client():
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN})

    async with app.router.lifespan_context(app), client() as owner, client() as other, client() as visitor:
        for name, http in [("owner-with-private-name", owner), ("second-private-owner", other)]:
            token = app.state.owners.create_owner(name)
            assert (await http.post("/api/session", headers={"Authorization": "Bearer " + token})).status_code == 204
        yield owner, other, visitor, app.state.owners


async def request(owner, guide="incomplete"):
    body = {"guide": guide}
    body["revision"] = (await owner.post("/api/preflight", json=body)).json()["revision"]
    assert (await owner.post("/api/approvals", json=body)).status_code == 200
    key = (await owner.post("/api/requests", json={"revision": body["revision"], "idempotency_key": "trial"})).json()["request_id"]
    return key, "/api/requests/" + key


def consent(preview):
    return {"approve_publication": True, "preview_id": preview["preview_id"], "digest": preview["digest"]}


@pytest.mark.anyio
async def test_private_preview_review_and_public_revocation(clients):
    owner, other, visitor, store = clients
    key, route = await request(owner)
    path = route + "/publication-preview"
    assert (await owner.post(path)).status_code == 409
    assert (await owner.post(route + "/run")).json()["state"] == "FAILED"
    canary = "<private-owner-canary>"
    encoded = base64.b64encode(canary.encode()).decode()
    with closing(store.connect()) as db, db:
        row = db.execute("SELECT seq,payload FROM events WHERE request_key=? AND kind='step'", (key,)).fetchone()
        db.execute("UPDATE events SET payload=? WHERE seq=?", (encode({**json.loads(row["payload"]),
                   "terminal": [canary, encoded], "internal_endpoint": "https://private.invalid"}), row["seq"]))
    assert (await visitor.post(path)).status_code == 401
    assert (await other.post(path)).status_code == 404
    assert (await visitor.get("/r/" + key)).status_code == 404
    first = (await owner.post(path)).json()
    assert (await owner.post(path)).json() == first
    assert first["publication"] is None and first["digest"] == revision(first["projection"])
    assert first["projection"]["baseline"]["status"] == "FAIL"
    assert first["projection"]["experiment"] is None
    for body in [{**consent(first), "digest": "0" * 64}, {**consent(first), "approve_publication": False},
                 {**consent(first), "approve_publication": 1},
                 {**consent(first), "text": "unreviewed"}, {"preview_id": first["preview_id"], "digest": first["digest"]}]:
        assert (await owner.post("/api/publications", json=body)).status_code in {409, 422}
    assert (await other.post("/api/publications", json=consent(first))).status_code == 404
    assert (await visitor.post("/api/publications", json=consent(first))).status_code == 401

    responses = await asyncio.gather(*(owner.post("/api/publications", json=consent(first)) for _ in range(4)))
    assert all(r.status_code == 200 and r.json() == responses[0].json() for r in responses)
    original = responses[0].json()
    assert original["slug"] not in {key, first["preview_id"], first["digest"]}
    public = await visitor.get(original["path"])
    assert public.status_code == 200 and public.headers["cache-control"] == "no-store"
    assert "could not import the bundled SDK" in public.text
    for private in (key, first["preview_id"], canary, encoded, "terminal", "private.invalid", "owner-with-private-name"):
        assert private not in public.text and private not in json.dumps(first["projection"])
    assert (await visitor.get(original["path"] + "/artifact/source")).status_code == 404

    proof = (await owner.post(route + "/experiment", json={"allow_fixture_install": True})).json()
    assert proof["verdict"] == "VERIFIED_REPAIR"
    assert (await owner.post("/api/publications", json=consent(first))).status_code == 409
    assert (await visitor.get(original["path"])).text == public.text
    second = (await owner.post(path)).json()
    assert second["preview_id"] != first["preview_id"] and second["digest"] != first["digest"]
    assert second["publication"] == original
    approval = await owner.post("/api/publications", json=consent(second))
    assert approval.status_code == 200
    published = approval.json()
    assert published["slug"] != original["slug"]
    assert (await visitor.get(original["path"])).status_code == 404
    second_html = (await visitor.get(published["path"])).text
    assert "Owned calculator rule" in second_html and "B · PASS" in second_html
    assert canary not in second_html and key not in second_html
    assert (await owner.delete("/api/publications/" + original["slug"])).status_code == 204
    assert (await visitor.get(published["path"])).status_code == 200
    revoke = "/api/publications/" + published["slug"]
    assert (await visitor.delete(revoke)).status_code == 401
    assert (await other.delete(revoke)).status_code == 404
    assert (await owner.delete(revoke)).status_code == (await owner.delete(revoke)).status_code == 204
    revoked = await visitor.get(published["path"])
    assert revoked.status_code == 404 and revoked.headers["cache-control"] == "no-store"
    assert (await owner.post("/api/publications", json=consent(second))).status_code == 409
    rereview = (await owner.post(path)).json()
    assert rereview["digest"] == second["digest"] and rereview["preview_id"] != second["preview_id"]
    assert (await owner.post("/api/publications", json=consent(second))).status_code == 409
    assert (await owner.post("/api/publications", json=consent(rereview))).json()["slug"] != published["slug"]


@pytest.mark.anyio
async def test_stale_private_evidence_needs_fresh_preview_even_with_same_visible_fields(clients):
    owner, _, visitor, store = clients
    key, route = await request(owner, "complete")
    assert (await owner.post(route + "/run")).json()["state"] == "PASSED"
    first = (await owner.post(route + "/publication-preview")).json()
    with closing(store.connect()) as db, db:
        db.execute("UPDATE events SET payload=json_set(payload,'$.internal_note','private') WHERE request_key=? AND kind='started'",
                   (key,))
    assert (await owner.post("/api/publications", json=consent(first))).status_code == 409
    second = (await owner.post(route + "/publication-preview")).json()
    assert second["digest"] == first["digest"] and second["preview_id"] != first["preview_id"]
    response = await owner.post("/api/publications", json=consent(second))
    assert response.status_code == 200
    path = response.json()["path"]
    assert "The calculation returned 42" in (await visitor.get(path)).text
    with closing(store.connect()) as db, db:
        db.execute("UPDATE publication_previews SET projection=? WHERE id=?", ('"broken', second["preview_id"]))
    assert (await visitor.get(path)).status_code == 404


@pytest.mark.anyio
async def test_inconsistent_result_and_source_are_ineligible(clients):
    owner, _, _, store = clients
    key, route = await request(owner, "complete")
    await owner.post(route + "/run")
    with closing(store.connect()) as db, db:
        db.execute("UPDATE events SET payload=json_set(payload,'$.stdout','21') WHERE request_key=? AND kind='step' "
                   "AND json_extract(payload,'$.step')='calculate'", (key,))
    assert (await owner.post(route + "/publication-preview")).status_code == 409
    with closing(store.connect()) as db, db:
        db.execute("UPDATE requests SET guide=? WHERE request_key=?", ("https://example.com", key))
    assert (await owner.post(route + "/publication-preview")).status_code == 409
