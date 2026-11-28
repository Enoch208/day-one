import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

FIXTURE = Path(__file__).resolve().parents[2] / "targets/owned_fixtures/calculator"
GUIDES = ("complete", "incomplete")
PROFILE = "local-calculator-v1"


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


def execute_in(plan: dict, root: Path, before_step=None):
    for step in plan["steps"]:
        if before_step is not None:
            before_step()
        if step == "install-sdk":
            (root / "day_one_calc.py").write_text(plan["sdk"])
            yield {"step": step, "exit_code": 0}
        elif step == "calculate":
            (root / "example.py").write_text(plan["example"])
            result = subprocess.run(
                [sys.executable, "-E", "-s", "-S", "-B", "example.py"],
                cwd=root, env={}, capture_output=True, text=True, timeout=5,
            )
            yield {
                "step": step,
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "diagnostic": result.stderr.splitlines()[-1] if result.stderr else "",
            }
            if result.returncode:
                return
        else:
            raise ValueError("Unsupported instruction")


def check_result(plan: dict, observations: list[dict]) -> bool:
    if not observations or observations[-1]["step"] != "calculate":
        return False
    result = observations[-1]
    return (
        all(row["exit_code"] == 0 for row in observations)
        and result["exit_code"] == plan["oracle"]["exit_code"]
        and result["stdout"] == plan["oracle"]["stdout"]
    )
