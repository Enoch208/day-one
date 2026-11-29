import ctypes
import errno
import hashlib
import json
import os
import resource
import runpy
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path("/var/lib/dayone-rookie")
UID = 65534
ENV = {"LC_ALL": "C.UTF-8"}
FILES = ("day_one_calc.py", "example.py", "complete.json", "incomplete.json")


def deny_sockets():
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add_array.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    context = lib.seccomp_init(0x7FFF0000)
    if not context:
        raise RuntimeError("Socket restriction unavailable")
    try:
        for name in (b"socket", b"socketpair", b"connect"):
            syscall = lib.seccomp_syscall_resolve_name(name)
            if syscall < 0 or lib.seccomp_rule_add_array(context, 0x00050000 | errno.EPERM, syscall, 0, None):
                raise RuntimeError("Socket restriction unavailable")
        if lib.seccomp_load(context):
            raise RuntimeError("Socket restriction unavailable")
    finally:
        lib.seccomp_release(context)


def worker(job, runner, workspace):
    limits = {"CapEff": 0, "CapBnd": 0, "NoNewPrivs": 1}
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    if os.getuid() != UID or os.getgid() != UID or os.getgroups() or any(int(status[k].strip(), 16) != v for k, v in limits.items()):
        raise RuntimeError("Worker privilege restriction failed")
    if os.access(BASE / "baseline", os.R_OK) or os.environ != ENV:
        raise RuntimeError("Worker inherited supervisor state")
    deny_sockets()
    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
        try:
            with socket.socket(family):
                raise RuntimeError("Worker socket creation was permitted")
        except PermissionError as error:
            if error.errno != errno.EPERM:
                raise
    for kind, maximum in ((resource.RLIMIT_NOFILE, 64), (resource.RLIMIT_FSIZE, 1048576),
                          (resource.RLIMIT_NPROC, 24), (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(kind, (maximum, maximum))
    engine = runpy.run_path(runner)
    plan = job["plan"]
    if engine["revision"](plan) != job["revision"]:
        raise ValueError("Frozen plan digest mismatch")
    observations = list(engine["execute_in"](plan, Path(workspace)))
    observations[-1]["runner"].update(dispatch="fly-restricted-t0", uid=UID, socket_creation="denied",
                                      supervisor_state="inaccessible", capabilities="none", no_new_privileges=True)
    return observations


def supervisor(job, child):
    os.umask(0o077)
    marker = BASE / "baseline"
    used = BASE / "used"
    if (os.getuid() != 0 or BASE.is_symlink() or BASE.stat().st_mode & 0o077 or marker.is_symlink()
            or hashlib.sha256(marker.read_bytes()).hexdigest() != job["baseline_sha256"] or used.exists()):
        raise RuntimeError("Rookie reset or supervisor boundary unconfirmed")
    with used.open("x") as fence:
        fence.write(str(job["fence"]))
    with tempfile.TemporaryDirectory(prefix="day-one-rookie-", dir="/tmp") as folder:
        root = Path(folder)
        root.chmod(0o755)
        runner = root / "app/orchestrator/fixture.py"
        sources = root / "targets/owned_fixtures/calculator"
        for directory in (runner.parent, sources):
            directory.mkdir(parents=True)
        for directory in (runner.parent, runner.parent.parent, sources, sources.parent, sources.parent.parent):
            directory.chmod(0o755)
        runner.write_text(job["runner"], encoding="utf-8")
        runner.chmod(0o444)
        for name in FILES:
            source = sources / name
            source.write_text(job["sources"][name], encoding="utf-8")
            source.chmod(0o444)
        workspace = root / "workspace"
        workspace.mkdir()
        os.chown(workspace, UID, UID)
        reply = subprocess.run(
            ["/usr/bin/setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", "--no-new-privs",
             "--inh-caps=-all", "--ambient-caps=-all", "--bounding-set=-all",
             sys.executable, "-I", "-S", "-B", "-c", child, str(runner), str(workspace)],
            input=json.dumps({"plan": job["plan"], "revision": job["revision"]}), text=True,
            capture_output=True, env=ENV, timeout=15, check=True,
        )
        observations = json.loads(reply.stdout)
    return {"revision": job["revision"], "fence": job["fence"], "observations": observations, "reset_marker": "verified"}


if __name__ == "__main__":
    data = json.load(sys.stdin)
    print(json.dumps(worker(data, *sys.argv[1:]) if len(sys.argv) == 3 else supervisor(data, data["child"])))
