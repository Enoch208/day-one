import copy
import json
import subprocess
import sys

import pytest

from app.verifier import evaluation


def cli(*args):
    return subprocess.run([sys.executable, "-m", "app.verifier.evaluation", *map(str, args)],
                          capture_output=True, text=True, timeout=15)


@pytest.fixture
def measured(tmp_path):
    directory = tmp_path / "development"
    result = cli("run", directory)
    assert result.returncode == 0, result.stderr
    return directory, json.loads(result.stdout)


def test_recounts_from_frozen_cases_without_running_again(measured):
    directory, first = measured
    reread = cli("report", directory, "--expect-sha256", first["ledger_sha256"])
    assert reread.returncode == 0 and json.loads(reread.stdout) == first
    assert first["split"] == "development" and first["family"] == "owned-calculator"
    assert first["held_out_cases"] == 0 and first["provider_receipts"] == 0
    assert first["metrics"]["clean_pass"] == first["metrics"]["verified_repair"] == evaluation.count(1, 1)
    assert first["metrics"]["false_certification"] == evaluation.count(0, 1)
    assert first["metrics"]["studio_handoff"] == evaluation.count(2, 2)
    assert cli("run", directory).returncode == 2
    assert cli("report", directory, "--expect-sha256", "0" * 64).returncode == 2
    assert not any(p.suffix == ".sqlite" for p in directory.iterdir())


def test_partial_evidence_keeps_missing_case_in_denominator(measured):
    directory, _ = measured
    (directory / "incomplete.json").unlink()
    partial = evaluation.report(directory)
    assert partial["cases"][1]["verdict"] == "MISSING"
    assert partial["metrics"]["verified_repair"] == evaluation.count(0, 1)
    assert partial["metrics"]["false_certification"] == evaluation.count(0, 0)
    sealed = json.loads((directory / "complete.json").read_text())
    sealed["content"]["experiment"]["verdict"] = "INCONCLUSIVE"
    (directory / "complete.json").write_text(json.dumps(sealed))
    with pytest.raises(ValueError, match="checksum mismatch"):
        evaluation.report(directory)


def test_inconclusive_replay_is_unchecked_and_objective_failure_is_counted(measured):
    directory, _ = measured
    original = evaluation.load(directory / "incomplete.json")
    path = directory / "incomplete.json"
    for verdict, failed, unchecked in [("INCONCLUSIVE", 0, 1), ("UNRESOLVED", 1, 0)]:
        change = copy.deepcopy(original)
        change["replay"]["verdict"] = verdict
        arm = change["replay"]["arms"]["B"]
        arm["status"] = "ERROR" if unchecked else "FAIL"
        arm["steps"][-1]["stdout"] = "21\n"
        path.unlink()
        evaluation.save(path, change)
        metrics = evaluation.report(directory)["metrics"]
        assert metrics["verified_repair"] == evaluation.count(0, 1)
        assert metrics["false_certification"] == evaluation.count(failed, 1 - unchecked)
        assert metrics["certifications_without_replay"] == unchecked
