from xml.etree import ElementTree

import httpx
import pytest

from app.main import app
from app.orchestrator.fixture import PROFILE


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("guide,outcome", [("complete", "Baseline passed"), ("incomplete", "Baseline failed")])
async def test_badge_and_card_follow_the_approved_fixture_version(tmp_path, monkeypatch, guide, outcome):
    origin = "https://dayone.test"
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "art.db"))
    monkeypatch.setenv("DAY_ONE_ORIGIN", origin)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=origin, headers={"origin": origin},
    ) as owner, httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=origin) as visitor:
        token = app.state.owners.create_owner("private-art-owner")
        await owner.post("/api/session", headers={"Authorization": "Bearer " + token})
        draft = (await owner.post("/api/preflight", json={"guide": guide})).json()
        approval = {"guide": guide, "revision": draft["revision"]}
        await owner.post("/api/approvals", json=approval)
        key = (await owner.post("/api/requests", json={"revision": draft["revision"],
                               "idempotency_key": "fixture"})).json()["request_id"]
        route = "/api/requests/" + key
        await owner.post(route + "/run")

        async def publish():
            preview = (await owner.post(route + "/publication-preview")).json()
            assert (await visitor.get(f"/r/{preview['preview_id']}/badge.svg")).status_code == 404
            receipt = await owner.post("/api/publications", json={
                "approve_publication": True, "preview_id": preview["preview_id"], "digest": preview["digest"],
            })
            assert receipt.status_code == 200
            return receipt.json(), preview["projection"]["measured_date"]

        first, date = await publish()
        for asset in ["badge.svg", "card.svg"]:
            image = await visitor.get(f"{first['path']}/{asset}")
            assert image.headers["content-type"].startswith("image/svg+xml")
            assert image.headers["cache-control"] == "no-store"
            root = ElementTree.fromstring(image.content)
            label = root.find("{http://www.w3.org/2000/svg}title").text
            assert all(field in label for field in [date, PROFILE, outcome, "Owned calculator fixture"])
            assert all(field not in image.text for field in ["repair verified", key, "private-art-owner", token])
        if guide == "incomplete":
            await owner.post(route + "/experiment", json={"allow_fixture_install": True})
            published, _ = await publish()
            assert published["slug"] != first["slug"]
            for asset in ["badge.svg", "card.svg"]:
                assert (await visitor.get(f"{first['path']}/{asset}")).status_code == 404
                rendered = (await visitor.get(f"{published['path']}/{asset}")).text
                assert "Baseline failed · repair verified" in rendered
        else:
            published = first
        assert (await owner.delete("/api/publications/" + published["slug"])).status_code == 204
        for asset in ["badge.svg", "card.svg"]:
            removed = await visitor.get(f"{published['path']}/{asset}")
            assert removed.status_code == 404 and removed.headers["cache-control"] == "no-store"
