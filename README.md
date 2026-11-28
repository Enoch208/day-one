# Day One

Day One aims to take the first day with a new SDK for you and hand you a machine where it already works. The local interface includes the First Run Observatory, an interactive machine diagram, and a workspace for drafting requests. Drafts are stored in the current browser.

## Run locally

From this directory, with uv installed, run the following commands.

```sh
uv sync --locked
uv run uvicorn app.main:app --reload
```

Open the [Observatory](http://127.0.0.1:8000/) or [local workspace](http://127.0.0.1:8000/app). Run `uv run pytest` to check the service.

## Run the local fixture

Preview the owned calculator guide, inspect its steps and expected output, and copy the revision printed by the first command.

```sh
uv run python -m app.fixture_cli preview complete
uv run python -m app.fixture_cli approve complete <revision> baseline-complete
uv run python -m app.fixture_cli run baseline-complete
uv run python -m app.fixture_cli show baseline-complete
```

Repeat with the guide `incomplete`, its own revision and key `baseline-incomplete`. The complete guide should print 42. The incomplete guide should fail at the missing SDK import. The run command returns exit code 1 for a failed check. The show command prints the frozen plan, expected answer and ordered observations for either outcome.

Each new request starts in a fresh temporary directory. Reusing a key returns the original result. To repeat the experiment, approve the same revision under a new key. Records live in `private/fixture.sqlite3`; set a separate path with `--db PATH` before the subcommand. This CLI runs only the two shipped fixtures on the local machine.

## Start building

Read the [project guide](docs/START_HERE.md), [build plan](docs/ROADMAP.md) and [UI/UX plan](docs/design/interface.md).

The [final v3.1 specification](docs/PRD_TRD.md) defines the project layout in §13.4, the stack in §16.1 and the ticket order in Appendix A.1. The first ticket is to qualify the Mentor, Rookie and Studio environments and record the results. Cloud provisioning, SDK trials and Studio handoff are pending.
