import hashlib
import json
import platform
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version


PACKAGE = "markdown-it-py"
REVIEWED_VERSION = "4.3.0"
SOURCE = "https://github.com/executablebooks/markdown-it-py/blob/d504583a458edfa399ee800074244fceec288862/docs/using.md#quick-start"
INPUT = "some *text*"
EXPECTED = "<p>some <em>text</em></p>\n"


def run():
    try:
        installed = version(PACKAGE)
    except PackageNotFoundError:
        installed = None
    receipt = {
        "operation": "MarkdownIt().render", "profile": "local-existing-dependency", "source": SOURCE,
        "package": PACKAGE, "reviewed_version": REVIEWED_VERSION, "installed_version": installed,
        "python": platform.python_version(), "measured_at": datetime.now(UTC).isoformat(),
        "input": INPUT, "expected_html": EXPECTED, "actual_html": None,
    }
    if installed != REVIEWED_VERSION:
        return {**receipt, "status": "BLOCKED", "reason": "The reviewed package version is required"}
    from markdown_it import MarkdownIt

    actual = MarkdownIt().render(INPUT)
    return {**receipt, "actual_html": actual, "output_sha256": hashlib.sha256(actual.encode()).hexdigest(),
            "status": "PASS" if actual == EXPECTED else "FAIL"}


def main():
    receipt = run()
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
