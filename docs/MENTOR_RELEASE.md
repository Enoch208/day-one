# Mentor source release

Run from the repository root with Python 3.12. The package command reads each allowed file directly from the current local Git commit. Output goes under `private/releases/`. The JSON receipt gives the archive path, Git commit and SHA-256. Building again at the same commit produces the same bytes.

```sh
.venv/bin/python scripts/mentor_bundle.py
```

The tar includes Mentor application code, templates, static resources, the six public seed URLs, the two shipped calculator guides and SDK sources, `pyproject.toml`, `.python-version` and `uv.lock`. The manifest records every released file digest, runtime dependency requirements and package versions in the lock. The production sync installs runtime dependencies only. Private databases, environment files, credentials, source control, test suites, local Studio directories and working-tree changes are excluded by the explicit file list.

On the 29 November Fly run the stock `python3` was 3.13.17. Automatic discovery and installation of 3.12 timed out. Both successful installations used a staged uv-managed CPython 3.12.13 for Linux x86_64. Verify the transferred runtime archive against its controller-side SHA-256, extract it on Mentor, check `bin/python3.12 --version`, and pass its absolute path to `uv sync --locked --no-dev --no-python-downloads --python /path/to/bin/python3.12`. A second clean installation used a wheelhouse of the 30 production wheels, each checked against its size and SHA-256 in the same release’s `uv.lock`.

## Start an already authorized Sprite

These commands assume the operator has copied the archive onto the authorized Mentor, has the SHA-256 from the build receipt through a trusted channel, and has `uv`, Python 3.12, `tar` and `sha256sum` available. This starts a loopback Mentor service. The operator can use the same final command in their authorized service configuration.

Set `ARCHIVE` to the absolute path of the uploaded tar and `RELEASE_SHA256` to that build receipt's digest. Run in the same shell.

```sh
set -eu
umask 077
printf '%s  %s\n' "$RELEASE_SHA256" "$ARCHIVE" | sha256sum --check --status
mkdir -p "$HOME/day-one-releases" "$HOME/day-one-state"
release_dir=$(mktemp -d "$HOME/day-one-releases/mentor.XXXXXXXX")
tar -xf "$ARCHIVE" -C "$release_dir"
cd "$release_dir"
tar -xOf "$ARCHIVE" manifest.json | sha256sum | cut -d' ' -f1 > .mentor-manifest.sha256
uv sync --locked --no-dev --python 3.12
export DAY_ONE_DB="$HOME/day-one-state/mentor.sqlite3"
export DAY_ONE_ORIGIN="http://127.0.0.1:8000"
```

On first setup, run `.venv/bin/python -m app.auth YOUR_OWNER_NAME` in this shell and store the printed credential privately. Set approved connector credentials and Watch signing keys through the operator's secret configuration for the features being used. Start the service in the extracted directory.

```sh
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

From another shell on Mentor, `curl --fail --silent http://127.0.0.1:8000/health` returns `{"status":"ok"}`. Keep release files and the verification stamp writable only by the trusted operator. Repair packets in an extracted bundle verify that stamp and the deployed file digests before reporting the release commit. The SQLite state directory survives replacement of the release directory.

## Restart qualification

Run `uv run --locked pytest -q tests/integration/test_mentor_bundle.py` from the checkout. The test installs the archive in two fresh production-only environments using the local dependency cache. It checks health, OpenAPI, the stylesheet, owner sign-in and the private partner board on loopback.

The first Mentor approves and queues the shipped calculator guide. The test kills that service immediately after it acknowledges the request. A Mentor in the second installation reopens the same SQLite state, accepts the original owner session, recovers the frozen plan and reuses the request ID on duplicate submission. It executes the fixture once and records the expected answer of 42. A third service process returns the same ordered receipt on retry and can create a new request from the saved approval. The database stays outside both release directories throughout. [Release tests](../tests/integration/test_mentor_bundle.py)
