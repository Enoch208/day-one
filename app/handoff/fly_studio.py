import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.orchestrator import fixture
from app.verifier import packet

SLUG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?")
SPRITE_ID = re.compile(r"sprite-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
INTERPRETER = re.compile(r"(?:python3|/[A-Za-z0-9._/-]+/python3(?:\.12)?)")
SOURCES = ("day_one_calc.py", "example.py", "complete.json", "incomplete.json")


class FlyStudioError(ValueError):
    pass


@dataclass(frozen=True)
class FlyStudio:
    org: str
    name: str
    identity: str
    python: str

    def target(self):
        return {"org": self.org, "name": self.name, "id": self.identity}

    def check_identity(self):
        row = cli_json(["sprite", "api", "-o", self.org, f"/sprites/{self.name}", "--",
                        "--fail", "--silent", "--max-time", "10"], timeout=13)
        url_settings, labels = row.get("url_settings"), row.get("labels")
        if (row.get("id") != self.identity or row.get("name") != self.name or row.get("organization") != self.org
                or not isinstance(url_settings, dict) or url_settings.get("auth") != "sprite"
                or not isinstance(labels, list) or "role-studio" not in labels):
            raise FlyStudioError("Studio identity, role or private URL setting changed")

    def rebuild(self, plan, generation):
        self.check_identity()
        job = {"generation": generation, "plan": plan, "revision": fixture.revision(plan),
               "runner": Path(fixture.__file__).read_text(encoding="utf-8"),
               "sources": {name: (fixture.FIXTURE / name).read_text(encoding="utf-8") for name in SOURCES}}
        guest = Path(__file__).with_name("fly_studio_guest.py").read_text(encoding="utf-8")
        result = cli_json(["sprite", "exec", "-o", self.org, "-s", self.name, "--stdin", "--no-port-forward", "--",
                           self.python, "-I", "-S", "-c", guest], stdin=fixture.encode(job), timeout=45)
        self.check_identity()
        return validate(result, plan, generation)


def configured():
    org, name, identity = (os.environ.get(f"DAY_ONE_STUDIO_{key}", "") for key in ("ORG", "NAME", "ID"))
    python = os.environ.get("DAY_ONE_STUDIO_PYTHON", "python3")
    if not any((org, name, identity)) and "DAY_ONE_STUDIO_PYTHON" not in os.environ:
        return None
    if (not SLUG.fullmatch(org) or not SLUG.fullmatch(name) or not name.endswith("-studio")
            or not SPRITE_ID.fullmatch(identity) or not INTERPRETER.fullmatch(python)):
        raise FlyStudioError("Configure a private Fly Studio organization, name, instance ID and interpreter")
    return FlyStudio(org, name, identity, python)


def cli_json(command, *, stdin=None, timeout):
    try:
        result = subprocess.run(command, input=stdin if stdin is not None else "", text=True, check=True,
                                capture_output=True, timeout=timeout, env={**os.environ, "UPGRADE_CHECK": "false", "NO_COLOR": "1"})
        value = json.loads(result.stdout)
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
        raise FlyStudioError("The private Fly Studio could not be verified") from None


def validate(result, plan, generation):
    manifest = packet.original_manifest(plan)
    try:
        workspace = PurePosixPath(result["workspace"])
        observations = result["observations"]
        runner = observations[-1]["runner"]
        verified = (
            type(result["generation"]) is int and result["generation"] == generation and result["revision"] == manifest["revision"]
            and result["sha256"] == manifest["files_sha256"] and workspace.is_absolute() and ".." not in workspace.parts
            and workspace.parent.name == ".day-one-studios" and re.fullmatch(f"studio-{generation}-[a-z0-9_]+", workspace.name)
            and all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) for part in workspace.parts[1:])
            and [row["step"] for row in observations] == plan["steps"] and fixture.check_result(plan, observations)
            and runner["system"] == "Linux" and runner["python"] == plan["python"] and runner["profile"] == plan["profile"]
            and runner["initial_workspace"] == "empty" and runner["process_group"] == "cleared"
        )
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        verified = False
    if not verified:
        raise FlyStudioError("Fly Studio did not reproduce the frozen plan and output")
    return str(workspace), observations, result["sha256"]
