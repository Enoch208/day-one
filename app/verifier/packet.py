import difflib
import hashlib
import json
import os
import re
import subprocess
from contextlib import closing
from pathlib import Path

from app.orchestrator.fixture import MISSING_SDK, check_result, revision


class PacketUnavailable(ValueError):
    pass


SCHEMA = "day-one/owned-repair-packet-v1"


def sha256(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


def source_operation(plan, decision):
    return {
        "op": decision["action"], "step": decision["step"], "expected": decision["anchor"],
        "pointer": "/steps/0", "source_sha256": sha256(plan["source"]),
    }


def patched_plan(plan, operation):
    allowed = {"op": "insert_before", "step": "install-sdk", "expected": "calculate",
               "pointer": "/steps/0", "source_sha256": sha256(plan["source"])}
    if operation != allowed or json.loads(plan["source"])["steps"] != ["calculate"] or plan["steps"] != ["calculate"]:
        raise PacketUnavailable("The patch does not match the frozen calculator source and anchor")
    return {**plan, "steps": [operation["step"], *plan["steps"]]}


def steps_diff(original, patched):
    return "".join(difflib.unified_diff(
        [step + "\n" for step in original], [step + "\n" for step in patched],
        fromfile="original/steps", tofile="patched/steps",
    ))


def reproduced_failure(plan, arms):
    a, confirm = arms["A"], arms["A-prime"]
    if a["status"] != "FAIL" or confirm["status"] != "FAIL":
        return False
    if a["arm_id"] == confirm["arm_id"] or a["steps"] != confirm["steps"] or len(a["steps"]) != 1:
        return False
    step = a["steps"][0]
    return (
        all(arm["revision"] == revision(plan) for arm in (a, confirm))
        and step["step"] == "calculate" and step["exit_code"] != 0 and step["diagnostic"] == MISSING_SDK
    )


def verified_trace(plan, arm):
    return (
        arm["revision"] == revision(plan) and arm["status"] == "PASS"
        and [row["step"] for row in arm["steps"]] == plan["steps"]
        and check_result(plan, arm["steps"])
    )


def repaired_verdict(original, patched, arms):
    if arms["B"]["status"] == "ERROR":
        return "INCONCLUSIVE"
    if not all(verified_trace(patched, arms[label]) for label in ("X", "B")):
        return "UNRESOLVED"
    if len({arm["arm_id"] for arm in arms.values()}) != 4:
        return "INCONCLUSIVE"
    manifests = [arms[label]["steps"][-1].get("runner") for label in ("A", "A-prime", "X", "B")]
    required = {"profile", "implementation", "python", "system", "machine", "initial_workspace",
                "cwd", "inherited_environment", "stdin", "process_group", "timeout_seconds", "output_limit_bytes"}
    if any(not isinstance(manifest, dict) or not required.issubset(manifest) for manifest in manifests):
        return "INCONCLUSIVE"
    if any(manifest["initial_workspace"] != "empty" or manifest["process_group"] != "cleared" for manifest in manifests):
        return "INCONCLUSIVE"
    comparable = all(manifest == manifests[0] for manifest in manifests)
    approved = manifests[0]["profile"] == original["profile"] and manifests[0]["python"] == original["python"]
    return "VERIFIED_REPAIR" if approved and comparable else "CONDITIONAL_REPAIR"


def implementation_commit(root, file_hashes):
    git_dir = root / ".git"
    if git_dir.exists() and not git_dir.is_symlink():
        try:
            result = subprocess.run(
                ["git", "--git-dir", str(git_dir), "rev-parse", "--verify", "HEAD^{commit}"],
                cwd=root, env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                capture_output=True, text=True, timeout=2, check=True,
            )
            commit = result.stdout.strip()
            return commit if re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", commit) else None
        except (OSError, subprocess.SubprocessError):
            return None
    try:
        stamp = root / ".mentor-manifest.sha256"
        manifest = root / "manifest.json"
        if stamp.is_symlink() or manifest.is_symlink():
            return None
        raw = manifest.read_bytes()
        if stamp.read_text().strip() != hashlib.sha256(raw).hexdigest():
            return None
        data = json.loads(raw)
        files = data["files"]
        if (data["format"] != "day-one-mentor-source-v1" or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", data["commit"])
                or not file_hashes.items() <= files.items() or data["dependencies"]["sha256"] != files["uv.lock"]):
            return None
        for name, expected in files.items():
            path = root / name
            if not path.is_relative_to(root) or path.resolve() != path or not path.is_file():
                return None
            with path.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                    return None
        return data["commit"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
        return None


def implementation():
    root = Path(__file__).resolve().parents[2]
    paths = ("app/orchestrator/fixture.py", "app/orchestrator/fly_rookie.py", "app/orchestrator/fly_rookie_guest.py",
             "app/verifier/experiment.py", "app/verifier/packet.py",
             "app/verifier/replay.py", "app/connectors/ollama.py")
    hashes = {path: hashlib.sha256((root / path).read_bytes()).hexdigest() for path in paths}
    return {"checkout_commit": implementation_commit(root, hashes), "file_sha256": hashes}


def source_snapshot(plan):
    return {"guide": plan["guide"], "snapshot": plan["source"], "sha256": sha256(plan["source"])}


def original_manifest(plan):
    return {
        "steps": plan["steps"], "revision": revision(plan), "oracle": plan["oracle"],
        "profile": plan["profile"], "python": plan["python"],
        "files_sha256": {"day_one_calc.py": sha256(plan["sdk"]), "example.py": sha256(plan["example"])},
    }


def content(key, plan, proof):
    if proof["original_revision"] != revision(plan) or proof["profile"] != plan["profile"] or proof["oracle"] != plan["oracle"]:
        raise PacketUnavailable("The experiment receipt differs from the approved input")
    return {
        "schema": SCHEMA, "request_id": key, "verdict": proof["verdict"], "scope": "private-owned-calculator",
        "source": source_snapshot(plan), "original": original_manifest(plan),
        "patch": proof["proposal"], "arms": proof["arms"], "repair_mode": proof["repair_mode"],
        "connector": proof.get("connector"), "rookie": proof["rookie"], "implementation": proof["implementation"],
    }


def repair_packet(store, key):
    with closing(store.connect()) as db:
        row = db.execute(
            """SELECT r.plan,e.receipt FROM requests r JOIN fixture_experiments e ON e.request_id=r.request_key
               WHERE r.request_key=?""", (key,),
        ).fetchone()
    if row is None:
        raise PacketUnavailable("Complete a verified calculator repair before requesting its packet")
    try:
        proof = json.loads(row["receipt"])
        if proof.get("verdict") != "VERIFIED_REPAIR" or not proof.get("packet_sha256"):
            raise PacketUnavailable("This experiment has no verified repair packet")
        packet = content(key, json.loads(row["plan"]), proof)
        if revision(packet) != proof["packet_sha256"]:
            raise PacketUnavailable("The repair packet failed its evidence checksum")
        return {**packet, "sha256": proof["packet_sha256"]}
    except (AttributeError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise PacketUnavailable("The repair packet is incomplete") from error
