# Day One

**Documentation makes promises. Day One tests them.**

A developer following the official PyYAML tutorial can install the right package and still hit a missing `Loader` argument on their first example. Day One runs the instructions on a clean machine, tries one small change at a time, and gives you a working starter when the evidence supports it.

**[Run the PyYAML example live](https://day-one-bvetf.sprites.app/quickstart?guide=pyyaml)** · [Recorded repair and downloadable starter](https://day-one-bvetf.sprites.app/proof/quickstarts/pyyaml) · [What Day One caught on a later source check](https://day-one-bvetf.sprites.app/proof/quickstarts/pyyaml#watch)

1. Review the selected blocks from the official page. The package’s documented installation is setup.
2. Watch the original error, the proposed change, and a second checkpoint restore. Day One compares the output against the reviewed page.
3. Download the Python example and wheel hashes. Return in the same browser session to reopen the receipt. For catalog examples, the receipt shows the latest source check. A changed guide asks for a new review before another execution.

![Recorded Fly staging run showing the missing Box2D dependency, second restore, exact output match and starter download](docs/lunar-quickstart.gif)

### What the evidence shows

| Example | Observed result |
| --- | --- |
| PyYAML tutorial | The original call raised `TypeError`. On a fresh restore, `yaml.safe_load` produced the documented four-item list. |
| Gymnasium LunarLander | After installing Gymnasium, the example reported missing Box2D. One install of `gymnasium[box2d]` allowed the unchanged program to print the documented environment. |
| XGBoost Get Started | The classification example ran after installing the scikit-learn extra. The guide gives no prediction output to compare. |
| Frozen evaluation | 13 of 14 planted defects recovered. The later wrong-result regression has its own record. |

[Acceptance checklist](docs/OPTION_B_ACCEPTANCE.md) · [Measured results](docs/claims.md) · [Frozen evaluation](docs/HELD_OUT_EVALUATION.md)

### Why Sprites

The public web Sprite accepts a reviewed selection. A restricted Fly connector passes it to a private controller, which restores a dedicated Rookie before each attempt. The Rookie installs wheels under a two-host network policy and runs the example offline. The controller compares the observations with the documentation. Its model credential stays outside the Rookie.

In the separate owner workflow, a persistent Studio replays the starter and retains the developer’s edits across later source checks. The historical PyYAML rehearsal caught a cookbook link change, held the new revision for approval, and preserved the developer’s second Python program. An operator approved the replay. [Workspace and Watch receipts](https://day-one-bvetf.sprites.app/proof/quickstarts/pyyaml#watch)

### What the connectors do

| Provider | Input and outcome | If unavailable |
| --- | --- | --- |
| Fly and Ollama | The private controller grants one model endpoint access to a masked failing call or missing import. The Rookie tests the proposal after a clean restore. | A model outage cannot produce a verified result. |
| TypeSafe AI | Jev assessed failure metadata in three separately qualified rehearsals and returned “Uncertain” for all three. The public judging controller runs with Jev disabled. | The deterministic comparison still decides the outcome. |
| Apify | The separately qualified owner Watch path reads a scoped source snapshot and opens a review on change. | The owner sees the fetch status. The judging catalog also supports direct source checks. |
| Pinecone | The separate memory qualification retrieves a sanitized repair record bound to the source digest. | The public runner can repair from the current observation. |
| Box | The archive qualification stored and retrieved a synthetic receipt with matching bytes. | A successful visitor run still offers the session-private ZIP. |

[Connector receipts and limits](docs/PARTNER_BOARD.md) · [Deployment and recovery](docs/RELEASE_AUDIT.md)

### Scope

The visitor flow supports selected Python blocks from approved documentation hosts. API keys, external services, unsupported GUI operations, and source builds can block a run. A clean exit without a documented answer gets the label “ran without errors, no documented output to compare”. A dedicated Fly timer wakes the production catalog independently of the developer’s laptop. The November 29 verification observed two automatic deliveries skip the twelve sources already checked that day. A source change asks for review and does not itself prove the program broke. Private visitor downloads stay in memory for up to 15 minutes.

## Run locally

From this directory, with uv installed, run the following commands.

```sh
uv sync --locked
uv run uvicorn app.main:app --reload
```

Open the [Observatory](http://127.0.0.1:8000/) or [local workspace](http://127.0.0.1:8000/app). Run `uv run pytest` to check the service.

Vite builds the browser interactions in `frontend/`. To edit them, run `npm ci` and `npm run dev` alongside Uvicorn. The watcher writes the bundle that FastAPI serves. Run `npm run build` for a one-time build. Templates and styles are served directly.

<details>
<summary>Operator workflows and development reference</summary>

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

Run `uv run python -m app.fixture_cli work` to process the next eligible request. It returns the receipt or `{"state":"IDLE"}`. For the CLI, set the job class with `approve --priority CLASS`. For the owner API, set `priority` on `POST /api/requests`. The default is `owner`.

| Start time in WAT (Africa/Lagos) | Job classes in dispatch order |
| --- | --- |
| 07:00 until 22:00 | Owner, hero, sponsor |
| 22:00 until 07:00 | Benchmark, comparison, background, owner, hero, sponsor |
| 02:00 until 03:00 | Watch can start after all other eligible classes |

Closing times are exclusive. Within a class, interrupted work gets the first eligible slot and new requests run in submission order. An active four-arm experiment keeps its Rookie through the final receipt, even across a window boundary. Each fixture command, connector dispatch and receipt write checks the reservation generation. Repeating a completed request returns the saved result at any hour.

All worker processes use the same SQLite database and lock directory on one POSIX controller. The next `work` invocation reconciles a dead holder on its Rookie. Safe local work starts from scratch with a new generation and gets one retry. A second interruption ends in `INCONCLUSIVE`. A connector dispatch with an unknown outcome stays held for owner review. The experiment receipt records the Rookie and generation. SQLite retains the reservation history.

`dayone-rookie` is the default worker. To register `dayone-rookie-2` locally after the owner approves paid capacity and reviews that worker’s G2 and G3 results, run `uv run python -m app.fixture_cli enable-second --approve-paid-capacity --monthly-cap-usd TOTAL --g2-receipt PATH --g3-receipt PATH`. Each JSON receipt must name `worker`, `gate`, `status` (`PASS`), `evidence` (a file relative to the receipt) and `evidence_sha256`. The controller verifies both evidence digests and records the approved total monthly USD cap. The command changes local scheduling capacity only. Use `work --worker dayone-rookie-2` to dispatch on that slot. Native repair on it requires a separate `DAY_ONE_OLLAMA_SECOND_CONNECTION_ID`. Live provisioning, spend enforcement and worker qualification belong to the Fly rollout.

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
| Download a starter from a verified run | GET /api/requests/{request_id}/starter | Packages the approved calculator files from a passing baseline or verified repair. The manifest identifies the source of verification. Available while another owner holds Studio. |
| Download the Studio starter | GET /api/handoffs/{request_id}/starter | Returns the fixture checked in Studio and a manifest containing the command, expected output, Python version and SHA-256 hashes. |
| Release the local Studio | POST /api/handoffs/{request_id}/release | Send the generation and `"confirm_release": true`. The next build gets a new directory. Existing owner files stay on disk. |
| End the session | DELETE /api/session | Revokes the session immediately. |

The default trusted origin is `http://127.0.0.1:8000`. Use the exact origin for your browser and the `Origin` header on writes from API clients. Configure `DAY_ONE_ORIGIN` for another port or HTTPS host. Set `DAY_ONE_DB` in the server and owner creation shell to use another private SQLite file. The owner dashboard uses these routes. Open a request to inspect its private evidence, prepare and claim Studio, enroll in Watch or review the fields of a public replay. Publication requires a separate approval. Revoking access withdraws the replay, badge and card.

## External documentation preflight

The [URL review guide](docs/URL_PREFLIGHT.md) covers arbitrary public documentation URLs, the six official seeds, approval revisions, scope narrowing and saved requests.

## Local verification

The authenticated request detail includes cancellation, event history, the verified repair packet and a read-only assessment. An explicit `POST /api/requests/{request_id}/judgment` with `{"allow_jev_call":true}` permits one assessment when the operator has configured `DAY_ONE_JEV_CONNECTION_ID` for Fly or `DAY_ONE_JEV_API_KEY` for direct TypeSafe access. The read-only endpoint uses a stored response or an unscored local rule. Public reports exclude owner identities, credentials, model prompts and raw output. [Jev qualification](docs/CONNECTOR_REPAIR.md#qualify-jev-through-fly)

Use the [Watch guide](docs/WATCH.md) to exercise signed local wakes and the [partner board guide](docs/PARTNER_BOARD.md) to inspect the six seeded goals. To reproduce the local evidence, run the [development evaluation](docs/DEVELOPMENT_EVALUATION.md), [independent demo audit](docs/DEMO_AUDIT.md) or [pinned Markdown quickstart](docs/MARKDOWN_QUICKSTART.md). An operator can [compare existing native repair receipts](docs/MODEL_RECEIPTS.md) once independently consented runs exist.

The [Mentor release instructions](docs/MENTOR_RELEASE.md) build a deterministic source archive from a commit and verify it on an already authorized host. The archive excludes private runs and credentials.

## Native connector qualification

Use the [Ollama repair runbook](docs/CONNECTOR_REPAIR.md) for the service configuration, one-command check and expected evidence on the authorized Mentor Sprite.

## Start building

Read the [project guide](docs/START_HERE.md), [build plan](docs/ROADMAP.md) and [UI/UX plan](docs/design/interface.md).

The [final v3.1 specification](docs/PRD_TRD.md) defines the project layout in §13.4, the stack in §16.1 and the ticket order in Appendix A.1. The first ticket is to qualify the Mentor, Rookie and Studio environments and record the results. Live partner trials, remote Studio takeover and submission depend on platform and provider qualification.

</details>
