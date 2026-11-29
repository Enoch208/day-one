import argparse
import hashlib
import json
from pathlib import Path

from app.verifier.holdout import heldout_metrics

FILE = Path(__file__).resolve().parents[1] / "targets/release_evidence.json"


def verify(path, expected):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected:
        raise ValueError("Evidence digest mismatch")
    proof = json.loads(raw)
    if proof["format"] != "day-one-reviewed-evidence-v1":
        raise ValueError("Unknown evidence format")
    cases = proof["heldout"]["cases"]
    ids = [row["id"] for row in cases]
    if len(ids) != len(set(ids)) or not ids:
        raise ValueError("Evidence has missing or reused case IDs")
    metrics = heldout_metrics(cases)
    if metrics != proof["heldout"]["metrics"]:
        raise ValueError("Evidence counters disagree with case outcomes")
    return {"sha256": digest, "evidence_commit": proof["evidence_commit"], "metrics": metrics}


def main():
    parser = argparse.ArgumentParser(description="Check the reviewed evidence digest and recount its cases")
    parser.add_argument("--file", type=Path, default=FILE)
    parser.add_argument("--expect-sha256", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.file, args.expect_sha256), indent=2))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.exit(2, f"Evidence verification failed: {error}\n")


if __name__ == "__main__":
    main()
