import argparse
import asyncio
import json
import os
import statistics
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from app.orchestrator.fixture import MISSING_SDK, check_result, preview, revision
from app.verifier import packet
from app.verifier.replay import replay

CASES = {"complete": "clean", "incomplete": "missing-prerequisite"}
SCHEMA = "day-one/calculator-development-v1"


def save(path, value):
    with path.open("x") as output:
        json.dump({"sha256": revision(value), "content": value}, output, indent=2)
        output.write("\n")


def load(path):
    envelope = json.loads(path.read_bytes())
    if revision(envelope["content"]) != envelope["sha256"]:
        raise ValueError(f"Evidence checksum mismatch in {path.name}")
    return envelope["content"]


async def collect(http, guide):
    evidence = {}
    try:
        async def call(method, path, body=None):
            response = await http.request(method, path, json=body)
            response.raise_for_status()
            return response.json()

        draft = await call("POST", "/api/preflight", {"guide": guide})
        evidence["plan"] = draft["plan"]
        approved = await call("POST", "/api/approvals", {"guide": guide, "revision": draft["revision"]})
        req = await call("POST", "/api/requests", {"revision": approved["revision"], "idempotency_key": guide})
        route = "/api/requests/" + req["request_id"]
        evidence["baseline"] = await call("POST", route + "/run")
        evidence["experiment"] = await call("POST", route + "/experiment", {"allow_fixture_install": True, "repair_mode": "fixture"})
        evidence["judgment"] = await call("GET", route + "/judgment")
        if evidence["experiment"]["verdict"] == "VERIFIED_REPAIR":
            archived = await call("GET", route + "/repair-packet")
            evidence["replay"] = replay(archived, evidence["experiment"]["packet_sha256"])
        if evidence["experiment"]["verdict"] in {"NOT_NEEDED", "VERIFIED_REPAIR"}:
            evidence["handoff_attempted"] = True
            evidence["handoff"] = await call("POST", route + "/handoff")
    except httpx.HTTPStatusError as error:
        evidence["error"] = {"stage": error.request.url.path.rsplit("/", 1)[-1], "http_status": error.response.status_code}
    except (ValueError, OSError) as error:
        evidence["error"] = {"type": type(error).__name__}
    return evidence


@contextmanager
def local_service_environment(db_path, origin):
    settings = {"DAY_ONE_ORIGIN": origin, "DAY_ONE_DB": str(db_path)}
    previous = {key: os.environ.get(key) for key in settings}
    os.environ.update(settings)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                del os.environ[key]
            else:
                os.environ[key] = value


async def run(directory):
    from app.main import app

    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(directory / "suite.json", {
        "schema": SCHEMA, "split": "development", "family": "owned-calculator", "cases": CASES,
        "revisions": {guide: revision(preview(guide)) for guide in CASES}, "implementation": packet.implementation(),
        "created_at": datetime.now(UTC).isoformat(),
    })
    origin = "https://dayone-evaluation.test"
    for guide in CASES:
        with (TemporaryDirectory(prefix="dayone-dev-eval-") as scratch,
              local_service_environment(Path(scratch) / "private.sqlite", origin)):
            async with app.router.lifespan_context(app):
                credential = app.state.owners.create_owner("development-evaluation")
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=origin,
                                             headers={"Origin": origin}, trust_env=False) as http:
                    login = await http.post("/api/session", headers={"Authorization": f"Bearer {credential}"})
                    login.raise_for_status()
                    try:
                        observations = await collect(http, guide)
                    finally:
                        await http.delete("/api/session")
            save(directory / f"{guide}.json", observations)


def count(num, den):
    return {"numerator": num, "denominator": den}


def case_result(guide, evidence, expected_revision):
    case = {"guide": guide, "ground_truth": CASES[guide], "attempted": False, "strict_pass": False, "reproduced": False,
            "localized": False, "assisted_pass": False, "certified": False, "independent_replay": None,
            "handoff_attempted": False, "handoff_pass": False, "rule_class": None, "arm_duration_ms": {}, "provider_receipts": 0}
    if evidence is None:
        return {**case, "verdict": "MISSING"}
    plan = evidence.get("plan")
    if plan and (plan["guide"] != guide or revision(plan) != expected_revision):
        raise ValueError(f"The recorded plan for {guide} differs from its frozen revision")
    proof = evidence.get("experiment", {})
    arms = proof.get("arms", {})
    baseline = evidence.get("baseline", {})
    a = arms.get("A", {})
    patched = {**plan, "steps": ["install-sdk", "calculate"]} if plan else None
    if proof and proof.get("repair_mode") != "fixture":
        raise ValueError("Unexpected repair mode for the frozen development suite")
    restored = evidence.get("replay", {})
    handoff = evidence.get("handoff", {})
    judgment = evidence.get("judgment", {})
    journal = handoff.get("receipt", {})
    observations = journal.get("observations", [])
    case.update(
        attempted=bool(baseline), request_id=baseline.get("request_key"), verdict=proof.get("verdict", "MISSING"),
        strict_pass=bool(plan and baseline.get("state") == "PASSED" and a and packet.verified_trace(plan, a)),
        reproduced=bool(plan and a and "A-prime" in arms and packet.reproduced_failure(plan, arms)),
        localized=any(s.get("step") == "calculate" and s.get("diagnostic") == MISSING_SDK and s.get("exit_code") for s in a.get("steps", [])),
        assisted_pass=bool(patched and "X" in arms and packet.verified_trace(patched, arms["X"])),
        certified=proof.get("verdict") == "VERIFIED_REPAIR", handoff_attempted=evidence.get("handoff_attempted", False),
        handoff_pass=bool(plan and handoff.get("state") == "READY" and check_result(plan, observations)),
        rule_class=judgment.get("assessment", {}).get("rule_hypothesis"),
        provider_receipts=int(judgment.get("provider", {}).get("status") == "ACCEPTED") + int("connector" in proof),
        arm_duration_ms={name: arm["duration_ms"] for name, arm in arms.items() if "duration_ms" in arm},
    )
    if restored:
        if restored.get("packet_sha256") != proof.get("packet_sha256"):
            raise ValueError("Independent replay references a different repair packet")
        repeated = restored.get("arms", {})
        b = repeated.get("B", {})
        if plan and set(repeated) == {"A", "A-prime", "X", "B"} and packet.reproduced_failure(plan, repeated):
            if restored.get("verdict") == "VERIFIED_REPAIR" and packet.repaired_verdict(plan, patched, repeated) == "VERIFIED_REPAIR":
                case["independent_replay"] = True
            elif b.get("status") == "FAIL" and b.get("revision") == revision(patched) and not check_result(plan, b.get("steps", [])):
                case["independent_replay"] = False
    if "error" in evidence:
        case["error"] = evidence["error"]
    return case


def report(directory, expected_digest=None):
    suite = load(directory / "suite.json")
    if suite["schema"] != SCHEMA or suite["cases"] != CASES or suite["split"] != "development" or suite["family"] != "owned-calculator":
        raise ValueError("Unknown development suite")
    raw = {}
    for key in CASES:
        path = directory / f"{key}.json"
        raw[key] = load(path) if path.exists() else None
    digest = revision({"suite": suite, "cases": raw})
    if expected_digest and digest != expected_digest:
        raise ValueError("Development ledger differs from the supplied digest")
    rows = [case_result(key, raw[key], suite["revisions"][key]) for key in CASES]
    clean, mutant = rows
    certified = [row for row in rows if row["certified"]]
    checked = [row for row in certified if row["independent_replay"] is not None]
    classified = mutant["rule_class"] not in (None, "UNKNOWN")
    durations = [v for row in rows for v in row["arm_duration_ms"].values()]
    return {
        "split": "development", "family": suite["family"], "held_out_cases": 0, "ledger_sha256": digest, "cases": rows,
        "metrics": {
            "clean_pass": count(int(clean["strict_pass"]), 1), "mutation_detection": count(int(mutant["reproduced"]), 1),
            "localization": count(int(mutant["localized"] and mutant["reproduced"]), int(mutant["reproduced"])),
            "rule_classification": count(int(mutant["rule_class"] == "MISSING_PREREQUISITE"), int(classified)),
            "unclassified_mutations": int(not classified),
            "assisted_recovery": count(int(mutant["assisted_pass"]), 1),
            "verified_repair": count(int(mutant["certified"] and mutant["independent_replay"] is True), 1),
            "false_certification": count(sum(row["independent_replay"] is False for row in checked), len(checked)),
            "certifications_without_replay": len(certified) - len(checked),
            "studio_handoff": count(sum(row["handoff_pass"] for row in rows), sum(row["handoff_attempted"] for row in rows)),
            "arm_duration_ms": {"n": len(durations), "median": statistics.median(durations) if durations else None,
                                "minimum": min(durations, default=None), "maximum": max(durations, default=None)},
        },
        "assistance": "owned-calculator-rule-v1", "provider_receipts": sum(row["provider_receipts"] for row in rows),
        "unmeasured": ["model comparison", "Bare/Stock contrast", "Jev calibration",
                                              "public false findings", "external connector outcomes"],
    }


def main():
    parser = argparse.ArgumentParser(description="Run or recount the private calculator development evaluation")
    parser.add_argument("command", choices=["run", "report"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--expect-sha256")
    args = parser.parse_args()
    try:
        if args.command == "run":
            asyncio.run(run(args.directory))
        print(json.dumps(report(args.directory, args.expect_sha256), indent=2))
    except (ValueError, OSError, KeyError, TypeError, httpx.HTTPError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
