import io
import json
import os
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import distribution
from pathlib import Path

import pytest

from scripts import studio_markdown_smoke as smoke


def installed_fixture_files():
    files = {"markdown_quickstart.py": (smoke.ROOT / "app/markdown_quickstart.py").read_bytes()}
    for name, version in smoke.VERSIONS.items():
        dist = distribution(name)
        assert dist.version == version
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as built:
            for path in dist.files:
                if ".." not in path.parts and "__pycache__" not in path.parts and path.suffix in (".py", ""):
                    built.writestr(str(path), dist.locate_file(path).read_bytes())
        files[f"{name.replace('-', '_')}-{version}-py3-none-any.whl"] = archive.getvalue()
    return files


def test_starter_reruns_without_network_site_packages_or_existing_workspace(tmp_path):
    files = installed_fixture_files()
    env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"]}
    seen = []
    for _ in range(2):
        setup = subprocess.run([sys.executable, "-I", "-S", "-"], input=smoke.payload(files), text=True,
                               cwd=tmp_path, env=env, capture_output=True, timeout=10, check=True)
        result = smoke.verify(setup.stdout, files)
        root = Path(result["directory"])
        assert root.parent == tmp_path and root.stat().st_mode & 0o777 == 0o700
        seen.append(root)
        fresh = subprocess.run([sys.executable, "-I", "-S", str(root / "run.py")], cwd=tmp_path, env=env,
                               capture_output=True, text=True, timeout=10, check=True)
        assert json.loads(fresh.stdout)["actual_html"] == smoke.EXPECTED
    assert seen[0] != seen[1]
    (seen[0] / "markdown_quickstart.py").write_text("print('untrusted')")
    tampered = subprocess.run([sys.executable, "-I", "-S", str(seen[0] / "run.py")], capture_output=True, text=True)
    assert tampered.returncode and "checksum mismatch" in tampered.stderr and "untrusted" not in tampered.stdout


def test_bad_wheel_is_stopped_before_sprite_exec(tmp_path, monkeypatch, capsys):
    script = smoke.ROOT / "scripts/studio_markdown_smoke.py"
    wheel = tmp_path / "markdown_it_py-4.3.0-py3-none-any.whl"
    wheel.write_bytes(b"different")
    monkeypatch.setattr(smoke, "private_studio", lambda org, name: "test-id")
    monkeypatch.setattr(sys, "argv", [str(script), "--org", "sample", "--studio", "dayone-q-example-studio",
                                     "--wheelhouse", str(tmp_path)])
    with pytest.raises(SystemExit) as stopped:
        smoke.main()
    assert stopped.value.code and "Wheel checksum mismatch" in capsys.readouterr().err
    blocked = subprocess.run([sys.executable, str(script), "--org", "sample", "--studio", "dayone-q-example-rookie"],
                             capture_output=True, text=True)
    assert blocked.returncode == 2


def test_caller_checks_actual_result_independently():
    with pytest.raises(ValueError, match="frozen Markdown oracle"):
        smoke.verify(json.dumps({"quickstart": {"status": "PASS", "actual_html": "wrong"}}), {})


@pytest.mark.parametrize("case", ["private", "public", "absent", "wrong_org", "missing_id", "changed_id", "became_public"])
def test_cli_checks_exact_private_studio_before_wheel_collection_and_remote_exec(case, monkeypatch, capsys):
    name, org = "dayone-q-example-studio", "sandbox"
    queried = []
    collected = []
    executed = []
    sample = {"name": name, "organization": org, "url_settings": {"auth": "sprite"}, "id": "instance-1"}
    def fake_run(args, **opts):
        if args == ["sprite", "list", "-o", org, "--prefix", name, "--json"]:
            queried.append(tuple(args))
            row = dict(sample)
            if case == "public" or (case == "became_public" and len(queried) == 2):
                row["url_settings"] = {"auth": "public"}
            elif case == "wrong_org":
                row["organization"] = "different"
            elif case == "missing_id":
                del row["id"]
            elif case == "changed_id" and len(queried) == 2:
                row["id"] = "replacement"
            rows = [{**sample, "name": name + "-backup"}]
            if case != "absent":
                rows.append(row)
            return subprocess.CompletedProcess(args, 0, json.dumps({"sprites": rows}), "")
        assert args == ["sprite", "exec", "-o", org, "-s", name, "--stdin", "--no-port-forward", "--", "python3", "-I", "-S", "-"]
        executed.append(tuple(args))
        return subprocess.CompletedProcess(args, 0, "{}", "")

    def collect(local_wheels):
        collected.append(True)
        return "example-commit", {}

    monkeypatch.setattr(smoke.subprocess, "run", fake_run)
    monkeypatch.setattr(smoke, "collect", collect)
    monkeypatch.setattr(smoke, "verify", lambda raw, files: {})
    monkeypatch.setattr(sys, "argv", ["studio_markdown_smoke", "--org", org, "--studio", name])
    if case == "private":
        smoke.main()
        receipt = json.loads(capsys.readouterr().out)
        assert len(queried) == 2 and len(executed) == len(collected) == 1
        assert receipt["sprite_id"] == "instance-1" and receipt["target"] == name
    else:
        with pytest.raises(SystemExit) as failed:
            smoke.main()
        assert failed.value.code == 1 and not executed
        if case in {"changed_id", "became_public"}:
            assert len(queried) == 2 and collected
        else:
            assert len(queried) == 1 and not collected


@pytest.fixture(scope="module")
def guest_smoke(tmp_path_factory):
    home = tmp_path_factory.mktemp("studio")
    files = installed_fixture_files()
    setup = subprocess.run([sys.executable, "-I", "-S", "-"], input=smoke.payload(files), text=True, cwd=home,
                           env={"HOME": str(home), "PATH": os.environ["PATH"]}, capture_output=True, timeout=10, check=True)
    return files, json.loads(setup.stdout)


def stub_export_command(monkeypatch, destination, files, receipt, identities=("studio-id",) * 3):
    replies = iter(identities)
    monkeypatch.setattr(smoke, "private_studio", lambda org, name: next(replies))
    monkeypatch.setattr(smoke, "collect", lambda wheelhouse: ("fixture-commit", files))

    def guest_response(argv, **options):
        assert argv[:2] == ["sprite", "exec"] and options["input"] == smoke.payload(files)
        return subprocess.CompletedProcess(argv, 0, json.dumps(receipt), "")

    monkeypatch.setattr(smoke.subprocess, "run", guest_response)
    monkeypatch.setattr(sys, "argv", ["smoke", "--org", "sandbox", "--studio", "dayone-q-example-studio",
                                     "--export-starter", str(destination)])


def test_exported_starter_replays_offline_and_reuses_identical_destination(guest_smoke, monkeypatch, tmp_path, capsys):
    files, receipt = guest_smoke
    destination = tmp_path / "starter.zip"
    file_stats = []
    for _ in range(2):
        with monkeypatch.context() as context:
            stub_export_command(context, destination, files, receipt)
            smoke.main()
        report = json.loads(capsys.readouterr().out)
        assert report["portable_starter"] == {
            "source": "controller-built-from-studio-verified-files", "path": str(destination),
            "bytes": destination.stat().st_size, "sha256": smoke.digest(destination.read_bytes()),
        }
        assert report["sprite_id"] == "studio-id" and report["source_commit"] == "fixture-commit"
        file_stats.append((destination.stat().st_ino, destination.stat().st_mtime_ns))
    assert file_stats[0] == file_stats[1]

    extracted = tmp_path / "replay"
    with zipfile.ZipFile(destination) as starter:
        assert sorted(starter.namelist()) == sorted([*files, "run.py", "pins.json"])
        assert {name: smoke.digest(starter.read(name)) for name in starter.namelist()} == receipt["starter_manifest"]
        starter.extractall(extracted)
    env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"]}
    offline = """import runpy, sys
def block_network(event, args):
    if event.startswith("socket."):
        raise RuntimeError("Offline replay attempted network access")
sys.addaudithook(block_network)
runpy.run_path(sys.argv[1], run_name="__main__")
"""
    replay = subprocess.run([sys.executable, "-I", "-S", "-c", offline, str(extracted / "run.py")],
                            cwd=tmp_path, env=env, capture_output=True, text=True, check=True, timeout=10)
    result = json.loads(replay.stdout)
    assert result["status"] == "PASS" and result["actual_html"] == receipt["quickstart"]["actual_html"]


@pytest.mark.parametrize("mutation", ["run.py", "pins.json", "markdown_quickstart.py", "wheel", "pins",
                                      "actual_html", "missing_manifest", "replaced_studio"])
def test_failed_verification_creates_no_export(guest_smoke, mutation, monkeypatch, tmp_path, capsys):
    files, original = guest_smoke
    receipt = json.loads(json.dumps(original))
    identities = ["initial"] * 3
    if mutation == "actual_html":
        receipt["quickstart"]["actual_html"] = "incorrect"
    elif mutation == "missing_manifest":
        del receipt["starter_manifest"]
    elif mutation == "replaced_studio":
        identities[-1] = "replacement"
    elif mutation == "pins":
        receipt["pins"] = {}
    else:
        name = next(name for name in files if name.endswith(".whl")) if mutation == "wheel" else mutation
        receipt["starter_manifest"][name] = "altered"
    stub_export_command(monkeypatch, tmp_path / "starter.zip", files, receipt, identities)
    with pytest.raises(SystemExit) as stopped:
        smoke.main()
    assert stopped.value.code == 1 and not capsys.readouterr().out and not list(tmp_path.iterdir())


@pytest.mark.parametrize("existing", ["file", "symlink"])
def test_export_preserves_existing_destination(guest_smoke, existing, tmp_path):
    files, _ = guest_smoke
    destination = tmp_path / "starter.zip"
    if existing == "symlink":
        target = tmp_path / "other"
        target.write_bytes(b"keep")
        destination.symlink_to(target)
    else:
        destination.write_bytes(b"keep")
    prior = set(tmp_path.iterdir())
    with pytest.raises((OSError, ValueError)):
        smoke.export_starter(destination, files)
    assert destination.read_bytes() == b"keep" and set(tmp_path.iterdir()) == prior
    assert destination.is_symlink() == (existing == "symlink")


def test_committed_mutation_is_rejected_even_with_matching_lock(guest_smoke, monkeypatch, tmp_path):
    files, _ = guest_smoke
    lock = ""
    for package, version in smoke.VERSIONS.items():
        name = f"{package.replace('-', '_')}-{version}-py3-none-any.whl"
        raw = files[name]
        (tmp_path / name).write_bytes(raw)
        lock += (f'[[package]]\nname = "{package}"\nversion = "{version}"\n'
                 f'wheels = [{{url = "https://files.pythonhosted.org/{name}", size = {len(raw)}, '
                 f'hash = "sha256:{smoke.digest(raw)}"}}]\n')
    committed = {"HEAD^{commit}": b"fixture", "fixture:uv.lock": lock.encode(),
                 "fixture:app/markdown_quickstart.py": files["markdown_quickstart.py"]}
    monkeypatch.setattr(smoke, "git", lambda *args: committed[args[-1]])
    monkeypatch.setattr(smoke, "QUALIFIED_STARTER_SHA256", smoke.checksums(smoke.starter_files(files)))
    assert smoke.collect(tmp_path) == ("fixture", files)
    committed["fixture:app/markdown_quickstart.py"] += b"\n"
    with pytest.raises(ValueError, match="qualified Markdown release"):
        smoke.collect(tmp_path)


def test_concurrent_exports_cannot_replace_each_other(guest_smoke, tmp_path):
    files, _ = guest_smoke
    destination = tmp_path / "starter.zip"
    other = {**files, "markdown_quickstart.py": b"alternative bytes"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        contenders = [pool.submit(smoke.export_starter, destination, inputs) for inputs in (files, other)]
    assert sum(task.exception() is None for task in contenders) == 1
    winner = next(task.result() for task in contenders if task.exception() is None)
    assert winner["sha256"] == smoke.digest(destination.read_bytes())
    assert isinstance(next(task.exception() for task in contenders if task.exception()), ValueError)
    assert list(tmp_path.iterdir()) == [destination]
