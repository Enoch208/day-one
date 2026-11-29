import argparse
import hashlib
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx

from app.orchestrator.fixture import revision
from app.verifier import evaluation, judgment, judgment_jev

ROOT = Path(__file__).resolve().parents[2]
SUITE = ROOT / "eval/heldout/suite.json"
SETUP = {"install", "stale", "input", "environment"}
OPERATIONS = {"run", "wrong-file", "wrong-flag", "wrong-result", "false-success", "auth", "transient"}
SKIPS = {"UNSUPPORTED", "POLICY_BLOCK", "MISSING_AUTH", "UPSTREAM_OR_NETWORK", "AGENT_ERROR"}
SOURCE = {
    "python": '''import os, sys
from helper import double, abi
if abi != 2: sys.exit("ABI_MISMATCH")
if os.getenv("MODE") != "ready": sys.exit("MODE_REQUIRED")
data = int(open(sys.argv[1], encoding="utf-8").read())
print(double(data) - (21 if len(sys.argv) > 2 else 0))
''',
    "node": '''import { upper, abi } from "./helper.mjs";
import { readFileSync } from "node:fs";
if (abi !== 2) { console.error("ABI_MISMATCH"); process.exit(65); }
if (process.env.MODE !== "ready") { console.error("MODE_REQUIRED"); process.exit(78); }
if (process.argv[2] !== "read") { console.error("FLAG_UNKNOWN"); process.exit(64); }
console.log(upper(readFileSync("input.txt","utf8").trim()));
''',
    "cli": '''set -eu
case "$1" in
  count) wc -l < input.txt | tr -d ' ' ;;
  announce) printf 'Done successfully\n' ;;
  *) printf 'FLAG_UNKNOWN\n' >&2; exit 64 ;;
esac
''',
}
FIXTURES = {"python": "21\n", "node": "hello\n", "cli": "one\ntwo\nthree\n", "http": "ready\n"}


def load_suite(path=SUITE):
    suite = json.loads(path.read_bytes())
    if suite["schema"] != "day-one/heldout-v1" or suite["thresholds"] != judgment.THRESHOLDS:
        raise ValueError("The holdout schema or scoring thresholds changed")
    cases = suite["cases"]
    if len({row["id"] for row in cases}) != len(cases):
        raise ValueError("The holdout contains duplicate cases")
    for case in cases:
        if (case["family"] not in FIXTURES or not case["id"].replace("-", "").isalnum()
                or not 1 <= len(case["steps"]) <= 4 or
                set(case["steps"]) - SETUP - OPERATIONS - {"unsupported", "external"}):
            raise ValueError("Unexpected held-out operation")
    return suite


def http_trial(root, mode):
    class Application(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if mode == "auth":
                return self.send_error(401)
            if mode == "transient":
                return self.send_error(503)
            if self.path != "/ready" or not (root / "input.txt").is_file():
                marker = b"ROUTE_UNKNOWN" if self.path != "/ready" else b"CONTENT_MISSING"
                self.send_response(404)
                self.end_headers()
                self.wfile.write(marker)
                return
            payload = (root / "input.txt").read_bytes()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(payload)

    with HTTPServer(("127.0.0.1", 0), Application) as server, ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(server.serve_forever, 0.05)
        try:
            route = "/missing" if mode == "wrong-file" else "/ready"
            with httpx.Client(trust_env=False, follow_redirects=False, timeout=3) as client:
                response = client.get(f"http://127.0.0.1:{server.server_port}" + route)
        finally:
            server.shutdown()
            job.result(timeout=2)
    status = response.status_code
    signal = {401: "AUTH_REQUIRED", 503: "UPSTREAM_UNAVAILABLE"}.get(status, "")
    if status == 404 and response.text in {"ROUTE_UNKNOWN", "CONTENT_MISSING"}:
        signal = response.text
    return {"exit": 0 if status == 200 else 1, "stdout": response.text if status == 200 else "",
            "signal": signal, "http": status}


def subprocess_trial(family, model, root, env):
    command = {
        "python": [sys.executable, "-E", "-s", "-S", "-B", "main.py", "missing.txt" if model == "wrong-file" else "input.txt"],
        "node": ["node", "main.mjs", "misspelled" if model == "wrong-flag" else "read"],
        "cli": ["/bin/sh", "main.sh", {"wrong-flag": "missing", "false-success": "announce"}.get(model, "count")],
    }[family]
    if family == "python" and model == "wrong-result":
        command.append("legacy")
    run = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=4)
    output = run.stdout if run.stdout in {"", "42\n", "21\n", "HELLO\n", "3\n", "Done successfully\n"} else "WITHHELD"
    diagnostic = run.stderr
    if "No module named 'helper'" in diagnostic or "ERR_MODULE_NOT_FOUND" in diagnostic:
        signal = "SDK_MISSING"
    elif "No such file" in diagnostic or "ENOENT" in diagnostic or "cannot open input.txt" in diagnostic:
        signal = "INPUT_MISSING"
    else:
        signal = next((code for code in ("FLAG_UNKNOWN", "ABI_MISMATCH", "MODE_REQUIRED") if code in diagnostic), "")
    return {"exit": run.returncode, "stdout": output, "signal": signal}


def attempt(case, steps):
    trace = {"id": str(uuid4()), "plan_sha256": revision(steps)}
    start = time.monotonic()
    family = case["family"]
    if steps[-1] in {"unsupported", "external"}:
        return {**trace, "status": "BLOCKED", "signal": "UNSUPPORTED" if steps[-1] == "unsupported" else "POLICY_BLOCK"}
    try:
        with TemporaryDirectory(prefix="dayone-heldout-") as scratch:
            root = Path(scratch)
            env = {"PATH": os.environ.get("PATH", os.defpath), "LC_ALL": "C.UTF-8"}
            if family in SOURCE:
                (root / {"python": "main.py", "node": "main.mjs", "cli": "main.sh"}[family]).write_text(SOURCE[family])
            for step in steps[:-1]:
                if step in {"install", "stale"}:
                    abi = 2 if step == "install" else 1
                    if family == "python":
                        (root / "helper.py").write_text(f"abi={abi}\ndef double(x): return 2*x\n")
                    elif family == "node":
                        (root / "helper.mjs").write_text(f"export const abi={abi}; export const upper=s=>s.toUpperCase();\n")
                elif step == "input":
                    (root / "input.txt").write_text(FIXTURES[family])
                elif step == "environment":
                    env["MODE"] = "ready"
            received = http_trial(root, steps[-1]) if family == "http" else subprocess_trial(family, steps[-1], root, env)
    except (OSError, subprocess.TimeoutExpired, httpx.HTTPError) as error:
        return {**trace, "status": "INCONCLUSIVE", "signal": type(error).__name__}
    passed = received["exit"] == 0 and received["stdout"] == case["stdout"]
    if not passed and not received["signal"] and received["exit"] == 0:
        received["signal"] = "ORACLE_MISMATCH"
    return {**trace, **received, "status": "PASS" if passed else "FAIL",
            "elapsed_ms": round(1000 * (time.monotonic() - start))}


def hypothesis(steps, observed):
    signal = observed["signal"]
    if signal in {"SDK_MISSING", "CONTENT_MISSING", "MODE_REQUIRED"}:
        return "DOCS_MISSING_STEP", {"SDK_MISSING": "install", "CONTENT_MISSING": "input", "MODE_REQUIRED": "environment"}[signal]
    if signal == "ABI_MISMATCH":
        return "DOCS_STALE", "install"
    if signal in {"FLAG_UNKNOWN", "ROUTE_UNKNOWN"}:
        return "DOCS_WRONG_COMMAND", "run"
    if signal == "INPUT_MISSING":
        return ("DOCS_MISSING_STEP", "input") if "input" not in steps else ("DOCS_WRONG_COMMAND", "run")
    if signal == "ORACLE_MISMATCH":
        return "UNKNOWN", None
    return {"AUTH_REQUIRED": "MISSING_AUTH", "UPSTREAM_UNAVAILABLE": "UPSTREAM_OR_NETWORK"}.get(signal, signal), None


def action(steps, diagnosis, step):
    if diagnosis == "DOCS_STALE":
        return ["install" if s == "stale" else s for s in steps]
    if diagnosis == "DOCS_WRONG_COMMAND":
        return [*steps[:-1], "run"]
    if diagnosis == "DOCS_MISSING_STEP" and step in SETUP and step not in steps:
        return [*steps[:-1], step, steps[-1]]
    return None


def state_for(case, initial, repeated):
    state = {
        "target": "controlled-" + case["family"], "operation": "documented operation",
        "system": platform.system(), "profile": "heldout-fixed-local-v1",
        "scope": "owned synthetic quickstart in a fresh workspace", "verbatim": True,
        "signal": "UPSTREAM_OR_NETWORK" if initial["signal"] == "UPSTREAM_UNAVAILABLE" else initial["signal"],
        "baseline": initial["status"], "exit_nonzero": initial.get("exit", 0) != 0, "reproduced": repeated,
        "comparable": repeated, "final_observation": "stdout present" if initial.get("stdout") else "no stdout",
        "oracle": initial["status"] if initial["status"] in {"PASS", "FAIL"} else "UNAVAILABLE",
        "has_deterministic_oracle": initial["status"] in {"PASS", "FAIL"},
    }
    return state


def run_case(case, assess=None):
    steps = case["steps"]
    initial = attempt(case, steps)
    diagnosis, located = hypothesis(steps, initial)
    repeated = attempt(case, steps) if diagnosis.startswith("DOCS_") else None
    matching = bool(repeated and repeated["status"] == initial["status"] == "FAIL" and
                    (repeated["exit"], repeated["stdout"], repeated["signal"]) ==
                    (initial["exit"], initial["stdout"], initial["signal"]))
    proposal = action(steps, diagnosis, located) if matching else None
    assisted = attempt(case, proposal) if proposal else None
    verification = attempt(case, proposal) if assisted and assisted["status"] == "PASS" else None
    certified = bool(verification and verification["status"] == "PASS")
    replay = attempt(case, proposal) if certified else None
    state = state_for(case, initial, matching)
    call = None
    if assess and initial["status"] in {"PASS", "FAIL"}:
        payload = {k: v for k, v in state.items() if k not in {"oracle", "has_deterministic_oracle"}}
        call = assess(payload)
    decision = judgment.assess_policy(state, call.get("answers") if call else None)["attribution"]
    return {"id": case["id"], "initial": initial, "repeated": repeated, "assisted": assisted,
            "verification": verification, "replay": replay, "candidate": decision, "proposal": proposal,
            "diagnosis": diagnosis, "localized": located, "provider": call}


def proved(case, evidence, steps):
    return bool(evidence and evidence["status"] == "PASS" and evidence.get("exit") == 0 and
                evidence.get("stdout") == case["stdout"] and evidence["plan_sha256"] == revision(steps))


def rows_for(suite, saved):
    rows = []
    for case in suite["cases"]:
        evidence = saved[case["id"]] or {}
        receipts = [evidence.get(k) for k in ("initial", "repeated", "assisted", "verification", "replay")]
        ids = [receipt["id"] for receipt in receipts if receipt]
        if len(ids) != len(set(ids)) or evidence and evidence["id"] != case["id"]:
            raise ValueError("Reused arm or mismatched case identity")
        initial, repeat, assisted, verification, replay = receipts
        reproduced = bool(initial and repeat and initial["status"] == repeat["status"] == "FAIL" and
                          initial["plan_sha256"] == repeat["plan_sha256"] == revision(case["steps"]) and
                          (initial["exit"], initial["stdout"], initial["signal"]) ==
                          (repeat["exit"], repeat["stdout"], repeat["signal"]))
        proposal = evidence.get("proposal")
        diagnosed, located = hypothesis(case["steps"], initial) if initial else (None, None)
        if evidence and (evidence["diagnosis"], evidence["localized"]) != (diagnosed, located):
            raise ValueError("The recorded diagnosis does not follow the observed signal")
        if proposal != (action(case["steps"], diagnosed, located) if reproduced else None):
            raise ValueError("The recorded proposal does not follow the bounded rule")
        recovered = proved(case, assisted, proposal)
        certified = recovered and proved(case, verification, proposal)
        independently_passed = certified and proved(case, replay, proposal)
        row = {"id": case["id"], "family": case["family"], "truth": case["fault"],
               "strict": initial["status"] if initial else "MISSING", "strict_pass": proved(case, initial, case["steps"]),
               "signal": initial["signal"] if initial else "MISSING", "detected": reproduced,
               "localized": bool(reproduced and evidence.get("localized") == case["localized"]),
               "diagnosed": evidence.get("diagnosis"), "assisted": recovered,
               "certified": certified, "replayed": independently_passed, "replay_status": replay["status"] if replay else None,
               "candidate": evidence.get("candidate"), "provider": (evidence.get("provider") or {}).get("status")}
        rows.append(row)
    return rows


def calibration(suite, rows, saved):
    bins = [{"correct": 0, "total": 0} for _ in range(len(suite["bands"]) + 1)]
    unscored, accepted, tokens = 0, 0, 0
    models = set()
    for row in rows:
        call = (saved[row["id"]] or {}).get("provider") or {}
        accepted += int(call.get("status") == "ACCEPTED")
        tokens += (call.get("usage") or {}).get("input_tokens", 0)
        if call.get("model"):
            models.add(call["model"])
        if row["truth"] == "CLEAN":
            continue
        fault = (call.get("answers") or {}).get("fault")
        if not fault:
            unscored += 1
            continue
        probability = fault["probabilities"][fault["choice"]]
        bucket = bins[sum(probability >= edge for edge in suite["bands"])]
        bucket["total"] += 1
        bucket["correct"] += int(fault["choice"] == row["truth"])
    return {"bands": suite["bands"], "fault": bins, "unscored_nonclean": unscored,
            "accepted": accepted, "input_tokens": tokens, "models": sorted(models)}


def heldout_metrics(rows):
    clean = [r for r in rows if r["truth"] == "CLEAN"]
    defects = [r for r in rows if r["truth"].startswith("DOCS_")]
    certified = [r for r in rows if r["certified"]]
    checked = [r for r in certified if r["replay_status"] in {"PASS", "FAIL"}]
    count = evaluation.count
    return {
        "clean_pass": count(sum(r["strict_pass"] for r in clean), len(clean)),
        "mutation_detection": count(sum(r["detected"] for r in defects), len(defects)),
        "localization": count(sum(r["localized"] for r in defects), sum(r["detected"] for r in defects)),
        "rule_classification": count(sum(r["diagnosed"] == r["truth"] for r in defects), len(defects)),
        "assisted_recovery": count(sum(r["assisted"] for r in defects), len(defects)),
        "verified_recovery": count(sum(r["certified"] and r["replayed"] for r in defects), len(defects)),
        "false_certification": count(sum(not r["replayed"] for r in checked), len(checked)),
        "unchecked_certifications": len(certified) - len(checked),
        "clean_docs_candidates": count(sum(r["candidate"] == "AWAITING_OWNER_REVIEW" for r in clean), len(clean)),
    }


def report(directory, expected=None):
    header = evaluation.load(directory / "header.json")
    suite = header["suite"]
    if suite != load_suite() or header["thresholds"] != judgment.THRESHOLDS:
        raise ValueError("Recorded evaluation does not match the frozen holdout")
    saved = {}
    for case in suite["cases"]:
        path = directory / (case["id"] + ".json")
        saved[case["id"]] = evaluation.load(path) if path.exists() else None
    sha = revision({"header": header, "cases": saved})
    if expected and expected != sha:
        raise ValueError("Holdout ledger checksum mismatch")
    rows = rows_for(suite, saved)
    exclusions = [r for r in rows if r["truth"] in SKIPS]
    return {
        "split": "held-out", "cases": rows, "ledger_sha256": sha, "frozen_sha256": revision(suite),
        "measured_at": header["measured_at"], "platform": header["platform"],
        "implementation_sha256": header["implementation_sha256"],
        "metrics": heldout_metrics(rows),
        "exclusions": [r["id"] for r in exclusions], "jev": calibration(suite, rows, saved),
    }


def measure(directory, connection=None):
    suite = load_suite()
    if not shutil.which("node"):
        raise ValueError("Node is required for the frozen holdout")
    if connection and not judgment_jev.CONNECTION_ID.fullmatch(connection):
        raise ValueError("The Fly Jev connection ID is invalid")
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    evaluation.save(directory / "header.json", {
        "suite": suite, "measured_at": datetime.now(UTC).isoformat(), "thresholds": judgment.THRESHOLDS,
        "implementation_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "platform": {"system": platform.system(), "python": platform.python_version(),
                     "node": subprocess.check_output(["node", "--version"], text=True, timeout=4).strip()},
    })
    cases = list(suite["cases"])
    random.Random(suite["seed"]).shuffle(cases)
    disabled = False

    def assess(payload):
        nonlocal disabled
        if disabled:
            return {"status": "SKIPPED_AFTER_PROVIDER_ERROR"}
        receipt = judgment_jev.assess(payload, connection_id=connection)
        disabled = receipt.get("http_status") in {401, 402, 403, 429} or receipt["status"] == "TIMEOUT"
        return receipt

    for case in cases:
        evaluation.save(directory / (case["id"] + ".json"), run_case(case, assess if connection else None))


def main():
    parser = argparse.ArgumentParser(description="Run or recount the fixed Day One holdout")
    parser.add_argument("command", choices=("run", "report"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--expect-sha256")
    parser.add_argument("--fly-jev", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "run":
            connection = os.environ["DAY_ONE_JEV_CONNECTION_ID"] if args.fly_jev else None
            measure(args.directory, connection)
        print(json.dumps(report(args.directory, args.expect_sha256), indent=2))
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(2, f"Holdout failed: {error}\n")


if __name__ == "__main__":
    main()
