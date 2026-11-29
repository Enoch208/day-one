"""Build offline SDK downloads from the release's reviewed starter and locked wheels."""
import argparse
import hashlib
import io
import json
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from scripts import studio_markdown_smoke as markdown

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "targets/hero"


def build(wheelhouse):
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    receipt = json.loads((DEST / "receipt.json").read_bytes())
    reviewed = json.loads((ROOT / "targets/release_evidence.json").read_bytes())["hero"]
    original = (DEST / "pyyaml-starter.zip").read_bytes()
    if hashlib.sha256(original).hexdigest() != reviewed["starter_sha256"]:
        raise ValueError("Studio starter checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(original)) as artifact:
        example = artifact.read("example.py")

    with tempfile.TemporaryDirectory() as temp:
        cache = Path(temp)
        for pkg in lock["package"]:
            if pkg["name"] not in {"pyyaml", *markdown.VERSIONS}:
                continue
            for wheel in pkg["wheels"]:
                name = Path(urlsplit(wheel["url"]).path).name
                if name != receipt["package"]["wheel"] and not name.endswith("-py3-none-any.whl"):
                    continue
                data = ((wheelhouse / name).read_bytes() if wheelhouse else
                        urllib.request.urlopen(wheel["url"], timeout=30).read(wheel["size"] + 1))
                if len(data) != wheel["size"] or "sha256:" + hashlib.sha256(data).hexdigest() != wheel["hash"]:
                    raise ValueError(f"Locked checksum mismatch for {name}")
                (cache / name).write_bytes(data)
        _, files = markdown.collect(cache)
        markdown.export_starter(DEST / "markdown-offline.zip", files)
        source = cache / receipt["package"]["wheel"]
        if hashlib.sha256(source.read_bytes()).hexdigest() != receipt["package"]["wheel_sha256"]:
            raise ValueError("Wheel differs from the recorded Sprite run")
        with zipfile.ZipFile(source) as wheel:
            sources = {n: wheel.read(n) for n in wheel.namelist() if n.startswith("yaml/") and n.endswith(".py")}
            license_name, = [n for n in wheel.namelist() if n.endswith("/LICENSE")]
            sources["PyYAML-LICENSE.txt"] = wheel.read(license_name)
        sources["example.py"] = example
        sources["README.txt"] = (
            "PyYAML 6.0.4 offline quickstart\n\n"
            "Extract the ZIP. From that directory run python3 -S example.py (Windows: py -3 -S example.py).\n"
            "Use Python 3.12. The yaml/ directory contains the pure Python modules from the recorded wheel.\n"
            "No installation or network connection is required.\n\n"
            "Expected output: " + reviewed["documented_output"] + "\n\n"
            "Next: add another list item in example.py, rerun the command, and check the parsed list.\n"
        ).encode()
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as bundle:
            for name, data in sorted(sources.items()):
                bundle.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
        (DEST / "pyyaml-offline.zip").write_bytes(output.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheelhouse", type=Path)
    build(parser.parse_args().wheelhouse)
