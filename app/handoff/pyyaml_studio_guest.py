"""Replay the reviewed portable distribution inside a fresh private Studio directory."""
import base64
import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def rebuild(job):
    archive = base64.b64decode(job["archive"], validate=True)
    digest = hashlib.sha256(archive).hexdigest()
    if digest != job["archive_sha256"] or sys.version_info[:2] != (3, 12):
        raise ValueError("Expected the pinned archive and Python 3.12")
    os.umask(0o077)
    root = Path.home().resolve() / ".day-one-studios"
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise ValueError("Studio workspace root must be private")
    generation = job["generation"]
    directory = Path(tempfile.mkdtemp(dir=root, prefix=f"studio-{generation}-"))
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            bundle.extractall(directory)
        result = subprocess.run([sys.executable, "-E", "-s", "-S", "-B", "example.py"],
                                cwd=directory, env={}, capture_output=True, timeout=10, check=True)
        output = result.stdout.decode()
        if output != job["expected_stdout"] or result.stderr:
            raise ValueError("The repaired example did not reproduce the tutorial output")
        files = {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in directory.rglob("*") if p.is_file()}
        return {"workspace": str(directory), "generation": generation, "archive_sha256": digest,
                "files_sha256": files, "stdout": output, "exit_code": result.returncode,
                "python": platform.python_version(), "system": platform.system()}
    except BaseException:
        shutil.rmtree(directory, ignore_errors=True)
        raise


if __name__ == "__main__":
    print(json.dumps(rebuild(json.load(sys.stdin))))
