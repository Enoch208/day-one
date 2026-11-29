import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from datetime import UTC, datetime

VERSION = re.compile(r"(?<![\w-])v[0-9]+(?![\w-])")
ARG = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
SPRITE_ID = re.compile(r"sprite-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
MARKER = 'set -eu; umask 077; p="${HOME:?}/$1/marker"; '
INITIALIZE = MARKER + 'mkdir "${p%/*}"; printf "%s\\n" "$2" > "$p"; cat "$p"'
CHANGE = MARKER + 'test "$(cat "$p")" = "$2"; printf "%s\\n" "$3" > "$p"; cat "$p"'
READ = MARKER + 'cat "$p"'
RUNTIME = """import hashlib, json, platform, uuid
from pathlib import Path
release = {}
for line in Path("/etc/os-release").read_text().splitlines():
    key, _, value = line.partition("=")
    if key in {"ID", "VERSION_ID"}:
        release[key] = value.strip('"')
boot = uuid.UUID(Path("/proc/sys/kernel/random/boot_id").read_text().strip())
print(json.dumps({
    "os": platform.system(), "distribution": release["ID"], "os_version": release["VERSION_ID"],
    "architecture": platform.machine(), "python_implementation": platform.python_implementation(),
    "python_version": platform.python_version(), "boot_id_sha256": hashlib.sha256(str(boot).encode()).hexdigest()
}))
"""
MANIFEST_FIELDS = ("os", "distribution", "os_version", "architecture", "python_implementation", "python_version")


class Inconclusive(Exception):
    pass


def invoke(args, timeout=90):
    try:
        result = subprocess.run(
            ["sprite", *args], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
            env={**os.environ, "UPGRADE_CHECK": "false", "NO_COLOR": "1"},
        )
    except (OSError, subprocess.TimeoutExpired):
        raise Inconclusive("cli_unavailable_or_timed_out") from None
    if result.returncode:
        raise Inconclusive("cli_command_failed")
    return result.stdout.decode(errors="replace"), result.stderr.decode(errors="replace")


def verify_identity(call, org, name, identity, run_id):
    out, _ = call(["--json", "list", "-o", org, "--prefix", name])
    try:
        matches = [row for row in json.loads(out)["sprites"] if row["name"] == name]
        if len(matches) != 1:
            raise Inconclusive("sprite_identity_mismatch")
        row = matches[0]
        if row["id"] != identity or row["organization"] != org or row["url_settings"]["auth"] != "sprite":
            raise Inconclusive("sprite_identity_mismatch")
    except (KeyError, TypeError, ValueError):
        raise Inconclusive("sprite_inventory_unrecognized") from None
    out, _ = call(["info", "-o", org, name])
    fields = dict(re.findall(r"^\s*(Name|Organization|ID|Auth|Labels):[ \t]*(.*)$", out, re.MULTILINE))
    labels = {label.strip() for label in fields.get("Labels", "").split(",")}
    if (fields.get("Name"), fields.get("Organization"), fields.get("ID")) != (name, org, identity):
        raise Inconclusive("sprite_identity_mismatch")
    if fields.get("Auth") != "sprite" or labels != {"dayone-qualification", "run-" + run_id, "role-rookie"}:
        raise Inconclusive("qualification_labels_or_auth_mismatch")


def runtime_sample(call, target):
    output, _ = call(["exec", *target, "--no-stdin", "--no-port-forward", "--",
                      "python3", "-I", "-S", "-c", RUNTIME], timeout=45)
    try:
        if len(output) > 1024:
            raise ValueError
        sample = json.loads(output)
        if set(sample) != {*MANIFEST_FIELDS, "boot_id_sha256"}:
            raise ValueError
        manifest = {field: sample[field] for field in MANIFEST_FIELDS}
        if not all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,63}", value) for value in manifest.values()):
            raise ValueError
        if not re.fullmatch(r"[0-9a-f]{64}", sample["boot_id_sha256"]):
            raise ValueError
        return {"runtime": manifest, "boot_id_sha256": sample["boot_id_sha256"]}
    except (ValueError, TypeError, KeyError):
        raise Inconclusive("runtime_sample_unrecognized") from None


def qualify(org, name, identity, run_id, rounds=1, *, call=invoke, wait=time.sleep, clock=time.monotonic):
    started = clock()
    start_date = datetime.now(UTC).isoformat()
    result = {"profile": "owned-rookie-marker", "started_at": start_date, "verdict": "INCONCLUSIVE",
              "requested_restores": rounds, "completed_restores": 0, "rounds": [],
              "runtime_consistent": None, "boot_id_changed": 0, "boot_id_retained": 0}
    boot_ids = set()
    reference_runtime = None
    stage = "arguments"
    try:
        if (not ARG.fullmatch(org) or not ARG.fullmatch(run_id) or not SPRITE_ID.fullmatch(identity)
                or name != f"dayone-q-{run_id}-rookie" or len(name) > 63 or not 1 <= rounds <= 10):
            raise Inconclusive("invalid_qualification_identity_or_round_count")
        target = ["-o", org, "-s", name]
        stage = "identity"
        verify_identity(call, org, name, identity, run_id)
        tag = secrets.token_hex(12)
        folder = ".dayone-checkpoint-" + tag
        baseline = "baseline-" + tag
        comment = "dayone-qualification-" + tag
        result["sprite"] = name
        result["sprite_id"] = identity

        def guest(script, *values, timeout=45):
            output, _ = call(["exec", *target, "--no-stdin", "--no-port-forward", "--",
                               "sh", "-c", script, "dayone-marker", folder, *values], timeout=timeout)
            return output.strip()

        stage = "write_baseline"
        if guest(INITIALIZE, baseline) != baseline:
            raise Inconclusive("baseline_marker_unconfirmed")
        result["baseline_sha256"] = hashlib.sha256((baseline + "\n").encode()).hexdigest()
        stage = "create_checkpoint"
        before = set(VERSION.findall("\n".join(call(["checkpoint", "list", *target]))))
        created = "\n".join(call(["checkpoint", "create", *target, "--comment", comment]))
        listing = "\n".join(call(["checkpoint", "list", *target]))
        candidates = (set(VERSION.findall(created)) | set(VERSION.findall(listing))) - before
        if len(candidates) != 1:
            raise Inconclusive("new_checkpoint_version_ambiguous")
        checkpoint = candidates.pop()
        info = "\n".join(call(["checkpoint", "info", *target, checkpoint]))
        listed_comment = any(comment in line and checkpoint in VERSION.findall(line) for line in listing.splitlines())
        if comment not in info and not listed_comment:
            raise Inconclusive("checkpoint_comment_unconfirmed")
        result["checkpoint"] = checkpoint

        for index in range(1, rounds + 1):
            stage = "write_changed_marker"
            changed = f"{tag}-round-{index}"
            if guest(CHANGE, baseline, changed) != changed:
                raise Inconclusive("changed_marker_unconfirmed")
            stage = "restore_identity"
            verify_identity(call, org, name, identity, run_id)
            stage = "sample_before_restore"
            before_restore = runtime_sample(call, target)
            if reference_runtime is None:
                reference_runtime = before_restore["runtime"]
            if before_restore["runtime"] != reference_runtime:
                result["runtime_consistent"] = False
            boot_ids.add(before_restore["boot_id_sha256"])
            row = {"round": index, "before_restore": before_restore, "changed_then_restored": False}
            result["rounds"].append(row)
            stage = "restore_checkpoint"
            restore_start = clock()
            call(["restore", *target, checkpoint])
            stage = "verify_restored_marker"
            deadline = clock() + 90
            while clock() < deadline:
                try:
                    observed = guest(READ, timeout=min(15, max(1, deadline - clock())))
                except Inconclusive:
                    observed = None
                if observed == baseline:
                    break
                wait(min(2, max(0, deadline - clock())))
            else:
                raise Inconclusive("restored_marker_unconfirmed")
            row.update(changed_then_restored=True, restore_ms=round((clock() - restore_start) * 1000))
            result["completed_restores"] += 1
            stage = "sample_after_recovery"
            after_restore = runtime_sample(call, target)
            row["after_recovery"] = after_restore
            boot_ids.add(after_restore["boot_id_sha256"])
            row["boot_id_changed"] = before_restore["boot_id_sha256"] != after_restore["boot_id_sha256"]
            result["boot_id_changed" if row["boot_id_changed"] else "boot_id_retained"] += 1
            if after_restore["runtime"] != reference_runtime:
                result["runtime_consistent"] = False
        stage = "final_identity"
        verify_identity(call, org, name, identity, run_id)
        stage = "compare_runtime"
        if result["runtime_consistent"] is False:
            raise Inconclusive("stock_runtime_changed")
        result["runtime_consistent"] = True
        result["verdict"] = "MARKER_RESTORE_VERIFIED"
    except Inconclusive as error:
        result.update(stage=stage, reason=str(error))
    result["distinct_boot_ids"] = len(boot_ids)
    result["filesystem_rollback_verified"] = result["completed_restores"] == rounds and 1 <= rounds <= 10
    result["elapsed_ms"] = round((clock() - started) * 1000)
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Measure marker rollback on an exclusively held, newly created dayone-q-RUN-rookie Sprite.",
        epilog="Requires prior operator approval and creation. This command restores only its own marked checkpoint.",
    )
    parser.add_argument("--org", required=True)
    parser.add_argument("--sprite", required=True)
    parser.add_argument("--expected-id", required=True, help="Immutable ID from this run's original Sprite creation")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--rounds", type=int, choices=range(1, 11), default=1)
    args = parser.parse_args()
    previous = os.getcwd()
    with tempfile.TemporaryDirectory() as local_context:
        try:
            os.chdir(local_context)
            receipt = qualify(args.org, args.sprite, args.expected_id, args.run_id, args.rounds)
        finally:
            os.chdir(previous)
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["verdict"] == "MARKER_RESTORE_VERIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
