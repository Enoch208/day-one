import argparse
import base64
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = {"markdown-it-py": "4.3.0", "mdurl": "0.1.2"}
EXPECTED = "<p>some <em>text</em></p>\n"
INPUT = "some *text*"
SOURCE = "https://github.com/executablebooks/markdown-it-py/blob/d504583a458edfa399ee800074244fceec288862/docs/using.md#quick-start"

QUALIFIED_STARTER_SHA256 = {
    "markdown_it_py-4.3.0-py3-none-any.whl": "7aa1511a46c39138de78d9eba92ce47e63124d8003fc98b3a351909e04239efa",
    "markdown_quickstart.py": "62e19e7b8d26f6f8740787c2ac410f77f086349d80e151d5e070683dda2a99d6",
    "mdurl-0.1.2-py3-none-any.whl": "84008a41e51615a49fc9966191ff91509e3c40b939176e643fd50a5c2196b8f8",
    "pins.json": "8de4d0b5994dac7fc02d8452cbe2885f08a43740a5cce9c3d78f77944a0eb1b1",
    "run.py": "3b62b686942c5802ab112fcf4f0cb6b93c828dfd0ab12205bb30d1fb991c84cd",
}

STARTER = """import hashlib
import json
import runpy
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
pins = json.loads((root / "pins.json").read_text())
for name, expected in pins.items():
    local = root / name
    if hashlib.sha256(local.read_bytes()).hexdigest() != expected:
        raise SystemExit("Starter input checksum mismatch")
    if name.endswith(".whl"):
        sys.path.insert(0, str(local))
run = runpy.run_path(str(root / "markdown_quickstart.py"))["run"]
receipt = run()
print(json.dumps(receipt))
raise SystemExit(0 if receipt["status"] == "PASS" else 1)
"""

INSTALL = """import base64
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

if sys.version_info < (3, 11):
    raise SystemExit("Studio smoke requires Python 3.11 or later")
bundle = json.loads(payload)
root = Path(tempfile.mkdtemp(prefix="day-one-markdown-", dir=Path.home()))
for name, encoded in bundle["files"].items():
    data = base64.b64decode(encoded, validate=True)
    if hashlib.sha256(data).hexdigest() != bundle["pins"][name]:
        raise SystemExit("Uploaded input checksum mismatch")
    (root / name).write_bytes(data)
result = subprocess.run([sys.executable, "-I", "-S", str(root / "run.py")], cwd=root,
                        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
if result.returncode:
    raise SystemExit("Studio quickstart failed")
manifest = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in bundle["files"]}
print(json.dumps({"directory": str(root), "pins": json.loads((root / "pins.json").read_bytes()),
                  "starter_manifest": manifest, "quickstart": json.loads(result.stdout)}))
"""


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def digest(data):
    return hashlib.sha256(data).hexdigest()


def collect(wheelhouse=None):
    commit = git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    lock = tomllib.loads(git("show", commit + ":uv.lock").decode())
    files = {"markdown_quickstart.py": git("show", commit + ":app/markdown_quickstart.py")}
    for name, version in VERSIONS.items():
        package = next((p for p in lock["package"] if (p["name"], p["version"]) == (name, version)), None)
        if not package:
            raise ValueError(f"The reviewed {name} version is absent from the commit")
        filename = f"{name.replace('-', '_')}-{version}-py3-none-any.whl"
        wheel, = [w for w in package["wheels"] if Path(urlsplit(w["url"]).path).name == filename]
        url = urlsplit(wheel["url"])
        if url.scheme != "https" or url.netloc != "files.pythonhosted.org" or not 0 < wheel["size"] < 256 * 1024:
            raise ValueError("Unrecognized pinned wheel source")
        if wheelhouse:
            stream = (wheelhouse / filename).open("rb")
        else:
            stream = urllib.request.urlopen(wheel["url"], timeout=15)
        with stream:
            data = stream.read(wheel["size"] + 1)
        if len(data) != wheel["size"] or "sha256:" + digest(data) != wheel["hash"]:
            raise ValueError(f"Wheel checksum mismatch for {name}")
        files[filename] = data
    if checksums(starter_files(files)) != QUALIFIED_STARTER_SHA256:
        raise ValueError("Starter differs from the qualified Markdown release")
    return commit, files


def checksums(files):
    return {name: digest(data) for name, data in files.items()}


def starter_files(files):
    return {**files, "pins.json": json.dumps(checksums(files)).encode(), "run.py": STARTER.encode()}


def payload(files):
    contents = starter_files(files)
    bundle = {"files": {name: base64.b64encode(raw).decode() for name, raw in contents.items()},
              "pins": checksums(contents)}
    return "payload = " + repr(json.dumps(bundle)) + "\n" + INSTALL


def verify(raw, files):
    receipt = json.loads(raw)
    if not isinstance(receipt, dict) or not isinstance(receipt.get("quickstart"), dict):
        raise ValueError("Studio did not return a quickstart receipt")
    result = receipt["quickstart"]
    checks = {"status": "PASS", "source": SOURCE, "package": "markdown-it-py", "reviewed_version": VERSIONS["markdown-it-py"],
              "installed_version": VERSIONS["markdown-it-py"], "input": INPUT, "expected_html": EXPECTED,
              "actual_html": EXPECTED, "output_sha256": digest(EXPECTED.encode())}
    if any(result.get(key) != value for key, value in checks.items()):
        raise ValueError("Studio result differs from the frozen Markdown oracle")
    if receipt["pins"] != checksums(files):
        raise ValueError("Studio reported different input checksums")
    if receipt["starter_manifest"] != checksums(starter_files(files)):
        raise ValueError("Studio starter files differ from the controller's verified inputs")
    directory = Path(receipt["directory"])
    if not directory.is_absolute() or not re.fullmatch(r"day-one-markdown-[a-zA-Z0-9_-]+", directory.name):
        raise ValueError("Studio returned an invalid starter directory")
    return {key: receipt[key] for key in ("directory", "pins", "starter_manifest", "quickstart")}


def export_starter(path, files):
    contents = starter_files(files)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in sorted(contents.items()):
            archive.writestr(zipfile.ZipInfo(name), data)
    data = output.getvalue()
    with tempfile.NamedTemporaryFile(dir=path.parent) as staged:
        staged.write(data)
        staged.flush()
        os.fsync(staged.fileno())
        try:
            os.link(staged.name, path)
        except FileExistsError:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as existing:
                if not stat.S_ISREG(os.fstat(fd).st_mode) or existing.read(len(data) + 1) != data:
                    raise ValueError("Export destination already exists with different contents") from None
    return {"path": str(path.absolute()), "sha256": digest(data), "bytes": len(data),
            "source": "controller-built-from-studio-verified-files"}


def private_studio(org, name):
    command = ["sprite", "list", "-o", org, "--prefix", name, "--json"]
    response = subprocess.run(command, check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20)
    report = json.loads(response.stdout)
    rows = report.get("sprites") if isinstance(report, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Sprite list did not return an inventory")
    matches = [row for row in rows if isinstance(row, dict) and row.get("name") == name]
    if len(matches) != 1 or matches[0].get("organization") != org:
        raise ValueError("Cannot identify the exact Studio in the selected organization")
    row = matches[0]
    if not isinstance(row.get("url_settings"), dict) or row["url_settings"].get("auth") != "sprite":
        raise ValueError("Studio URL authentication must be private")
    identity = row.get("id")
    if not isinstance(identity, str) or not identity.strip():
        raise ValueError("Studio instance ID is unavailable")
    return identity


def main():
    parser = argparse.ArgumentParser(description="Smoke-test the fixed Markdown quickstart on an existing private Studio")
    parser.add_argument("--org", required=True)
    parser.add_argument("--studio", required=True)
    parser.add_argument("--wheelhouse", type=Path, help="Directory containing the exact two wheels in uv.lock")
    parser.add_argument("--export-starter", type=Path, metavar="FILE.zip",
                        help="Save an offline ZIP of the verified inputs in an existing local directory")
    args = parser.parse_args()
    if not re.fullmatch(r"dayone-(?:[a-z0-9-]+-)?studio", args.studio):
        parser.error("Pass the name of an existing Day One Studio")
    try:
        identity = private_studio(args.org, args.studio)
        commit, files = collect(args.wheelhouse)
        if private_studio(args.org, args.studio) != identity:
            raise ValueError("Studio instance changed during dependency collection")
        command = ["sprite", "exec", "-o", args.org, "-s", args.studio, "--stdin", "--no-port-forward", "--", "python3", "-I", "-S", "-"]
        response = subprocess.run(command, input=payload(files), capture_output=True, text=True, timeout=120)
        if response.returncode:
            parser.exit(1, response.stderr[-1500:].strip() + "\n")
        receipt = verify(response.stdout, files)
        if args.export_starter:
            if private_studio(args.org, args.studio) != identity:
                raise ValueError("Studio instance changed during smoke test")
            receipt["portable_starter"] = export_starter(args.export_starter, files)
        print(json.dumps({"status": "PASS", "target": args.studio, "org": args.org, "sprite_id": identity, "source_commit": commit,
                          "profile": "independent-studio-wheel-replay", **receipt}, indent=2))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Studio smoke failed: {error}\n")


if __name__ == "__main__":
    main()
