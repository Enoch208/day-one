<div align="center">

<a href="https://day-one-bvetf.sprites.app/"><img src="docs/observatory.png" alt="The Day One Observatory, showing the machines that plan, run, and rebuild a quickstart" width="800"></a>

# Day One

**Documentation makes promises. Day One tests them.**

[![Tests](https://github.com/Enoch208/day-one/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Enoch208/day-one/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB)](pyproject.toml)

**[Watch the demo on YouTube](https://youtu.be/LR4uYZD06v0)** · [Open the Observatory](https://day-one-bvetf.sprites.app/) · [Try PyYAML live](https://day-one-bvetf.sprites.app/quickstart?guide=pyyaml) · [Replay the repair](https://day-one-bvetf.sprites.app/proof/quickstarts/pyyaml) · [Run locally](#run-locally)

</div>

Day One helps developers get through their first run with an unfamiliar Python library. Give it a supported quickstart, choose the example you want to try, and it follows the instructions on a clean Fly Sprite. If the example breaks, Day One tests a small repair against the answer in the guide. You get a record of what ran and a starter you can download and edit.

Built for Fly.io Hacksgiving. [Architecture](#architecture) · [Repair sequence](#how-day-one-proved-the-pyyaml-repair) · [Studio and Watch](#owner-handoff-and-watch) · [Verified examples](#verified-examples) · [Project layout](#project-layout) · [Documentation](#documentation)

## Try it with PyYAML

The official PyYAML tutorial promises a list of four butterfly and moth families. With PyYAML 6.0.4 installed, its first call to `yaml.load` raised a `TypeError` because it omitted the required `Loader` argument. Day One reproduced the error after a clean restore. Ollama proposed this one-line change. [Recorded experiment](docs/PYYAML_HERO.md)

```diff
-result = yaml.load("""
+result = yaml.safe_load("""
```

On a fresh machine the repaired example printed all four names in the documented order. A separate workspace rebuilt the example and reproduced the same list.

1. **Run the guide.** Open the live quickstart, review the selected Python blocks, and choose **Run on a clean Sprite**. The receipt shows the error, the change, and the output comparison. [Live quickstart](https://day-one-bvetf.sprites.app/quickstart?guide=pyyaml)
2. **Change the input.** On the recorded repair page, enter `coffee` and `tea` on separate lines and choose **Run my input**. The result should be `['coffee', 'tea']`. [Try your own input](https://day-one-bvetf.sprites.app/proof/quickstarts/pyyaml#your-input)
3. **Take it offline.** Choose **Download my example**, extract the ZIP, and run `python3 -S my_example.py` inside the extracted folder with Python 3.12. The ZIP includes the library. The same two items should print on your machine.

## Architecture

Day One runs the instructions on a disposable machine. A reset must preserve both the evidence used to judge the run and any work a developer has already claimed. The controller keeps the evidence, Rookie runs the trial, and Studio holds the owner’s working copy.

### From a public URL to a run receipt

```mermaid
flowchart TD
    Browser["Visitor's browser"] -->|Review a URL and select blocks| Web["Public web Sprite · FastAPI and visitor queue"]
    Web -->|Fetch the guide| Docs["Approved documentation source"]
    Web -->|Snapshot hash, block IDs and plan hash| Gateway["Scoped Fly Custom API connector"]
    Gateway --> Control["Private controller"]
    Control -->|Fetch again and rebuild the plan| Docs
    Control -->|Reserve one run| DB[("SQLite admissions and leases")]
    Control -->|Restore checkpoint and dispatch| Rookie["Dedicated Rookie Sprite"]
    Rookie -->|Install reviewed wheels| PyPI["PyPI package hosts"]
    Rookie -->|Exit status, output and diagnostics| Control
    Control -->|Request a bounded repair if needed| Model["Ollama via Fly connector"]
    Model -->|Proposed change| Control
    Control -->|Progress, receipt and eligible starter| Web
    Web -->|Session-private result| Browser
```

1. **Review the source.** The web service fetches an approved documentation URL, identifies the Python blocks and installation step, and shows the visitor what will run. The request binds the selection to a snapshot of the page. The private controller fetches the source independently and recomputes both the snapshot and the plan. If either changed, the visitor must review the new version. [Plan construction](app/visitor_plan.py) · [Controller admission](app/visitor_controller.py)
2. **Run the original instructions.** The web queue orders submissions. A separate SQLite lease on the controller reserves the dedicated Rookie for one run at a time. Before each attempt, the controller restores its checkpoint. Installation can reach the two PyPI package hosts. The selected example then runs offline, without provider credentials. [Queue](app/visitor_queue.py) · [Rookie execution](app/visitor_fly.py)
3. **Test a proposed repair.** On an eligible failure, the controller can ask Ollama for one supported change, such as adding a package extra or replacing a method call. The controller validates the proposal and restores Rookie before trying it. The hosted visitor path allows up to two repair attempts after the baseline, within a shared 90-second deadline. [Repair and retry loop](app/visitor_fly.py) · [Visitor acceptance checks](docs/OPTION_B_ACCEPTANCE.md)
4. **Return the evidence.** The browser receives progress during execution. The final receipt ties the result to the source snapshot, selected blocks, package setup, and individual attempts. For each completed attempt it records the program hash, exit status, output hash, and diagnostic. SQLite keeps the receipt so the same browser session can reopen it. Eligible starter ZIPs stay in memory for up to 15 minutes. A visitor ZIP contains the selected Python, reproduction instructions, and requirements with wheel hashes. The recorded PyYAML replay also offers an offline distribution with the library bundled. [Controller transport](app/visitor_transport.py) · [Receipt and download handling](app/visitor_queue.py)

### How Day One proved the PyYAML repair

The recorded PyYAML experiment asked two separate questions. Would the original failure recur on a clean machine? Would the proposed correction reproduce the answer printed in the tutorial? The recorded experiment contains five checks. The public visitor queue uses the shorter retry policy described above.

```mermaid
sequenceDiagram
    participant M as Mentor
    participant R as Rookie
    participant O as Ollama
    participant S as Studio
    M->>R: A · run the documented example
    R-->>M: TypeError, missing Loader
    M->>R: A′ · restore and repeat the original
    R-->>M: Same TypeError
    M->>O: Request one change using the failure and expected output
    O-->>M: Replace yaml.load with yaml.safe_load
    M->>R: X · try the proposed line
    R-->>M: Four documented names match
    M->>R: B · restore and verify the edited example
    R-->>M: Same four names in the same order
    M->>S: Rebuild independently and replay the exported starter
    S-->>M: Documented output reproduced
```

The expected list was extracted from the saved tutorial before the model proposed its edit. The controller can therefore catch a program that exits successfully but prints the wrong values. The receipt includes the exact exception, Python and package versions, program digests, and outputs for the individual runs. [Recorded experiment](docs/PYYAML_HERO.md) · [Machine-readable receipt](targets/hero/receipt.json)

| Visitor result | What a developer can conclude |
| --- | --- |
| `PASS` | The original example produced the documented output. |
| `FIXED` | An accepted change produced that output after a fresh restore. |
| Ran without errors, no documented output to compare | The program completed. The page supplied no expected value to verify. |
| `OUTPUT MISMATCH` | The program completed, but its output differed from the guide. |
| `FAILED` | The example exited with an error. The receipt identifies the attempt and diagnostic. |
| `BLOCKED` | A prerequisite or policy stopped the run. The receipt gives the reason, such as missing credentials or a required external service. |
| `INCONCLUSIVE` | An execution condition, such as an expired deadline or an unconfirmed worker boundary, prevented a reliable conclusion. |

### Owner handoff and Watch

The public visitor gets a portable starter. A signed-in owner with a configured private Studio can also claim a working directory. The owner approves workspace access, Studio rebuilds and checks the example, and the claim identifies the workspace generation. Future Rookie resets take place on a different Sprite. [Owner takeover record](docs/PYYAML_HERO.md#authenticated-owner-takeover)

```mermaid
flowchart TD
    Owner["Signed-in owner"] -->|Approve workspace access| Studio["Private Studio"]
    Studio -->|Verified directory and starter| Work["Owner edits and runs their program"]
    Owner -->|Enroll an approved source| Watch["Watch checks the approved source"]
    Timer["Signed scheduler wake"] --> Watch
    Watch --> Changed{"Did the source change?"}
    Changed -->|No| Keep["Keep the recorded baseline"]
    Changed -->|Yes| Review["Open a source review"]
    Review -->|Owner reviews the revision| Updated["New approved source snapshot"]
```

A source edit can be as small as a changed link. Watch therefore records the revision and asks for review before the example is run again. In the historical PyYAML rehearsal, a cookbook link changed, an operator approved the source and reran the example, and the owner’s second program still printed `['first', 'next']` in Studio. Its file hash also matched the earlier copy. [Watch behavior](docs/URL_WATCH.md) · [Rehearsal receipt](targets/hero/pyyaml-watch.json)

## Verified examples

| Guide | What Day One observed |
| --- | --- |
| PyYAML tutorial | Switching to `yaml.safe_load` produced the documented list on a clean Rookie and in Studio. |
| Gymnasium LunarLander | The first run reported a missing Box2D dependency. Installing `gymnasium[box2d]` let the original program print the documented environment. |
| XGBoost Get Started | The example ran after installation of the scikit-learn extra. The guide supplies no prediction values to compare. |

The recording below follows the LunarLander run from the missing dependency through the clean retry and starter download.

![Recorded LunarLander staging run showing the missing Box2D dependency, checkpoint restore, matching output and starter download](docs/lunar-quickstart.gif)

In a separate frozen evaluation of 23 controlled cases, all four clean cases passed and Day One recovered 13 of 14 planted defects. The missed recovery was a program that exited successfully but printed `21` when the expected answer was `42`. The output check caught the mismatch, and Day One withheld a repair. [Evaluation and case counts](docs/HELD_OUT_EVALUATION.md) · [Claim ledger](docs/claims.md)

## Run locally

The local service includes the Observatory, an owner workspace, and controlled examples. The hosted visitor runner uses a separately configured Fly controller. You can try a local example with Python 3.12 and uv. [Install uv](https://docs.astral.sh/uv/getting-started/installation/)

```sh
git clone https://github.com/Enoch208/day-one.git
cd day-one
uv sync --locked
uv run uvicorn app.main:app --reload
```

Open the [local Observatory](http://127.0.0.1:8000/), [owner workspace](http://127.0.0.1:8000/app), or [API explorer](http://127.0.0.1:8000/docs). To check a real library locally, run the Markdown example in a second terminal from the same directory.

```sh
uv run --offline --locked python -m app.markdown_quickstart
```

Look for `"status": "PASS"` in the JSON receipt. The command renders `some *text*` with the locked Markdown library and compares the resulting HTML, including its trailing newline, with the expected answer. [Markdown quickstart](docs/MARKDOWN_QUICKSTART.md)

### Development

```sh
uv run pytest
```

FastAPI serves the checked-in browser bundle. When editing `frontend/`, run `npm ci` and then `npm run dev` alongside Uvicorn to rebuild on changes. Use `npm run build` for a single production build.

## Project layout

| Path | Contents |
| --- | --- |
| [app/](app/) | FastAPI routes, SQLite-backed workflow state, source review, execution, verification, and Studio handoff |
| [runner/visitor/](runner/visitor/) | Code that executes approved visitor examples inside the isolated Rookie |
| [frontend/](frontend/) · [app/templates/](app/templates/) | Browser interactions and server-rendered pages for the Observatory and workspace |
| [targets/](targets/) · [eval/heldout/](eval/heldout/) | Registered quickstarts, sanitized run receipts, and the frozen evaluation cases |
| [tests/](tests/) · [scripts/](scripts/) | Unit and integration tests, browser rehearsals, and operator verification tools |

## Integrations

The hosted visitor demo uses Fly for execution and Ollama for repair proposals. The other providers below have separate qualification records. The workflow column identifies where each one was exercised.

| Provider | Workflow | Recorded operation |
| --- | --- | --- |
| Fly.io | Hosted visitor | The public Sprite submits a reviewed plan through a scoped Custom API connector. The private controller restores Rookie before each attempt. |
| Ollama | Repair | A model receives a bounded failure case and proposes an edit. The PyYAML receipt records one proposal and the subsequent output checks. |
| TypeSafe AI / Jev | Failure assessment | Jev assessed the failure metadata in three qualified rehearsals and returned “Uncertain” in all three. The public judging controller ran with Jev disabled. |
| Apify | Owner Watch | Mentor read an approved dataset snapshot and opened a review when the source changed. |
| Pinecone | Repair retrieval | The qualification retrieved a sanitized record tied to the source digest. |
| Box | Evidence archive | The qualification stored and retrieved a synthetic receipt and checked that its bytes matched. |

[Partner records and limits](docs/PARTNER_BOARD.md) · [Fly qualification](docs/FLY_QUALIFICATION.md) · [Native repair runbook](docs/CONNECTOR_REPAIR.md)

## Documentation

- [PyYAML repair and handoff](docs/PYYAML_HERO.md) follows the original error, the fresh retry, the offline starter, and the later source change.
- [URL preflight](docs/URL_PREFLIGHT.md) and [Watch](docs/URL_WATCH.md) explain how owners approve a guide and review changes.
- [Release audit](docs/RELEASE_AUDIT.md) and [Mentor release instructions](docs/MENTOR_RELEASE.md) cover deployment and recovery.
- [Day One v3.1 specification](docs/PRD_TRD.md) defines the product and technical design. Appendix A lists the implementation order and acceptance criteria.

<details>
<summary>Operator reference · local calculator, worker queue, and private owner API</summary>

## Run the local fixture

Preview the owned calculator guide, inspect its steps and expected output, and replace `REVISION` with the digest printed by the first command.

```sh
uv run python -m app.fixture_cli preview complete
uv run python -m app.fixture_cli approve complete REVISION baseline-complete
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

[Native connector setup](docs/CONNECTOR_REPAIR.md) · [Independent demo audit](docs/DEMO_AUDIT.md) · [Compare native repair receipts](docs/MODEL_RECEIPTS.md)

</details>
