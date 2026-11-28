import json
import os
import shutil
import subprocess
import tempfile

import pytest

from app.orchestrator import fixture
from app.orchestrator.requests import RequestStore


def trusted_example(tmp_path, monkeypatch, source):
    target = tmp_path / "owned"
    shutil.copytree(fixture.FIXTURE, target)
    (target / "example.py").write_text(source)
    monkeypatch.setattr(fixture, "FIXTURE", target)
    return fixture.preview("complete")


def test_profile_records_fresh_cwd_and_clean_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("DAY_ONE_TEST_SENTINEL", "parent-private-value")
    plan = trusted_example(tmp_path, monkeypatch, """
from pathlib import Path
import os
import sys

assert 'DAY_ONE_TEST_SENTINEL' not in os.environ
assert sys.stdin.read() == ''
assert sorted(path.name for path in Path.cwd().iterdir()) == ['day_one_calc.py', 'example.py']
Path('prior-arm.canary').write_text('owned canary')
print(42)
""")
    for _ in range(2):
        events = list(fixture.execute(plan))
        assert fixture.check_result(plan, events)
        profile = events[-1]["runner"]
        assert profile["python"] == plan["python"] and profile["profile"] == plan["profile"]
        assert profile["initial_workspace"] == "empty" and profile["process_group"] == "cleared"
        assert not profile["inherited_environment"] and profile["stdin"] == "devnull"
        assert str(tmp_path) not in json.dumps(events)


def test_only_trusted_plans_and_empty_workspace_can_run(tmp_path):
    plan = fixture.preview("complete")
    for changes in ({"example": "print(123)"}, {"steps": ["calculate"]}, {"steps": ["install-sdk"] * 5}):
        with pytest.raises(ValueError, match="approved calculator"):
            list(fixture.execute_in({**plan, **changes}, tmp_path))
        assert not list(tmp_path.iterdir())
    existing = tmp_path / "example.py"
    existing.write_text("owner contents")
    with pytest.raises(OSError, match="empty workspace"):
        list(fixture.execute_in(plan, tmp_path))
    assert existing.read_text() == "owner contents"


def test_private_output_is_withheld_before_persistence(tmp_path, monkeypatch):
    plan = trusted_example(tmp_path, monkeypatch, """
import sys
print('private stdout canary')
print('private stderr canary', file=sys.stderr)
""")
    store = RequestStore(tmp_path / "requests.db")
    store.approve("privacy", "complete", fixture.revision(plan))
    report = store.run("privacy")
    assert report["state"] == "FAILED"
    last = report["events"][-2]["payload"]
    assert last["exit_code"] == 0 and last["stdout"] == "[output withheld]"
    assert last["diagnostic"] == "Calculator emitted stderr"
    assert "canary" not in json.dumps(report["events"])


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_evidence_budget_is_shared_and_prevents_pass(tmp_path, monkeypatch, stream):
    monkeypatch.setattr(fixture, "OUTPUT_LIMIT_BYTES", 80)
    plan = trusted_example(tmp_path, monkeypatch, f"""
import sys
sys.{stream}.write('a' * 76)
sys.{'stderr' if stream == 'stdout' else 'stdout'}.write('b' * 8)
""")
    store = RequestStore(tmp_path / "limits.db")
    store.approve("oversize", "complete", fixture.revision(plan))
    report = store.run("oversize")
    assert report["state"] == "FAILED_INTERNAL"
    assert report["events"][-1]["payload"] == {"error": "FixtureOutputLimitExceeded"}


def test_timeout_cleans_entire_process_group(tmp_path, monkeypatch):
    pid_path = tmp_path / "child-pid"
    plan = trusted_example(tmp_path, monkeypatch, f"""
import os
import time
from pathlib import Path

if os.fork() == 0:
    Path({str(pid_path)!r}).write_text(str(os.getpid()))
time.sleep(20)
""")
    monkeypatch.setattr(fixture, "COMMAND_TIMEOUT_SECONDS", 0.5)
    with pytest.raises(subprocess.TimeoutExpired):
        list(fixture.execute(plan))
    child = int(pid_path.read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(child, 0)


def test_cancel_after_first_step_releases_temporary_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    run = fixture.execute(fixture.preview("complete"))
    assert next(run)["step"] == "install-sdk"
    directory, = tmp_path.iterdir()
    assert directory.is_dir()
    run.close()
    assert not directory.exists()
