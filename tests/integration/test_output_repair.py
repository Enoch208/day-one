from app.verifier.output_repair import DEVELOPMENT, diagnose


def test_successful_process_requires_matching_independent_outputs():
    edges = [{"example": "strong", "markdown": "**hello**", "html": "<p><strong>hello</strong></p>\n"}]
    fixed = diagnose(["emphasis"], DEVELOPMENT, edges)
    assert fixed["status"] == "VERIFIED_REPAIR" and fixed["proposed_rule"] == "emphasis"
    assert fixed["repeat"] == fixed["baseline"]
    assert fixed["replay"] == fixed["verification"]
    assert diagnose(["emphasis", "heading"], DEVELOPMENT, edges)["status"] == "ABSTAIN"
    contradictory = [{**edges[0], "html": "<p>unrelated</p>\n"}]
    rejected = diagnose(["emphasis"], DEVELOPMENT, contradictory)
    assert rejected["status"] == "ABSTAIN" and "replay" not in rejected


def test_published_wrong_result_followup_can_be_regenerated():
    import json
    from pathlib import Path
    from app.verifier import wrong_result_regression

    record = wrong_result_regression.evaluate()
    published = Path(__file__).resolve().parents[2] / "targets/hero/python-wrong-result-regression.json"
    assert json.loads(json.dumps(record)) == json.loads(published.read_bytes())
    assert record["recovered"] and record["original_stdout"] == "21\n" and record["corrected_stdout"] == "42\n"
