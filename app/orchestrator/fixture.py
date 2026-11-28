import hashlib
import json
import os
import platform
import selectors
import signal
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

FIXTURE = Path(__file__).resolve().parents[2] / "targets/owned_fixtures/calculator"
GUIDES = ("complete", "incomplete")
PROFILE = "local-calculator-v1"
COMMAND_TIMEOUT_SECONDS = 5
OUTPUT_LIMIT_BYTES = 256 * 1024
CLEANUP_TIMEOUT_SECONDS = 1
MISSING_SDK = "ModuleNotFoundError: No module named 'day_one_calc'"


class FixtureOutputLimitExceeded(OSError):
    pass


class FixtureCleanupUnconfirmed(OSError):
    pass


def encode(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def revision(plan: dict) -> str:
    return hashlib.sha256(encode(plan).encode()).hexdigest()


def preview(guide: str) -> dict:
    if guide not in GUIDES:
        raise ValueError("Unknown fixture guide")
    source = (FIXTURE / f"{guide}.json").read_text()
    steps = json.loads(source)["steps"]
    if not steps or any(step not in {"install-sdk", "calculate"} for step in steps):
        raise ValueError("Unknown fixture instruction")
    return {
        "guide": guide,
        "source": source,
        "steps": steps,
        "profile": PROFILE,
        "python": platform.python_version(),
        "sdk": (FIXTURE / "day_one_calc.py").read_text(),
        "example": (FIXTURE / "example.py").read_text(),
        "oracle": {"version": "exact-output-v1", "exit_code": 0, "stdout": "42\n"},
    }


def execute(plan: dict, before_step=None):
    with TemporaryDirectory(prefix="day-one-calculator-") as directory:
        root = Path(directory)
        yield from execute_in(plan, root, before_step)


def _cleanup(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + CLEANUP_TIMEOUT_SECONDS
    try:
        process.wait(timeout=CLEANUP_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as error:
        raise FixtureCleanupUnconfirmed("The calculator did not exit") from error
    while True:
        try:
            os.killpg(process.pid, 0)
        except ProcessLookupError:
            return
        if time.monotonic() >= deadline:
            raise FixtureCleanupUnconfirmed("Calculator process group cleanup could not be confirmed")
        time.sleep(0.01)


def _calculate(root):
    command = [sys.executable, "-E", "-s", "-S", "-B", "example.py"]
    deadline = time.monotonic() + COMMAND_TIMEOUT_SECONDS

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise subprocess.TimeoutExpired(command, COMMAND_TIMEOUT_SECONDS)
        return seconds

    process = subprocess.Popen(command, cwd=root, env={}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    with process.stdout, process.stderr:
        stdout = bytearray()
        stderr = bytearray()
        try:
            with selectors.DefaultSelector() as streams:
                streams.register(process.stdout, selectors.EVENT_READ, stdout)
                streams.register(process.stderr, selectors.EVENT_READ, stderr)
                while streams.get_map():
                    for stream, _ in streams.select(remaining()):
                        chunk = os.read(stream.fd, 16384)
                        if len(stdout) + len(stderr) + len(chunk) > OUTPUT_LIMIT_BYTES:
                            raise FixtureOutputLimitExceeded("Calculator output exceeded the step budget")
                        if chunk:
                            stream.data.extend(chunk)
                        else:
                            streams.unregister(stream.fileobj)
            exit_code = process.wait(timeout=remaining())
        finally:
            _cleanup(process)
    output = bytes(stdout)
    safe_output = output.decode("ascii") if output in (b"42\n", b"21\n", b"") else "[output withheld]"
    diagnostic = ""
    if stderr:
        diagnostic = MISSING_SDK if stderr.splitlines()[-1] == MISSING_SDK.encode() else "Calculator emitted stderr"
    return {
        "step": "calculate", "exit_code": exit_code, "stdout": safe_output, "diagnostic": diagnostic,
        "runner": {
            "profile": PROFILE, "implementation": platform.python_implementation(), "python": platform.python_version(),
            "system": platform.system(), "machine": platform.machine(), "initial_workspace": "empty",
            "cwd": ".", "inherited_environment": False, "stdin": "devnull", "process_group": "cleared",
            "output_limit_bytes": OUTPUT_LIMIT_BYTES, "timeout_seconds": COMMAND_TIMEOUT_SECONDS,
        },
    }


def execute_in(plan: dict, root: Path, before_step=None):
    approved = preview(plan["guide"])
    allowed_steps = [["install-sdk", "calculate"]]
    if plan["guide"] == "incomplete":
        allowed_steps.append(["calculate"])
    if plan["steps"] not in allowed_steps or {**plan, "steps": approved["steps"]} != approved:
        raise ValueError("Only the approved calculator guide or its bounded repair can run")
    if root.is_symlink() or any(root.iterdir()):
        raise OSError("The calculator needs an empty workspace")
    for step in plan["steps"]:
        if before_step is not None:
            before_step()
        if step == "install-sdk":
            with (root / "day_one_calc.py").open("x") as module:
                module.write(plan["sdk"])
            yield {"step": step, "exit_code": 0}
        else:
            with (root / "example.py").open("x") as example:
                example.write(plan["example"])
            yield _calculate(root)


def check_result(plan: dict, observations: list[dict]) -> bool:
    if not observations or observations[-1]["step"] != "calculate":
        return False
    result = observations[-1]
    return (
        all(row["exit_code"] == 0 for row in observations)
        and result["exit_code"] == plan["oracle"]["exit_code"]
        and result["stdout"] == plan["oracle"]["stdout"]
    )
