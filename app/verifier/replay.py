import argparse
import json
from pathlib import Path

from app.orchestrator.fixture import preview, revision
from app.verifier import packet
from app.verifier.experiment import observe


def validate(document, expected_digest):
    body = {name: value for name, value in document.items() if name != "sha256"}
    digest = revision(body)
    if document.get("sha256") != digest or (expected_digest is not None and digest != expected_digest):
        raise packet.PacketUnavailable("Repair packet checksum mismatch")
    if body["schema"] != packet.SCHEMA or body["scope"] != "private-owned-calculator" or body["verdict"] != "VERIFIED_REPAIR":
        raise packet.PacketUnavailable("Only verified, owned calculator packets can be replayed")
    plan = preview("incomplete")
    if body["original"] != packet.original_manifest(plan) or body["source"] != packet.source_snapshot(plan):
        raise packet.PacketUnavailable("The installed fixture differs from the frozen input")
    edit = body["patch"]
    patched = packet.patched_plan(plan, edit["operation"])
    expected = {"revision": revision(patched), "steps": patched["steps"], "diff": packet.steps_diff(plan["steps"], patched["steps"])}
    if any(edit[key] != value for key, value in expected.items()):
        raise packet.PacketUnavailable("The frozen patch differs from its source operation")
    arms = body["arms"]
    if set(arms) != {"A", "A-prime", "X", "B"} or not packet.reproduced_failure(plan, arms):
        raise packet.PacketUnavailable("The packet does not contain matching baseline failures")
    if packet.repaired_verdict(plan, patched, arms) != "VERIFIED_REPAIR":
        raise packet.PacketUnavailable("The recorded patch does not satisfy the frozen oracle and controls")
    return plan, patched


def replay(document, expected_digest=None):
    try:
        plan, patched = validate(document, expected_digest)
    except (AttributeError, IndexError, KeyError, TypeError) as error:
        raise packet.PacketUnavailable("Malformed calculator repair packet") from error
    arms = {"A": observe(plan), "A-prime": observe(plan)}
    verdict = "NOT_REPRODUCED"
    if any(arm["status"] == "ERROR" for arm in arms.values()):
        verdict = "INCONCLUSIVE"
    elif packet.reproduced_failure(plan, arms):
        arms["X"] = observe(patched)
        if arms["X"]["status"] == "ERROR":
            verdict = "INCONCLUSIVE"
        elif packet.verified_trace(patched, arms["X"]):
            arms["B"] = observe(patched)
            verdict = packet.repaired_verdict(plan, patched, arms)
            if verdict == "VERIFIED_REPAIR" and arms["B"]["steps"] != document["arms"]["B"]["steps"]:
                verdict = "CONDITIONAL_REPAIR"
        else:
            verdict = "UNRESOLVED"
    return {"packet_sha256": document["sha256"], "mode": "local-frozen-patch-replay", "verdict": verdict, "arms": arms}


def main():
    parser = argparse.ArgumentParser(description="Replay a private repair packet on the shipped calculator fixture")
    parser.add_argument("packet", type=Path)
    parser.add_argument("--expect-sha256", help="Digest from the authenticated experiment receipt")
    args = parser.parse_args()
    try:
        with args.packet.open("rb") as source:
            raw = source.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise packet.PacketUnavailable("Repair packet exceeds 2 MiB")
        result = replay(json.loads(raw), args.expect_sha256)
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, indent=2))
    return 0 if result["verdict"] == "VERIFIED_REPAIR" else 1


if __name__ == "__main__":
    raise SystemExit(main())
