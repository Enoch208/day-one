import hashlib

import pytest
from fastapi.testclient import TestClient

from app.api import proof
from app.main import app
from scripts.verify_evidence import verify


def test_reviewed_digest_controls_evidence_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("DAY_ONE_DB", str(tmp_path / "review.sqlite3"))
    monkeypatch.delenv("DAY_ONE_PROOF_SHA256", raising=False)
    with TestClient(app) as client:
        for path in ("/proof", "/connected", "/proof.json"):
            assert client.get(path).status_code == 404
        assert "Verified evidence" not in client.get("/").text
        monkeypatch.setenv("DAY_ONE_PROOF_SHA256", "0" * 64)
        assert client.get("/proof").status_code == 404

        digest = hashlib.sha256(proof.FILE.read_bytes()).hexdigest()
        verified = verify(proof.FILE, digest)
        assert verified["metrics"]["verified_recovery"] == {"numerator": 13, "denominator": 14}
        monkeypatch.setenv("DAY_ONE_PROOF_SHA256", digest)
        assert "Verified evidence" in client.get("/").text
        assert "13 / 14" in client.get("/proof").text
        assert "Scoped Fly grant withdrawn" in client.get("/connected").text
        manifest = client.get("/proof.json")
        assert manifest.headers["cache-control"] == "no-store"
        assert manifest.json()["artifact_sha256"] == digest
        assert client.get("/api/board").status_code == 401

        with pytest.raises(ValueError, match="digest mismatch"):
            verify(proof.FILE, "0" * 64)
