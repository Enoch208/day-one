# Claim ledger

| Claim | Release status | Evidence ID/path | Reproduce / inspect | Limits / reviewer |
| --- | --- | --- | --- | --- |
| Local Mentor service responds to a health check | Locally tested | tests/unit/test_health.py | `uv run pytest` | Local process only |
| A local approved calculator request survives a worker restart and rejects a wrong result | Locally tested | tests/integration/test_fixture_requests.py | `uv run pytest tests/integration/test_fixture_requests.py` | Owned calculator fixture on a local POSIX host |
| The local queue admits jobs by WAT window, keeps a whole experiment on one Rookie and fences interrupted workers | Locally tested | tests/integration/test_rookie_queue.py | `uv run --locked pytest tests/integration/test_rookie_queue.py` | Process races and forced exits on one POSIX controller. Second-worker tests use fixture qualification evidence. Live Fly qualification is pending. |
| Authenticated owners can approve, execute and inspect their own local fixtures | Locally tested | tests/integration/test_owner_api.py | `uv run pytest tests/integration/test_owner_api.py` | Owned fixture API with two independent sessions |
| A local Studio replays an owned fixture independently and preserves claimed work across release | Locally tested | tests/integration/test_owner_api.py | `uv run pytest -k studio` | Local filesystem and SQLite. The starter reproduces the verified original version. |
| Two local clean runs reproduce the owned fixture failure and a fresh patched run passes the original check | Locally tested | tests/integration/test_owner_api.py | `uv run pytest -k experiment_through_handoff` | Four measured arms. The proposal uses a deterministic owned-fixture rule. |
| An authorized native-mode request validates a bounded model response, preserves its origin and independently checks the patch | Transport contract tested | tests/integration/test_owner_api.py and tests/unit/test_ollama_repair.py | `uv run pytest -k "native or connector or qualification"` | Mock gateway transport; live Ollama receipt pending |
| An authenticated owner can review and approve a bounded documentation snapshot | Tested locally with six official sources | docs/URL_PREFLIGHT.md | `uv run pytest tests/unit/test_url_fetch.py tests/integration/test_owner_api.py` | Inert source review and frozen policy. External execution awaits qualification. |
