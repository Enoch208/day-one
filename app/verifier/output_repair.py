"""Diagnose successful SDK calls that return incorrect output using independent examples.

Run with the local copy of CommonMark 0.31.2's spec.json. The three development
examples select a candidate. The upstream examples are reserved for verification.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from markdown_it import MarkdownIt

SPEC_SHA256 = "d431b29d97b6f73e69d547109cf5081578fac931e72afe95639ebe766c1b2a20"
SECTIONS = {"Emphasis and strong emphasis", "ATX headings", "Code spans"}
RULES = ("emphasis", "heading", "backticks")
DEVELOPMENT = [
    {"example": "inline emphasis", "markdown": "some *text*", "html": "<p>some <em>text</em></p>\n"},
    {"example": "heading", "markdown": "# First run", "html": "<h1>First run</h1>\n"},
    {"example": "inline code", "markdown": "use `echo`", "html": "<p>use <code>echo</code></p>\n"},
]


def render(disabled, documents):
    # Only the reviewed SDK and fixed rule names enter the child process.
    payload = json.dumps({"disabled": disabled, "documents": documents})
    proc = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--render"],
                          input=payload, capture_output=True, text=True, check=True, timeout=15)
    return json.loads(proc.stdout)


def witness(disabled, examples):
    actual = render(disabled, [row["markdown"] for row in examples])
    if len(actual) != len(examples):
        raise ValueError("Incomplete renderer output")
    return {"tested": len(actual),
            "output_sha256": hashlib.sha256(json.dumps(actual, ensure_ascii=False).encode()).hexdigest(),
            "mismatches": [row["example"] for row, output in zip(examples, actual) if row["html"] != output]}


def diagnose(disabled, checks, independent):
    candidates = {rule: [item for item in disabled if item != rule] for rule in RULES}
    return verify_candidates(disabled, candidates, checks, independent, witness, "proposed_rule")


def verify_candidates(baseline, candidates, checks, independent, observe, proposal_field):
    """Compare only reviewed alternatives. Both fresh verification arms must agree."""
    if not checks or not independent:
        raise ValueError("Both selection and verification require examples")
    original = observe(baseline, checks)
    record = {"baseline": original, "status": "ABSTAIN", "candidates": {}}
    if not original["mismatches"]:
        independent_run = observe(baseline, independent)
        record.update(verification=independent_run,
                      status="CLEAN" if not independent_run["mismatches"] else "ABSTAIN")
        return record
    repeat = record["repeat"] = observe(baseline, checks)
    if original != repeat:
        return record
    matched = []
    for rule, proposal in candidates.items():
        evidence = record["candidates"][rule] = observe(proposal, checks)
        if not evidence["mismatches"]:
            matched.append((rule, proposal))
    if len(matched) != 1:
        return record
    rule, proposal = matched[0]
    record[proposal_field] = rule
    verification = record["verification"] = observe(proposal, independent)
    if verification["mismatches"]:
        return record
    replay = record["replay"] = observe(proposal, independent)
    if verification == replay:
        record["status"] = "VERIFIED_REPAIR"
    return record


def evaluate(path, *, all_sections=False):
    if version("markdown-it-py") != "4.3.0":
        raise ValueError("Evaluation requires markdown-it-py 4.3.0")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SPEC_SHA256:
        raise ValueError("CommonMark suite digest mismatch")
    suite = json.loads(data)
    cases = suite if all_sections else [row for row in suite if row["section"] in SECTIONS]
    scenarios = {"clean": [], **{rule + "-disabled": [rule] for rule in RULES},
                 "two-rules-disabled": ["heading", "emphasis"]}
    return {"spec_sha256": SPEC_SHA256, "sdk_version": version("markdown-it-py"),
            "sections": sorted({row["section"] for row in cases}), "verification_examples": len(cases),
            "scenarios": {name: diagnose(disabled, DEVELOPMENT, cases) for name, disabled in scenarios.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--spec", type=Path)
    mode.add_argument("--render", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--all-sections", action="store_true", help="Verify every published CommonMark example")
    args = parser.parse_args()
    if args.render:
        task = json.load(sys.stdin)
        renderer = MarkdownIt().disable(task["disabled"])
        print(json.dumps([renderer.render(text) for text in task["documents"]]))
    else:
        print(json.dumps(evaluate(args.spec, all_sections=args.all_sections), indent=2))
