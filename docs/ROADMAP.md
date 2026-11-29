# Day One build plan

The owner dashboard drives the approved local request, independent repair check, Studio handoff and publication review. Its visual design is still open for owner quality review. The first live Fly run used an $8 total budget for three temporary private Sprites. Ticket IDs below refer to [Appendix A.1](PRD_TRD.md#a1-suggested-implementation-tickets-in-dependency-order).

## Progress map

**29 November 2026 · 13 of 14 implementation tickets demonstrated (93%) · 1 qualified live Studio handoff.** Each Appendix A.1 ticket carries one point when its stated acceptance check passes. Partial work earns zero points. Tickets differ in size, so this percentage measures demonstrated scope. Remaining effort and competition results are separate measures.

| Tickets | Progress | What the evidence shows |
| --- | --- | --- |
| T05 · Frozen plan and independent result check | 1/1 | The owned calculator fixture freezes the guide and expected result, passes on 42 and rejects 21 even with exit code zero. The scope is local. |
| T03 · URL preflight and owner approval | 1/1 | Six official quickstarts retrieved and hashed. Tests cover public destination checks, redirect limits, immutable approval, narrowing of hosts/effects, expiring credential scope, stale revisions and owner isolation. [Evidence and API guide](URL_PREFLIGHT.md) |
| T02 · Durable owner requests and Rookie scheduling | 1/1 | On one local controller, competing processes claim each request once. A reserved Rookie holds the complete experiment across a window change. Tests cover WAT cutoffs, stale generations, bounded crash recovery, owner isolation, Studio ownership and gated second-worker registration. [Queue and restart tests](../tests/integration/test_rookie_queue.py) |
| T01 · Fly platform and isolation tiers | 1/1 | Three private roles ran together. A one-Rookie credential was denied on both peer roles and on the replacement, then rejected after revocation. The trusted controller rebuilt Rookie from pinned inputs and reran the calculator. The qualified execution scope is the owned fixture on Stock. [Live platform evidence](FLY_QUALIFICATION.md#verified-platform-boundaries-and-rookie-rebuild) |
| T04 · Restricted Fly Rookie runner | 1/1 | The owner API dispatched a baseline and all four calculator repair arms to a private Rookie. Every arm restored its checkpoint first. The non-root worker had no capabilities or socket creation, and the final arm returned 42. [Live Rookie evidence](FLY_QUALIFICATION.md#verified-restricted-fly-rookie) |
| T07 · Reproducible repair packet | 1/1 | A and A′ reproduced the missing SDK, X and B passed, and a separate process replayed the patch from its checksum-bound private packet. [Packet tests](../tests/integration/test_repair_packet.py) |
| T09 · Owner dashboard and reviewed replay | 1/1 | Browser-tested sign-in, plan approval, baseline execution, repair, Studio claim, publication preview, approval and revocation on a disposable local server. Separate tests verify isolation across owners, cancellation and a public projection that excludes private evidence. [Workspace tests](../tests/integration/test_workspace.py) and [publication tests](../tests/integration/test_publications.py) |
| T06 · Native repair and typed Jev judgments | 1/1 | A private Mentor verified a real Ollama repair and a separate live Jev response with all five typed answers. The policy withheld fault attribution and kept the deterministic pass. The Jev receipt survived a service restart. [Native repair](FLY_QUALIFICATION.md#verified-native-ollama-repair) · [Live Jev judgment](FLY_QUALIFICATION.md#verified-live-jev-judgment) |
| T08 · Studio handoff | 1/1 | A private Fly Studio rebuilt the verified calculator repair. The authenticated owner claimed it, reopened the same workspace after a controller restart, and downloaded a starter that replayed to 42. A competing owner was blocked until release, and the next generation preserved the prior owner’s file. [Live Studio evidence](FLY_QUALIFICATION.md#verified-private-fly-studio-handoff) |
| T10 · Nightly Watch, source changes and alert delivery | 1/1 | An external signed wake scheduled one passing Fly baseline during the WAT window. A later signed wake reached Mentor when Fly reported it cold and returned the same request from a fresh service process. Four controlled change wakes held a new host for approval and opened one alert. The receiver saved it once across two delivery attempts. [Live Watch evidence](FLY_QUALIFICATION.md#verified-fly-watch-wake-and-alert-delivery) |
| T11 · Six partner goals | 1/1 | All six partners passed their registered goals. The revoked Fly token returned 401. Each connector-backed partner returned 403 after its Fly access was withdrawn. [Partner board](PARTNER_BOARD.md#live-partner-qualification) |
| T12 · Two models, profiles and memory | 1/1 | GPT-OSS 20B and 120B both recovered the same calculator on independently restored Fly Stock workspaces. The separate 20B memory trial passed with memory off and abstained with a verified hint. The pinned Bare rootfs cleared ten inner and outer reset checks and stopped at missing Python. Stock stays the default. [Model comparison](MODEL_RECEIPTS.md#live-two-model-comparison-on-fly) · [Profile contrast](FLY_QUALIFICATION.md#bare-and-stock-profile-contrast) |
| T13 · Held-out evaluation, provider proof and dated assets | 1/1 | Fly independently recovered 13 of 14 planted defects, passed all four clean controls and produced a dated badge and card. Jev returned 15 validated judgments. Apify Watch recorded one review and one alert, Pinecone returned the exact verified source match, and Box returned a byte-for-byte copy of the synthetic receipt. [Held-out evidence](HELD_OUT_EVALUATION.md) |
| T14 · Claim audit, hero and submission | 0/1 | The hero is a real third-party repair: the official PyYAML tutorial example failed twice on clean Fly Sprites, an Ollama one-line fix passed two clean runs and a Studio replay. [PyYAML repair](PYYAML_HERO.md). The public Sprite at https://day-one-bvetf.sprites.app serves the reviewed evidence and a rate-limited trial of the owned calculator. A 112-second demo recorded on the live site is ready. The tagged post and organizer submission remain open. |

Evidence for T05 is in the [fixture integration tests](../tests/integration/test_fixture_requests.py) and the [passing CI run](https://github.com/Enoch208/day-one/actions/runs/46198275437). Update the count when an acceptance check passes.

Four simultaneous signed documentation wakes after a controller crash produced one recovery fetch and one review alert in local tests. The audit rejects interrupted baseline reservations, and model comparison excludes verified-repair claims without a final independent run. [Watch recovery](URL_WATCH.md) · [Demo audit](DEMO_AUDIT.md) · [Model comparisons](MODEL_RECEIPTS.md)

| Order | Work | Acceptance |
| --- | --- | --- |
| 1 · T01 | Qualify Mentor, Rookie and Studio in the chosen Fly organization. Record the supported runtime, connector access, reset behavior, cost and capacity. | A dated qualification record names the usable execution mode and any blockers. |
| 2 · T02–T03 | Add owner authentication, durable requests, a single-worker reservation, inert source inspection and versioned approval. | The owner can review and approve a bounded plan. Duplicate requests are harmless and a changed permission requires another review. |
| 3 · T04–T07 | Run one supported quickstart from a clean baseline. Capture the source, expected outcome and observed result. Verify any proposed repair on a fresh baseline. | Another run can reproduce the pass or the documented failure. Every displayed result links to evidence. |
| 4 · T08–T09 | Rebuild the verified setup in Studio, validate it independently and connect real run events to the owner screens. | The owner can take over a verified environment. A public replay contains only reviewed evidence. |
| 5 · T10–T14 | Add Watch, expand the six-target registry, evaluate controlled comparisons and assemble the demo. | Published rows distinguish measured results and blockers. The demo, claim ledger and evidence agree. |

## Local request milestone

Implemented through the [local fixture CLI](../README.md#run-the-local-fixture). SQLite retains the approved request, frozen guide, expected answer and ordered receipts. The integration tests cover a real worker interruption, concurrent retries, a changed revision and an incorrect answer with a successful exit code. This is a local milestone. Live Sprite qualification and model-driven repair have separate acceptance gates.

1. Define a small quickstart fixture with a known calculation, a correct guide, and a second guide that omits one required setup step. Freeze both inputs and one expected answer. A process that exits successfully with the wrong answer must fail the check.
2. Persist the request, approved plan revision, expected result and ordered events in SQLite. Accepting the same request twice must produce one job. A restart must preserve its state. A change to the approved plan must require fresh approval.
3. Drive the fixture through the same application service that the UI will eventually call. Run the complete guide and the incomplete guide in separate fresh local directories. Save both observed outcomes and enough information to replay them.
4. Review the tests and the two records before merging. Keep the browser mock available for design feedback.

## Next qualification

**Ollama qualification checklist finished (6/6).** Local checks cover (1) gateway request shape and secret-free input, (2) typed patch or abstention, (3) independent X/B verification, (4) durable one-call reservation and replay, and (5) the operator command through the owner API. The funded Mentor run cleared the sixth check through a real gateway response and an independently verified B receipt. [Native repair evidence](FLY_QUALIFICATION.md#verified-native-ollama-repair)

Restricted dispatch, checkpoint resets, cross-Sprite denial and trusted rebuild passed for the owned calculator. The recorded platform decision uses Stock and blocks external T1/T2 execution until the required target-specific controls are qualified. [Live Rookie evidence](FLY_QUALIFICATION.md#verified-restricted-fly-rookie) · [Platform decision](FLY_QUALIFICATION.md#verified-platform-boundaries-and-rookie-rebuild)

## First live demonstration

A local fallback already runs the upstream pinned Markdown quickstart and the separate owned-calculator repair. [Third-party quickstart](MARKDOWN_QUICKSTART.md) and [repair audit](DEMO_AUDIT.md). For the live demonstration, use one qualified Rookie and one approved operation. If the original guide fails, reproduce the failure on a fresh baseline, let the agent propose a bounded repair through a native connector, and rerun the frozen patch against the original success check. If the original guide passes, keep the pass. Then replay the successful plan independently on Studio and verify the owner can take it over.

For the competition demo, prefer a verified third-party repair. The fallback from §18 is a real passing quickstart alongside a clearly labeled owned repair fixture. Begin eligible six-target attempts as soon as the core path works. Defer visual polish to owner review and lower-priority comparison work until the demo has evidence.

## Owner input

The owner authorized $8 total for the first Fly run and funded the Ollama connection with $5 in one-time credits on 29 November. Keep provider credentials in Fly’s connector settings. [Fly qualification](FLY_QUALIFICATION.md)
