"""Retrospective diagnosis of the sealed Python wrong-result case in local workspaces."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from app.verifier import holdout
from app.verifier.output_repair import verify_candidates

# These expected outputs are frozen independently of the program being checked.
DEVELOPMENT = [(21, "42\n"), (5, "10\n")]
VERIFICATION = [(-9, "-18\n"), (0, "0\n"), (1, "2\n"), (13, "26\n"), (32, "64\n"), (101, "202\n")]


def witness(options, probes):
    results = []
    mismatches = []
    for number, expected in probes:
        with TemporaryDirectory(prefix="dayone-command-check-") as temp:
            root = Path(temp)
            (root / "main.py").write_text(holdout.SOURCE["python"])
            (root / "helper.py").write_text("abi=2\ndef double(x): return 2*x\n")
            (root / "input.txt").write_text(str(number) + "\n")
            call = subprocess.run([sys.executable, "-E", "-s", "-S", "-B", "main.py", "input.txt", *options],
                                  cwd=root, env={"MODE": "ready", "LC_ALL": "C"}, capture_output=True,
                                  text=True, check=False, timeout=4)
        results.append([call.returncode, call.stdout, call.stderr])
        if call.returncode or call.stdout != expected or call.stderr:
            mismatches.append(number)
    return {"tested": len(probes), "output_sha256": hashlib.sha256(json.dumps(results).encode()).hexdigest(),
            "mismatches": mismatches}


def evaluate():
    suite = holdout.load_suite()
    suite_digest = holdout.revision(suite)
    if suite_digest != "3eb0582549d05154a8142a555fca56754b13a9e5f82303ce78670cab130a83d4":
        raise ValueError("The frozen reference suite changed")
    case = next(row for row in suite["cases"] if row["id"] == "python-wrong-result")
    original = holdout.attempt(case, case["steps"])
    if (original["status"], original["exit"], original["stdout"]) != ("FAIL", 0, "21\n"):
        raise ValueError("The original mismatch did not reproduce")
    # Only optional arguments are editable; executable, input file, SDK and oracle are fixed.
    optional = ["legacy"]
    edits = {"omit " + arg: optional[:i] + optional[i+1:] for i, arg in enumerate(optional)}
    diagnosis = verify_candidates(optional, edits, DEVELOPMENT, VERIFICATION, witness, "selected_edit")
    corrected = holdout.attempt(case, [*case["steps"][:-1], "run"]) if diagnosis["status"] == "VERIFIED_REPAIR" else None
    passed = bool(corrected and corrected["status"] == "PASS" and corrected["stdout"] == case["stdout"])
    return {"case": case["id"], "scope": "local retrospective regression", "suite_sha256": suite_digest,
            "original_stdout": original["stdout"], "expected_stdout": case["stdout"],
            "corrected_stdout": corrected["stdout"] if corrected else None, "recovered": passed,
            "development_probes": DEVELOPMENT, "verification_probes": VERIFICATION, "diagnosis": diagnosis}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
