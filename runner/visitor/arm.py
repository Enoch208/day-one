"""Run as a trusted supervisor in a new private mount and PID namespace on the dedicated Rookie."""
import base64
import hashlib
import json
import os
import re
import resource
import selectors
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

BASE = Path("/var/lib/dayone-visitor")
PYTHON = BASE / "python"
JAIL = BASE / "jail.py"
ENV = {"LC_ALL": "C.UTF-8", "HOME": "/tmp", "PATH": "/python/bin", "OMP_NUM_THREADS": "1",
       "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "TMPDIR": "/tmp",
       "SSL_CERT_FILE": "/etc/ssl/certs/ca-certificates.crt"}


def mount(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        target.mkdir(exist_ok=True)
    else:
        target.touch()
    subprocess.run(["mount", "--bind", source, target], check=True)
    subprocess.run(["mount", "-o", "remount,bind,ro,nosuid" if source.is_char_device() else "remount,bind,ro,nosuid,nodev", target], check=True)


def invoke(root, args, deadline, remaining):
    # The downloader and the example both run without the management socket or a host home.
    # Only pip shares the two-host external network. Example processes also get a new network namespace.
    command = ["chroot", "--userspec=65534:65534", "--groups=65534", str(root),
               "/python/bin/python3.12", "-I", "-S", "-B", "/jail.py", *args]
    if args[0] != "install":
        command = ["unshare", "--net", "--", *command]
    def limits():
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=True, env={**ENV, "PATH": "/usr/sbin:/usr/bin:/bin"}, preexec_fn=limits)
    data = [bytearray(), bytearray()]
    try:
        with selectors.DefaultSelector() as sel:
            for i, pipe in enumerate((proc.stdout, proc.stderr)):
                sel.register(pipe, selectors.EVENT_READ, i)
            while sel.get_map():
                left = deadline - time.time()
                if left <= 0:
                    raise TimeoutError("Run time limit reached")
                for key, _ in sel.select(left):
                    chunk = os.read(key.fileobj.fileno(), min(16384, remaining[0] + 1))
                    if not chunk:
                        sel.unregister(key.fileobj)
                    else:
                        remaining[0] -= len(chunk)
                        if remaining[0] < 0:
                            raise ValueError("Run output limit reached")
                        data[key.data].extend(chunk)
        return proc.wait(timeout=max(.01, deadline-time.time())), bytes(data[0]), bytes(data[1])
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        proc.stdout.close()
        proc.stderr.close()


def locked_requirements(report):
    lines = []
    for package in report["install"]:
        info = package["download_info"]
        url = urlsplit(info["url"])
        name = package["metadata"]["name"]
        version = package["metadata"]["version"]
        digest = info["archive_info"]["hashes"]["sha256"]
        if (url.scheme != "https" or url.hostname != "files.pythonhosted.org" or not url.path.endswith(".whl")
                or not re.fullmatch(r"[\w.-]+", name, re.ASCII) or not re.fullmatch(r"[\w.+!-]+", version, re.ASCII)
                or not re.fullmatch(r"[a-f0-9]{64}", digest)):
            raise ValueError("Cannot confirm a PyPI wheel hash")
        lines.append(f"{name}=={version} --hash=sha256:{digest}\n")
    return "".join(sorted(lines))


def display_failure(exit_code, last_line):
    """Expose only the recognized display diagnostic from the observed error."""
    if exit_code:
        message = re.search(
            r"no available video device|could(?:n't| not) open (?:X11 )?display|"
            r"could not connect to display|no display name and no \$DISPLAY environment variable",
            last_line, re.I,
        )
        if message:
            return "Needs a display — " + message.group()
    return None


def arm(job):
    if os.getuid() or hashlib.sha256((BASE/"baseline").read_bytes()).hexdigest() != job["baseline"]:
        raise ValueError("Clean checkpoint identity mismatch")
    # A second arm cannot run until restoring this checkpoint.
    with (BASE/"used").open("x") as fence:
        fence.write(job["nonce"])
    deadline = min(time.time()+90, job["deadline"])
    remaining = [min(512*1024, job["output_limit"])]
    before = remaining[0]
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        subprocess.run(["mount", "-t", "tmpfs", "-o", "size=1800M,nosuid,nodev", "tmpfs", temp], check=True)
        try:
            root.chmod(0o755)
            for dest, src in (("python", PYTHON), ("lib/x86_64-linux-gnu", Path("/usr/lib/x86_64-linux-gnu")),
                              ("lib64/ld-linux-x86-64.so.2", Path("/lib64/ld-linux-x86-64.so.2")),
                              ("etc/ssl/certs/ca-certificates.crt", Path("/etc/ssl/certs/ca-certificates.crt")),
                              ("etc/resolv.conf", Path("/etc/resolv.conf")), ("dev/urandom", Path("/dev/urandom")),
                              ("dev/null", Path("/dev/null")), ("jail.py", JAIL)):
                mount(src, root/dest)
            for name in ("tmp", "work"):
                (root/name).mkdir()
                os.chown(root/name, 65534, 65534)
            # Only the null and random devices are mounted. No procfs, home or control socket.
            script = root/"example.py"

            lock = ""
            if job["packages"]:
                code, out, err = invoke(root, ["install", *job["packages"]], deadline, remaining)
                if code:
                    missing_wheel = re.search(rb"No matching distribution found for ([A-Za-z0-9._=<>!+\[\]-]{1,120})", err)
                    reason = ("No compatible PyPI wheel for "+missing_wheel[1].decode("ascii")
                              if missing_wheel else "Could not install the required PyPI wheels")
                    return {"blocked": reason, "bytes": before-remaining[0]}
                lock = locked_requirements(json.loads((root/"work/report.json").read_bytes()))
            outputs = []
            for program in job["programs"]:
                script.write_text(program)
                script.chmod(0o444)
                code, out, err = invoke(root, ["example"], deadline, remaining)
                outputs.append(base64.b64encode(out).decode())
                if code:
                    break
            # Pass only a bounded exception class and missing import name to the model.
            last = err.decode(errors="replace").splitlines()[-1:] or [""]
            error = re.match(r"([\w.]+(?:Error|Exception|DependencyNotInstalled)):", last[0])
            missing = re.fullmatch(r"ModuleNotFoundError: No module named '([a-zA-Z0-9_.]+)'", last[0])
            parameter = re.search(r"missing 1 required positional argument: '([A-Za-z_]\w{0,40})'", last[0])
            required = re.search(r": ([A-Za-z][A-Za-z0-9_-]{0,55}) is not installed", last[0])
            if reason := display_failure(code, last[0]):
                return {"blocked": reason, "bytes": before-remaining[0]}
            return {"exit": code, "outputs": outputs, "requirements": lock,
                    "error": error[1] if error else "", "missing": missing[1] if missing else required[1] if required else "",
                    "parameter": parameter[1] if parameter else "", "bytes": before-remaining[0]}
        finally:
            subprocess.run(["umount", "--recursive", root], check=True)


if __name__ == "__main__":
    payload = json.load(sys.stdin)
    try:
        result = arm(payload)
    except (TimeoutError, subprocess.TimeoutExpired):
        result = {"blocked": "Run time limit reached"}
    except ValueError as error:
        result = {"blocked": str(error)}
    print(json.dumps({**result, "nonce": payload["nonce"]}))
