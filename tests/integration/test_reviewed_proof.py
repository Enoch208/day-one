import hashlib

import httpx
import pytest

from app.api import proof
from app.main import app
from scripts.verify_evidence import verify


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_reviewed_digest_controls_evidence_routes(tmp_path, monkeypatch, anyio_backend):
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "review.sqlite3"))
    monkeypatch.delenv("DAY_ONE_PROOF_SHA256", raising=False)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://proof.test",
    ) as client:
        for path in ("/proof", "/connected", "/proof.json"):
            assert (await client.get(path)).status_code == 404
        assert "Verified evidence" not in (await client.get("/")).text
        monkeypatch.setenv("DAY_ONE_PROOF_SHA256", "0" * 64)
        assert (await client.get("/proof")).status_code == 404

        digest = hashlib.sha256(proof.FILE.read_bytes()).hexdigest()
        verified = verify(proof.FILE, digest)
        assert verified["metrics"]["verified_recovery"] == {"numerator": 13, "denominator": 14}
        monkeypatch.setenv("DAY_ONE_PROOF_SHA256", digest)
        assert "Verified evidence" in (await client.get("/")).text
        assert "13 / 14" in (await client.get("/proof")).text
        assert "Scoped Fly grant withdrawn" in (await client.get("/connected")).text
        manifest = await client.get("/proof.json")
        assert manifest.headers["cache-control"] == "no-store"
        assert manifest.json()["artifact_sha256"] == digest
        assert (await client.get("/api/board")).status_code == 401

        with pytest.raises(ValueError, match="digest mismatch"):
            verify(proof.FILE, "0" * 64)


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_pyyaml_hero_and_starter_follow_the_reviewed_digest(tmp_path, monkeypatch, anyio_backend):
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "review.sqlite3"))
    monkeypatch.delenv("DAY_ONE_PROOF_SHA256", raising=False)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://proof.test",
    ) as client:
        assert (await client.get("/proof/pyyaml-starter.zip")).status_code == 404
        monkeypatch.setenv("DAY_ONE_PROOF_SHA256", hashlib.sha256(proof.FILE.read_bytes()).hexdigest())
        home = (await client.get("/")).text
        assert "The PyYAML tutorial fails as written" in home and "TypeError: load() missing" in home
        page = (await client.get("/proof")).text
        assert "+result = yaml.safe_load(" in page and "Studio" in page
        starter = await client.get("/proof/pyyaml-starter.zip")
        evidence = (await client.get("/proof.json")).json()["hero"]
        assert starter.status_code == 200 and hashlib.sha256(starter.content).hexdigest() == evidence["starter_sha256"]
        assert [arm["status"] for arm in evidence["arms"]] == ["FAIL", "FAIL", "PASS", "PASS", "PASS"]
        receipt = (proof.FILE.parent / "hero/receipt.json").read_bytes()
        assert hashlib.sha256(receipt).hexdigest() == evidence["receipt_sha256"]
