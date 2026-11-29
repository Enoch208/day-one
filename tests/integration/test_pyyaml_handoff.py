import hashlib
import json
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from app import reviewed_evidence, url_watch
from app.auth import OwnerStore
from app.docs_ingestion import fetch, review
from app.handoff import fly_studio, studio


@pytest.fixture
def source_request(monkeypatch, tmp_path):
    store = OwnerStore(tmp_path / "rehearsal.db")
    store.create_owner("builder")
    doc = json.loads(reviewed_evidence.FILE.read_bytes())
    source = doc["hero"]["source"]
    body = b"<pre>yaml.load(document)</pre>"
    source["sha256"] = hashlib.sha256(body).hexdigest()
    snapshot = fetch.Snapshot((source["url"],), "text/html", body)
    monkeypatch.setattr(reviewed_evidence, "reviewed", lambda: doc)
    candidate = review.Candidate(url=source["url"], goal="Read my list")
    plan = review.make_plan(candidate, candidate.goal, snapshot)
    record = review.record(store, "builder", plan, snapshot, None)

    def enqueue(key, effects):
        consent = review.Consent(revision=record["revision"], review_id=record["review_id"], effects=effects)
        digest = review.approve(store, "builder", consent)["revision"]
        with closing(store.connect()) as db, db:
            review.enqueue(db, store, "builder", key, digest, False, "owner")
            db.execute("INSERT INTO owner_requests VALUES (?,?,?)", ("builder", key, key))
        return digest

    return store, enqueue, plan, snapshot, record


def test_tutorial_requires_current_workspace_approval_and_a_private_studio(source_request, monkeypatch):
    store, enqueue, plan, snapshot, record = source_request
    enqueue("monitor", [])
    with pytest.raises(studio.StudioConflict, match="workspace approval"):
        studio.prepare(store, "monitor", pyyaml=True)
    enqueue("workspace", ["local_workspace"])
    monkeypatch.setattr(fly_studio, "configured", lambda: None)
    with pytest.raises(studio.StudioConflict, match="private Fly Studio"):
        studio.prepare(store, "workspace", pyyaml=True)
    review.record(store, "builder", {**plan, "goal": "A later request"}, snapshot, record["review_id"])
    with pytest.raises(studio.StudioConflict, match="current workspace approval"):
        studio.prepare(store, "workspace", pyyaml=True)


def test_tutorial_handoff_checks_smoke_and_preserves_claimed_work(source_request, tmp_path, monkeypatch):
    store, enqueue, _, _, _ = source_request
    digest = enqueue("tutorial", ["local_workspace"])
    target = fly_studio.FlyStudio("team", "test-studio", "expected-identity", "python3")
    monkeypatch.setattr(fly_studio, "configured", lambda: target)
    identity = {"organization": target.org, "name": target.name, "id": target.identity,
                "labels": ["role-studio"], "url_settings": {"auth": "sprite"}}
    wrong = True
    builds = []

    def simulate(command, *, stdin=None, timeout):
        if command[1] == "api":
            return identity
        result = subprocess.run([sys.executable, *command[-4:]], input=stdin, text=True, env={"HOME": str(tmp_path)},
                                check=True, capture_output=True, timeout=timeout)
        captured = json.loads(result.stdout)
        builds.append(captured)
        return {**captured, "system": "Linux", "stdout": "wrong" if wrong else captured["stdout"]}

    monkeypatch.setattr(fly_studio, "cli_json", simulate)
    with pytest.raises(studio.StudioConflict, match="did not reproduce"):
        studio.prepare(store, "tutorial", pyyaml=True)
    wrong = False
    ready = studio.prepare(store, "tutorial", pyyaml=True)
    assert ready["state"] == "READY" and "workspace" not in ready and ready["generation"] == 2
    assert ready["environment"] == "fly-pyyaml"
    identity["id"] = "changed-identity"
    with pytest.raises(studio.StudioConflict, match="identity"):
        studio.transition(store, "tutorial", 2, "OWNED")
    identity["id"] = target.identity
    owned = studio.transition(store, "tutorial", 2, "OWNED")
    marker = Path(owned["workspace"]) / "example.py"
    marker.write_text("my ongoing work")
    url_watch.subscribe(store, "builder", digest)
    assert studio.prepare(OwnerStore(store.path), "tutorial", pyyaml=True) == owned
    name, starter = studio.starter_file(store, "tutorial")
    assert name == "pyyaml-offline.zip" and hashlib.sha256(starter).hexdigest() == owned["receipt"]["archive_sha256"]
    assert store.report("tutorial")["state"] == "BLOCKED"
    assert marker.read_text() == "my ongoing work" and len(builds) == 2
    assert studio.transition(store, "tutorial", 2, "RELEASED")["state"] == "RELEASED"
