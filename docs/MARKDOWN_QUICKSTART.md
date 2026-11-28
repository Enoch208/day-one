# One local third-party SDK operation

The markdown-it-py quickstart constructs the default parser and renders a short literal. Day One already uses this package for documentation preflight. The example runs its first render on the installed, locked dependency and compares the actual HTML to a fixed expected string, including the trailing newline. The reviewed example is pinned to the upstream release commit. [Official quickstart](https://github.com/executablebooks/markdown-it-py/blob/d504583a458edfa399ee800074244fceec288862/docs/using.md#quick-start) · [Package release](https://pypi.org/project/markdown-it-py/4.3.0/)

## Reproduce

Run from a workspace with the locked environment already installed. The command reads no credentials or documents. The fixed renderer operation works offline.

```sh
uv run --offline --locked python -m app.markdown_quickstart
```

The command emits one JSON receipt. A different installed SDK version yields `BLOCKED`. Any output mismatch yields `FAIL`. Both exit with status 1.

## Measured result

| Field | Observation |
| --- | --- |
| Local run | 29 November 2026, 00:44 WAT |
| SDK and runtime | markdown-it-py 4.3.0, Python 3.12.11 |
| Input | `some *text*` |
| Expected and actual HTML (JSON string) | `"<p>some <em>text</em></p>\n"` |
| SHA-256 of actual UTF-8 output | `837697bd3f6d1e6dc9e6ea25ce2a482822e30a9a8bf2c9b6f3c167fc08e77bb4` |
| Outcome | PASS |

The receipt covers one passing operation in the existing local environment. Fresh installation, third-party repair, sponsor SDK execution and Fly qualification have separate evidence requirements. [Regression tests](../tests/integration/test_markdown_quickstart.py)
