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
        for path in ("/proof", "/connected", "/proof.json", "/proof/pyyaml-watch.json", "/proof/pyyaml-takeover.json"):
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
        watch = (await client.get("/proof/pyyaml-watch.json")).json()
        assert [event["state"] for event in watch["watch_events"]] == ["AWAITING_APPROVAL", "UNCHANGED"]
        assert watch["studio_edit_before_watch"] == watch["studio_edit_after_watch"]
        claim = (await client.get("/proof/pyyaml-takeover.json")).json()
        assert claim["states"] == ["READY", "OWNED", "RELEASED"]
        assert claim["edit_sha256_before"] == claim["edit_sha256_after"]
        assert claim["temporary_studio_removed"] and claim["other_owner_http"] == 404
        starter = await client.get("/proof/pyyaml-starter.zip")
        assert hashlib.sha256(starter.content).hexdigest() == watch["starter_sha256"]
        evidence = (await client.get("/proof.json")).json()["hero"]
        assert starter.status_code == 200 and hashlib.sha256(starter.content).hexdigest() == evidence["starter_sha256"]
        assert [arm["status"] for arm in evidence["arms"]] == ["FAIL", "FAIL", "PASS", "PASS", "PASS"]
        receipt = (proof.FILE.parent / "hero/receipt.json").read_bytes()
        assert hashlib.sha256(receipt).hexdigest() == evidence["receipt_sha256"]


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize(("sdk", "command"), [("pyyaml", ["-S", "example.py"]), ("markdown", ["-I", "-S", "run.py"])])
async def test_visitor_can_repeat_each_sdk_and_run_its_download_offline(tmp_path, monkeypatch, sdk, command):
    import io
    import json
    import subprocess
    import sys
    from zipfile import ZipFile

    path = "/proof/quickstarts/" + sdk
    monkeypatch.delenv("DAY_ONE_PROOF_SHA256", raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://proof.test") as http:
        for suffix in ("", "?run=true", "/starter.zip"):
            assert (await http.get(path + suffix)).status_code == 404
        monkeypatch.setenv("DAY_ONE_PROOF_SHA256", hashlib.sha256(proof.FILE.read_bytes()).hexdigest())
        assert 'href="/proof/quickstarts/pyyaml"' in (await http.get("/")).text
        assert "Replay the example" in (await http.get(path)).text
        checked = await http.get(path + "?run=true")
        assert checked.status_code == 200 and "<strong>passed</strong>" in checked.text
        archive = await http.get(path + "/starter.zip")
        assert archive.status_code == 200
        with ZipFile(io.BytesIO(archive.content)) as bundle:
            bundle.extractall(tmp_path)
        env = {"PYTHONNOUSERSITE": "1"}
        run = subprocess.run([sys.executable, *command], cwd=tmp_path, env=env, check=True,
                             capture_output=True, text=True, timeout=10)
        if sdk == "pyyaml":
            assert run.stdout.strip() == proof.require_proof()["hero"]["documented_output"]
            example = tmp_path / "example.py"
            example.write_text(example.read_text().replace("- Hesperiidae", "- My example"))
            result = subprocess.check_output([sys.executable, *command], cwd=tmp_path, env=env, text=True)
            assert result.startswith("['My example',")
        else:
            assert json.loads(run.stdout)["output_sha256"] == proof.require_proof()["markdown"]["output_sha256"]
        monkeypatch.setattr(proof, "STARTER", tmp_path / "missing.zip")
        (tmp_path / (sdk + "-offline.zip")).write_bytes(b"unreviewed replacement")
        assert (await http.get(path + "/starter.zip")).status_code == 404


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("sdk", ["pyyaml", "markdown"])
async def test_personal_inputs_run_and_export_the_same_sdk_operation(monkeypatch, tmp_path, sdk):
    import html
    import io
    import subprocess
    import sys
    from zipfile import ZipFile
    from app import quickstart_inputs

    value = "Developer's first *run* 🦋\n<sample>\u0081"
    output, _ = quickstart_inputs.run(sdk, value)
    path = f"/proof/quickstarts/{sdk}/input"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://proof.test") as http:
        monkeypatch.delenv("DAY_ONE_PROOF_SHA256", raising=False)
        assert (await http.post(path, data={"value": value, "action": "run"})).status_code == 404
        monkeypatch.setenv("DAY_ONE_PROOF_SHA256", hashlib.sha256(proof.FILE.read_bytes()).hexdigest())
        page = await http.post(path, data={"value": value, "action": "run"})
        assert output in html.unescape(page.text)
        assert "<sample>" not in page.text and "Your SDK output" in page.text
        empty = await http.post(path, data={"value": "", "action": "run"})
        assert "Enter between 1 and 256 characters" in empty.text
        archive = await http.post(path, data={"value": value, "action": "download"})
        with ZipFile(io.BytesIO(archive.content)) as bundle:
            bundle.extractall(tmp_path)
        replay = subprocess.check_output([sys.executable, "-S", "my_example.py"], cwd=tmp_path, env={}, text=True)
        assert replay == (output + "\n" if sdk == "pyyaml" else output)
        assert (await http.post(path, data={"value": "x"*5000, "action": "run"})).status_code == 413
        assert (await http.post(path, json={"value": value})).status_code == 415
