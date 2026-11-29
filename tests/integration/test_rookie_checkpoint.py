import hashlib
import json
import platform
from pathlib import Path

import pytest

from scripts import rookie_checkpoint as routine

ORG = "demo-org"
RUN = "a1b2c3d4"
NAME = "dayone-q-a1b2c3d4-rookie"
IDENTITY = "sprite-00000000-0000-4000-8000-000000000001"


class FakeSprites:
    def __init__(self):
        self.identity = IDENTITY
        self.labels = {"dayone-qualification", "run-" + RUN, "role-rookie"}
        self.auth = "sprite"
        self.calls = []
        self.value = None
        self.saved = None
        self.comment = None
        self.restore_result = True
        self.restoring = False
        self.time = 0
        self.checkpoint_confirmed = True
        self.replace_after_write = False
        self.restore_count = 0
        self.change_boot = False
        self.change_runtime = False
        self.bad_sample = False

    def clock(self):
        return self.time

    def wait(self, seconds):
        self.time += seconds

    def call(self, args, timeout=90):
        self.calls.append(args)
        assert 0 < timeout <= 90 and args[args.index("-o")+1] == ORG
        if args[0] == "--json":
            assert args == ["--json", "list", "-o", ORG, "--prefix", NAME]
            return json.dumps({"sprites": [{"name": NAME, "id": self.identity, "organization": ORG,
                                            "url_settings": {"auth": self.auth}}]}), ""
        if args[0] == "info":
            assert args == ["info", "-o", ORG, NAME]
            return f"Name: {NAME}\nOrganization: {ORG}\nID: {self.identity}\nAuth: {self.auth}\nLabels: {', '.join(self.labels)}\n", ""
        assert args[args.index("-s")+1] == NAME
        if args[0] == "exec":
            boundary = args.index("--")
            if args[boundary+1] == "python3":
                assert args[boundary-2:] == ["--no-stdin", "--no-port-forward", "--", "python3", "-I", "-S", "-c", routine.RUNTIME]
                if self.bad_sample and self.restore_count:
                    return '{"secret": "PRIVATE-DATA"}', ""
                return json.dumps({"os": "Linux", "distribution": "ubuntu", "os_version": "24.04",
                                   "architecture": "aarch64", "python_implementation": "CPython",
                                   "python_version": "3.12.3" if self.change_runtime and self.restore_count else "3.12.2",
                                   "boot_id_sha256": f"{self.restore_count if self.change_boot else 1:064x}"}), ""
            assert args[boundary-2:boundary+3] == ["--no-stdin", "--no-port-forward", "--", "sh", "-c"]
            script, cmd, directory, *values = args[boundary+3:]
            assert cmd == "dayone-marker" and directory.startswith(".dayone-checkpoint-")
            if script == routine.INITIALIZE:
                assert self.value is None
                self.value, = values
            elif script == routine.CHANGE:
                before, updated = values
                assert self.value == before
                self.value = updated
                if self.replace_after_write:
                    self.identity = "different-id"
            else:
                assert script == routine.READ and not values
                if self.restoring:
                    self.restoring = False
                    raise routine.Inconclusive("cli_command_failed")
                if self.restore_result:
                    self.value = self.saved
            return self.value + "\n", ""
        if args[:2] == ["checkpoint", "list"]:
            line = "v2\t" + self.comment if self.comment and self.checkpoint_confirmed else ""
            return f"v1 old checkpoint\n{line}", ""
        if args[:2] == ["checkpoint", "create"]:
            self.comment = args[args.index("--comment")+1]
            self.saved = self.value
            return "Created checkpoint v2", ""
        if args[:2] == ["checkpoint", "info"]:
            assert args[-1] == "v2"
            return ("Comment: " + self.comment if self.checkpoint_confirmed else "other checkpoint"), ""
        assert args[0] == "restore" and args[-1] == "v2"
        self.restoring = True
        self.restore_count += 1
        return "", ""


def run(fake, **overrides):
    args = dict(org=ORG, name=NAME, identity=IDENTITY, run_id=RUN, rounds=1)
    return routine.qualify(**{**args, **overrides}, call=fake.call, wait=fake.wait, clock=fake.clock)


def test_ten_marker_transitions_through_simulated_cli():
    fake = FakeSprites()
    result = run(fake, rounds=10)
    assert result["verdict"] == "MARKER_RESTORE_VERIFIED" and result["completed_restores"] == 10
    assert [row["round"] for row in result["rounds"]] == list(range(1, 11))
    assert all(row["restore_ms"] == 2000 for row in result["rounds"])
    assert result["runtime_consistent"] and result["filesystem_rollback_verified"]
    assert result["distinct_boot_ids"] == 1 and result["boot_id_retained"] == 10 and result["boot_id_changed"] == 0
    assert len([cmd for cmd in fake.calls if cmd[0] == "restore"]) == 10
    assert all(cmd[0] not in {"create", "destroy"} for cmd in fake.calls)
    assert all(cmd[:2] != ["checkpoint", "delete"] for cmd in fake.calls)
    assert fake.saved not in json.dumps(result)


def test_changing_boot_ids_can_preserve_both_runtime_and_filesystem():
    fake = FakeSprites()
    fake.change_boot = True
    result = run(fake, rounds=3)
    assert result["verdict"] == "MARKER_RESTORE_VERIFIED"
    assert result["distinct_boot_ids"] == 4 and result["boot_id_changed"] == 3 and result["boot_id_retained"] == 0
    for row in result["rounds"]:
        assert row["before_restore"]["runtime"] == row["after_recovery"]["runtime"]
        assert row["before_restore"]["boot_id_sha256"] != row["after_recovery"]["boot_id_sha256"]
        assert row["changed_then_restored"] and row["boot_id_changed"]


def test_guest_python_hashes_boot_uuid_and_reads_only_stock_runtime(monkeypatch, capsys):
    boot = "00112233-4455-6677-8899-aabbccddeeff"
    files = {"/etc/os-release": 'ID=ubuntu\nVERSION_ID="24.04"\n', "/proc/sys/kernel/random/boot_id": boot + "\n"}
    monkeypatch.setattr(Path, "read_text", lambda path: files[str(path)])
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "aarch64")
    exec(compile(routine.RUNTIME, "<guest-runtime>", "exec"), {})
    output = capsys.readouterr().out
    assert boot not in output
    assert json.loads(output) == {
        "os": "Linux", "distribution": "ubuntu", "os_version": "24.04", "architecture": "aarch64",
        "python_implementation": platform.python_implementation(), "python_version": platform.python_version(),
        "boot_id_sha256": hashlib.sha256(boot.encode()).hexdigest(),
    }


def test_changed_runtime_preserves_marker_evidence():
    fake = FakeSprites()
    fake.change_runtime = True
    result = run(fake, rounds=2)
    assert result["verdict"] == "INCONCLUSIVE" and result["reason"] == "stock_runtime_changed"
    assert result["filesystem_rollback_verified"] and result["completed_restores"] == 2
    assert result["runtime_consistent"] is False and result["boot_id_retained"] == 2


def test_unrecognized_after_sample_preserves_marker_evidence_and_discards_raw_output():
    fake = FakeSprites()
    fake.bad_sample = True
    result = run(fake)
    assert result["stage"] == "sample_after_recovery" and result["reason"] == "runtime_sample_unrecognized"
    assert result["filesystem_rollback_verified"] and result["runtime_consistent"] is None
    assert result["distinct_boot_ids"] == 1 and result["boot_id_retained"] == 0
    assert "PRIVATE-DATA" not in json.dumps(result)


@pytest.mark.parametrize("invalid", [
    {"name": "dayone-studio"}, {"name": "dayone-rookie"}, {"run_id": "another"},
    {"identity": "rookie"}, {"org": "--help"}, {"rounds": 0}, {"rounds": 11},
])
def test_invalid_operator_targets_perform_no_cli_operations(invalid):
    fake = FakeSprites()
    assert run(fake, **invalid)["verdict"] == "INCONCLUSIVE"
    assert not fake.calls


@pytest.mark.parametrize("change", ["wrong_id", "labels", "auth"])
def test_remote_guards_precede_writes(change):
    fake = FakeSprites()
    if change == "wrong_id":
        fake.identity = "another-id"
    elif change == "labels":
        fake.labels.remove("role-rookie")
        fake.labels.add("role-studio")
    else:
        fake.auth = "public"
    result = run(fake)
    assert result["stage"] == "identity"
    assert all(cmd[0] in {"--json", "info"} for cmd in fake.calls)


def test_disappearing_checkpoint_comment_or_replaced_sprite_prevents_restore():
    for field in ["checkpoint_confirmed", "replace_after_write"]:
        fake = FakeSprites()
        setattr(fake, field, field == "replace_after_write")
        result = run(fake)
        assert result["verdict"] == "INCONCLUSIVE"
        assert not any(cmd[0] == "restore" for cmd in fake.calls)


def test_restore_ack_alone_is_insufficient_and_polling_is_bounded():
    fake = FakeSprites()
    fake.restore_result = False
    result = run(fake)
    assert result["verdict"] == "INCONCLUSIVE" and result["reason"] == "restored_marker_unconfirmed"
    assert result["completed_restores"] == 0 and fake.time == 90
