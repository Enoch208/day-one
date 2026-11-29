import argparse
import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path

RELEASE_FILES = (
    "app/visitor_controller.py", "app/visitor_transport.py",
    "targets/visitor_examples.json", "app/visitor_catalog.py", "app/api/visitor.py", "app/visitor_project.py", "app/visitor_plan.py", "app/visitor_queue.py", "app/visitor_fly.py",
    "app/templates/visitor.html", "app/static/visitor.js", "app/static/visitor.css", "runner/visitor/arm.py", "runner/visitor/jail.py",
    ".python-version", "pyproject.toml", "uv.lock",
    "app/__init__.py", "app/reviewed_evidence.py", "app/auth.py", "app/board.py", "app/fixture_cli.py", "app/main.py",
    "app/markdown_quickstart.py", "app/publication.py", "app/publication_art.py", "app/qualify_connector.py", "app/qualify_jev.py",
    "app/guest_trial.py", "app/watch.py", "app/watch_delivery.py", "app/watch_wake.py", "app/workspace.py",
    "app/api/board.py", "app/api/guest.py", "app/api/proof.py", "app/api/owner.py", "app/api/publication.py", "app/api/run_control.py", "app/api/watch.py",
    "app/connectors/ollama.py", "app/docs_ingestion/fetch.py", "app/docs_ingestion/review.py", "app/handoff/studio.py",
    "app/handoff/fly_studio.py", "app/handoff/fly_studio_guest.py", "app/handoff/pyyaml_studio_guest.py",
    "app/orchestrator/fixture.py", "app/orchestrator/requests.py", "app/orchestrator/rookies.py",
    "app/orchestrator/fly_rookie.py", "app/orchestrator/fly_rookie_guest.py",
    "app/verifier/assisted_comparison.py", "app/verifier/audit.py", "app/verifier/experiment.py", "app/verifier/judgment.py", "app/verifier/judgment_jev.py",
    "app/verifier/packet.py", "app/verifier/replay.py",
    "app/static/owner.js", "app/static/site.css", "app/static/site.js",
    "app/templates/connected.html", "app/templates/proof.html", "app/templates/base.html", "app/templates/lab.html", "app/templates/replay.html",
    "app/templates/request.html", "app/templates/run.html", "app/templates/targets.html", "app/templates/workspace.html",
    "targets/release_evidence.json", "targets/hero/pyyaml-starter.zip", "targets/quickstarts.json", "targets/partner_evidence.json", "targets/owned_fixtures/calculator/complete.json",
    "targets/owned_fixtures/calculator/incomplete.json", "targets/owned_fixtures/calculator/day_one_calc.py",
    "targets/owned_fixtures/calculator/example.py",
)
URL_WATCH_FILES = ("app/url_watch.py", "app/api/url_watch.py")
OBSERVATORY_FILES = (
    "app/static/observatory.css", "app/quickstart_inputs.py", "app/templates/quickstart_replay.html", "app/templates/matched_example.html", "app/templates/watch_activity.html",
    "targets/hero/pyyaml-watch.json", "targets/hero/pyyaml-takeover.json", "targets/hero/python-wrong-result-regression.json", "targets/hero/markdown-profile-check.json", "targets/hero/markdown-conformance.json", "targets/hero/markdown-offline.zip", "targets/hero/pyyaml-offline.zip", "app/templates/run_stories.html", "app/static/draft.js", "app/static/lenis-LICENSE.txt", "app/static/day-one.svg", "app/static/technologies.svg",
    "app/static/fonts/dm-sans-latin.woff2", "app/static/fonts/dm-sans-OFL.txt",
    "app/static/fonts/geist-mono-latin.woff2", "app/static/fonts/geist-mono-OFL.txt",
)


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def digest(data):
    return hashlib.sha256(data).hexdigest()


def archive(repo):
    commit = git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    allowlist = RELEASE_FILES + URL_WATCH_FILES + OBSERVATORY_FILES
    tree = git(repo, "ls-tree", "-r", "-z", commit, "--", *allowlist)
    files = {}
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        name = path.decode()
        mode, kind, blob = meta.split()
        if name not in allowlist or kind != b"blob" or mode not in {b"100644", b"100755"}:
            raise ValueError(f"Expected an allowlisted regular release file: {name}")
        files[name] = git(repo, "cat-file", "blob", blob.decode())
    required = set(RELEASE_FILES)
    for group in (URL_WATCH_FILES, OBSERVATORY_FILES):
        if any(name in files for name in group):
            required.update(group)
    missing = required - files.keys()
    if missing:
        raise ValueError("Missing committed release files: " + ", ".join(sorted(missing)))
    lock = tomllib.loads(files["uv.lock"].decode())
    project = tomllib.loads(files["pyproject.toml"].decode())["project"]
    manifest = {
        "format": "day-one-mentor-source-v1", "commit": commit,
        "files": {name: digest(data) for name, data in files.items()},
        "dependencies": {"lockfile": "uv.lock", "sha256": digest(files["uv.lock"]),
                         "python": project["requires-python"], "runtime_requirements": project["dependencies"],
                         "locked_packages": sorted(f"{p['name']}=={p['version']}" for p in lock["package"])},
    }
    files["manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return commit, output.getvalue()


def save(repo, output=None):
    commit, data = archive(repo)
    path = output if output else repo / "private" / "releases" / f"day-one-mentor-{commit[:12]}.tar"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(data)
        tmp.flush()
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
                raise ValueError("The output path already exists with different contents") from None
    return {"path": str(path.resolve()), "commit": commit, "sha256": digest(data), "bytes": len(data)}


def main():
    parser = argparse.ArgumentParser(description="Package the committed Mentor service for an authorized release")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(save(Path(__file__).resolve().parents[1], args.output), indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
