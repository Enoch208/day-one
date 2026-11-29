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
