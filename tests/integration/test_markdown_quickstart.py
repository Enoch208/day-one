import hashlib
import json
import subprocess
import sys
import tomllib
from datetime import datetime
from pathlib import Path

from markdown_it import MarkdownIt

from app import markdown_quickstart as example


def test_reviewed_sdk_operation_from_the_locked_environment():
    command = subprocess.run([sys.executable, "-m", "app.markdown_quickstart"], check=True,
                             capture_output=True, text=True, timeout=5)
    receipt = json.loads(command.stdout)
    lock = tomllib.loads((Path(example.__file__).resolve().parents[1] / "uv.lock").read_text())
    package = next(p for p in lock["package"] if p["name"] == receipt["package"])
    assert receipt["status"] == "PASS" and datetime.fromisoformat(receipt["measured_at"]).tzinfo
    assert receipt["installed_version"] == receipt["reviewed_version"] == package["version"]
    assert receipt["input"] == "some *text*"
    assert receipt["actual_html"] == receipt["expected_html"] == "<p>some <em>text</em></p>\n"
    assert hashlib.sha256(receipt["actual_html"].encode()).hexdigest() == receipt["output_sha256"]


def test_oracle_rejects_a_different_result_and_skips_unreviewed_version(monkeypatch, capsys):
    monkeypatch.setattr(MarkdownIt, "render", lambda self, text: "<p>some text</p>\n")
    assert example.main() == 1
    assert json.loads(capsys.readouterr().out)["status"] == "FAIL"
    monkeypatch.setattr(example, "version", lambda package: "0.0.1")
    assert example.main() == 1
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "BLOCKED" and receipt["actual_html"] is None
