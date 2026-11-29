import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import connector_readiness as check


@pytest.mark.parametrize(("rows", "status", "count", "code"), [
    ([], "MISSING", 0, 1),
    ([{"provider": "other", "id": "private-other"}], "MISSING", 0, 1),
    ([{"provider": "ollama", "id": "private-id", "metadata": "private-provider-secret"}], "CONFIGURED", 1, 0),
    ([{"provider": "ollama", "id": "private-id"}] * 2, "CONFIGURED", 1, 0),
    ([{"provider": "other", "id": "private-other"}, {"provider": "ollama", "id": "private-one"},
      {"provider": "ollama", "id": "private-two"}], "AMBIGUOUS", 2, 1),
])
def test_single_inventory_request_and_minimal_output(monkeypatch, capsys, rows, status, count, code):
    commands = []
    def sprite(args, **options):
        commands.append(args)
        assert options["stdin"] == options["stderr"] == subprocess.DEVNULL
        assert options["stdout"] == subprocess.PIPE and options["timeout"] == 15
        assert options["env"]["UPGRADE_CHECK"] == "false"
        return subprocess.CompletedProcess(args, 0, json.dumps({"connections": rows, "log": "private-data"}).encode())
    monkeypatch.setattr(subprocess, "run", sprite)
    assert check.main(["--org", "private-org"]) == code
    assert commands == [["sprite", "api", "-o", "private-org", "/oauth/connections?provider=ollama",
                         "--", "--request", "GET", "--fail", "--silent", "--max-time", "10"]]
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == {"scope": "organization_connector_inventory", "status": status,
                                        "ollama_connections": count}
    assert "private" not in captured.out


@pytest.mark.parametrize("org", ["", "-o", "one/other", "name\nsecond", "private-org?provider=other", "x" * 64])
def test_invalid_organization_never_invokes_sprite(monkeypatch, capsys, org):
    monkeypatch.setattr(subprocess, "run", lambda *args, **kw: pytest.fail("CLI invoked for invalid organization"))
    assert check.main(["--org=" + org]) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "invalid_organization"


@pytest.mark.parametrize("stdout", [b"private-cli-text", b"{}", b"[]", b'{"connections":null}',
                                    b'{"connections":[{}]}', b'{"connections":[{"provider":"ollama"}]}',
                                    b'{"connections":[{"provider":"ollama","id":"private/id"}]}'])
def test_unrecognized_inventory_never_claims_missing_or_prints_the_response(monkeypatch, capsys, stdout):
    monkeypatch.setattr(subprocess, "run", lambda *args, **kw: subprocess.CompletedProcess([], 0, stdout))
    assert check.main(["--org", "org"]) == 2
    captured = capsys.readouterr()
    assert json.loads(captured.out)["reason"] == "invalid_inventory"
    assert captured.err == "" and "private" not in captured.out


@pytest.mark.parametrize(("failure", "reason"), [
    (FileNotFoundError("private-path"), "cli_unavailable"),
    (subprocess.TimeoutExpired("private-command", 15), "cli_timeout"),
    (OSError("private-environment"), "cli_failed"),
    (None, "cli_failed"),
])
def test_cli_failures_are_sanitized(monkeypatch, capsys, failure, reason):
    def fail(*args, **kwargs):
        if failure:
            raise failure
        return subprocess.CompletedProcess([], 22, b"private-response", b"private-authentication-error")
    monkeypatch.setattr(subprocess, "run", fail)
    assert check.main(["--org", "org"]) == 2
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"scope": "organization_connector_inventory", "status": "ERROR", "reason": reason}
    assert captured.err == ""

def test_standalone_operator_command_discards_private_cli_streams(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    (fake_bin / "sprite").symlink_to(sys.executable)
    (tmp_path / "api").write_text(
        "import json, sys\n"
        "assert sys.argv[1:4] == ['-o', 'private-org', '/oauth/connections?provider=ollama']\n"
        "print('private diagnostic', file=sys.stderr)\n"
        "print(json.dumps({'connections': [{'provider': 'ollama', 'id': 'private-id', 'metadata': 'private'}]}))\n"
    )
    run = subprocess.run([sys.executable, str(Path(check.__file__).resolve()), "--org", "private-org"],
                         cwd=tmp_path, env={"PATH": str(fake_bin)}, capture_output=True, check=True, text=True, timeout=5)
    assert json.loads(run.stdout) == {"status": "CONFIGURED", "ollama_connections": 1,
                                      "scope": "organization_connector_inventory"}
    assert run.stderr == "" and "private" not in run.stdout
