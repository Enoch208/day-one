import io
import json
import os
import subprocess
import sys
import zipfile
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
