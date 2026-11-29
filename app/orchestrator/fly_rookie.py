import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar, copy_context
from dataclasses import dataclass
from pathlib import Path

from app.orchestrator import fixture, rookies

SLUG = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?")
SPRITE_ID = re.compile(r"sprite-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
INTERPRETER = re.compile(r"/[A-Za-z0-9._/-]+/python3\.12")
DENY_ALL = {"rules": [{"action": "deny", "domain": "*"}]}
FILES = ("day_one_calc.py", "example.py", "complete.json", "incomplete.json")
SETTINGS = tuple(f"DAY_ONE_ROOKIE_{key}" for key in ("ORG", "NAME", "ID", "PYTHON", "CHECKPOINT", "BASELINE_SHA256"))


CONTROL_DEADLINE = ContextVar("fly_control_deadline", default=None)


class FlyRookieBoundaryError(OSError):
    pass


def command(args, *, body=None, timeout=16):
    deadline = CONTROL_DEADLINE.get()
    if deadline is not None:
        timeout = min(timeout, deadline - time.monotonic())
        if timeout <= 0:
            raise TimeoutError("Run time limit reached")
    try:
        return subprocess.run(["sprite", *args], input=body or "", text=True, check=True, capture_output=True,
                              timeout=timeout, env={**os.environ, "UPGRADE_CHECK": "false", "NO_COLOR": "1"}).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise FlyRookieBoundaryError("The private Fly Rookie operation could not be confirmed") from error


@dataclass(frozen=True)
class FlyRookie:
    org: str
    name: str
    identity: str
    python: str
    checkpoint: str
    baseline_sha256: str

    def read(self, path):
        args = ["api", "-o", self.org, path, "--", "--silent", "--fail", "--max-time", "8"]
        try:
            raw = command(args)
        except FlyRookieBoundaryError:
            # A read can be retried without repeating a restore, model call or grant change.
            deadline = CONTROL_DEADLINE.get()
            if deadline is not None and deadline - time.monotonic() < 1:
                raise
            raw = command(args)
        try:
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError
            return result
        except (ValueError, RecursionError) as error:
            raise FlyRookieBoundaryError("Invalid Fly Rookie control response") from error

    def read_many(self, paths):
        # The shared run deadline also bounds each concurrent CLI request.
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(copy_context().run, self.read, path) for path in paths]
            return [future.result() for future in futures]

    def check(self, *, network=None):
        sprite = f"/sprites/{self.name}"
        row, actual_network, inventory = self.read_many([sprite, sprite + "/policy/network", "/oauth/connections"])
        url_settings, labels = row.get("url_settings"), row.get("labels")
        if (row.get("id") != self.identity or row.get("name") != self.name or row.get("organization") != self.org
                or not isinstance(url_settings, dict) or url_settings.get("auth") != "sprite"
                or not isinstance(labels, list) or "role-rookie" not in labels or any(not isinstance(label, str) for label in labels)):
            raise FlyRookieBoundaryError("Fly Rookie identity, role or private URL changed")
        if actual_network != (DENY_ALL if network is None else network):
            raise FlyRookieBoundaryError("Fly Rookie requires deny-all egress" if network is None else "Fly Rookie network policy changed")
        connections = inventory.get("connections")
        if not isinstance(connections, list):
            raise FlyRookieBoundaryError("Invalid connector inventory")
        paths = []
        for row in connections:
            connection = row.get("id") if isinstance(row, dict) else None
            if not isinstance(connection, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", connection):
                raise FlyRookieBoundaryError("Invalid connector inventory")
            paths.append(f"/oauth/connections/{connection}")
        for response in self.read_many(paths):
            metadata = response.get("connection")
            if not isinstance(metadata, dict) or permits(metadata.get("access_policy"), self.name, set(labels)):
                raise FlyRookieBoundaryError("Fly Rookie must have zero connector grants")

    def execute(self, plan, reservation, before_step):
        target = ["-o", self.org, "-s", self.name]
        reservation.check()
        self.check()
        before_step()
        command(["restore", *target, self.checkpoint], timeout=45)
        self.check()
        before_step()
        guest = Path(__file__).with_name("fly_rookie_guest.py").read_text(encoding="utf-8")
        payload = {"plan": plan, "fence": reservation.fence, "revision": fixture.revision(plan),
                   "baseline_sha256": self.baseline_sha256, "child": guest,
                   "runner": Path(fixture.__file__).read_text(encoding="utf-8"),
                   "sources": {name: (fixture.FIXTURE / name).read_text(encoding="utf-8") for name in FILES}}
        reply = command(["exec", *target, "--stdin", "--no-port-forward", "--",
                         "/usr/bin/sudo", "-n", self.python, "-I", "-S", "-B", "-c", guest],
                        body=fixture.encode(payload), timeout=35)
        self.check()
        before_step()
        observations = validated(reply, plan, reservation.fence)
        yield from observations


def permits(policy, name, labels):
    if not isinstance(policy, dict) or set(policy) - {
        "allow_all", "sprite_name_prefix", "sprite_labels", "allowed_endpoints", "blocked_endpoints"
    }:
        raise FlyRookieBoundaryError("Unknown connector scope")
    prefix, required = policy.get("sprite_name_prefix"), policy.get("sprite_labels", [])
    if (type(policy.get("allow_all", False)) is not bool or (prefix is not None and not isinstance(prefix, str))
            or not isinstance(required, list) or any(not isinstance(label, str) or not label for label in required)):
        raise FlyRookieBoundaryError("Invalid connector scope")
    return policy.get("allow_all", False) or (bool(prefix or required)
            and (not prefix or name.startswith(prefix)) and set(required) <= labels)


def requested():
    return any(os.environ.get(key) for key in SETTINGS)


def configured():
    values = [os.environ.get(key, "") for key in SETTINGS]
    if not any(values):
        return None
    org, name, identity, python, checkpoint, digest = values
    if (not SLUG.fullmatch(org) or not SLUG.fullmatch(name) or not name.endswith("-rookie") or not SPRITE_ID.fullmatch(identity)
            or not INTERPRETER.fullmatch(python) or not re.fullmatch(r"v[1-9][0-9]*", checkpoint)
            or not re.fullmatch(r"[a-f0-9]{64}", digest)):
        raise FlyRookieBoundaryError("Configure the private Fly Rookie and its baseline")
    return FlyRookie(*values)


def validated(reply, plan, fence):
    try:
        if len(reply) > 65536:
            raise ValueError
        result = json.loads(reply)
        observations = result["observations"]
        row = observations[-1]
        runner = row["runner"]
        stage = (len(observations) == 1 or observations[0] == {"step": "install-sdk", "exit_code": 0})
        if (result["reset_marker"] != "verified" or result["revision"] != fixture.revision(plan)
                or type(result["fence"]) is not int or result["fence"] != fence
                or [step["step"] for step in observations] != plan["steps"] or not stage
                or type(row["exit_code"]) is not int or row["stdout"] not in ("42\n", "21\n", "", "[output withheld]")
                or row["diagnostic"] not in ("", fixture.MISSING_SDK, "Calculator emitted stderr")
                or any(runner[key] != value for key, value in {
                    "dispatch": "fly-restricted-t0", "uid": 65534, "socket_creation": "denied",
                    "supervisor_state": "inaccessible", "capabilities": "none", "no_new_privileges": True,
                    "system": "Linux", "python": plan["python"], "profile": plan["profile"],
                    "initial_workspace": "empty", "process_group": "cleared", "cwd": ".",
                    "inherited_environment": False, "stdin": "devnull",
                }.items())):
            raise ValueError
        return observations
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError) as error:
        raise FlyRookieBoundaryError("Fly Rookie dispatch evidence did not match the frozen plan and fence") from error


def dispatch(plan, reservation, before_step, local):
    remote = configured()
    if remote is None:
        yield from local(plan, before_step=before_step)
    else:
        if reservation.worker != rookies.PRIMARY:
            raise FlyRookieBoundaryError("The configured Fly Rookie is the primary worker only")
        yield from remote.execute(plan, reservation, before_step)
