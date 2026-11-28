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

### Pull the next job

Run `uv run python -m app.fixture_cli work` from the repository root to process one pending local job. It returns the stored receipt or `{"state":"IDLE"}`. Multiple worker invocations on the same local database share one operating-system lock. The worker resumes interrupted jobs first, then takes owner requests in submission order, then background jobs. To enqueue a background fixture, pass `--priority background` to the CLI approval command. The owner API uses normal owner priority.

## Private owner API

Start the server on loopback with the local startup command above. In a separate terminal, run `uv run python -m app.auth YOUR_OWNER_NAME` to generate an owner credential. Keep the printed credential private. Each owner has a separate approval and request history.

Open [the API explorer](http://127.0.0.1:8000/docs), choose **Authorize**, enter the generated credential, and call `POST /api/session` to start an eight-hour session. The server stores the credential and session token as hashes. Clear the bearer credential from the explorer after sign-in. Private API calls use the secure HTTP-only session cookie.

| Action | Route | Input or result |
| --- | --- | --- |
| Inspect an owned guide | POST /api/preflight | Send `{"guide":"complete"}` or `{"guide":"incomplete"}`. Read the returned plan and revision. |
| Approve it | POST /api/approvals | Send the guide and exact revision from preflight. |
| Create a request | POST /api/requests | Send the approved revision and an `idempotency_key`. Repeating the same submission returns the same request ID. |
| Run it | POST /api/requests/{request_id}/run | Executes the frozen owned fixture locally and returns the receipt. |
| Inspect evidence | GET /api/requests/{request_id} | Returns the stored state, attempt, frozen plan and ordered events. |
| Run a controlled repair experiment | POST /api/requests/{request_id}/experiment | After the baseline, send `{"allow_fixture_install":true}`. The incomplete guide runs twice from scratch, then a fixture-specific rule proposes the missing install. A fresh patched run checks the original expected answer. Each arm has its own recorded ID and timing. |
| Prepare the local Studio | POST /api/requests/{request_id}/handoff | Independently replays a passing fixture or a verified local repair in a fresh persistent directory. Returns its generation and verification receipt. |
| Claim the local Studio | POST /api/handoffs/{request_id}/claim | Send the returned generation to obtain the verified workspace path on the server host. |
| Download the starter | GET /api/handoffs/{request_id}/starter | Returns the verified original fixture and a manifest containing the command, expected output, Python version and SHA-256 hashes. |
| Release the local Studio | POST /api/handoffs/{request_id}/release | Send the generation and `"confirm_release": true`. The next build gets a new directory. Existing owner files stay on disk. |
| End the session | DELETE /api/session | Revokes the session immediately. |

The default trusted origin is `http://127.0.0.1:8000`. Use the exact origin for your browser and the `Origin` header on writes from API clients. Configure `DAY_ONE_ORIGIN` for another port or HTTPS host. Set `DAY_ONE_DB` in the server and owner creation shell to use another private SQLite file. The browser workspace remains a UI mock.

## External documentation preflight

The [URL review guide](docs/URL_PREFLIGHT.md) covers arbitrary public documentation URLs, the six official seeds, approval revisions, scope narrowing and saved requests.

## Native connector qualification

Use the [Ollama repair runbook](docs/CONNECTOR_REPAIR.md) for the service configuration, one-command check and expected evidence on the authorized Mentor Sprite.

## Start building

Read the [project guide](docs/START_HERE.md), [build plan](docs/ROADMAP.md) and [UI/UX plan](docs/design/interface.md).

The [final v3.1 specification](docs/PRD_TRD.md) defines the project layout in §13.4, the stack in §16.1 and the ticket order in Appendix A.1. The first ticket is to qualify the Mentor, Rookie and Studio environments and record the results. Cloud provisioning, SDK trials and Studio handoff are pending.
