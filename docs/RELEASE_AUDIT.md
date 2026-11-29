# Day One release rehearsal

The featured third-party repair is the official PyYAML tutorial. It failed twice on clean Fly Sprites, passed twice with the one-line repair and passed again in Studio. [PyYAML receipt](PYYAML_HERO.md)

The original rehearsal used the upstream Markdown pass and the owned calculator repair. The Markdown example passed on Fly Rookie and Studio. A separate recorded calculator experiment reproduced the missing SDK twice, used a bounded Ollama action and verified the patched result. The independently qualified Studio returned 42, recorded the owner claim and exported a starter that reran offline. [Fly evidence](FLY_QUALIFICATION.md)

| Gate | Evidence and scope |
| --- | --- |
| G1 · Sprites and native connector | Git history records the build during Hacksgiving week. The Fly qualification ties an actual Ollama completion to the owned repair. [Native repair](FLY_QUALIFICATION.md#verified-native-ollama-repair) |
| G2 · Clean state | Stock remains the default. Fly checkpoint series cleared the expected canaries, including the ten Bare checks. Bare requires a Python prerequisite for the calculator. [Profile contrast](FLY_QUALIFICATION.md#bare-and-stock-profile-contrast) |
| G3 · Boundaries | The fixed owned runner had no socket creation and no connector grants. Peer access was denied, the scoped token was revoked and the trusted controller rebuilt Rookie. Wider untrusted dispatch remains outside the qualified scope. [Platform boundaries](FLY_QUALIFICATION.md#verified-platform-boundaries-and-rookie-rebuild) |
| G4–G5 · Repair and counterfactual | The two original runs reproduced the missing SDK. A real typed model decision produced a bounded insertion, and both the patched run and independent replay passed. [Native repair](FLY_QUALIFICATION.md#verified-native-ollama-repair) |
| G6 · Studio | Private Fly Studio rebuilt the fixture, verified the output, recorded owner takeover and produced a verified offline starter. [Studio handoff](FLY_QUALIFICATION.md#verified-private-fly-studio-handoff) |
| G7 · Watch | The signed one-shot wake reached Fly-reported cold Mentor, and the controlled alert was saved once after two attempts. [Watch evidence](FLY_QUALIFICATION.md#verified-fly-watch-wake-and-alert-delivery) |
| G8 · Partner board | The reviewed bundle records passes for all six partners: Fly.io, Ollama and TypeSafe in the rehearsal, then Apify, Pinecone and Box in later scoped Fly checks. [Six-partner board](PARTNER_BOARD.md#live-partner-qualification) |
| G9 · Evidence integrity | The sealed holdout regenerated 13 of 14 verified recoveries and zero false certifications across 13 replays. The false-success case was rejected. [Holdout](HELD_OUT_EVALUATION.md) |
| G10 · Usability | The isolated rehearsal verified a reviewed replay, Observatory, proof and connector pages, local owner claim, badge/card and starter download. A private Fly staging check returned HTTP 200 for the Observatory and evidence routes, and HTTP 401 for owner routes. An anonymous check on November 29 also reached the public Observatory, evidence, connector board and original PyYAML starter. The private board returned HTTP 401. |
| G11 · Qualified depth | Both GPT-OSS variants independently recovered the calculator on Fly. Jev returned 15 validated held-out judgments. Signed Apify Watch recorded one review and one alert. Pinecone returned one exact verified source match, and Box returned a byte-for-byte copy of the synthetic receipt. [Models](MODEL_RECEIPTS.md#live-two-model-comparison-on-fly) · [Held-out evidence](HELD_OUT_EVALUATION.md) |

## Evidence pages and five-beat demo

The current build serves the reviewed evidence on `/proof`, the machine-readable case ledger on `/proof.json` and connector results on `/connected`. The Observatory shows the same six reviewed outcomes when the bundle is enabled. The bundled copy contains sanitized observations and recorded evidence from the private release history.

```sh
proof_sha=2c357cfb7bd5559dfee34b9244bcc7e4c5ca9a8558aac04173aaa5a58fed1636
uv run --locked python -m scripts.verify_evidence --expect-sha256 "$proof_sha"
DAY_ONE_PROOF_SHA256="$proof_sha" uv run --locked uvicorn app.main:app --host 127.0.0.1
```

Review the digest before enabling the pages on a host. A missing or different digest leaves the evidence routes unavailable. The release video is a local rehearsal using actual local app screens and separately labeled recorded Fly receipts.

| Time | Material |
| --- | --- |
| 00:00–00:10 | First-run goal with the Observatory screen |
| 00:10–00:25 | Pinned Markdown result measured on Fly |
| 00:25–00:45 | Owned calculator, two reproduced failures, typed insertion and clean pass |
| 00:45–01:05 | Verified Studio claim and offline starter result |
| 01:05–01:30 | Six-partner board and held-out evidence page |

The private Fly staging run used runtime build `47ee920`. The Mentor source archive SHA-256 was `050bb7021a72e2d3fe4030895b617b5ef76a347797c098a354bf617f7dd75b4d`. The temporary Sprite was removed after the route checks. Both previously qualified Fly starters were replayed offline during rehearsal.

The [submission draft](SUBMISSION_DRAFT.md) follows the official form fields. The [public Observatory](https://day-one-bvetf.sprites.app/) is reachable. The tagged post and organizer submission belong to the entrant.

## November 29 release checks

The executable release at `bc22553` passed 359 tests locally and again on Ubuntu. Its source archive contained 82 checksum-verified files. A clean Linux x86-64 container installed the pinned wheels offline, started Mentor against an empty database, served both SDK replays and personal downloads, and returned HTTP 401 on the private board. [CI run](https://github.com/Enoch208/day-one/actions/runs/46254246738)

Chrome and WebKit completed both SDK journeys at 320, 390 and 1440 CSS pixels, with JavaScript disabled at 390 pixels. Firefox 160.0.1 completed both journeys on desktop and with JavaScript disabled in a narrow window. Each browser downloaded the visitor's program, and Python reproduced the displayed output. A separate calculator trial at two viewport widths went from approval through Studio claim. Changing its downloaded input from 21 to 32 produced 64.

An automated axe-core 4.14.1 scan of six anonymous pages returned zero WCAG A/AA violations for the 2.0 and 2.1 rule sets at two viewport widths. A local link check resolved 21 destinations and all referenced anchors. These are technical checks. First-time user feedback remains outstanding.

### Public rollout

On November 29 the existing public Day One Sprite moved from `98ac200` to `f72f153`. The new source archive SHA-256 is `07dfbb85fee579b2db38ab789d221822cc9b1118af7ec79e864101cc339d495f`. A staged instance on the target verified all 83 packaged files and exercised the release against a disposable database before the service switched. The previous release was retained for rollback.

The public service returned HTTP 200 for health, proof and the connector board and HTTP 401 for the private board. Chrome, WebKit and Firefox each replayed both SDKs, submitted personal inputs and downloaded programs that reproduced the displayed output offline. The narrow-window checks also worked with JavaScript disabled. The link check resolved 22 destinations and all anchors across 168 internal references. [Live PyYAML repair](https://day-one-bvetf.sprites.app/proof/quickstarts/pyyaml) · [Release CI](https://github.com/Enoch208/day-one/actions/runs/46254728830)

### Visitor run controller

The public web process owns session receipts, the visitor queue and the site-wide worker lock. Its controller credential authorizes one operation, running selected blocks from a reviewed official URL. The private controller fetches the source again and checks both the snapshot and execution plan before using Fly. It keeps its own run count and single-run reservation in a persistent SQLite database.

Set the controller variables shown in [.env.example](../.env.example) on their respective services. The same random base64url key of at least 32 bytes authenticates the two processes. For a private Unix socket, start the controller with `uv run uvicorn app.visitor_controller:app --uds "$DAY_ONE_VISITOR_CONTROLLER_SOCKET" --no-access-log` inside an operator-owned directory. A separate host can use an authenticated HTTPS endpoint. Give Fly control access only to the private controller. Set `DAY_ONE_VISITOR_MODE=controller` on the web service after staging. An empty mode keeps the existing replay available.

The catalog Watch requests a source check at 02:15 WAT, with a second delivery opportunity at 16:53 WAT. The service compares each of the 12 reviewed documentation snapshots at most once per WAT day after a completed check. Set its dedicated `DAY_ONE_VISITOR_WATCH_SECRET` on the web service and in GitHub Actions. The scheduled workflow runs from the default branch when `DAY_ONE_VISITOR_WATCH=enabled`. The picker shows separate timestamps for checking the source and running the example.

### Judging deployment and recovery

The web Sprite uses a session-bound invitation for the final four admissions. The normal visitor flow stays open while public capacity remains. The invitation does not override the hourly limit, the WAT-day limit, the campaign limit or the spending guard. Keep its value on the web service only. Configure the same numeric reserve on the web and controller. The controller uses the campaign-start Unix timestamp for its organization usage query.

The catalog scheduler needs the web-only signing secret, an HTTPS release origin, the enabled flag and the UTC expiration timestamp in GitHub Actions. A signed wake compares the twelve published sources. It does not fetch or run arbitrary visitors’ past URLs. Returning visitors see the current state next to the qualifying receipt in their own session.

For rollback, drain active leases first. The public Sprite retains the preceding release and the configuration saved before the switch. The private controller retains the previous launcher and settings separately. The local release directory contains the pinned web rollback helper and recovery instructions. Verify the homepage, public quickstart and PyYAML fallback after a change. Keep the existing admission database across restarts.

### Independent Watch timer for judging

A private 256 MB Fly Machine in Ashburn wakes the catalog endpoint on a UTC clock. It has zero public services, public IPs or volumes. Its encrypted configuration holds a finite list of signed requests. Each signature authorizes a single timestamp, event ID and endpoint within the web service’s five-minute window. The signing key stays off the Machine. The web service still checks each guide once per WAT day. A duplicate delivery acknowledges the event and skips completed guides.

The timer retries a failed delivery within that ticket’s window, catches upcoming tickets after a restart, and exits at 09:15 WAT on December 2. Fly is configured to remove the Machine on exit. The judging controller reserves 40 cents for this Machine in addition to its existing per-run reservations. The GitHub schedule remains a second delivery path. A clean exit from a guest or a source-check timestamp has no effect on the original receipt’s output verification.

Use the private Fly app logs to match a “timer due” line to its acceptance. Check the public picker for the new source timestamps after the first wake of each WAT day. The timer’s six-hour cadence provides retries across the day without spending visitor admissions. [Timer implementation](../scripts/visitor_watch_timer.py) · [Public picker](https://day-one-bvetf.sprites.app/quickstart)
