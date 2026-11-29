import hashlib
import io
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest

from app.verifier import packet
from scripts import mentor_bundle

ROOT = Path(__file__).resolve().parents[2]


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args], capture_output=True, text=True, check=True).stdout.strip()


def test_release_only_reads_allowlisted_regular_commit_blobs(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    for name in mentor_bundle.RELEASE_FILES:
        dest = repo / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / name, dest)
    hidden = ["private/demo.db", ".env", ".sprite/token", "tests/test_sample.py", "app/api/accidental_key.py"]
    for name in hidden:
        item = repo / name
        item.parent.mkdir(exist_ok=True, parents=True)
        item.write_text("private-sentinel")
    git(repo, "add", "--all")
    git(repo, "commit", "-qm", "Release")
    commit = git(repo, "rev-parse", "HEAD")
    (repo / "app/main.py").write_text("working-tree-sentinel")
    (repo / "notes.md").write_text("untracked-sentinel")
    path = tmp_path / "release.tar"
    first = mentor_bundle.save(repo, path)
    assert first == mentor_bundle.save(repo, path)
    data = path.read_bytes()
    assert first["commit"] == commit and first["sha256"] == hashlib.sha256(data).hexdigest()
    assert not any(value in data for value in [b"private-sentinel", b"working-tree-sentinel", b"untracked-sentinel"])
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        assert set(archive.getnames()) == set(mentor_bundle.RELEASE_FILES) | {"manifest.json"}
        assert all(member.isfile() and member.mtime == 0 for member in archive)
        manifest = json.load(archive.extractfile("manifest.json"))
        assert manifest["commit"] == commit
        assert manifest["files"] == {name: hashlib.sha256(archive.extractfile(name).read()).hexdigest()
                                     for name in mentor_bundle.RELEASE_FILES}
        lock = tomllib.loads(archive.extractfile("uv.lock").read().decode())
        assert manifest["dependencies"]["sha256"] == manifest["files"]["uv.lock"]
        assert manifest["dependencies"]["locked_packages"] == sorted(f"{p['name']}=={p['version']}" for p in lock["package"])
    path.write_bytes(b"existing")
    with pytest.raises(ValueError, match="different contents"):
        mentor_bundle.save(repo, path)
    assert path.read_bytes() == b"existing"
    watch_service, watch_router = mentor_bundle.URL_WATCH_FILES
    (repo / watch_service).write_text("service = True\n")
    git(repo, "add", watch_service)
    git(repo, "commit", "-qm", "Partial Watch")
    with pytest.raises(ValueError, match="Missing committed release files"):
        mentor_bundle.archive(repo)
    (repo / watch_router).write_text("router = True\n")
    git(repo, "add", watch_router)
    git(repo, "commit", "-qm", "Complete Watch")
    _, with_watch = mentor_bundle.archive(repo)
    with tarfile.open(fileobj=io.BytesIO(with_watch)) as bundle:
        assert {watch_service, watch_router} <= set(bundle.getnames())
    stylesheet, *assets = mentor_bundle.OBSERVATORY_FILES
    shutil.copyfile(ROOT / stylesheet, repo / stylesheet)
    git(repo, "add", stylesheet)
    git(repo, "commit", "-qm", "Partial Observatory")
    with pytest.raises(ValueError, match="Missing committed release files"):
        mentor_bundle.archive(repo)
    for name in assets:
        dest = repo / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / name, dest)
    git(repo, "add", *assets)
    git(repo, "commit", "-qm", "Complete Observatory")
    _, with_observatory = mentor_bundle.archive(repo)
    with tarfile.open(fileobj=io.BytesIO(with_observatory)) as bundle:
        for name in mentor_bundle.OBSERVATORY_FILES:
            assert bundle.extractfile(name).read() == (ROOT / name).read_bytes()
    (repo / "app/main.py").unlink()
    (repo / "app/main.py").symlink_to(repo / ".env")
    git(repo, "add", "app/main.py")
    git(repo, "commit", "-qm", "Broken release")
    with pytest.raises(ValueError, match="regular"):
        mentor_bundle.archive(repo)


def install_release(archive, release, env):
    with tarfile.open(archive) as bundle:
        bundle.extractall(release, filter="data")
    sync = subprocess.run(["uv", "sync", "--locked", "--offline", "--no-dev", "--python", sys.executable],
                          cwd=release, env=env, capture_output=True, text=True, timeout=60)
    assert sync.returncode == 0, sync.stderr
    python = release / ".venv" / "bin" / "python"
    check_code = "import app.main, importlib.util\nprint(app.main.__file__)\nassert importlib.util.find_spec('pytest') is None"
    check = subprocess.run([python, "-c", check_code], cwd=release, env=env, check=True,
                           text=True, capture_output=True, timeout=10)
    assert Path(check.stdout.strip()).resolve() == release / "app/main.py"
    subprocess.run([python, "-m", "app.qualify_connector", "--help"], cwd=release, env=env, check=True,
                   capture_output=True, text=True, timeout=10)
    return python


@contextmanager
def serve_release(python, release, env, port):
    with subprocess.Popen([python, "-m", "uvicorn", "app.main:app", "--fd", str(port.fileno())],
                          cwd=release, env=env, pass_fds=(port.fileno(),),
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) as service:
        try:
            origin = env["DAY_ONE_ORIGIN"]
            with httpx.Client(base_url=origin, trust_env=False, timeout=5, headers={"Origin": origin}) as client:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if service.poll() is not None:
                        pytest.fail(service.stderr.read())
                    try:
                        assert client.get("/health", timeout=.5).json() == {"status": "ok"}
                        break
                    except httpx.TransportError:
                        time.sleep(.05)
                else:
                    pytest.fail("Extracted Mentor did not become healthy")
                yield client, service
        finally:
            if service.poll() is None:
                service.terminate()
                service.wait(timeout=5)


def test_extracted_release_preserves_approval_request_and_receipt_across_restart(tmp_path):
    receipt = mentor_bundle.save(ROOT, tmp_path / "mentor.tar")
    env = {k: os.environ[k] for k in ["PATH", "HOME", "UV_CACHE_DIR", "XDG_CACHE_HOME", "TMPDIR"] if k in os.environ}
    release = tmp_path / "release"
    replacement = tmp_path / "replacement"
    python = install_release(receipt["path"], release, env)
    replacement_python = install_release(receipt["path"], replacement, env)
    state = tmp_path / "state" / "mentor.db"
    with socket.socket() as port:
        port.bind(("127.0.0.1", 0))
        port.listen()
        env.update(DAY_ONE_DB=str(state), DAY_ONE_ORIGIN=f"http://127.0.0.1:{port.getsockname()[1]}")
        with serve_release(python, release, env, port) as (client, service):
            assert "Day One" in client.get("/").raise_for_status().text
            assert client.get("/static/site.css").status_code == 200
            schema = client.get("/openapi.json").raise_for_status().json()
            assert "/api/session" in schema["paths"]
            if (release / "app/api/url_watch.py").is_file():
                assert "post" in schema["paths"]["/api/url-watch"]
                assert "post" in schema["paths"]["/api/url-watch/{watch_id}/wake"]
            assert "Owner sign-in" in client.get("/app").raise_for_status().text
            owner = subprocess.run([python, "-m", "app.auth", "release-check"], cwd=release, env=env,
                                   check=True, text=True, capture_output=True, timeout=10)
            login = client.post("/api/session", headers={"Authorization": "Bearer " + owner.stdout.strip()})
            assert login.status_code == 204
            cookie = login.headers["set-cookie"].split(";", 1)[0]
            client.headers["Cookie"] = cookie
            assert "Preparation queue" in client.get("/app").raise_for_status().text
            assert "Pinecone" in client.get("/app/targets").raise_for_status().text
            preview = client.post("/api/preflight", json={"guide": "complete"}).raise_for_status().json()
            approval = {"guide": "complete", "revision": preview["revision"]}
            assert client.post("/api/approvals", json=approval).raise_for_status().json() == {"revision": preview["revision"]}
            submission = {"revision": preview["revision"], "idempotency_key": "restart-proof"}
            key = client.post("/api/requests", json=submission).raise_for_status().json()["request_id"]
            route = f"/api/requests/{key}"
            queued = client.get(route).raise_for_status().json()
            assert queued["state"] == "QUEUED" and queued["attempt"] == 0
            assert queued["plan"] == preview["plan"] and [e["kind"] for e in queued["events"]] == ["approved"]
            service.kill()
            assert service.wait(timeout=5) == -signal.SIGKILL

        assert state.is_file()
        with serve_release(replacement_python, replacement, env, port) as (client, _):
            assert client.get(route).status_code == 401
            client.headers["Cookie"] = cookie
            assert client.get(route).raise_for_status().json() == queued
            assert client.post("/api/requests", json=submission).raise_for_status().json() == {"request_id": key}
            finished = client.post(route + "/run").raise_for_status().json()
            assert finished["state"] == "PASSED" and finished["attempt"] == 1
            assert finished["revision"] == preview["revision"]
            events = finished["events"]
            assert [e["kind"] for e in events] == ["approved", "started", "step", "step", "finished"]
            assert events[-2]["payload"]["stdout"] == "42\n"
            assert events[-1]["payload"]["matched"] is True

        with serve_release(replacement_python, replacement, env, port) as (client, _):
            client.headers["Cookie"] = cookie
            assert client.get(route).raise_for_status().json() == finished
            assert client.post(route + "/run").raise_for_status().json() == finished
            later = client.post("/api/requests", json={**submission, "idempotency_key": "reuse-approval"})
            assert later.status_code == 202 and later.json()["request_id"] != key
    assert not (release / "private").exists() and not (replacement / "private").exists()


def test_packet_provenance_uses_verified_release_instead_of_enclosing_repo(tmp_path, monkeypatch):
    outer = tmp_path / "unrelated"
    outer.mkdir()
    git(outer, "init", "-q")
    git(outer, "commit", "--allow-empty", "-qm", "Other project")
    release = outer / "installed"
    meta = mentor_bundle.save(ROOT, tmp_path / "release.tar")
    with tarfile.open(meta["path"]) as bundle:
        bundle.extractall(release, filter="data")
        verified_manifest = bundle.extractfile("manifest.json").read()
    monkeypatch.setenv("GIT_DIR", str(outer / ".git"))
    assert packet.implementation()["checkout_commit"] == meta["commit"]
    monkeypatch.setattr(packet, "__file__", str(release / "app/verifier/packet.py"))
    assert packet.implementation()["checkout_commit"] is None
    stamp = release / ".mentor-manifest.sha256"
    stamp.write_text(hashlib.sha256(verified_manifest).hexdigest() + "\n")
    assert packet.implementation()["checkout_commit"] == meta["commit"]
    core = release / "app/orchestrator/fixture.py"
    original = core.read_bytes()
    core.write_bytes(original + b"\n")
    assert packet.implementation()["checkout_commit"] is None
    core.write_bytes(original)
    manifest = release / "manifest.json"
    manifest.write_bytes(verified_manifest.replace(meta["commit"].encode(), b"1" * len(meta["commit"]), 1))
    assert packet.implementation()["checkout_commit"] is None
