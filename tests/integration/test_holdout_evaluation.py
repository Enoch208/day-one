from app.verifier import evaluation, holdout


def case(steps, expected="42\n", family="python", fault="DOCS_MISSING_STEP", localized="install"):
    return {"id": "development-probe", "family": family, "steps": steps, "stdout": expected,
            "fault": fault, "localized": localized}


def test_development_probe_has_independent_witnesses():
    example = case(["input", "environment", "run"])
    evidence = holdout.run_case(example)
    assert evidence["initial"]["signal"] == "SDK_MISSING"
    assert evidence["proposal"] == ["input", "environment", "install", "run"]
    suite = {"cases": [example]}
    row, = holdout.rows_for(suite, {"development-probe": evidence})
    assert row["detected"] and row["localized"] and row["certified"] and row["replayed"]
    assert len({evidence[arm]["id"] for arm in ("initial", "repeated", "assisted", "verification", "replay")}) == 5


def test_false_success_and_denied_route_are_conclusive_without_provider_access():
    false = case(["input", "false-success"], "3\n", "cli", "AGENT_ERROR", "run")
    passed_output = holdout.run_case(false)
    assert passed_output["initial"]["exit"] == 0
    assert passed_output["initial"]["signal"] == "ORACLE_MISMATCH"
    assert passed_output["replay"] is None
    blocked = case(["input", "external"], "ready\n", "http", "POLICY_BLOCK", None)
    receipt = holdout.run_case(blocked, lambda payload: (_ for _ in ()).throw(AssertionError("Unexpected provider call")))
    assert receipt["initial"]["status"] == "BLOCKED" and receipt["provider"] is None


def test_sealed_report_retains_missing_case_in_denominator(tmp_path):
    suite = holdout.load_suite()
    evaluation.save(tmp_path / "header.json", {"suite": suite, "thresholds": suite["thresholds"],
                    "measured_at": "2026-11-29T00:00:00Z", "platform": {}, "implementation_sha256": "f" * 64})
    report = holdout.report(tmp_path)
    clean = sum(row["fault"] == "CLEAN" for row in suite["cases"])
    assert report["metrics"]["clean_pass"] == evaluation.count(0, clean)
    assert len(report["cases"]) >= 20 and all(row["strict"] == "MISSING" for row in report["cases"])
