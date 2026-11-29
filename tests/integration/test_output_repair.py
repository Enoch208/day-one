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
