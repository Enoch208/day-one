import argparse
import base64
import hashlib
import json
import re
import subprocess
import tomllib
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = {"markdown-it-py": "4.3.0", "mdurl": "0.1.2"}
EXPECTED = "<p>some <em>text</em></p>\n"
INPUT = "some *text*"
SOURCE = "https://github.com/executablebooks/markdown-it-py/blob/d504583a458edfa399ee800074244fceec288862/docs/using.md#quick-start"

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
(root / "pins.json").write_text(json.dumps(bundle["pins"]))
(root / "run.py").write_text(starter)
result = subprocess.run([sys.executable, "-I", "-S", str(root / "run.py")], cwd=root,
                        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
if result.returncode:
    raise SystemExit("Studio quickstart failed")
print(json.dumps({"directory": str(root), "pins": bundle["pins"], "quickstart": json.loads(result.stdout)}))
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
    return commit, files


def payload(files):
    bundle = {"files": {name: base64.b64encode(raw).decode() for name, raw in files.items()},
              "pins": {name: digest(raw) for name, raw in files.items()}}
    return "payload = " + repr(json.dumps(bundle)) + "\nstarter = " + repr(STARTER) + "\n" + INSTALL


def verify(raw, files):
    receipt = json.loads(raw)
    result = receipt["quickstart"]
    checks = {"status": "PASS", "source": SOURCE, "package": "markdown-it-py", "reviewed_version": VERSIONS["markdown-it-py"],
              "installed_version": VERSIONS["markdown-it-py"], "input": INPUT, "expected_html": EXPECTED,
              "actual_html": EXPECTED, "output_sha256": digest(EXPECTED.encode())}
    if any(result.get(key) != value for key, value in checks.items()):
        raise ValueError("Studio result differs from the frozen Markdown oracle")
    if receipt["pins"] != {name: digest(data) for name, data in files.items()}:
        raise ValueError("Studio reported different input checksums")
    directory = Path(receipt["directory"])
    if not directory.is_absolute() or not re.fullmatch(r"day-one-markdown-[a-zA-Z0-9_-]+", directory.name):
        raise ValueError("Studio returned an invalid starter directory")
    return receipt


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
        print(json.dumps({"status": "PASS", "target": args.studio, "org": args.org, "sprite_id": identity, "source_commit": commit,
                          "profile": "independent-studio-wheel-replay", **receipt}, indent=2))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Studio smoke failed: {error}\n")


if __name__ == "__main__":
    main()
