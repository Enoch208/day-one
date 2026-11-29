import hashlib
import json
import os
import runpy
import shutil
import sys
import tempfile
from pathlib import Path

FILES = ("day_one_calc.py", "example.py")


def rebuild(job):
    os.umask(0o077)
    root = Path.home().resolve() / ".day-one-studios"
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise ValueError("Studio workspace root must be private")
    generation = job["generation"]
    if type(generation) is not int or generation <= 0:
        raise ValueError("Invalid Studio generation")
    with tempfile.TemporaryDirectory(prefix="day-one-studio-runner-") as runtime:
        runtime = Path(runtime)
        module = runtime / "app/orchestrator/fixture.py"
        module.parent.mkdir(parents=True)
        module.write_text(job["runner"], encoding="utf-8")
        sources = runtime / "targets/owned_fixtures/calculator"
        sources.mkdir(parents=True)
        for name in (*FILES, "complete.json", "incomplete.json"):
            (sources / name).write_text(job["sources"][name], encoding="utf-8")
        fixture = runpy.run_path(str(module))
        plan = job["plan"]
        if fixture["revision"](plan) != job["revision"]:
            raise ValueError("Studio input digest mismatch")
        directory = Path(tempfile.mkdtemp(prefix=f"studio-{generation}-", dir=root))
        try:
            observations = list(fixture["execute_in"](plan, directory))
            if set(p.name for p in directory.iterdir()) != set(FILES) or any((directory / name).is_symlink() for name in FILES):
                raise ValueError("Unexpected Studio files")
            if not fixture["check_result"](plan, observations):
                raise ValueError("Studio oracle failed")
            hashes = {name: hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in FILES}
        except BaseException:
            shutil.rmtree(directory, ignore_errors=True)
            raise
    return {"workspace": str(directory), "generation": generation, "revision": job["revision"],
            "observations": observations, "sha256": hashes}


if __name__ == "__main__":
    print(json.dumps(rebuild(json.load(sys.stdin))))
