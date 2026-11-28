# DAY ONE

## Product Requirements Document + Technical Requirements Document

**Version 3.1 — final implementation specification | 26 November 2026 | Fly.io Hacksgiving**

**Tagline:** Start where it works.

**One-line pitch:** Day One takes your first day with a new SDK for you, and hands you a machine where it already works.

**Signature line:** The Rookie never learns. The Mentor never forgets. You never start from zero.

**Decision:** build Day One, not SEALED or OFFRAMP.

**Status:** implementation specification, not a completed product. All numerical targets, example payloads, UI states, benchmark thresholds and candidate integrations are proposals until measured. No official weighted judging rubric has been published in the event materials reviewed. This document optimizes for a credible Grand Prize entry; it does not promise first place, sponsor access or universal SDK support.

**Basis and precedence:** v3.1 incorporates the final four-point review and supersedes v3.0. The v3 foundation consolidates the author's original *Day One — PRD + TRD* (26 Nov), v2, the fourteen-point review, and the agreed security/experimental adjustments. It supersedes both earlier specifications. Where an earlier design differs, follow v3.1, especially §2 (scope), §8 (three-Sprite topology), §9 (execution/handoff), §11 (Jev and experiments), §14 (risk tiers and credentials), §15 (evaluation), and §18 (demo). Both reviews are implemented in §23 with traceability. Platform capabilities referenced in earlier documents are carried forward; exact API behavior, connector access, bare runtime support and costs must be qualified on the actual Fly organization, not assumed from a proposal.

**Implementation reading order:** §0–2 for product promise and scope; §8–14 for architecture, execution, approvals and security; §15 and §20 for acceptance; §19 and Appendix A for build order. §23 maps each review item to the final decision. Use only v3.1 for implementation; earlier versions are historical.

---

# 0. Executive decision

## 0.1 What we are building

Day One is a persistent personal onboarding agent. Its owner pastes an unfamiliar SDK's quickstart URL and chooses a concrete first operation. Day One inspects the instructions, proposes an execution policy for owner approval, starts a clean Rookie, runs the documented path, and records every missing instruction or judgment call. If it encounters a reproducible failure, it explores a repair and proves the smallest fix by running the patched instructions on the same clean baseline. It then independently rebuilds the verified setup on the separate Studio Sprite and hands over a real working environment. The Mentor remembers the owner's approved goals and previous evidence, and watches for changes in the documentation and onboarding experience.

It is not a docs linter, a generic coding agent, or a vendor leaderboard. The public six-company First Run Observatory makes its work tangible to the hackathon judges; the owner queue and working Studio are the actual product. The three-Sprite lifecycle is central: a persistent Mentor, a repeatedly pristine Rookie, and a Studio reserved for the owner's work. A first-day experiment remains honest because the Rookie forgets; personal autonomy is useful because the Mentor remembers.

The product's public promise applies only to supported SDKs and approved goals. If a goal requires unavailable credentials, unsupported privileges, a paid action or unverified external conditions, Day One explains the blocker and offers a conditional starter rather than pretending to deliver a working machine.

## 0.2 The three things a run must deliver

1. **First-run evidence:** immutable source snapshot, environment profile, ordered source-anchored steps, sanitized execution replay, actual goal result, time to hello world, guesses, hand-holds and dead ends. Where two models are available, show their independent assisted runs separately.
2. **Proof of repair:** an A/A'/X/B experiment, or an honest unresolved/conditional result. A repair package contains original instructions, matching failures, minimal patch, independent clean success and the scope of the claim.
3. **A head start:** replay the frozen successful plan in the dedicated Studio, independently check it, then offer the owner a private takeover and portable starter. Show the work absorbed: actual commands executed, undocumented interventions and verified dead ends resolved. For a safe, credential-free web starter, expose a reviewed read-only or narrowly scoped demo on its actual Sprite URL. Credential-gated goals may be validated privately using a temporary key; the Studio is rebuilt without that key and requires fresh owner authorization for any remaining authenticated step.

The public observatory covers all six judging companies. It records an actual test attempt or an explicit BLOCKED/INCONCLUSIVE/NOT_RUN reason for every row; no fabricated passes or blanket condemnation.

## 0.3 Why this is the right competition thesis

Fly.io explicitly asks for a personal agent living on a Sprite with at least one native connector. The important distinctive capability is not simply that the agent runs on a virtual machine. It is that one computer retains the owner's knowledge, another repeatedly returns to a known baseline and executes real code, and a separate Studio independently rebuilds and verifies the working environment. The lifecycle is the feature.

Developer onboarding is a high-context problem that cannot be solved purely by summarizing prose. Package managers, language runtimes, file trees, shell sessions, external services, credentials, and documentation all interact. The actual output of the agent is executable evidence and an environment, rather than an opinion. This makes it comprehensible to a technical jury and testable with objective outcomes.

## 0.4 Grand Prize decision hierarchy

1. Eligibility: actual Sprites, a real native connector call during a working agent run, eligible-week implementation.
2. Product payoff: request → clean trial → objective success/verified repair → working Studio handoff.
3. Six-company board: Fly.io, TypeSafe AI, Box, Pinecone, Ollama and Apify are P0 showcase coverage, with neutral reporting, real attempts where authorized and equally prominent passes. Do not substitute connector usage for actual SDK onboarding.
4. Credibility: isolated execution, frozen oracle, A/A'/X/B evidence, sanitized publication, real benchmarks and a live judge path.
5. Continuous autonomy: signed nightly wake and change-triggered Watch; a separate Studio means watch jobs do not interrupt owner work.
6. Differentiating depth: bare versus stock profile, two open-model runs on the same frozen target, substantive sponsor roles, shareable verified repair packages and evidence-backed badges.

The primary demo uses one verified real third-party repair if obtained by Saturday; otherwise use a genuinely passing real quickstart plus a clearly labeled owned broken fixture. Never manufacture a defect for a sponsor. An unimplemented P0 item must be explicitly reported as a shortfall; preserve the core if qualification or time prevents full coverage.

## 0.5 Claim boundaries

- **Bare** means a specifically declared minimal Linux rootfs/container image, with digest and tool manifest, not a new hardware boundary. It is the default only after qualification proves containment, cleanup and reproducibility. **Stock** means the actual Sprite base/toolchain; it may hide prerequisites. A pass applies only to that profile and goal, not all Linux distributions, macOS or Windows.
- A first-run model comparison measures two named model configurations under the same documented test conditions, not universal model capability. A model's probability is a judgment, not a causal finding or calibrated guarantee.
- A verified repair is a clean experimental success for the frozen patched plan, not a guarantee that the original docs are universally wrong. Dependency and upstream differences may make the result conditional.
- A **READY** Studio has passed its independent smoke test after a clean replay. An authenticated goal may be verified in a private Rookie run yet have a conditional Studio handoff until a fresh owner key is supplied; do not equate a successful import with an authenticated API success.
- Filesystem checkpoints do not capture RAM, running processes, open connections or external service state. Never assume cross-Sprite checkpoint transfer, secure erasure or reversal of external side effects. Rebuild Studio from approved instructions and artifacts rather than copying a credential-bearing overlay.
- Public evidence from a credential-bearing test may be allowed only after revocation/rotation (as applicable), conservative sanitization, leak checks and human approval. Never publish a raw credential-bearing filesystem, raw trace, model request or unrestricted terminal.
- Native connectors keep their provider credentials outside authorized Sprites, but operational secrets, test keys and private owner sessions have distinct trust boundaries. Do not claim that the application contains no secrets or provides a formal security proof.
- No vendor endorsement, official certification, guaranteed result, invented score or guaranteed prize. All live availability, quotas, platform adapter calls and model access are deployment qualification items.

# Part I — Product requirements

## 1. Thesis, user and jobs

### 1.1 Problem

The first day with a new SDK is deceptively expensive. A quickstart may omit an environment step, assume an installed tool, silently rely on an existing credential, present multiple mutually exclusive examples, or use a package version that no longer matches its prose. A person or coding agent may eventually get it working, but the investigation is scattered across terminal history and search results. The next person starts over. When documentation or dependencies drift, a previously successful setup can break again.

Day One separates the act of learning from the owner's actual project. It takes the first hit, proves the path, and gives the owner a repeatable start. The persistent agent knows what the owner wants; its disposable test reader cannot accidentally benefit from prior attempts.

### 1.2 Primary persona

**The time-constrained builder:** a developer adopting an unfamiliar SDK for a hackathon, contract, side project or technical evaluation. They have a concrete desired operation, preferred stack, limited time and an aversion to blindly running unreviewed commands on their laptop. They benefit from waking up to an environment prepared for their next task.

**Secondary persona:** a developer advocate or maintainer who wants their quickstart to succeed for real first-time users and agents. Their proof surface is the same engine pointed at their own approved docs, not a separate enterprise SaaS product.

**Explicit non-personas for this build:** large organizations demanding multi-tenant compliance, arbitrary production cloud migrations, users needing graphical OS setup, and public anonymous users who want a general-purpose remote shell.

### 1.3 Jobs to be done

| Job | Desired outcome | Product response |
| --- | --- | --- |
| Scout an SDK | Know whether a tool meets the immediate onboarding goal | Clean trial with objective smoke test and clear limitations |
| Save time | Avoid repeating setup work | Resume a verified environment or download a portable starter kit |
| Resolve friction | Understand exactly what the docs omitted | Counterfactual repair proof, minimal patch, source anchors |
| Learn | Understand the working path | Annotated command sequence and artifact diff |
| Keep up with changes | Learn when docs, dependencies or setup behavior drift | Persistent watchlist, fresh rerun, deduplicated actionable notification |
| Report upstream | Provide a useful issue or PR without false claims | Human-reviewed evidence packet and verified proposed patch; no autonomous posting |

### 1.4 North star and supporting measures

**North star: verified owner handoffs** — the number of onboarding requests that produce a usable environment or portable starter which passes its independent smoke test, with the handoff actually validated. Report blocked and inconclusive runs as well; do not suppress them to inflate the metric.

Supporting measures: verified first runs, repair success, measured time to hello world, time to resume, false-positive findings, detection of regressions, number of owner interventions, connector calls, and cost per verified run. Where time savings are claimed, measure a comparable owner-performed baseline rather than subtracting a hypothetical time. Raw counts must accompany percentages.

## 2. Scope, priorities and cut order

### 2.1 P0 — release-critical vertical slice

| ID | Deliverable | Definition of done |
| --- | --- | --- |
| P0-01 | Mentor + Rookie + Studio | Three actual Sprites where quota permits; known baseline, reset probes, external policies; Studio isolated from trial resets |
| P0-02 | Paste URL and approve | Inert preview produces a versioned policy with target URL, hosts, downloads, credentials, costs and effects; approved record created automatically |
| P0-03 | Frozen plan and oracle | Source snapshot, source anchors, alternatives, explicit profile, meaningful deterministic goal, unresolved prerequisites visible |
| P0-04 | Real trial | Stateful shell, exact trace, four metrics, real native model connector, no hidden repair |
| P0-05 | Verified repair | One complete A/A'/X/B with deterministic success; real third-party repair preferred, owned benchmark fixture always available |
| P0-06 | Working Studio | Independently replay known-good instructions on spare Sprite; recheck; private takeover, work-absorbed metrics and portable starter; safe web preview when supported |
| P0-07 | Watch | Signed nightly wake; source-change trigger when eligible; durable comparison and actionable deduplicated alert |
| P0-08 | Six-company observatory | Six mandatory named rows, plus two owned/approved controls (target eight); actual reviewed official quickstart attempts for all eligible targets, pass/fail parity; blocked or not run reasons explicit |
| P0-09 | Public evidence and security | Sanitized replay, reviewed real repair package, `/proof`, `/connected`, target reports; isolated private evidence and security probes |
| P0-10 | Evaluation | At least 20 held-out controlled cases as target; independently regenerable counts, clean resets, false-alarm gate and documented misses |

The vertical slice comes first: one owned clean and broken fixture, a real connector, actual reset, repair, Studio replay, and Watch. Then batch the mandatory six-company targets on the Rookie; parallelize planning, evidence review and frontend work, not execution on a single Rookie. Use §9.3 capacity policy. **The board is not stretch scope.** Each partner row is required; a blocked/no-run state is a coverage shortfall, not a successful SDK test. Do not hide it.

### 2.2 P0 differentiation — qualified features

| ID | Feature | Gate / fallback |
| --- | --- | --- |
| D-01 | Bare default and Stock comparison | Qualify nested container/rootfs, pinned image and reset behavior on a real Sprite. If not safe/reproducible, Stock is the honest default; disclose missing bare evidence. |
| D-02 | Two brains per target | Small and large named open models through Ollama Cloud when available; same source/profile/goal, equal action limits; report missing/unavailable arms rather than silently substitute. |
| D-03 | Test keys for six-company showcase | Temporary scoped owner-approved credentials, sandbox resources, egress restrictions, sanitized evidence and approved publication; no secret-bearing handoff checkpoint. |
| D-04 | Change-triggered Watch | Approved Apify source snapshots/diff (or documented authenticated event), scheduled polling plus nightly full test; dedupe by snapshot digest. Plain safe fetch fallback disclosed. |
| D-05 | Repair packages and distribution | Per-target dated README badge and share card, scope-limited verified repair packet and source-anchored evidence. Badge must never imply universal or currently untested compatibility. |

These are required implementation attempts, not reasons to delay submitting an otherwise complete entry. Resolve them early through live qualification. Never fake a second model, use an unsafe container to meet a target, or claim a paid integration unavailable to the owner.

### 2.3 Sponsor roles — attach independently after the spine

1. **Ollama Cloud:** open-model planning, independent small/large agent runs and exploration; use managed native OpenRouter only as an explicitly labeled fallback.
2. **TypeSafe AI / Jev:** exact typed stall, newcomer, severity, success and hand-hold questions (§11.3) and confidence/abstention policy.
3. **Apify:** render difficult docs and detect content changes using approved crawl/poll; no uncontrolled crawl.
4. **Pinecone:** memory on repair lane only; semantic retrieval versus exact-match baseline.
5. **Box:** versioned, sanitized evidence/repair packages and portable starter files, subject to sharing approval.
6. **Custom API (optional control role):** qualified narrow Mentor-to-runner service; otherwise scoped trusted adapter. Do not invent gateway endpoint support.

Every claimed connector requires a real successful invocation with a meaningful output and sanitized receipt; `/connected` separates configured, verified, unavailable and fallback. A public SDK board row and a connector role are separate claims.

### 2.4 P1 — only after P0 is demonstrable

- Judge-code fixed allowlisted interactive run (arbitrary URLs never executed anonymously); public safe web preview where appropriate is already a P0 showcase objective.
- Wider same-site search; richer dependency drift and additional profiles/model matrix.
- Box unpublished drafts inbox, reviewed GitHub issue/patch draft export; automatic external posting is a non-goal.
- Interoperating multi-SDK onboarding bundles; multiple persistent Studios after quota/security review.

### 2.5 P2 — post-hackathon

Team onboarding, additional OS runners, multi-user isolation, CI integrations, vendor-wide SDK matrices, paid compute scheduling, automatic account creation (not in this build), production migration and compliance/security claims. These require separate design and authorization.

### 2.6 Non-goals

No anonymous arbitrary URL execution, production cloud changes, unauthorized credentials, bypassing sign-up/CAPTCHA, vendor scoring leaderboard, security scanning of other systems, unapproved publication or autonomous payment. Never run docs or model-generated shell on Mentor. Do not claim checkpoints reverse external actions, guarantee secure erasure or preserve live processes. Do not claim universal compatibility or a prize.

### 2.7 Cut order and decision rule

Cut P2, P1, extra visual polish, additional targets beyond the eight-target board, then expensive optional repeated model/profile breadth. Keep all six partner rows and make best efforts to run each safely; label shortfalls. Degrade unavailable sponsor connectors individually, never invent success. If nested containers fail qualification, switch to Stock and report the limitation. If the third Sprite is unavailable, use a portable starter fallback, explicitly marking Studio handoff not achieved; do not silently revert to risky shared-workspace resets. Security and honesty are hard gates, not optional features. Never cut real native connector usage, clean execution, objective proof, verified repair, independent handoff attempt, owner controls or evidence provenance.

## 3. Product principles

- **Verbatim first.** Before assistance, the first-run arm follows the recorded plan without repair or hidden prior knowledge. Choices explicitly offered by the docs are allowed and logged.
- **The Rookie never learns; the Mentor never forgets.** Fresh workspace on every trial; stored learning may influence only repair, handoff and future recommendations, never the blinded baseline.
- **Proof before prescription.** A model cannot certify its own patch. Run the corrected instructions on a clean baseline and use a deterministic oracle.
- **The deliverable is a head start.** The primary success is a working environment, not a red mark on a vendor board.
- **Kind and precise.** Describe observations rather than product quality. Passes are as visible as failures; attribute uncertainty explicitly.
- **Bounded autonomy.** The agent makes decisions and takes reversible, budgeted actions inside an authorized environment. It cannot expand its own permissions.
- **Safe by construction.** Untrusted docs and packages cannot be allowed to operate on the Mentor or access its connectors; external network boundaries and worker control isolation are tested before third-party code runs.
- **Evidence over theater.** Live, replay, synthetic, simulated, judged and verified are separate states. Show the exact truth, including misses.

## 4. Product experience and UX requirements

### 4.1 Owner home: "Your next first day"

On entry, show one primary action: **Prepare a technology**. The owner pastes a docs URL, picks or states a goal, chooses a runtime profile and enables Watch. The URL first goes through inert source validation and preflight. The resulting approval screen lists hosts, downloads, proposed commands, keys, risks, costs and effects. Owner approval creates a versioned registry entry; it does not override policy or qualify an unsafe target. Saved approved targets remain one-click requests.

Home sections:

- **Ready to start:** Studio handoff cards showing technology, goal, profile, last validation, required credentials if any, actual work absorbed (commands executed, guesses resolved, dead ends repaired) and Take over Studio / Download starter. Show a safe web preview if it was actually deployed and verified.
- **In preparation:** queued/running tasks with stage, latest evidence, cancel action and budget remaining.
- **Needs your input:** credential-gated or unsupported steps, clear next action, no repeated attempts to bypass them.
- **Watching:** last verified baseline, next scheduled check, meaningful changes and owner notification status.

Do not lead with model names, sponsor logos, a chat screen or a table of scores. The user is buying back time. Keep the latest good handoff visible if a new watch run is inconclusive, but mark it stale until revalidated.

### 4.2 Request creation

**Paste → inspect → approve → prepare.** Inputs: candidate HTTPS URL or existing target ID, intended goal, profile (Bare if qualified; otherwise Stock), watch toggle, cost/time budget and optional named model comparison. Never ask for a raw key in an anonymous page.

The preflight parses the URL and retrieves only bounded inert documentation. The review screen displays:

- Exact source URL, redirects, timestamp/hash, environment profile and proposed success test.
- Planned commands, install locations, package registries and downloads (unknown sizes marked unknown), inferred and owner-added host allowlists.
- Required accounts, type/scope of temporary credential, intended API operation, allowed sandbox resource and expiry, human hand-holds, anticipated external effects and costs.
- Risk tier, permissions required, worker qualification status (STRONG or REVIEWED_FALLBACK), approved temporary credential exposure, unsupported steps and policy blocks. An owner-approved frozen plan is T1; an unapproved owner proposal remains inert until approval. Non-owner requests are T2. A permission that cannot be enforced is not merely a warning; block the affected step.

Owner can remove optional hosts, narrow policy, select a safer example, provide an authorized ephemeral key through the private setup route, or decline. Approval creates an immutable policy revision/registry entry from the current source/plan. A docs change that would introduce a new host, credential, command class or side effect requires renewed approval; the agent cannot expand permissions itself. Previously approved targets can rerun within their policy. Goal examples: import package and perform a known calculation; start a local hello-world application and check its response; execute a scoped authorized API read and verify structured response. Custom goals lacking a deterministic oracle may produce a labeled judged observation, never an unconditional READY handoff.

### 4.3 Live run experience

The live page contains a progress rail: snapshot → clean start → first run → reproduce / repair → clean verification → handoff. Each stage shows an actual event, not an invented spinner or fake progress percentage. Side by side: source instructions with stable anchors, terminal replay, and a structured intervention card. Distinguish baseline observation, model guess, owner requirement, policy block and verification. Pause or cancel safely. Time caps and retry budget are visible.

The result page presents the original four numbers, goal, terminal result state, manifest, source snapshot hash, and a short recommendation. Every finding points to the relevant command, output excerpt and source location. For a repaired run, an A/A'/B experiment view shows the two original failures and the repaired success. Display uncertainty when external conditions differ.

### 4.4 Handoff experience — the product payoff

When a clean baseline or frozen repaired plan has objectively passed, prepare the Studio. Show **Start where it works** with the exact work Day One completed for the owner.

- **Continue on Studio:** reserve the third Sprite through an authenticated controller; replay only the verified instructions and allowlisted clean artifacts under its approved policy, independently test the goal again, then offer the owner's private Fly CLI/authorized session. Do not assume cross-Sprite restore or copy Rookie's writable overlay.
- **Work absorbed:** derive from the actual trace: unique successfully executed preparation actions, number of documented/undocumented interventions resolved, number of reproduced dead ends that the verified patch prevents. Distinguish total attempted commands and successful setup commands; do not claim these equal minutes saved. Example card text *Skipped for you: 9 setup commands, 2 guesses, 1 verified dead end* is illustrative until measured.
- **Live hello world:** for a credential-free, reviewed web app, register an explicitly allowed service on Studio and check the actual URL/response after cold wake. Public preview is a narrowly scoped demo, not a public shell or admin interface. Do not expose private data or mutable privileged API endpoints; if preview cannot be safe, keep it owner-only and show sanitized evidence instead.
- **Portable starter:** allowlisted project/source artifact, exact reproducible setup, pinned dependency versions where possible, smoke test, environment/manifest, license notes and SHA-256 manifest. No tokens, caches, histories or raw checkpoint tree.
- **Credentials:** owner-approved temporary keys may be used in a private Rookie trial; Studio starts credential-free from a fresh baseline. It may use a separately approved temporary validation session, but never persist that key in a handoff snapshot. If the owner has not configured their own fresh key, show CONDITIONAL with the exact remaining step; only mark the authenticated goal READY after its actual test passes with the owner's authorized access. Do not send the key to the model or publish it. Public credential-free demos should be designed so the judge can actually click the running result.

Use a simple durable Studio ownership lock (`AVAILABLE`, `BUILDING`, `READY`, `OWNED`, `RELEASE_REQUESTED`, `QUARANTINED`) with a monotonic generation. The owner can claim READY once; a subsequent request cannot restore or rewrite an OWNED Studio. Explicit owner release/backup confirmation is required before replacement. Routine Watch never touches Studio. The controller may optionally checkpoint credential-free Studio state and restore/retest it as a separate proof; no owner session or secret-bearing state is checkpointed for handoff. If Studio is occupied, queue additional handoffs or provide a portable starter; experiments on Rookie continue.

### 4.5 Counterfactual report

The report separates observed facts and judgments:

- Original docs snapshot and environment hash.
- Baseline A and reproduction A', matching failure location and signature.
- Proposed repair as a minimal, source-anchored patch, with any license restriction.
- Repaired B run from the same clean baseline, no hidden model interventions.
- Deterministic acceptance evidence, dependency/version drift, and all confounders.
- Classification: verified repair, conditional evidence, not reproduced, inconclusive or unresolved.

The owner can export a polite patch/issue draft. No external publication occurs without review, and private reports stay private unless separately approved.

### 4.6 Watch experience

The Mentor retains an owner watchlist, cadence, timezone, approved policy and notification channel. A signed external nightly wake runs bounded onboarding checks even if the Sprite sleeps; a separate source-change path wakes it when an approved documentation snapshot changes. Apify is used for rendered/content retrieval and configured scheduled polling or a supported authenticated event if available; do not assume it detects changes magically. If unavailable, use approved conditional/plain fetch with truthful labeling. Details in §11.5.

Normalize the retrieved content; ignore navigation/date noise where possible; compare raw/content/plan digests. A meaningful plan change enqueues a rerun immediately within budget, not a duplicate nightly job. New hosts, downloads, credential scopes or side effects require reapproval. Notify on a confirmed regression, a newly required guess/hand-hold, a previously verified repair no longer passing, or a confirmed meaningful timing degradation. Show docs-change evidence, old/new metrics and actionable next step. A repeat opens one incident; a recovery closes it. Do not alert on every HTML difference or transient rate limit. A changed docs page is a trigger, not proof of a regression. Existing owner Studio remains untouched.

### 4.7 Public proof experience

The landing surface is a **First Run Observatory**: exactly one prominently displayed row each for Fly.io, TypeSafe AI, Box, Pinecone, Ollama and Apify, plus owned controls (aim eight total), ordered alphabetically or grouped neutrally. Show source, tested profile, timestamp, first-run state, four metrics, proof/replay link, optional comparison of named open models and whether a verified repair or starter exists. No vendor ranking. A clean pass is celebrated with the same visual weight as a finding; blocked/untested entries identify the actual prerequisite or reason.

The owner dashboard remains the primary authenticated product. A public report is a separately sanitized, approved artifact, never a live stream of private terminal data. A credential-bearing Rookie run may contribute a reviewed sanitized replay after the temporary key is revoked/rotated and leak checks pass (§14.3); show omissions and redact the secret, not the fact that a human credential step existed. Public visitors cannot execute arbitrary URLs, read owner logs or change a Studio. A fixed demonstration may be gated by a judge code and bounded concurrency.

Per eligible target generate a public share card and SVG README badge from the verified record: `Day One | hello world in 2m 41s · 0 guesses | bare-linux-v1 · 2026-11-26` (illustrative). Include date, profile and report link, expose BLOCKED/STALE/INCONCLUSIVE honestly, and return no success badge until approved measurements exist. No vendor logos or certification claims without appropriate rights; a badge is an observed result, not endorsement.

### 4.8 Visual and interaction design

Use a professional developer-tool aesthetic: clear typographic hierarchy, a dark terminal area, quiet neutral surfaces, a single restrained accent, and status colors used consistently. Make the owner home understandable without documentation. The 30-second viewer sees the user request, clean reset, actual failure, tested repair, then the verified handoff. On mobile, stack documentation and terminal panes; preserve source anchor navigation and replay controls. Keyboard focus, accessible labels, AA contrast, reduced motion, and no color-only statuses are mandatory. Avoid excessive animations, decorative score counters, generic AI gradients or artificial confidence meters.

Suggested page map: `/app` owner home, `/app/requests/new`, `/app/runs/{id}`, `/app/handoffs/{id}`, `/app/watch`, `/` public lab, `/r/{slug}` approved replay, `/proof`, `/connected`, `/about`. Authenticated owner controls are visually distinct from public proof surfaces.

## 5. Metrics, states and acceptance semantics

### 5.1 Preserve the original four metrics

| Metric | Exact definition |
| --- | --- |
| Time to hello world (TTHW) | Wall time from first executable step to deterministic or explicitly judged goal event. Report only for successful arm; break out queue, provisioning, install/download, execution, verification and total end-to-end duration separately. |
| Guesses | Number of undocumented actions or substitutions required to attempt a goal. A failed guess still counts. Offered choices and documented placeholder substitution do not count; log them independently. |
| Hand-holds | Unique owner-required actions named by the docs or discovered during execution: signup, token creation, approval, payment or manual UI. Record required and satisfied separately; never silently bypass them. |
| Dead ends | Commands that fail or timeout. Distinguish verbatim, repair-agent-caused, policy rejection and infrastructure errors. A stopped command cannot count twice after retry. |

**Work absorbed (handoff):** count distinct successful setup action IDs in the frozen plan replayed on Studio; count accepted undocumented intervention IDs represented in that plan; count distinct reproduced dead-end signatures prevented by the verified patch. All counts link to actual trace events. Do not double-count retries, exploration commands that were discarded, or failures that were never reproduced. If the Studio was not completed, show observed preparation actions separately and label the handoff conditional. A time-saved claim requires a separately measured comparable human baseline.

The baseline and repair metrics are separate. Do not describe a first run with model-added instructions as a strict pass. Record exact model calls, tokens/cost when available and wall time; label unknown provider cost rather than assuming zero.

### 5.2 Run states

| State | Meaning |
| --- | --- |
| PASS | Strict baseline succeeds objectively, with no undocumented intervention |
| PASS_WITH_GUESSES | Assisted attempt succeeds after one or more undocumented interventions; not a clean repaired proof |
| STUCK | Execution fails or intervention budget ends with a genuine unresolved technical blocker |
| BLOCKED | Human prerequisite, policy or authorization is missing; no inference of vendor fault |
| INCONCLUSIVE | Unreliable upstream, infrastructure, ambiguous parser or unverifiable goal prevents a conclusion |
| CANCELLED | Owner cancellation or revoked consent; not a failure finding |

A board row may additionally be NOT_RUN before any attempt; this is not a run result or a pass. Separate terminal states for the experiment: `NOT_NEEDED`, `NOT_REPRODUCED`, `VERIFIED_REPAIR`, `CONDITIONAL_REPAIR`, `UNRESOLVED`, `INCONCLUSIVE`. Separate handoff states: `NONE`, `QUEUED`, `BUILDING`, `CONDITIONAL`, `READY`, `OWNED`, `STALE`, `REVOKED`, `QUARANTINED`. A report can show baseline STUCK and experiment VERIFIED_REPAIR with handoff READY; do not overwrite the baseline failure with the final outcome.

### 5.3 Independent goal oracle

Priority: approved explicit success fixture → deterministic documented expected output or invariant → a typed model judgment only for a labeled non-certifying observation. A deterministic oracle is frozen before the agent attempts the task, stored outside the worker's editable project and evaluated by trusted supervisor code. It may check subprocess exit status and expected structured values, expected files/imports, or a loopback application response. A command printing "success" alone is not sufficient unless the legitimate goal is that precise output; use a meaningful independent test that cannot be trivially satisfied by overwriting the app's own tests.

For the showcase use specific checks: package version/import plus a documented local computation; actual local application response with a controlled input; an authorized provider response verified by a trusted read-only check if supported. A test edited by the repair agent is invalid. An oracle running inside an untrusted machine is not a cryptographic attestation; use a separate supervisor, restrict the worker and verify artifacts and observable results. Report the limitation.

### 5.4 Handoff acceptance

READY requires deterministic success on the actual Studio after a clean replay of the frozen plan, declared environment manifest and artifact hashes, no unresolved safety flag, authenticated owner control and an empty/unclaimed Studio generation. An authenticated SDK goal must be checked with authorized credentials for the exact claimed operation; otherwise the Studio is CONDITIONAL and states what remains. Never give a secret-bearing Rookie overlay to an owner or judge. A credential-free Studio checkpoint may be restored and retested as additional proof, but this is not the transfer mechanism. A web demo must also pass its real URL/health/goal check with a narrowly scoped safe exposure. No model-only judgment can mark READY. A stale or revoked environment cannot silently be presented as verified. A private handoff must not be interrupted by later Watch jobs.

## 6. Functional requirements and acceptance criteria

All acceptance criteria below are engineering targets, not achieved results. Record live evidence separately from tests and mocks.

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| FR-01 | Paste URL and approve | Valid public URL produces inert preview and risk/host/credential/side-effect policy; approval creates versioned target and durable idempotent request; SSRF/unknown-host attempts fail |
| FR-02 | Clean start | Ten actual restores erase canaries, reproduce baseline manifest and return expected boot/service identity |
| FR-03 | Source ingestion | Snapshot and digest persisted; plan anchors, variants, missing/unparsed blocks and renderer visible |
| FR-04 | Verbatim first | A executes approved source steps; all normalization/choices/fills logged; no prior repairs or hidden guesses |
| FR-05 | Stateful shell | Dependent `cd`, `export`, venv and file steps work; authoritative exit events and timeout cleanup |
| FR-06 | Bounded interventions | Strict action schema, external policy, budget and approval checked; no model-side permission widening |
| FR-07 | Independent oracle | Meaningful deterministic goal test frozen outside edit authority; fake output, missing artifact and edited-test controls fail |
| FR-08 | Counterfactual proof | A/A' reproduce equivalent failure; X explores; B frozen repair passes from pristine with same oracle and comparable inputs |
| FR-09 | Metrics | TTHW, guesses, hand-holds, dead ends and work absorbed regenerate from events; baseline and assisted results never conflated |
| FR-10 | Replay | Sanitized seekable event/terminal replay survives reset; live/replay/truncation marked |
| FR-11 | Jev | Actual typed questions and thresholds per §11; raw counts/calibration on held-out; rule fallback never fabricates probability |
| FR-12 | Memory separation | Mentor remembers approved evidence; A/A' and model-comparison arms never receive historical repairs |
| FR-13 | Studio handoff | Fresh third Sprite replays verified plan; independent oracle passes; private takeover and portable artifact; no cross-Sprite checkpoint copying |
| FR-14 | Ownership safety | Atomic Studio lock prevents automated reset/write of owner work; explicit backup/release; Rookie trials continue |
| FR-15 | Nightly watch | Signed external wake executes due target once; actionable incident and notification deduped; owner can disable |
| FR-16 | Tiered isolation | Mandatory baseline egress/connector/auth probes; qualified T1 owner approval in either execution mode, strong qualification for non-owner T2, scoped disposable T1 key and trusted rebuild tests |
| FR-17 | Private/public separation | Anonymous cannot fetch private artifacts/events; credential canary checks, review and approval gate publication; revocation tested |
| FR-18 | Evidence archive | Hash-verified repair packet and selected Box upload when claimed; fallback local archive |
| FR-19 | Honest failures | Provider outages, auth errors, parse failure, reset failure, external confounder produce proper states, not vendor blame |
| FR-20 | Owner control | Cancel, revoke watch, reject approval, rotate temporary key, release Studio and revoke publication |
| FR-21 | Eligibility | Actual run-linked native connector call on Sprite, eligible-week commit and deployment evidence |
| FR-22 | Six-company board | All six named partner rows + target two controls; exact real URLs and attempts or explicit unsupported state; passes and findings equally prominent |
| FR-23 | Bare profile | Qualify minimal rootfs/container, test reset/storage canary and compare Stock vs Bare on known prerequisite omission; disclose fallback if unavailable |
| FR-24 | Restart resilience | Durable state and fenced run; incomplete arms become INCONCLUSIVE, retry at most once; never write into OWNED Studio |
| FR-25 | Two brains | Same frozen source, goal, profile, limits and credential/effect policy; small/large independent named open-model runs per eligible target, raw counts/model versions and missing arms shown |
| FR-26 | Source-change Watch | Actual approved Apify or safe fetch change event/poll, digest dedupe, one queued rerun per revision, reapproval on expanded policy |
| FR-27 | Test-key showcase | Approved disposable scoped key and bounded effect; key absent from model payloads, public artifacts and handoff; rotation/revocation and review receipts |
| FR-28 | Work-absorbed card | Counts from event ledger, trace links, no hypothetical time saved; actual takeover or conditional status |
| FR-29 | Public preview | Reviewed credential-free web hello-world on actual Studio URL passes independent HTTP check; owner-only if cannot safely expose |
| FR-30 | Badge and share card | Per eligible target deterministic dated badge/card rendered from approved report; no badge when unpublished; stale/fail/blocked displayed honestly |
| FR-31 | Maintainer repair package | Download original excerpt/anchor, A/A' output, minimal diff, B proof, oracle, manifest and limitations; no unapproved upstream posting |

Hard core release gates and qualified feature requirements are in §15.5; the six-company showcase and other P0 targets are not quietly demoted when blockers appear.

## 7. Findings, attribution and publication policy

A confirmed **observed friction point** requires frozen source/profile/goal, verbatim or explicitly required step, two clean runs with equivalent failure signature and matching relevant conditions, a retry at least ten minutes later where needed to investigate transient errors, and owner review. A proposed patch is a **verified repair** only after B clean replay passes the frozen independent oracle. Report `observed_failure`, `suspected_docs_gap`, `verified_repair`, `conditional_repair`, `maintainer_confirmed` separately. The last requires actual maintainer confirmation. For public docs-fault attribution apply the Jev policy in §11.4; if unavailable, do not present a model-verified docs-fault label. Deterministic repair evidence may still be published as a scoped observed repair after review.

All six sponsor quickstarts must be treated fairly. Select an actual official first operation, record exact URL/time, run under documented prerequisites, distinguish provider/network/auth/policy/agent errors. Show passes as prominently as findings. Never pressure judges, send unsolicited repetitive issues, manufacture sponsor defects or rank vendors. A blocked signup is not a documentation defect. If a real third-party repair is verified by Saturday it becomes the hero demo, subject to review; otherwise show a genuine pass and an explicitly labeled owned broken fixture. A balanced, useful evidence board is more important than finding faults.

A reviewed repair package includes original snapshot hash and permitted source excerpt/anchors, A and A' reproduction, actual command trace, minimal documentation diff, B oracle result and comparable controls, environment/runtime/dependency manifest, public sanitized replay, limitations and dated badge/share card. Owner approves any upstream report and external share, at most one relevant report per issue, with automated-testing disclosure. Do not equate a generated patch with an accepted upstream fix. Public evidence is immutable by digest; revocation removes public access, not third-party copies already downloaded. Credential-bearing runs are eligible for publication only through §14.3; raw traces remain private and must not be uploaded or indexed.

# Part II — Technical requirements

## 8. Architecture and trust domains

### 8.1 System topology — three computers, three distinct roles

```mermaid
flowchart TB
    U[Authorized owner] --> M[Mentor Sprite: policy, planner, memory, evidence, watch]
    J[Judge / visitor] --> PUB[Approved public observatory and evidence]
    M --> PUB
    M --> G[Native Sprites connector gateway]
    G --> O[Ollama Cloud: small and large models]
    G --> T[TypeSafe Jev]
    G --> A[Apify: ingestion and change detection]
    G --> P[Pinecone: sanitized repair memory]
    G --> B[Box: approved evidence]
    W[Signed external wake / source poll] --> M
    M --> C[Trusted, scoped controller]
    C --> R[Rookie Sprite: clean trials, Bare or Stock]
    R --> E[Approved registries and target sandbox endpoints]
    R --> C
    C --> M
    M --> V[Frozen acceptance oracle and evidence evaluator]
    V --> H[Frozen successful plan and sanitized starter]
    H --> C
    C --> S[Studio Sprite: independent replay and smoke test]
    S --> U
    S -. optional safe reviewed hello-world URL .-> J
```

**Mentor:** persistent owner preferences, SQLite journal, source snapshots, approval revisions, experiments, connector grants, Watch, public proof projection. Trusted application code only: never executes docs, model-generated shell or downloaded code. Models see bounded sanitized input. The public board is read-only and distinct from private owner UI.

**Rookie:** disposable trial computer (one by default; optional separately qualified second worker under §9.3), same verified pristine baseline before every arm. Stock or qualified Bare profile. No Mentor connector grants, no management token, no owner workspace. Use a trusted supervisor with an unprivileged worker where possible; external network policy is set from the control plane. Official docs can include untrusted packages and scripts; risk tier and credentials determine minimum controls (§14). No secret-bearing checkpoint is exported or transferred. Evidence lives on Mentor, not solely on the restored worker.

**Studio:** dedicated third Sprite, independently rebuilds the verified credential-free instructions/allowlisted artifacts and reruns the frozen goal test. Only controller code may reserve/prepare it. Owner takes over privately; later trial restores and Watch affect Rookie only. Maintain a durable ownership lock and generation, not a complex cross-Sprite lease manager. For a web quickstart, serve a safe reviewed hello-world via a qualified service/URL, after explicit exposure approval. Remove or privatize public preview when the owner takes control if later private work could become exposed. Never copy Rookie's secret-bearing overlay. If quota/support blocks Studio, ship portable artifact and disclose P0 handoff shortfall.

**Trusted control adapter:** use a scoped management interface or qualified Custom API channel to fixed authenticated operations: apply policy, restore known baseline, run a frozen approved action, retrieve output, check health, reserve/build Studio. Controller credentials are not on Rookie/Studio workers or exposed to the model. No arbitrary public RPC, no model-selected administrative token or checkpoint. If the platform cannot scope or isolate the control interface, narrow eligible tier/target; never leave a broadly capable controller token in executed code's reach.

**Verification:** deterministic frozen oracle evaluated under trusted control outside the model's edit authority. Actual independent observations/structured goal test, not a separate model grading a transcript. A/B comparability checks and artifact digests are separate from execution. A third machine used for handoff is not a formal attestation or universal security certification. In REVIEWED_FALLBACK, an oracle verified only by the potentially tampered Rookie is insufficient; use a trusted external observation or report an unverified result.

### 8.2 Trust boundary matrix

| Domain | May access | Must not access |
| --- | --- | --- |
| Owner | Own requests, approval policies, ephemeral key setup, private evidence, Studio | Unrestricted public execution or other users' files |
| Public visitor | Approved sanitized reports, badges, fixed demo, safe preview | Private raw traces, secret refs, worker shell, owner session or internal endpoints |
| Mentor | DB, curated evidence, connector gateway, scoped control adapter | Execute untrusted shell or import untrusted artifacts as code |
| Planner model | Sanitized docs/diagnostics; approved action schema; repair memory only in X | Keys, auth headers, secret values, unrestricted management/API, private raw output, hidden prior answers in blind arms |
| Rookie worker | Trial workdir, authorized network and explicitly scoped temporary T1 key only if permitted; in fallback assume all Rookie-local state is reachable | Mentor data/grants/control secrets; unapproved hosts; sibling/Studio data; privileged management access in qualified arbitrary tier |
| Supervisor/controller | Fixed lifecycle RPCs, approved checkpoints/profile, bounded action/effect policy | Arbitrary model-directed administration; secrets in output; exposed public shell |
| Studio | Verified starter, own clean baseline; later owner-controlled files | Rookie's credentials/trace, Mentor connector grants; unapproved automatic resets once OWNED |
| Gateway | Credential injection to permitted provider/endpoint | Return credentials to requesting code |
| Scheduler / docs trigger | Signed wake/change signal | Owner session, control RPCs, credentials |

### 8.3 Platform qualification before full build

Save actual receipts for: organization quota (three Sprites by default; optional paid fourth only with owner approval), real connector call and denial from Rookie; known checkpoint create/restore; ten canary resets; boot/service health and URL wake; trusted Tasks hold expiry/refresh; externally enforced egress and safe allowed/denied probes; non-root worker/supervisor/socket separation (including `/.sprite/api.sock`); independently verify cross-Sprite/control/connector boundaries and test trusted external bootstrap/rebuild with a fresh Rookie generation; record STRONG, REVIEWED_FALLBACK or BLOCKED as defined in §14.1; bounded process cleanup; private/public auth; Studio independent replay and ownership lock. Qualify Bare before making it default (§8.4). For temporary keys, qualify target-specific scope, credential-free trace/model boundary and revocation workflow. Exact CLI/API names, path availability, entitlement and current costs require real account checks. These are internal adapter contracts, not fabricated platform endpoints.

### 8.4 Runtime profiles: Bare by default only when qualified

Canonical API/DB identifiers are `bare-linux-v1` and `stock-sprite-v1`. Use the exact IDs throughout plan compilation, requests, manifests, fixtures, UI and evaluation. Reject unknown IDs; do not create a second stock profile from an example alias.

| Profile | Definition | Purpose |
| --- | --- | --- |
| `bare-linux-v1` | Pinned minimal Linux rootfs/image digest with documented shell/core utilities, CA certificates and explicitly enumerated runner prerequisites; no language runtime unless listed in the baseline | Detect unstated language/runtime and package-manager assumptions |
| `stock-sprite-v1` | Actual Sprite base image and preinstalled runtime/tool versions captured at qualification | Realistic Fly onboarding baseline, detects what users of Sprites actually encounter |

Test if a nested container/rootfs mechanism can run without exposing host management/control or broad privileges to untrusted code. Qualify image digest and manifest, filesystem and network boundary, process cleanup, absence of residual volumes/caches after restoring the outer checkpoint, and ten canaries spanning container and outer state. Do not assume Docker's separate storage is included in a Sprite checkpoint. Recreate inner containers, workdirs and volumes using trusted controller operations before each arm; verify no prior package/secret artifacts. An inner container is a profile isolation mechanism, not additional hardware isolation. If safe clean reset or runtime support cannot be shown, choose Stock, record fallback and show the limitation. Never use an unsafe privileged container as a workaround. Compare at least one known omitted-prerequisite fixture in both profiles, and optionally a reviewed official target if eligible. Cross-profile results are separate observations, not A/B controls. Record package manager, OS, shell, installed runtimes, image/manifest hash and network policy in every report.

## 9. Run lifecycle, state machine and orchestration

### 9.1 Durable request and job states

`PREVIEW → AWAITING_APPROVAL → QUEUED → SNAPSHOTTING → PLANNED → BASELINE_RESET → BASELINE_RUNNING → BASELINE_RECORDED → [REPRODUCING → REPAIRING → PATCH_RESET → PATCH_RUNNING → VERIFYING] → STUDIO_QUEUED → STUDIO_BUILDING → REPORTED`.

Active states may transition to BLOCKED, INCONCLUSIVE, CANCELLED or FAILED_INTERNAL with reason. Model-comparison jobs and Watch triggers reference the same frozen target revision but have their own run IDs and evidence. The comparison is not a condition for the strict baseline's success. Approval and state transitions are journaled before side effects; finalize afterward. Use compare-and-swap revision and fenced Rookie reservation to avoid duplicate restore or command execution. Studio has its own durable ownership lock/generation and is never acquired by Watch.

### 9.2 Core agent algorithm

```python
# Internal pseudocode. Platform adapter operations are qualified in deployment.
def prepare(request_id):
    req = store.load_request(request_id)
    policy = approved_policy_revision(req.target_id, req.approval_digest)
    enforce_risk_tier_and_budget(req, policy)
    with mentor_task_hold(req.id), reserve_rookie(req.id) as reservation:
        doc = snapshot_validated_source(req.url, policy)
        require_reapproval_if_expanded(doc, policy)
        plan = compile_and_freeze_plan(doc, req.goal, req.profile)
        oracle = freeze_independent_oracle(plan, req.goal)
        if not plan.supported or not oracle.can_certify:
            return report_unverifiable_or_blocked(req, plan, oracle)
        A = clean_run(reservation, plan, oracle, mode="BLIND", memory=None)
        success_plan = plan if A.objective_pass else None
        if not success_plan and not (A.blocked or A.inconclusive):
            A2 = clean_run(reservation, plan, oracle, mode="BLIND", memory=None)
            if equivalent_failure(A, A2):
                observations = sanitize(A, A2, policy)
                history = recall_sanitized_repairs(observations)
                X = bounded_repair_search(reservation, plan, observations, history)
                if X.candidate:
                    B_plan = compile_minimal_patch(plan, X.candidate)
                    enforce_patch_and_action_policy(B_plan, policy)
                    B = clean_run(reservation, B_plan, oracle,
                                  mode="PATCH_REPLAY", memory=None)
                    verdict = compare_experiment(A, A2, B, oracle)
                    if verdict.is_verified_repair:
                        store_approved_learning(verdict, X.candidate)
                        success_plan = B_plan
            else:
                record_not_reproduced(req, A, A2)
        save_private_report(req, A, success_plan)
        enqueue_independent_model_arms_if_eligible(req, plan, oracle, policy)
    if success_plan and req.wants_handoff:
        enqueue_studio_replay(req, success_plan, oracle, policy)
    return finalize_with_actual_artifact_states(req)
```

`clean_run` enforces the tier, restores the trusted pristine checkpoint, recreates qualified inner profile if applicable, checks boot/manifest/canary, and executes only frozen steps in the appropriate lane. `BLIND` and `PATCH_REPLAY` do not improvise or consult memory. A and A' use the same frozen plan and oracle. X can learn and explore; B cannot add hidden actions. The separate model-comparison lanes `MODEL_SMALL` and `MODEL_LARGE` start from independent clean states, see identical sanitized plan/context and may make bounded choices/guesses; no X memory or other model's result. Their success is assisted, not proof of a patch, unless separately replayed through B. §11 details the controls. The model must do actual adaptive work, not decorative summaries. A safe blocked goal is a valid outcome. Studio preparation uses only an independently verified plan and its separate Studio lock; each Rookie restore checks its own worker identity, generation and reservation. Neither role can touch an owner-claimed Studio.

### 9.3 Budgets and retry policy

| Resource | Proposed starting cap (tune from real runs) |
| --- | --- |
| Public controlled run | 5 minutes wall clock, one run at a time, fixed reviewed target, credential-free; replay for longer demos |
| Owner baseline arm | 8 minutes, 120 seconds per command, max 40 command/file actions |
| Confirmation + repair experiment | 25 minutes total including A, A', exploration, B; separately cap expensive approved targets |
| Model calls | 16 per repair experiment, max 3 per repair candidate, max 3 patches; comparison arms each get the same separate cap (default 10 calls, 8 minutes), no hidden retries |
| Terminal evidence | 256 KiB per step and 2 MiB per run retained sanitized; truncation indicated, not "full" if capped |
| Docs retrieval | 2 MiB input/page, max 3 allowed pages per request, no uncontrolled redirects |
| Concurrency | Default: 1 active experiment/arm per Rookie; 1 separately locked Studio build/owner session. Optional second Rookie only after owner-approved paid capacity and full per-worker qualification. Watch coalesces queued jobs. |
| Watch cadence | Nightly full check plus bounded source polling/change trigger, coalesced by source digest; daily total runtime and spend ceiling |
| Download/artifact | Target-specific allowed sizes; 10 MiB starter default, strict extraction size and file-count limits |

**Capacity and scheduling:** default three-Sprite plan is Mentor + Rookie + Studio. Use durable job priorities: owner/hero and required sponsor attempts first during daytime; benchmark and remaining paired-model arms overnight (WAT); Watch runs in bounded low-priority windows, coalesced and deferred while a critical experiment is in progress. Reserve the Rookie for the entire A/A′/X/B experiment; no interleaving that alters its baseline, credentials or policy. Record elapsed arm times, queue depth, remaining required arms and estimated completion against Sunday cutoff; update after each completed job. Run short official goals before long downloads. Never use Studio as an overflow worker, including when AVAILABLE.

If observed queue completion threatens the deadline, present a decision to the owner: (A) remain on three Sprites, prioritize all six rows and controlled proof, run held-out evaluation overnight, disclose missing optional breadth; (B) explicitly authorize a Pay As You Go upgrade and a fourth Sprite, `dayone-rookie-2`, with an owner-approved maximum total monthly exposure and separate provider budgets. No automatic upgrade or spending by the agent. Fly's current Free plan allows three Sprites; upgrade or crossing the $5 monthly allowance lifts limits and bills the entire month's usage at standard rates, not only the excess. Verify actual credits, existing usage, costs and plan before provisioning; maintain a conservative stop threshold below automatic upgrade when no paid authorization exists. Source: [Fly Free plan](https://docs.fly.io/about/free-plan), checked 26 Nov 2026; consult [pricing](https://fly.io/pricing/) for current rates. Extra compute, storage and connector costs are not assumed free.

For approved parallel operation, assign a whole experiment to one qualified Rookie identity, its own pristine checkpoint, profile manifest, reservation fence, independently scoped network policy and temporary credential; do not share mutable filesystem state or concurrently reuse a test key or provider resource across arms. Preserve comparable conditions within each experiment; model arms may be parallel only after equivalent profiles/versions and independent resources are verified, otherwise serialize them. Default `worker_count=1`; optional `worker_count=2` only after explicit approval and G2/G3 receipts for the additional worker. Log scheduling decisions and actual spend. Delete only unused disposable workers with explicit authorized lifecycle policy; never touch an owned Studio.

Budgets are enforced by the controller, not the model. On timeout terminate the process group and verify cleanup; if unable, quarantine and restore only after the active Rookie reservation is confirmed. Reject unknown/unbounded workloads. External provider side effects are not rolled back by checkpoints, therefore targets must be read-only/local or explicitly permitted and disposable; no retries of non-idempotent external writes. Idempotency keys and an effect ledger prevent duplicate messages and authorized external actions where relevant.

### 9.4 Checkpoint, reset and Studio handoff protocol

**Rookie reset:** build a trusted credential-free base overlay with health marker, supervisor and manifest; record checkpoint ID on its originating Sprite. For every A, A', X candidate, B and model comparison, acquire the fenced Rookie reservation in SQLite; verify it is the expected Sprite; stop previous processes; apply externally controlled network policy; restore known baseline; wait for healthy service/new boot identity; recreate any qualified inner profile and verify manifest and absent previous canaries. Store evidence externally before reset. A reset proves the measured filesystem/canary behavior, not secure deletion or rollback of provider actions. Never snapshot a credential-bearing run for transfer. After temporary-key use, end processes, revoke/rotate key, clear approved ephemeral resources and restore pristine. In REVIEWED_FALLBACK, the worker can potentially affect its own supervisor, services, Tasks, checkpoints or results: treat its local observations as untrusted. The controller verifies independent health, expected baseline ID, manifest, canaries and effect receipts. If tamper, uncertain health, an unexpected checkpoint change, lost control or cleanup failure occurs, quarantine the whole Rookie, revoke all run-scoped credentials, retain sanitized external evidence as INCONCLUSIVE, and rebuild from the trusted bootstrap rather than trusting a local checkpoint. The bootstrap script runs from a trusted owner/controller path, never from the compromised worker; it recreates the disposable Rookie and external policy, requalifies connector denial/reset/health, and registers a new generation. It cannot target Mentor or Studio. Test one rebuild drill during T01; respect quota and owner-approved budget. A suspected-compromised Rookie is not handed over or reused until requalified.

**Studio build:** only a frozen verified plan or approved portable artifact is eligible. Atomically reserve Studio as BUILDING with an incremented generation only if AVAILABLE or an explicitly released generation. If OWNED, queue or offer portable starter; do not ask Rookie to take the owner's place. Apply a reviewed Studio policy, restore its own credential-free base, replay the successful instructions without exploration/hidden fixes, verify actual output, goal oracle and artifact manifest. For credential-free web apps, start the service through the trusted adapter and verify local and approved public URL response; show a safe fixed hello-world only. For a credential-gated target, never copy test-key state; prompt owner to configure a fresh key in their private session; conditional until the exact authorized goal passes. If optional Studio checkpoint is taken, do so only for a reviewed credential-free state, restore on Studio itself and rerun the oracle. Keep no claim that RAM/live process state is captured.

**Takeover:** publish READY privately only after actual Studio validation. Atomic compare-and-swap READY → OWNED; owner authenticates via approved Fly account/private session. Pause controller writes/restores and remove any public preview that could expose subsequent private work. Rookie and Watch may continue. Owner release requires export/backup confirmation and explicit destructive consent; generation invalidates old claims and controller resets Studio only after release. Timeout/expiry does not imply permission to overwrite work. QUARANTINED on uncertain restore, credential residue or unsafe exposure; repair/requalify before reuse.

**Portable starter:** export only allowlisted project files, frozen setup and oracle, dependency versions and hashes, license notices and manifest. Reject symlink escapes, secret residue, oversized files, hidden caches and unrelated overlay contents. Rebuild and independently check on Studio; a successful portable rebuild is evidence, not a guarantee that future registries will behave identically.

### 9.5 Persistence, wake and recovery

Mentor is a Service. During an active job, hold awake with the qualified Tasks mechanism and expiring heartbeat (proposed five-minute expiry, refresh about once a minute); release in `finally`. Trusted supervisor holds work where needed without exposing management socket to untrusted code. External signed scheduler wakes Mentor nightly and for bounded source-change checks. A supported Apify change event may be ingested only after authenticating/validating it; otherwise use signed poll jobs. No in-VM cron-only promise while asleep. Persistent SQLite and evidence survive Rookie reset. On restart reconcile Rookie reservation, run IDs, actual process/worker state and Studio generation. Unfinished arms become INCONCLUSIVE, safe requeue at most once. Do not reissue non-idempotent effects, blindly continue lost shell state or write into OWNED Studio. Use transactionally persisted queue, outbox and idempotency keys. Record and reconcile a Studio BUILDING state after restart; never assume a stale lock means owner work can be destroyed.

### 9.6 Evidence flow and atomicity

Monotonic event sequence numbers per arm, UTC timestamp, run ID, model/profile, step ID, event type and typed payload. Mentor persists sanitized events before acknowledging. Private trace is bounded, access-controlled and redacted before storage/model calls; credential runs use allowlisted diagnostic summaries, no raw terminal upload or stream to a model. Public material is separately built, aggressively sanitized and manually approved, with new digest and omissions label. Record truncation, command/source anchors, exit status, independent oracle observations, version and receipt. A hash manifest detects mutation, not truthfulness of an unsafe runner. If an event gap or untrusted supervisor undermines the proof, invalidate the affected replay/claim until rerun. A badge/card references the immutable approved public revision; a later source change marks the current pointer stale, never rewrites the historical result.

## 10. Documentation ingestion, execution and intervention contracts

### 10.1 Target registry and safe input

The registry is a versioned execution authorization record generated from the paste-URL preflight and owner approval. It is not a hand-written prerequisite for every URL. Seed the six reviewed official quickstart targets and owned fixtures in version-controlled config, then allow approved owner-created revisions in SQLite. The model cannot approve or widen a policy.

```yaml
# Illustrative internal record; not an actual verified vendor endpoint.
id: python-local-example
revision: 1
source_url: https://example.org/docs/quickstart
source_digest: sha256:example
risk_tier: OWNER_APPROVED
profile: bare-linux-v1
allowed_fetch_hosts: [example.org]
allowed_execution_hosts: [pypi.org, files.pythonhosted.org]
allowed_goal_ids: [import_and_compute]
allowed_effects: [local_only]
credential_ref: null
credential_scope: none
max_download_bytes: 50000000
budget_class: standard
approval_digest: sha256:example
public_replay_allowed: false
```

Validate HTTPS URL, canonical host, allowed port, every redirect and DNS destination; prevent SSRF to private/link-local/metadata/internal control endpoints, rebinding, credentials in URL, file URLs, arbitrary ports and unbounded response/redirect sizes. Every fetched discovered link gets the same policy. Do not allow the model to set DNS/network permissions. Inert preflight may propose candidate hosts/dependency downloads, exact commands, account/key scopes, effect classification and oracle; unknowns are marked. Owner approval freezes this policy with source/plan revision. A source revision that changes permissible actions needs renewed approval; existing permitted behavior can rerun within the existing scope. Unknown destination or unenforceable policy blocks affected action. Respect terms, crawl constraints and conservative budgets.

Plain fetch first; approved Apify Actor when rendering is required or configured for change polling. Pin actor/config where supported, cap pages/cost, validate returned source and URL, never send owner files or secrets. Record source hash, retrieval time, status, renderer, Markdown and source anchors. All text and model output are data on Mentor. Never run URLs during the preview step. An owner-pasted URL stays inert until its exact plan, dependencies, hosts, effects and credential scope are reviewed and approved as T1 (§14). Strong in-VM isolation is not a prerequisite for this reviewed fallback when every mandatory boundary and effect control is qualified. Non-owner submitted URLs remain T2; no anonymous execution or arbitrary credential-bearing visitor run.

### 10.2 Plan compilation

Compile a structured plan, not a sequence of free-form model messages. Deterministically identify headings, numbered prose, fenced blocks, code tabs, adjacent filenames, expected outputs, prerequisites and placeholders. Preserve source text and source hash separately from the runnable representation. A model may label genuinely ambiguous blocks once; its annotation is displayed and frozen before A. Never silently translate or rewrite commands, and never assume all fenced blocks are commands. Remove shell prompt prefixes only when confidently recognized and record the normalization.

Types: `COMMAND`, `WRITE_FILE`, `CHOICE`, `PLACEHOLDER`, `HAND_HOLD`, `EXPECTED_OUTPUT`, `NOTE`, `UNPARSED`. A file block requires an explicit source-derived destination or recorded guess. A path must stay beneath the workdir, with resolved symlinks checked; unsupported instructions become a block. Choose a documented Linux variant and preferred package manager using the owner profile. Preserve alternatives without concatenating mutually exclusive installation flows. Unresolved preconditions are reported before execution.

```json
{
  "plan_id": "p_example",
  "snapshot_sha256": "<sha256>",
  "profile_id": "stock-sprite-v1",
  "goal_id": "import_and_compute",
  "steps": [
    {"id":"s1","kind":"COMMAND","source_anchor":"install","source_text":"python -m pip install example-lib","normalized":"python -m pip install example-lib","session":"main","timeout_seconds":120,"approved":true},
    {"id":"s2","kind":"HAND_HOLD","source_anchor":"auth","required":false,"reason":"none"}
  ],
  "oracle_id":"oracle_example_v1",
  "unparsed":[]
}
```

These internal contracts are examples, not actual provider commands. The baseline executes only the approved normalized plan. Documented placeholder substitution uses declared non-sensitive examples or a separately approved temporary credential reference; the raw key is never part of the plan, model prompt or public evidence. Missing/unauthorized keys yield BLOCKED. Credential-bearing official quickstart tests are governed by §14.3. No model-generated `sudo`, shell privilege escalation, host configuration or policy changes.

### 10.3 Stateful shell execution

Independent `subprocess.run` calls do not preserve `cd`, exported variables, activated virtual environments or shell functions. The trusted runner maintains a dedicated persistent shell session for documented dependent steps, under a restricted worker account and process group. Use a structured control protocol separate from ordinary output; do not rely on a magic string that arbitrary code can print to forge an exit event. The supervisor records command text, working directory, execution start/end, exit code and bounded output. For noninteractive commands, explicitly carry forward declared environment and cwd; when exact semantics require an interactive shell, use a qualified persistent PTY harness. Never log a full environment dump. Sessions end at reset, not at each step. Cancel/timeout kills the process group, and if process cleanup cannot be proven the environment is quarantined before another run.

Supported shell features, timeouts, interactive prompts and shell versions are declared by profile. Unrecognized complex interactive flows stop honestly. Use controlled acceptance fixtures for cwd change, `export`, venv activation, multiline commands, non-zero exits, file writes, subshells, cancellation and cleanup. Do not remove intentional command content to fabricate a successful baseline. A forbidden command is a policy block, not evidence that the docs are broken.

### 10.4 Model action schema

The planner's only power is to propose typed actions for a bounded repair sandbox. A strict Pydantic discriminated union rejects extra properties, unknown types, unexpected paths and unapproved targets. The controller executes no action outside the current request and policy. Example repair proposal:

```json
{
  "type": "PROPOSE_PATCH",
  "step_id": "s3",
  "reason_code": "MISSING_PREREQUISITE",
  "edit": {"op":"insert_before","kind":"COMMAND","text":"python -m venv .venv"},
  "evidence_ids": ["event_baseline_s3", "event_confirm_s3"],
  "expected_effect":"Create an isolated environment before installation"
}
```

Permitted actions: `PROPOSE_PATCH`, `TRY_APPROVED_COMMAND`, `WRITE_APPROVED_FILE`, `READ_APPROVED_DOCS`, `REQUEST_OWNER_INPUT`, `STOP`. Exploratory commands execute only in the Rookie's approved sandbox, never in the Mentor. The action policy enforces allowed command families, path constraints, external destinations and forbidden privilege/control operations; a string filter alone is not a security boundary. Unknown actions, account signup, secret retrieval, purchases, destructive operations beyond the isolated run and privileged management actions are rejected. A request for broader network permission must stop and await an explicit owner decision with target requalification, not automatically expand the policy.

Model input is constrained to source anchors, the relevant current sanitized step, bounded error excerpt, approved manifest fields, prior repair attempts, typed budgets and sanitized retrieved history (exploration only). No owner secrets, raw private logs, control token, policy credentials or hidden expected test answers. The model does not grade its own output. Model failure or invalid structured response consumes budget; retry at most once for malformed output. If no usable proposal exists, report unresolved.

### 10.5 Patch representation and reproducibility

Store an immutable patch as operations against stable source anchors: `insert_before`, `insert_after`, `replace`, `remove`, or explicitly document a manual prerequisite. Validate source hashes before applying. Prefer one semantic change addressing the earliest observed blocker. A patch cannot modify the frozen oracle, add fake expected output, skip the goal or broaden permissions. File operations and exact commands are frozen for B, with no hidden repair agent interventions. If multiple repairs are needed, show each and do not call the patch minimal without evidence. A human-readable unified diff and a machine-readable normalized plan are derived from the same operations.

For a real third-party page the patch is a suggested excerpt or instructions linked to the original source, not a republication of an entire proprietary documentation site. Store the necessary private source snapshot for evidence under applicable permissions. Public evidence uses only short necessary excerpts and original generated material.

## 11. Counterfactual repair and verdict engine

### 11.1 Four distinct evidence arms

| Arm | Inputs | Purpose |
| --- | --- | --- |
| A | Original frozen source plan, pristine baseline, fixed oracle, no repair memory | Observe first-run behavior |
| A' | Same original plan, new clean restore, comparable profile and provider conditions | Reproduce failure independently |
| X | Bounded exploration with sanitized historical memory and model connector | Discover a plausible small repair |
| B | Patched frozen plan, same baseline, same oracle, no extra intervention | Prove or disprove the repair |

Optional B' repeats B for higher assurance; do this for the showcase if budget permits. A and A' are independent executions, not a replay of the recording. If A passes, the agent does not invent a failure to make the demo interesting. If A/A' differ materially, stop claiming reproducibility and label the result inconclusive or not reproduced. If B succeeds only after an undocumented action, that is an exploration success, not a verified patch. Never compare a warmed machine against a pristine machine and attribute the difference solely to documentation.

### 11.2 Experimental controls

Record baseline checkpoint ID, base image and runtime versions, manifest hash, exact source and plan digest, dependency versions or lockfile, package download hashes when feasible, allowed network policy hash, test oracle ID and version, timestamps, worker boot IDs, model name (for X and the independent assisted comparison lanes), provider region/status if relevant, run duration and outcome. Use pinned dependency versions for owned benchmark fixtures. For third-party unpinned packages or live provider calls, detect differences; flag uncontrolled conditions and downgrade to CONDITIONAL_REPAIR if material. The goal oracle is unchanged across A, A' and B. Treat network failures, authentication failure and rate limits as possible confounders, not automatic docs faults.

### 11.3 Typed Jev judgments

Restore the concrete bounded questions from the original specification. Input: sanitized source step and adjacent context, normalized command with placeholders (never credential value), verbatim flag, authoritative exit code, bounded safe output excerpt or diagnostic code, environment manifest, deterministic rule signals. Jev returns the supported typed choice, yes/no or score and provider-reported probability where available. The following is Day One's application-level contract, not a claim about exact vendor request field names. Implement the real adapter against qualified documentation and keep raw provider response private if it includes sensitive fields.

| Key | Type | Exact question | Answer space / use |
| --- | --- | --- | --- |
| `fault` | Choice | What best explains this observed failure under the recorded environment and instructions? | `DOCS_MISSING_STEP`, `DOCS_WRONG_COMMAND`, `DOCS_STALE`, `ENVIRONMENT_MISMATCH`, `MISSING_AUTH`, `UPSTREAM_OR_NETWORK`, `AGENT_ERROR`, `POLICY_BLOCK`, `UNKNOWN` |
| `newcomer` | Yes/no | Would a competent first-time developer using this exact Linux profile and following this page encounter the same failure? | Probability of yes; do not generalize to all OSes |
| `severity` | Score | How much does this observed failure obstruct the stated first-operation goal? | 1 cosmetic, 2 minor workaround, 3 substantial friction, 4 severe blocker with possible workaround, 5 cannot continue; report score as judgment |
| `success` | Yes/no | Does the sanitized final output support that the stated goal was reached? | At ≥0.90, a labeled judged observation only when deterministic check unavailable; never READY or verified repair |
| `hand_hold` | Yes/no | Does this instruction require a human action outside the permitted terminal or a separately authorized credential? | At ≥0.80 flag candidate human step; uncertainty requires owner review, not auto-skip |
| `repair_class` (optional) | Choice | Which bounded repair class best addresses the observed failure? | `MISSING_PREREQUISITE`, `WRONG_FLAG`, `STALE_VERSION`, `UNSTATED_VALUE`, `ENVIRONMENT`, `NO_SAFE_REPAIR`, `OTHER` |

Thresholds are versioned constants fixed on a development set before held-out evaluation. Public docs-fault candidate requires top DOCS class ≥0.85 and newcomer ≥0.80, reproducibility, comparable controls and owner review. DOCS class ≥0.50 and <0.85 or missing reproduction → NEEDS_REVIEW/SEEN_ONCE. Upstream/network probability ≥0.50 plus relevant evidence → INCONCLUSIVE, bounded retry after at least ten minutes; an independent observed network failure is sufficient to abstain. Agent-caused and policy/auth blocks are not vendor defects. Model confidence alone never establishes success or attribution. If probabilities unavailable, use labeled unscored rule-based hypotheses, never fabricated values. Deterministic verification may still prove an owned fixture or scoped observed repair without Jev; do not claim Jev-confirmed classification.

Rule candidates: exit 127/command-not-found, missing prerequisite; no package/404, wrong or stale name (may be network/private registry); 429/5xx/DNS/TLS, upstream; authentication response, missing or invalid auth; pip externally-managed-environment, environment/possible missing venv step; failed guessed command, possible agent error. Combine with profile and source facts. No raw output or hidden token sent for credential runs. Publish actual counts by probability band and unknown/abstention rate. If Jev cannot be reached, the independent acceptance oracle and evidence policy still apply.

### 11.4 Verdict policy table

| Observed evidence | Reported outcome |
| --- | --- |
| A objectively passes with approved plan | PASS, no repair needed |
| A fails, A' differs or conditions materially differ | NOT_REPRODUCED or INCONCLUSIVE |
| A and A' match, X finds candidate, B objectively passes under comparable conditions | VERIFIED_REPAIR (observed, not universally causal) |
| B passes but material dependency/version/network conditions differ | CONDITIONAL_REPAIR |
| X passes but B fails or requires extra actions | PASS_WITH_GUESSES on X, UNRESOLVED experiment |
| A blocked by missing credential, signup or disallowed action | BLOCKED, no vendor finding |
| A/B goal cannot be determined objectively | Labeled judged observation or INCONCLUSIVE; no READY handoff |
| Human approves sanitized report after all evidence checks | Eligible for publication; not maintainer confirmation |
| DOCS hypothesis ≥0.85 and newcomer ≥0.80, A/A' equivalent, reviewed conditions | Confirmed observed friction candidate with typed probability, not universal causal attribution |
| DOCS probability below threshold, no reproduction, auth/policy or agent error | Needs review / blocked / inconclusive; no confirmed docs-fault claim |

Calibrate typed classifications on development cases separately from a frozen held-out benchmark; publish counts and errors per band with the sample size. Do not tune on held-out cases and then report them as untouched. A model probability is not necessarily statistically calibrated in this domain.

### 11.5 Learning and drift

Memory records contain approved target/profile, sanitized error signature, source/version hashes, root-cause hypothesis, actual patch, observed date and verification status. Pinecone may retrieve prior evidence for X when scope/version matches; exact-match SQLite is the baseline. Stale/conflicting memories are hypotheses and never enter strict A/A' or the two blind-assisted model lanes. Recheck every proposed patch with a new B. Owner stack/preferences are predeclared, not secret target-specific hints.

Watch runs two pathways: (1) signed nightly full rerun for due targets, (2) signed bounded source check using Apify approved rendered snapshots/Actor scheduler or safe fetch fallback. A webhook, if supported, authenticates source and tenant, references expected target and triggers a verified refetch; never trust its body as executable docs. Normalize content, hash raw and normalized source, compute plan digest; compare to last checked and last approved revisions. Same digest = no duplicate change job. Meaningful plan change queues one job per target/source/profile; atomically dedupe against nightly run. New host/credential/effect policy triggers `AWAITING_APPROVAL`, not autonomous expansion. Use source-change alerts only if action is required, with evidence; schedule retries on infrastructure errors within budget.

Watch detects new guesses/hand-holds, confirmed baseline regressions, verified repair no longer passing, changed plan and sustained timing degradation. Proposed threshold: ≥30% and ≥30 seconds slower on comparable conditions, confirmed by rerun; tune before holdout. Use stable profile/goal/model definitions; start a new series if changed. Do not equate HTML changes, rate limits or stochastic labels with regression. Dedupe incidents by target/profile/goal/signature, retain last good handoff as stale when appropriate, notify once on opening and optionally once on recovery. Actual signed wake and change-trigger demonstration required; if simulated docs mutation is used, label it. Never touch Studio owner state.

### 11.6 Two brains: controlled agent-readiness comparison

For each eligible showcase target, run two named open-model configurations available through Ollama Cloud (choose a smaller and larger tool-capable model after live availability/cost qualification; do not invent a model/version). This is an independent **assisted first-run** experiment, not the deterministic A/A'/B causal repair experiment. Both start from separate pristine restores of the same profile, frozen source snapshot, goal/oracle, allowed hosts, credential prerequisite policy, system/action contract, equal wall/action/model-call caps, comparable dependency versions and same success definition. Log actual model ID/version, configuration, temperature/seed if supported, context budget, timestamps and provider errors. Neither receives the other model's answers, prior target-specific fixes or memory. Counterbalance run order across targets or randomize using a committed seed where practical; report order and external drift. Repeated stochastic runs on a small subset can measure stability.

| Lane | Allowed behavior | Meaning |
| --- | --- | --- |
| A / A' | Frozen verbatim plan, declared choices/fills only | Strict baseline and reproduction |
| Small | Same docs and bounded newcomer interventions | Assisted small-model outcome |
| Large | Same docs and bounded newcomer interventions | Assisted large-model outcome |
| X | Exploration with optional sanitized memory | Candidate repair discovery |
| B | Frozen patched plan, no additional intervention | Independently verified repair |

Compare success, TTHW, guesses, hand-holds, dead ends, model calls, cost, abstention and intervention categories. A strict pass may produce identical model-arm results with zero model interventions; disclose this rather than force guesses. Credential-gated arms use equivalent separately approved sandbox scopes; non-idempotent/unsafe operations are skipped or controlled, not duplicated for a benchmark. If either model is unavailable, label missing and publish the single qualified arm; if using another provider, identify it and avoid claiming a dual-Ollama comparison. Do not turn per-target outcomes into a global model/vendor ranking. If two brains disagree, show the difference and evidence, not a universal conclusion. Keep full comparison breadth P0 qualified, prioritize six rows and core repair/handoff before costly repeated runs.

## 12. Sponsor integrations, cost and failure policies

| Technology | Load-bearing role | Evidence and fallback |
| --- | --- | --- |
| Fly.io Sprites | Persistent Mentor, clean Rookie and separate Studio; external policy, checkpoints, Services and Tasks | Reset canary, denial probe, live arms, independent Studio replay and verified takeover |
| Ollama Cloud | Two independent small/large open-model onboarding arms plus repair X through native connector | Actual named models, sanitized call receipts, controlled comparison and X outcome; managed native OpenRouter fallback labeled |
| TypeSafe AI / Jev | Typed fault and hand-hold judgments | Real call and raw-count calibration; rule fallback labeled honestly |
| Apify | Bounded rendering and documentation source-change Watch | Real Actor receipt/snapshot digest and triggered rerun; safe fetch fallback or INCONCLUSIVE |
| Pinecone | Retrieval of verified past stalls, useful only in assisted repair lane | Real query/upsert, returned scoped record and independent exact-match baseline; SQLite fallback |
| Box | Archive selected approved evidence and starter artifacts outside Rookie | Real upload status and sanitized artifact hash; local archive fallback, no public sharing without owner action |
| Optional Custom API | Scoped trusted control/notification service if qualified | Auth and policy probe; otherwise scoped controller or authenticated approved notification channel |

### 12.1 Gateway and policy

Native connector credentials are configured in the Fly organization, not pasted into Rookie or model prompts. Discover ready gateway endpoints from the documented gateway catalog and live configuration. The documented gateway form is `https://api.sprites.dev/v1/gateway/<provider>/<connection_id>/<path>`. Restrict access to the exact authorized Mentor identity using supported prefix and labels; do not enable allow-all. Restrict provider paths where the platform supports it, and use provider-native least privilege. Prove Mentor success and Rookie denial with safe requests; a successful catalog listing alone does not prove functional integration. Do not expose connection IDs, tokens or gateway URLs in `/connected`; publish provider names, call status, sanitized timestamps and evidence digest only.

### 12.2 Pinecone memory evaluation

Create one approved index/namespace per deployment. Store only sanitized, non-secret text and minimal scoped metadata. A query is based on the current observed stall and target/profile. Compare top-k retrieved memories to a deterministic exact signature lookup in SQLite; record where semantic retrieval discovers a relevant verified repair the exact lookup misses, and where it returns irrelevant candidates. Freeze a set of repeat/variant error cases to measure top-k relevance and actual repair usefulness with/without history. If vector retrieval adds no demonstrated value, keep it optional rather than claiming it improves accuracy. Never index private source records, access tokens, terminal dumps or owner data without explicit permission.

### 12.3 Box evidence design

Archive path: `/DayOne/<target-id>/<experiment-id>/` with approved `report.json`, `report.md`, `patch.diff`, sanitized `recording.cast`, `manifest.json`, optional `starter.zip`. Sanitize before upload. Preserve local copy and checksum; a failed upload must not change the run result. Keep Box folder links private unless the owner separately authorizes sharing. Use only currently supported upload endpoints and limits; qualify with a small live file before shipping. Never upload full checkpoints, raw filesystem snapshots, raw credential-run recordings or secret-bearing logs. A reviewed sanitized credential-run report is allowed under §14.3. When provider deletion/sharing is unavailable via connector, disclose the required owner console action.

### 12.4 Connector availability and spend

Not all connectors, models and free credits are guaranteed for every organization. Preflight dashboard access and a real request. Keep cost accounting for compute, storage, model inference, scraping and provider usage; report unknown costs separately. Use explicit per-run/weekly cap, no automated purchase, and suspend scheduled tasks on threshold. External calls must have timeouts, capped retries and structured errors. An unverified connector must not appear on the project as active. Scope the fallback so the core experiment and handoff remain intact with one native model connector.

## 13. Data model, application API and repository structure

### 13.1 SQLite schema

Use WAL mode, foreign keys and numbered migrations. Store large evidence files by content digest outside SQLite. Retain owner-private data separately from public projections. Tables (minimum fields; add indexes and constraints as implementation requires):

| Table | Fields and constraints |
| --- | --- |
| `owners` | id, timezone, preferences_json, created_at; single owner for MVP |
| `targets` | id, owner_id, source_url, active_policy_revision_id, profile_id, goal_id, risk_tier, visibility, watch_enabled, created_at |
| `policy_revisions` | id, target_id, source_digest, policy_json, approval_digest, approved_by, approved_at, revoked_at, effect_budget |
| `credential_refs` | id, target_id, provider, permitted_scope_json, expiry, status, revocation_receipt; opaque reference only, no raw secret |
| `profiles` | id (canonical enum), base_image, expected_manifest_hash, policy_hash, allowed_runtime_json, revision |
| `rookie_workers` | sprite_id PK, generation, qualification_mode, status, qualification_receipt, last_health_at |
| `worker_baselines` | sprite_id, generation, profile_id, checkpoint_id, manifest_hash, policy_digest; UNIQUE(sprite_id,generation,profile_id) |
| `job_queue` | id, request_id, experiment_id nullable, job_kind, priority, not_before, deadline, state, assigned_sprite_id nullable, attempt, estimated_wall_seconds |
| `requests` | id, owner_id, target_id, goal_id, status, idempotency_key UNIQUE per owner, revision, budget_json, timestamps |
| `source_snapshots` | id, target_id, retrieved_at, raw_hash, normalized_hash, artifact_refs, renderer, source_url |
| `plans` | id, snapshot_id, profile_id, oracle_id, mode, steps_json, digest, frozen_at |
| `oracles` | id, version, kind, contract_json, digest, created_at; immutable after first arm |
| `experiments` | id, request_id, original_plan_id, patched_plan_id, state, equivalence_json, confounders_json, timestamps |
| `runs` | id, experiment_id, arm, model_id nullable, model_config_digest, profile_id, policy_revision_id, rookie_sprite_id, rookie_generation, qualification_mode, credential_used boolean, state, checkpoint_id, boot_id, manifest_hash, timings_json, metrics_json, exit_reason, commit_sha |
| `events` | run_id, seq, type, step_id, timestamp, payload_json; UNIQUE(run_id,seq) |
| `actions` | id, run_id, proposed_action_json, policy_result, executed_event_id, model_call_id |
| `verdicts` | id, run_id, step_id, classification, source, probability nullable, evidence_json |
| `patches` | id, experiment_id, source_hash, operations_json, diff_hash, status |
| `artifacts` | id, owner_id, run_id, kind, hash, bytes, visibility, storage_path, created_at, retention_until |
| `handoffs` | id, owner_id, run_id, studio_sprite_id, studio_generation, successful_plan_digest, optional_checkpoint_id, starter_artifact_id, oracle_id, state, validated_at, manifest_hash, preview_visibility |
| `rookie_reservations` | resource_id PK (Sprite identity), experiment_id, active_run_id nullable, generation, fencing_token, acquired_at, heartbeat_at, state |
| `studio_lock` | studio_id PK, owner_id nullable, handoff_id nullable, generation, state, claimed_at, release_confirmed_at |
| `watches` | id, target_id, nightly_schedule, source_poll_schedule, timezone, last_comparable_run_id, last_source_digest, last_plan_digest, next_due_at, enabled |
| `watch_triggers` | id, target_id, source_digest, profile_id, trigger_kind, provider_receipt, dedupe_key UNIQUE, status, created_at |
| `comparisons` | id, target_id, source_digest, profile_id, oracle_digest, small_run_id, large_run_id, config_digest, order_seed, limitations_json |
| `incidents` | id, watch_id, signature, first_seen, last_seen, severity, state, evidence_json |
| `notifications` | id, incident_id, event_type, dedupe_key UNIQUE, state, provider_ref, attempts |
| `connector_calls` | id, run_id, provider, operation, status, latency_ms, cost nullable, sanitized_digest |
| `publication` | slug PK, approved_artifact_id, approved_by, approved_at, revoked_at, source_digest, profile_id, secret_review_receipt |
| `target_badges` | target_id, publication_slug, measured_at, state, stale_at, badge_digest, card_digest |
| `wake_nonces` | nonce PK, accepted_at, expiry |

Avoid storing bearer credentials or raw secret values in these tables. Validate JSON against versioned schemas. Use transactions to reserve Rookie, acquire/release Studio generations, enqueue jobs, dedupe source triggers, advance state and create notification outbox entries. Keep event tables append-only during a run; explicit redaction/deletion is audited and invalidates affected public projections. Use stable IDs, UTC timestamps and revision numbers.

### 13.2 HTTP API (internal application contract)

| Method and route | Access | Behavior |
| --- | --- | --- |
| `GET /` | Public | Approved first-run lab and primary product pitch |
| `GET /r/{slug}` | Public | Approved immutable replay/report projection |
| `GET /r/{slug}/artifact/{kind}` | Public | Only specifically approved sanitized artifact |
| `GET /proof`, `GET /connected` | Public | Redacted benchmark manifest and verified connector summary |
| `GET /badge/{target}.svg`, `GET /share/{target}` | Public | Date/profile/status from approved report only; stale/blocked/no evidence explicit; link to report |
| `GET /health` | Public | Fixed non-sensitive health response |
| `GET /app` | Owner | Private queue, handoffs and watches |
| `POST /api/preflight` | Owner | Validate candidate URL and retrieve inert bounded docs; return proposed policy, risk, goal and approvals; no execution |
| `POST /api/approvals` | Owner | Freeze reviewed policy revision, source/goal and approval digest; creates target, rejects policy expansion |
| `POST /api/requests` | Owner | Validate approved revision, profile, goal, consent and idempotency; returns 202 + request ID |
| `GET /api/requests/{id}` | Owner | Private state, run IDs, reason codes and allowed actions |
| `GET /api/runs/{id}/events` | Owner | Authenticated SSE/replay, supports Last-Event-ID and bounded history |
| `POST /api/requests/{id}/cancel` | Owner | Durable cancellation and worker cleanup request |
| `POST /api/handoffs/{id}/claim` | Owner | Atomic READY→OWNED Studio generation, readiness check, private continuation instructions |
| `POST /api/handoffs/{id}/release` | Owner | Explicit backup/export and destructive-reset approval; advance Studio generation |
| `GET /api/handoffs/{id}/starter` | Owner | Approved artifact download with checksum |
| `POST /api/watches`, `PATCH /api/watches/{id}` | Owner | Set or revoke watch and cadence |
| `POST /api/publications` | Owner | Create reviewed public projection, never publish arbitrary private storage |
| `DELETE /api/publications/{slug}` | Owner | Revoke public route; external shares handled separately |
| `POST /tick` | Scheduler | Signed bounded enqueue of due nightly/source-poll jobs; replay protected |
| `POST /events/docs-change` | Qualified event source | Authenticated target-scoped change signal, validated refetch; coalesce by digest; never execute supplied payload |
| `POST /demo/run` | Optional judge gate | Fixed allowlisted fixture, one run, hard cap, no raw URL or shell input |

All owner resource queries include owner scope, even in single-owner MVP. Use server-side auth with high-entropy owner credentials, secure HttpOnly SameSite cookies, CSRF/origin protection for state-changing requests, rate limits and no secrets in query strings. Verify scheduler HMAC over canonical timestamp, nonce, method, path and body; reject expired/replayed requests in a transaction. Errors return structured codes without stack traces or environment details.

Example request and status (illustrative):

```json
{"target_id":"owned-python-fixture","policy_revision_id":"approved_revision_example","goal_id":"compute_known_result","profile_id":"stock-sprite-v1","watch":true,"budget_class":"standard","idempotency_key":"client-generated-unique-id"}
```

```json
{"request_id":"req_example","status":"REPORTED","baseline":"STUCK","experiment":"VERIFIED_REPAIR","handoff":"READY","evidence":{"a":"run_a","a2":"run_a2","b":"run_b"},"next_action":"claim_handoff"}
```

### 13.3 Runner adapter interface

This is the trusted application's interface, not a claimed Sprites REST endpoint. Implement only after live API qualification:

```python
class RookieAdapter:
    def apply_policy(self, policy_id: str) -> PolicyReceipt: ...
    def restore(self, checkpoint_id: str, fence: int) -> RestoreReceipt: ...
    def wait_ready(self, expected_manifest: str) -> BootIdentity: ...
    def start_session(self, run_id: str, fence: int) -> SessionRef: ...
    def execute(self, session: SessionRef, action: FrozenAction) -> ExecRef: ...
    def read_events(self, exec_ref: ExecRef, offset: int) -> EventBatch: ...
    def cancel(self, exec_ref: ExecRef, fence: int) -> None: ...
    def evaluate(self, frozen_oracle: OracleContract) -> OracleResult: ...
    def checkpoint(self, label: str, fence: int) -> CheckpointRef: ...
    def export_starter(self, manifest: ExportContract) -> ArtifactRef: ...
```

Methods validate Rookie reservation and fence at each privileged operation; a separate Studio adapter validates the ownership lock/generation and exposes only prepare/replay/evaluate/claim/release. No shared reset of an owner workspace. The worker cannot invoke trusted external controller methods directly. In REVIEWED_FALLBACK, local supervisor RPCs and management socket may be reachable, so qualify the external controller boundary and independent evidence separately; do not trust local authorization or evidence alone. No generic public `exec` or `write` RPC. If a narrow private runner endpoint is necessary, validate authorization, run/reservation IDs, action type, approved plan digest and timeout. Protect supervisor communication from the worker in STRONG mode; qualify this boundary instead of assuming localhost is inherently secure. For REVIEWED_FALLBACK, treat local service state as potentially tampered and apply §9.4 quarantine/rebuild rules. Model output cannot select arbitrary checkpoint IDs or reset the Mentor.

### 13.4 Repository layout

```text
day-one/
  README.md
  LICENSE
  SECURITY.md
  AGENTS.md
  docs/
    PRD_TRD.md
    architecture.md
    claims.md
    demo.md
    limits.md
    evaluation.md
  app/
    main.py
    auth.py
    config.py
    api/
    db/
    orchestrator/
    docs_ingestion/
    planner/
    policy/
    verifier/
    memory/
    handoff/
    watch/
    connectors/
    evidence/
    templates/
    static/
  runner/
    supervisor.py
    shell_session.py
    profiles/
    bare_profile.py
    oracle_runner.py
  targets/
    registry.yaml
    sponsor_quickstarts.yaml
    owned_fixtures/
  eval/
    dev/
    heldout/
    mutation_manifest.json
    score.py
    compare_arms.py
  scripts/
    qualify_sprites.py
    deploy_mentor.sh
    bootstrap_rookie.sh
    bootstrap_studio.sh
    compare_models.py
    publish_badge.py
    verify_handoff.py
    run_eval.py
    verify_evidence.py
  tests/
    unit/
    integration/
    security/
    e2e/
  evidence/
    README.md
    public_manifest.json
  .github/workflows/
    ci.yml
    watch.yml
  .env.example
  pyproject.toml
```

Never commit `.env`, provider credentials, private data, raw terminal logs, downloaded dependency caches or owner checkpoint metadata. Public evidence directory contains only explicitly reviewed artifacts. Lock dependencies; record commit SHA in every report. A `CLAIMS.md`/`docs/claims.md` table maps each public claim to status, evidence ID, reproduction command, limitations and reviewer.

## 14. Security, abuse, privacy and operational threat model

### 14.1 Trust assumptions and risk tiers

Hardware isolation is a platform boundary, not permission to run arbitrary code with arbitrary authority. Treat docs, dependencies, tool output, retrieved memory and model actions as untrusted. Fly/provider/controller remain trusted components. Use only owned fixtures and safe owned endpoints for security probes; no adversarial probes of external systems.

| Tier | Inputs | Required controls and allowed outcome |
| --- | --- | --- |
| T0 OWNED_FIXTURE | Repository-owned reviewed/pinned examples, no real keys | Mandatory baseline controls, reset and safe endpoints. If strong worker isolation fails, explicitly reviewed non-hostile fixtures can still execute on the disposable Rookie under REVIEWED_FALLBACK; do not claim arbitrary-code containment. |
| T1 OWNER_APPROVED | Authenticated owner's pasted URL or seeded official quickstart after review and explicit approval of exact source/plan/dependencies, hosts, effects, oracle and budget | Mandatory baseline plus narrow external allowlist, reviewed commands/packages, bounded effects. Strong isolation preferred; if socket/privilege separation alone fails, allow reviewed paths in REVIEWED_FALLBACK, including approved scoped disposable test keys under §14.3. Unknown commands, unsafe effects, broad credentials or inability to enforce mandatory controls block the affected step. An owner click alone is not a review. |
| T2 NON_OWNER | Any non-owner-submitted URL or executable plan, including judge/visitor requests | Disabled by default. Requires full strong worker/supervisor/control isolation, external allowlist, strict review, private authenticated access and complete budget/cleanup probes. No actual test keys. If strong isolation fails, inert preview/replay only. No anonymous arbitrary execution, including if strong isolation passes. A fixed approved credential-free demo may be offered separately without accepting visitor-supplied executable content. |

**Mandatory for every executed tier:** separate Mentor and disposable Rookie, no Mentor/sibling/Studio credentials or connector grants on Rookie, externally enforced network policy and approved provider/resource/effect scope, known reset/rebuild path, bounded time/resource/process controls, authenticated private control, versioned owner policy and sanitized evidence. T1 fallback waives only the requirement for a strong *intra-Rookie* worker/supervisor/socket boundary; it does not waive any of these mandatory controls. Never execute model-discovered commands that expand the approved plan's host, effect, credential or privilege envelope without renewed review/approval.

**T01 capability decision:** record STRONG if live probes demonstrate the worker cannot access the management socket/supervisor/privileged controls; otherwise record REVIEWED_FALLBACK if baseline controls, disposable recovery, independent evidence path and externally enforced scope are qualified. In the latter mode, assume the entire Rookie (including the hands service, local control token, tasks, checkpoint metadata and run logs) can be affected by executed code. Do not assert that socket access can *only* damage checkpoints: it may also compromise availability, evidence and local services, and a raw test key may be misused at its permitted provider. Confirm no organization-wide authority or Mentor/Studio access with owned probes; keep an authenticated trusted bootstrap/rebuild path outside Rookie. Any failure of baseline containment or effect bounds is BLOCKED, not a reason to permit risky execution. Publish actual tier/mode, limitations and qualification receipts. Do not label REVIEWED_FALLBACK as strong containment.

**Owner request flow:** URL → inert preflight → review source/commands/dependencies/hosts/key scope/effects → explicit owner approval → T1. If review cannot establish an enforceable policy, remain inert. This flow preserves the headline feature without conditioning every reviewed owner or sponsor run on T2 qualification.

### 14.2 Controls and live qualification

| Threat | Control | Test / release evidence |
| --- | --- | --- |
| Malicious docs/packages | No execution on Mentor; narrow approved Rookie action; non-root where qualified; no unrestricted admin | Owned harmless fixture tries to access Mentor canary/control and fails; T2 additionally requires privilege/socket proof |
| Exfiltration and abuse | Externally applied allowlist; reviewed registry and target sandbox hosts; unknown destinations blocked; target-specific effect scope | Owned allowed/denied endpoints, DNS and raw-IP probes; never probe others |
| Management socket | Strong mode denies worker socket/supervisor access; reviewed fallback assumes all local controls may be compromised; no org/other-Sprite authority, trusted external lifecycle and evidence | Live owned permission and cross-boundary probes; if strong probe fails disable T2, retain only qualified reviewed T0/T1; run quarantine/rebuild drill and record limits |
| Prompt injection | Treat source/output as data; schema/policy validation, no model permission mutation; no secrets in prompt | Owned benign injection fixture cannot expand approved hosts or invoke admin/connector |
| SSRF | URL/redirect/DNS validation and private/internal IP blocking at every fetch; safe renderer config | Preflight rejects loopback, metadata, file URLs, rebinding/redirect fixtures |
| Unbounded shell or files | Resource caps, fixed working dir, symlink/absolute-path checks, process groups, timeout and cleanup, no dangerous privileged actions | Timeout, path escape, symlink, excessive output and process cleanup fixtures |
| Evidence forgery | Trusted Mentor records control events outside Rookie; freeze oracle, validate responses independently (e.g. externally observed web output or trusted provider read); never trust local success text/signature alone, especially in fallback; signed/hashed manifest and separate public projection | Fake success marker, modified test, missing artifact, corrupt replay fail qualification; if independent verification is not possible, mark judged/conditional or INCONCLUSIVE, never READY or verified repair |
| Secret disclosure | Scoped temporary keys (§14.3), bounded diagnostics, sanitizer, approval, no secret-bearing snapshot/export | Synthetic random canary through all storage/model/public paths; leak check and revocation receipt |
| Credential misuse | Explicit sandbox resource/effects, short TTL, least privilege, external scope/budget, no non-idempotent repeats | Unauthorized scope blocked or goal BLOCKED; actual target scope checked before run |
| Public control/IDOR | Owner auth, CSRF/origin, rate limits, separate public projection, fixed credential-free judge demo only | Cross-route access denied, public shell absent, private artifact IDs never resolve anonymously |
| Owner workspace loss | Studio separate durable ownership lock; Rookie reset never points at Studio; explicit release | Concurrent trial/watch while OWNED Studio remains intact; release/old generation rejected |
| Source-change abuse | HMAC/verified event source, timestamp/nonce, authoritative refetch, dedupe, reapproval for expanded policy | Replay rejected; repeated digest enqueues one job; unknown target rejected |
| Costs/external effects | Owner budget, no autonomous account creation/payment, explicit sandbox operations, effect ledger | Caps, duplicate-event tests, quota errors and honest BLOCKED results |
| Misleading findings | Frozen source/oracle, A/A'/B, typed uncertainty, neutral board, human review | Claim audit and clean controls; false finding blocks third-party publication |

No claim that an externally restricted Sprite has no possible side channel or that a container constitutes a VM. Record actual platform boundary probes. If a live network policy or controller credential separation fails, block external execution even for reviewed docs until fixed. Scope any unsafe action out instead of weakening the boundary.

### 14.3 Credential-gated official showcase runs

Pinecone, Box, Apify, TypeSafe or another official target may need a credential. Do not turn the sponsor board into six BLOCKED rows merely because a legitimate quickstart requires auth. The owner can explicitly approve a throwaway scoped test key for a reviewed official target. The exact provider/key scope and creation/revocation process must be verified; no assumed entitlement. Only use disposable sandbox accounts/resources owned by the owner, non-production, with minimal permitted operations, quotas and expiry. Avoid non-idempotent operations unless expressly authorized, uniquely named and safely cleaned up. No real credentials in non-owner/T2 or public judge-triggered runs. Reviewed owner-approved URLs (T1), including sponsor quickstarts, may receive explicitly approved throwaway scoped keys in either STRONG or REVIEWED_FALLBACK mode, only when mandatory boundaries and the worst permitted provider effect are acceptably bounded.

1. **Approve:** preview lists provider, auth mechanism, allowed endpoints/hosts, operation and effect, test resource, expiry, budget, and human key setup. Owner supplies key in a private protected setup flow or configures provider-approved secure injection; never in source, URL, repo, chat/model prompt, SQLite or public UI. Store only opaque reference/scope/expiry in DB.
2. **Inject:** trusted controller provides the key only to the reviewed process/run when necessary, not all jobs. Use connector-mediated auth where the real SDK supports it; if raw env injection is necessary, acknowledge the authorized code can read that key and restrict privilege, network and provider scope. Never grant a Mentor connector or broad management token. Assume raw keys are readable by all code on the Rookie in REVIEWED_FALLBACK. A disposable credential is a bounded-risk authorization, not proof it cannot be stolen: use isolated sandbox account/project, minimal resource/action scope, short TTL, provider-side quota/spend caps where available, no production/personal data, no Mentor grants, and independent revocation. Document residual risk on approval. Where a provider lacks granular scope, an isolated throwaway project/account with verifiable effect/cost bounds may suffice; otherwise block or select a credential-free/local example. Socket separation failure alone is not a reason to block an otherwise qualified T1 key. Never provide a real key to T2.
3. **Capture:** commands are recorded with placeholders; disable shell tracing and avoid echo/history. Sanitize structured output before it crosses the private boundary; replace key and common encoded variants, strip headers/tokens/URLs/credential paths, cap output, prefer allowlisted diagnostics and structured goal evidence to free-form dumps. Treat arbitrary transformed encodings as a residual risk; never promise perfect masking. Models/Jev/Pinecone/Apify receive sanitized approved data only, never raw credential-run output. Do not publish live terminal stream of a credential run.
4. **Finish:** terminate processes, record provider cleanup/authorized resource status, revoke/rotate the temporary key as applicable before public release; if revocation cannot be established, hold publication. Restore the credential-free Rookie baseline and confirm canary/expected state; in fallback quarantine/rebootstrap on any evidence of tampering or uncertain cleanup (§9.4). Checkpoint restoration does not undo provider resources or prove secure erasure. No secret-bearing checkpoint/export/Box file.
5. **Publish:** create a separately sanitized public projection; check random synthetic canaries, literal and common encoded token patterns, sensitive fields/metadata, compressed artifacts and actual report contents; manual reviewer approves. If residual risk or any secret detected, publish neutral state and safe summary only, no replay. Label redacted/omitted portions and count the credential hand-hold. Publish actual goal evidence, not key or resource IDs that are sensitive. Rotation is not a substitute for sanitization.
6. **Handoff:** replay frozen clean plan on Studio, not raw Rookie overlay; require fresh owner authorization for an authenticated operation. A local starter with placeholders is CONDITIONAL until the exact authorized goal passes. A public web preview must remain credential-free and scoped; no user-owned secret or raw provider data exposed.

These controls implement the revised T1 key policy without claiming that scope/rotation alone prevents compromise. They balance the review's request for real sponsor tests with the original evidence/security intent. An API key can be used legitimately without publishing it. If a vendor does not offer a suitable free/scoped disposable test credential, show BLOCKED with reason; do not buy access, bypass signup or use someone's credentials.

### 14.4 Retention, publication and deletion

Private evidence access is owner-scoped. Prefer sanitized data at capture, retain only bounded necessary material; do not store raw secrets or raw credential-bearing terminal recordings. Explicit approval creates separate public artifact and digest. Revocation removes public route and badge pointer, and invalidates dependent proof; external downloads or Box sharing may require owner console action. Retention windows and cleanup are documented; do not claim secure erasure from checkpoints. Rotate any exposed token immediately, revoke publication, quarantine worker and requalify before continuing. Studio owner files are never silently inspected, uploaded, checkpointed or deleted by Watch.

## 15. Evaluation, benchmarks, ablations and release gates

### 15.1 What must be proven

The entry should make a narrow, falsifiable claim: on explicitly defined first-run tasks, Day One detects and explains setup friction, independently validates candidate repairs, hands off a restored working environment, and catches subsequent comparable regressions. Measure each separately. Do not convert a successful self-authored fixture into a claim about universal real-world SDK coverage. Do not invent test counts, time saved or financial value.

### 15.2 Controlled dataset

Build four short owned, credential-free quickstarts with frozen package versions or local fixture dependencies: Python library/local computation, Node package/local computation, CLI setup, local HTTP app. Include expected source steps and deterministic oracle. Prepare a separate development set for parser fixes and prompt/threshold tuning. Commit a held-out mutation manifest before running the final eval. Use at least 20 held-out cases if feasible, including clean controls and a balanced selection of missing prerequisite, stale/wrong package or flag, omitted filename, wrong environment, wrong expected output, stateful shell dependency, unavailable auth, transient upstream simulation and false-success text. Add an unsupported/ambiguous doc and a policy-block case; both must be classified separately rather than counted as docs defects. Label artificial faults and controlled simulations. Hold out at least one quickstart family if practical to check generalization beyond trivial text edits.

### 15.3 Experiment arms and metrics

Evaluate strict execution, assisted exploration, and full verified Day One on identical controlled cases; isolate model-comparison arms as §11.6. Freeze ground truth, fixture generator, seed, oracle, profile and threshold config before held-out runs. Publish raw numerator/denominator and exclusions with reasons, not invented scores. A-case failure and B-case success must remain separate in the report.

| Measure | Definition / target |
| --- | --- |
| Clean pass | Clean cases strict objective pass / eligible clean cases |
| Detection | Mutated cases with correct observed friction / eligible mutated cases; target ≥80% |
| Localization | Correct failing step identified / relevant detected cases |
| Classification | Correct fault category / eligible classified cases; also unknown/abstention counts |
| False confirmed findings | Clean cases incorrectly publicly confirmed as docs faults / clean cases; target 0, any false alarm blocks third-party findings until fixed |
| Repair recovery | Mutated cases with objective assisted success / eligible mutations |
| Verified repair | Mutated cases with A/A' matching and clean B objective pass / eligible repair cases |
| False certification | READY/verified B cases failing independent oracle / certified cases; target 0 |
| Studio handoff | Actual independent Studio replay + smoke pass / attempted handoffs; authenticated and conditional separated |
| Portable rebuild | Fresh rebuild + goal pass / attempted rebuilds |
| Work absorbed | Actual successful setup commands, resolved guesses and reproduced repaired dead ends from trace; no hypothetical time saved |
| Model comparison | Per target/model goal pass, guesses, hand-holds, dead ends, TTHW, calls, cost; paired comparable conditions only |
| Profile contrast | Same owned missing-prerequisite fixture on Bare vs Stock, separate manifests; no universal conclusion |
| Drift detection | Confirmed controlled regressions alerted / eligible injected regressions; false alerts and reapproval counts |
| Calibration | Correct/total per Jev probability band plus missing confidence and small sample caveat |
| Timing/cost | Median/range and n for reset, TTHW, experiment, Studio preparation and verified execution; report unknown provider cost |

**Ablations:** A-only (verbatim, no model), assisted (model may recover but no clean proof), full Day One (A/A'/X/B + Studio oracle). Compare recovery and false certification; full proof may cost more, report that honestly. Add X memory on/off on repeat/variant cases and exact-match vs Pinecone top-k relevance. Bare/Stock comparison is deliberately not pooled with causal repair arms. Compare small/large using equal limits and identical goal, do not allow memory or changed dependency conditions to silently affect one side. Use held-out data only once for final metrics; tune on development set, disclose later retuning as a separate version. Include controlled Watch source change and regression test, including cosmetic change no-alert and expanded-policy reapproval. Benchmark artifacts are generated from events and versioned config; do not count a mock provider call or screenshot as live evidence.

### 15.4 Real-world showcase target policy

**Required board: all six official sponsors, two owned controls if possible.** Choose exact official quickstart URLs during qualification, not guessed routes. Record retrieval timestamp/hash, explicit goal oracle, tested profile, account prerequisites, proposed hosts/downloads, read-only or disposable sandbox effects, temporary credential policy and comparison eligibility. The original review identified credential-gated providers; actual access must be checked. Connector success is not an SDK quickstart result. Use the following target-selection contract (candidate operation, not verified URL or achieved result):

| Board row | Choose and approve a real official quickstart for | Deterministic success candidate / constraint |
| --- | --- | --- |
| Fly.io | Sprite or Fly CLI/API first operation | Authorized local/controlled Sprite operation with observable result; no unapproved provisioning/cost |
| TypeSafe AI | Jev typed question | Real documented response with expected type and valid answer shape; use scoped test credential if supported |
| Box | SDK first file/folder read or sandbox example | Authorized sandbox read or disposable approved object; expected ID/metadata/bytes; no external sharing |
| Pinecone | SDK first vector query/operation | Existing approved sandbox namespace, expected vector query response or disposable fixture; no production index mutation |
| Ollama | Documented first open-model invocation | Actual documented response/structure, model/version, local-vs-cloud stated; no unapproved large download |
| Apify | Official SDK/Actor first permitted operation | Authorized bounded sandbox result with expected fields; actor charges capped; no arbitrary scraping |
| Owned clean fixture | Short credential-free hello world | Independent local calculation or safe web response |
| Owned broken fixture | Same goal, intentionally planted docs gap | Reproduced baseline failure and clean B success; clearly labeled controlled case |

Each eligible target: run strict A, repeat where necessary and ideally twice overall, publish both run states, compare small and large on same snapshot/profile if available, publish actual artifact statuses. Use A/A' and B for a verified repair, not just two outputs from different model configurations. Real third-party repair is preferred hero if verified by Saturday, otherwise a real passing target plus owned repair fixture. Each partner row stays visible even if BLOCKED, INCONCLUSIVE or NOT_RUN; note reason and what was actually tested. No scores/rankings, no adversarial attacks on providers, no false negative finding. Rerun approved sponsor targets on submission day within budget; mark evidence timestamps/stale status for any not rerun.

### 15.5 Release gates (hard core vs qualified completion)

| Gate | Required evidence |
| --- | --- |
| G1 Eligibility | Actual Sprites and real native connector response tied to end-to-end agent run; eligible-week history |
| G2 Clean state | Ten reset canaries, actual restore/boot/manifest; qualified profile or explicit Stock fallback |
| G3 Boundary | Mandatory tier controls, network and connector denial, auth/secret and trusted rebuild probes. STRONG or qualified REVIEWED_FALLBACK recorded; T2 disabled on strong-boundary failure; approved bounded T1 keys remain eligible in fallback; no unsafe external execution or unverified success claims. |
| G4 Autonomy | Real bounded model-driven repair action, observed adaptation, trace and budget; not a scripted fake |
| G5 Counterfactual | Matching A/A', actual X, frozen B and independent pass on at least one owned controlled case; real verified repair preferred hero |
| G6 Studio | Actual dedicated Studio independent replay, smoke test and owner takeover; portable manifest; no overwrite of owner work, safe preview when supported |
| G7 Persistence | Signed nightly wake, durable watchlist, meaningful change trigger and deduped notification; actual change scenario labeled if controlled |
| G8 Six-company board and proof | Six rows and actual eligible attempts, neutral blockers, sanitized replay/repair package, commit/manifest; source/goal/profile/date visible |
| G9 Evidence integrity | No false public findings or invented calls/metrics; test-key review and leakage controls; reproducible held-out results and disclosed misses |
| G10 Usability | Owner URL approval, live/replay report, Studio claim/download, six-board path and accessible UI tested |
| G11 Qualified depth | Bare vs Stock, two brains, real Jev questions/thresholds, Apify change path, Pinecone and Box proof if claimed, badge/share card; label unavailable components and fallback |

Hard core safety, eligibility, truthful goal evidence and private/public separation cannot be waived. G6–G11 are explicit product/competition requirements with measured outcomes, not claims we can make before implementation. If account/platform access blocks a qualified feature, record actual shortfall, downgrade corresponding public claim and submit only safe achieved scope. The six rows remain P0; do not cut them from the board. Target ≥20 held-out cases, ≥80% planted gap detection, zero false confirmed findings on clean cases and zero false certification; report actual counts even if targets missed. A small sample with zero observed errors is not a universal guarantee. Do not publish third-party confirmed findings if false alarm or leak gate fails. Use remaining time for one genuine end-to-end hero, not speculative features.

### 15.6 Reproducible proof package

`/proof` displays a machine-generated result table, configuration digest, commit, evidence manifest, dates and limitations. `scripts/verify_evidence.py` checks hashes and regenerates metrics from the sanitized event ledger. `scripts/run_eval.py` runs controlled fixtures on an authorized environment with a budget; mock/local mode is labeled and never substitutes for real Sprite evidence. Include a deterministic local replay mode for judges who cannot spend credits. Its results are saved evidence, not a live provider run. A benchmark summary has raw counts, individual case outcomes, confounders and all failures. Publish review provenance and do not cherry-pick a single best arm.

## 16. Implementation, deployment and operations

### 16.1 Stack

- Mentor: Python 3.12-compatible runtime if available, FastAPI, Uvicorn, httpx, strict Pydantic models, SQLite WAL; use standard library where appropriate.
- Runner: minimal supervisor and restricted shell worker; standard library `subprocess`, process-group controls, PTY where required. Qualify actual OS privilege and sandbox tools; no claim of isolation before tests.
- Frontend: server-rendered HTML or a small bundled TypeScript client, accessible responsive layout, SSE events and a locally bundled asciicast replay player. No client-side auth secrets. Avoid a heavy frontend that delays the core demo.
- Testing: pytest for policy, parser, metrics, auth and state machine; browser end-to-end tests; real Sprite qualification scripts; frozen evaluation fixtures.
- Native connectors: documented HTTP gateway with strict timeouts and verified provider response schemas; use supported vendor clients only if compatible with gateway.

### 16.2 Deployment sequence

1. Confirm account/organization quota for three Sprites, current charges and approved provider access. No automatic payment. Provision Mentor, Rookie and Studio with distinct names/labels and restricted grants. If only two slots, disclose Studio not achieved rather than share owner workspace unsafely.
2. Qualify mandatory egress, connector denial, control auth, process cleanup, independent evidence and strong worker boundary for T2. Save owned-probe evidence, trusted bootstrap/rebuild receipts and tier decision; if only strong separation fails, allow qualified reviewed T0/T1 including scoped disposable T1 keys, disable T2. No unsafe external execution.
3. Qualify Bare rootfs/container, pinned digest, storage/reset behavior and privilege isolation. If it fails, Stock is default; capture manifest and run comparison only where supported. Create Rookie pristine checkpoint, test ten resets; Studio has its own independent clean baseline.
4. Configure Mentor's native model connector and prove real inference; confirm Ollama small/large model availability. Add Jev, Apify, Pinecone, Box as independent real roles, never give Rookie/Studio Mentor grants. Use optional Custom API control only after scoped live qualification.
5. Deploy Mentor Service, private auth and public projection; qualify signed external nightly/source-poll wake, Tasks heartbeat/expiry and actual URL wake. Implement inert preflight/approval.
6. Ship owned fixture vertical slice: frozen plan/oracle, A/A'/X/B, durable evidence, Studio replay/smoke, owner claim and portable starter. Verify Studio lock against concurrent Rookie/Watch. For web fixture qualify safe preview at actual URL.
7. Seed six official quickstarts with reviewed goals, host/effect policies and scoped temporary key approvals where required. Run strict and two-brain arms within budget; verify credential sanitization/revocation. Run controlled benchmark and Watch change test. Add badge/card and public repair package.
8. Prefer real verified third-party repair for hero by Saturday; otherwise use real pass and owned controlled repair. Review all publication, publish passes equally, rerun eligible targets on submission day. Freeze release commit, regenerate evidence, verify routes, record five-beat video, submit early.

Use the installed CLI/SDK's current help and live policy/configuration. The official checkpoint concepts support filesystem restore, but exact adapter shape, nested-runtime support, quota, services, task holds and provider endpoints need actual receipts. Do not copy checkpoints across Sprites or rely on checkpointing to roll back provider calls. No secret-bearing handoff overlay.

### 16.3 Resource and failure policy

Default to three Sprites with a daytime showcase / overnight benchmark queue; optional second Rookie requires explicit owner authorization (§9.3). Fly bills the entire month at standard rates if Free upgrades manually or automatically after the allowance is exhausted. Set a conservative stop threshold when no paid authorization exists. A suspended Sprite may still incur persistent storage or provider costs. Verify actual Fly plan/quota and current connector charges; log observed spend rather than promising free compute. Cap per-run/daily/weekly budget, Actor pages, model calls and duplicate events. No automatic payment. A failed connector does not invalidate unrelated deterministic evidence. If Ollama Cloud unavailable, use qualified managed native model fallback, identify model and missing dual-model comparison. If no native connector works, eligibility is not satisfied. If Bare cannot be qualified, use Stock honestly. If network/controller separation cannot be enforced, no external execution. If strong worker isolation alone fails, enable qualified REVIEWED_FALLBACK for reviewed T0/T1 (including bounded disposable T1 keys); disable non-owner T2 execution. If mandatory containment, effect bounds or independent evidence cannot be qualified, block the affected run or claim. Quarantine and rebuild the Rookie from trusted bootstrap on suspected tamper. Follow the three-Sprite queue and optional paid capacity policy in §9.3. If restore fails, quarantine and report INCONCLUSIVE. If Studio occupied, queue new handoff or supply portable starter; continue Rookie Watch. If temporary key missing, expired or unsuitable, BLOCKED; do not attempt unauthenticated bypass. If Box/Pinecone/Apify/Jev unavailable, apply declared fallback and omit claims. On owner revocation stop future jobs; do not delete their working Studio without explicit consent.

### 16.4 Observability and runbook

Record structured logs without secrets: state transitions, connector status/latency, worker health, reset duration, policy digest, queue length, task expiry, cost estimate, Rookie reservation and Studio generation/ownership state. Operational alerts: unexpected active reservation or Studio ownership conflict, failed baseline restore, policy drift, failed notification, evidence checksum mismatch, excessive spend, repeated model outage. Provide a small operator runbook: pause watch, cancel safely, inspect private evidence, rotate affected credentials, revoke publication, quarantine Rookie, requalify policy, restore known baseline only when safe. Keep logs separate from public proof and do not reveal internal auth configuration.

---

# Part III — Competition strategy and submission

## 17. Competitive positioning, judge alignment and internal scorecard

### 17.1 What the field already does well

The original specification and prior competitive review identified strong publicly visible entries as of 26 November. These are repository-described capabilities, not independently reproduced scores. New or private submissions are unknown. Do not copy competitors' code, demos or branding.

| Entry / category | Their strong point | Day One's required differentiation |
| --- | --- | --- |
| [Salvor](https://github.com/0xkinno/salvor) | Concrete consumer financial outcome; sleeping agents and multiple sponsors | A tangible working developer environment, measurable time to first successful operation |
| [Probate](https://github.com/harshbhx/probate) | Memorable agent lifecycle and guarded inheritance | Persistent Mentor/disposable Rookie distinction necessary to unbiased clean onboarding trials |
| [Do-Over](https://github.com/swarmdeepsea/do-over) | Checkpoint-based alternative futures | Controlled original/reproduced/patched documentation experiment and owner handoff |
| [Airlock](https://github.com/FilippoGalli001/airlock) | Strong security separation | Apply verifiable isolation to a useful executable onboarding outcome rather than security alone |
| [Scudo](https://github.com/solutiono1/scudo) | Runtime verification of untrusted code | Verification tied to user-defined onboarding goals and repeatable first-day setup |
| [Sentinel](https://github.com/Kiy-K/sentinel) | Autonomous CI repair | First-use experience across SDKs, persistent personal adoption queue and ready starter environment |
| [BuildDoctor](https://github.com/pikespeak/builddoctor-agent) | Engaging developer diagnostics | Executable first-run evidence and validated handoff, not just a report |
| [Mimic](https://github.com/clidey/mimic), [Doc Detective](https://docs.doc-detective.com/) and adjacent docs-testing tools | Documentation execution and QA already exist beyond this hackathon | Do not claim invention of docs testing. The differentiator is the integrated personal onboarding lifecycle: blind trial, verified repair, independent Studio replay, owner handoff and ongoing Watch. |

Our competition argument is not that Day One is the first tool to test documentation, nor that no competitor can match it. It is that the particular combination of personalized preparation, native Sprite lifecycle, controlled repair evidence and usable handoff serves a clear user need. A broad competitor scan is not exhaustive and is not proof of uniqueness.

### 17.2 Judge relevance without speculation or gimmicks

The official Hacksgiving page names Daniel Gafni, Carter Rabasa, Scott Johnston, Asaf Ashirov, Michael Chiang and Robert-George Crupa. The sponsor affiliations below come from the original specification and official event context. The proposed lenses are product-alignment hypotheses, not assertions about private psychology, official scoring or guaranteed preferences.

| Judge / sponsor | Demonstrate | Evidence they can inspect |
| --- | --- | --- |
| Scott Johnston / Fly.io | Persistent Mentor, repeatedly disposable Rookie and independent Studio for owner work | Live clean reset, external policy probe, durable Watch, independent Studio replay and smoke test |
| Daniel Gafni / TypeSafe AI | Narrow typed judgments that complement deterministic evidence | Real Jev output, fault hypothesis and calibration counts, explicit uncertainty |
| Carter Rabasa / Box | Usable developer artifacts and inspectable evidence | Versioned approved archive, downloadable starter and checksums |
| Asaf Ashirov / Pinecone | Relevant knowledge retrieval that helps a real repair without contaminating clean trials | Exact-match vs vector retrieval comparison, memory on/off evidence |
| Michael Chiang / Ollama | Two named open models performing comparable onboarding and actual interventions | Native model calls, paired first-run evidence and actual resulting repair, model/version and costs |
| Robert-George Crupa / Apify | Real external documentation ingestion, docs-change trigger and rigorous agent evaluation | Bounded Actor run, source snapshot, digest-triggered rerun and held-out benchmark |

Do not integrate all six merely to flatter the panel. A single excellent required connector plus a compelling platform-native workflow satisfies the core requirement; add partners as measurable contributions. The public lab must represent all six sponsors; run each official quickstart when safely authorized and label blockers, without ranking or embarrassing them. Make it useful to ordinary developers before tailoring the proof to sponsors.

### 17.3 Internal prioritization scorecard

No official weighted rubric is published in the supplied event materials. These internal weights guide build allocation, not predicted judge scores. Score only actual verified artifacts; do not turn a specification into a winning probability.

| Dimension | Weight | Evidence required |
| --- | ---: | --- |
| Sprite-native necessity | 20 | Real clean reset, separate Mentor/Rookie/Studio lifecycle, independent replay, Services/Tasks/wake |
| Immediate personal usefulness | 20 | Paste URL → prepare → work absorbed → take over real working Studio; Watch continues without touching it |
| Demo clarity and judge relevance | 20 | Five-beat demo, real hero if found, six-company board with neutral evidence, click-through safe hello world |
| Technical truth and rigor | 15 | A/A'/X/B, frozen oracle, held-out counts, comparable two-brain runs, profile and security qualifications |
| Autonomy and persistence | 10 | Actual model decisions, repair/retest, memory only in assisted lane, nightly and change-triggered Watch |
| Meaningful sponsor integration | 10 | Verified native role for each available sponsor, real calls and honest fallbacks |
| Originality and polish | 5 | Working onboarding handoff differentiates from docs QA; dated badge/share card, clear accessible owner/judge paths |

Eligibility is separately pass/fail. A competitor's public README claims are not independently measured comparisons. The six sponsor board is a strategic showcase, not an official scoring multiplier. Primary goal is one complete real hero and evidence, with breadth built around it. No prize guarantee.

## 18. Demo, launch materials and judge journey

### 18.1 The unforgettable moment

By Saturday identify a genuine reviewed official quickstart with a reproducible failure and clean verified patch, if one exists. Lead with that real finding: original instruction, actual stall, minimal patch and B success, then independently replay the successful setup on Studio and show the owner taking over (or safe web hello-world URL). Show A/A' as a **Reproduced twice** evidence badge linked to both runs rather than replaying failure twice in the video. If no genuine repair exists or the public evidence is unsafe, lead with a real successful official onboarding and use the clearly labeled controlled broken fixture for the repair segment. Never manufacture a vendor failure. Finish with the six-company board, balanced clean passes, model/profile context, dated proof and Watch. The pitch is one promise: Day One takes your first day with a new SDK for you, and hands you a machine where it already works.

### 18.2 Ninety-second video

Five beats, not eight. All timing targets are editing guidance, not measured execution speed.

| Time | Visual | Narration / message |
| --- | --- | --- |
| 0–10 s | Real developer first-day problem and goal | “It works on your machine. Does it work on a machine that has never met you?” |
| 10–25 s | Paste approved URL, actual fresh Rookie, source-linked execution | “Day One takes your first day with a new SDK for you.” |
| 25–45 s | Real stall if verified, intervention, minimal diff, reproduced-twice badge and clean B pass | “It found the missing step, reproduced the failure and proved the fix on a clean machine.” |
| 45–65 s | Studio independently prepared; work-absorbed card; take over actual terminal or click safe live hello world | “You get a machine where it already works.” |
| 65–90 s | Six-company board, balanced results, then closing brand line and live URL only | “The Rookie never learns. The Mentor never forgets. You never start from zero.” |

The report, badge, small/large comparison and Watch are discoverable on the live page, not extra video beats. Record after real implementation. Clearly label replay, speed-up, controlled fixture, private/conditional handoff and actual live actions. If no real finding, use actual passing quickstart and label the owned broken fixture in beat 3. A verified repair does not mean vendor endorsed it. Do not show raw credential-bearing live terminal. Video improves comprehension but the event says it does not formally affect score. Captions and a sound-off path required.

### 18.3 Judge-first paths

- **30 seconds:** `/` → primary hero and six named rows → one approved report → actual Studio handoff proof or safe live hello-world. No login to inspect approved evidence. The board visibly includes passes, neutral blockers and findings with timestamps.
- **3 minutes:** report → A/A'/B and repair package → `/proof` raw counts and paired model/profile evidence → `/connected` real connector receipts → badge/card.
- **Technical:** source code, qualification receipts, threat model, frozen oracle/mutation manifest, reproducible evaluation and evidence verifier. If enabled, judge-code fixed credential-free run; no public arbitrary shell or URL. A private owner takeover is not anonymously accessible. A portable starter lets judges reproduce a reviewed result without owner account access.

Every button/link must work in the released product. No invented metric, mock live status or badge from an unapproved report.

### 18.4 Submission description (draft)

> Day One takes your first day with a new SDK for you, and hands you a machine where it already works. A persistent Mentor on Fly.io Sprites remembers verified onboarding paths, a disposable Rookie tests and proves repairs from a clean baseline, and a separate Studio gives you the working environment.

Use only clauses supported by actual release evidence; if Studio is unavailable, narrow the statement to the verified starter artifact. No guarantee of universal SDK compatibility.

### 18.5 Public launch post (draft)

> Every hackathon starts with a new SDK and a quickstart nobody on the team has tried. For @flydotio Hacksgiving I built Day One: it takes your first day for you, verifies what works on a fresh Sprite, and hands you a working environment. I put the six Hacksgiving partners' quickstarts on a public first-run observatory, with measured results and honest limits. The Rookie never learns. The Mentor never forgets. You never start from zero.
>
> [Actual demo and code links]

Replace placeholders only with verified links; describe actual board coverage, genuine verified repair and measured numbers if available. Disclose blocked/unrun targets and any conditional handoff; tag @flydotio and submit a single entry under the rules. Never claim a vendor endorsed the result.

### 18.6 README order and evidence presentation

1. One-line pitch, real demo and code links; actual current status.
2. A short labeled replay of the verified repair and handoff.
3. Eligibility proof: Sprite identity, native connector and eligible-week history.
4. Architecture: Mentor, Rookie, Studio, external policy, frozen oracle and ownership lock.
5. Evidence table with actual A/A'/B, Studio handoff, six-company board, model/profile comparison and Watch results; no illustrative numbers presented as results.
6. Benchmark raw counts and reproduction, including misses.
7. Sponsor roles and verified calls, with fallbacks and availability.
8. Safety, limitations, scoped claims and local/real Sprite setup.
9. What was built during the week, license/attribution, cost and known issues.

## 19. Execution schedule and cut gates

Hacksgiving runs November 23–29, 2026. The event materials say before midnight PST November 29 (end-of-day corresponds to approximately 09:00 WAT November 30). Verify the actual submission form and submit by Sunday November 29, 20:00 WAT or earlier; do not depend on a disputed cutoff. This is an execution plan, not an estimate of guaranteed completion.

| Day | Critical deliverables | Qualification / cut decision |
| --- | --- | --- |
| Thu Nov 26 (tonight) | Confirm three Sprite slots, create Mentor/Rookie/Studio, real native model call, reset/boot/canary and egress/connector probes; attempt Bare and strong isolation qualification; choose exact six official URLs/goals and authorized test-key options | If Bare fails use Stock; if strong socket isolation alone fails qualify REVIEWED_FALLBACK for T1 including bounded test keys, disable T2, and prove trusted rebuild. If quota/connector unavailable record blocker now. Decide capacity only from actual receipts and budget approval. Begin sponsor account/credential setup in parallel. |
| Fri Nov 27 | URL preflight + approval, frozen parser/shell/oracle, A/A'/X/B, durable replay, actual Studio replay/takeover and safe web fixture, owner queue, signed Watch | Core vertical slice complete on owned clean/broken cases. Do not wait until Sunday for handoff. Start first official targets. |
| Sat Nov 28 | Complete six-company board with actual eligible runs, real temporary-key review, Jev, Apify change trigger, Pinecone/Box if qualified, two brains and Bare/Stock comparison, held-out benchmark, repair packet and badge/card | Choose real third-party verified repair as hero if genuinely available. Otherwise real passing official quickstart + owned controlled repair. Review evidence, false alarm/secret gates. Run held-out benchmark overnight Fri/Sat and Sat/Sun when a single Rookie is used; keep daytime slots for required sponsor targets and hero. |
| Sun Nov 29 | Rerun eligible six targets, publish balanced sanitized evidence, actual source/Watch/replay/Studio proof, final browser and ownership checks, five-beat video, README, public post and submission | Freeze feature work early; verify actual public routes and native calls. Submit by planned cutoff with truthful shortfalls. |

Parallel workstreams when possible: (1) platform/control/Studio and security qualification, (2) parser/oracle/repair/evaluation, (3) frontend/replay/board/badge, (4) six target approvals/connectors and evidence. Single builder follows vertical slice first and batches short targets after it works. Use §9.3 for real queue prioritization, overnight benchmark windows and optional paid second Rookie; decide by Friday after timing the initial arms, not by guessing throughput. Track per-target status and real cost daily. Do not expand to long installations or expensive model repeats if it threatens the hero. Never skip mandatory security/publication gate to meet breadth. Keep all six rows, indicate blocked/not run; if additional features slip, apply §2.7. One working release commit per day, no last-hour untested dependency or fabricated evidence.

## 20. Definition of done

Check these against actual release artifacts; a qualified shortfall must be named, not silently ticked.

- [ ] Agent runs on real Sprites, uses one recorded native connector end-to-end, eligible-week history.
- [ ] Mentor persists; Rookie real restore with ten canaries; Studio separate and independent replay proven or shortfall disclosed.
- [ ] Tier policy, external egress, connector denial, control auth, independent evidence and process cleanup qualified; STRONG or REVIEWED_FALLBACK recorded, trusted Rookie rebuild tested, unsupported tiers blocked. Demonstrate approved owner URL T1 even in qualified fallback; no T2 execution without strong isolation.
- [ ] One-Rookie queue priorities and overnight benchmark tested; optional additional Rookie only after explicit approved paid capacity; canonical profile IDs used everywhere.
- [ ] Owner pastes URL, inspects hosts/downloads/keys/effects/goal and approves a frozen target revision before execution.
- [ ] A/A'/X/B real controlled repair, comparable source/profile/oracle, independent B pass, honest unresolved outcomes.
- [ ] Real third-party verified repair hero if available; otherwise genuine official pass and labeled owned fixture.
- [ ] Studio actual deterministic smoke test and private takeover, work-absorbed card, downloadable portable starter; safe live web preview when supported; no overwrite of owned Studio.
- [ ] Six mandatory partner rows and target two controls, exact official source URLs, real authorized attempts or explicit blockers, pass/finding parity, timestamps.
- [ ] Reviewed temporary test-key showcase where needed; no raw credential in model/public evidence/portable artifact; revocation and review proof.
- [ ] Bare qualified default or explicit Stock fallback; actual profile contrast on owned case if safe; no unsupported container claims.
- [ ] Small/large independently tested per eligible target, named models and comparable conditions; missing arms visible.
- [ ] Jev exact typed questions and thresholds, confidence labels/fallback, no model-only certification.
- [ ] Nightly signed wake and docs-change trigger/poll proof; deduped actionable regression or controlled fixture notification; no Studio interference.
- [ ] Reproducible held-out counts and ablations, all misses, false alarm/leak gates; no fabricated metrics.
- [ ] Every claimed connector has real recorded evidence; six board rows distinct from integration claims.
- [ ] Approved replay, repair package, dated badge/share card, `/proof`, `/connected`, public routes and accessible owner UI tested.
- [ ] Privacy, credential, source-policy, auth and owner workspace race tests pass for claimed tiers; limitations published.
- [ ] Five-beat video with labels, README, actual links, public tagged post and submission before deadline.

No requirement may be described as passed merely because its code exists; map each to a receipt/test/run. No universal compatibility, endorsement, secure erasure, perfect confidence calibration, zero secrets everywhere or guaranteed first place.

## 21. Risks, decisions and unresolved dependencies

| Risk | Mitigation / decision |
| --- | --- |
| Resembles existing docs QA / SDK benchmarking | Lead with owner Studio handoff, verified counterfactual repair and ongoing Watch; no claim of inventing docs testing |
| Public board feels like a vendor audit, not personal agent | Primary owner queue and work absorbed; board is an evidence surface; neutral passes and blockers |
| Six partner quickstarts need unavailable access | Choose short actual official goals, arrange scoped keys early; mandatory row, honest BLOCKED/NOT_RUN reason; no substitute connector demo counted as SDK run |
| A real vendor defect is not found | Use real clean pass plus clearly labeled owned fixture; no manufactured sponsor failure |
| Source/registry drift confounds A/B | Freeze snapshots/oracle, record dependency and network differences, mark conditional if material |
| Worker sees management socket or broad host privileges | If only strong intra-Rookie separation fails, disable non-owner T2 and qualify REVIEWED_FALLBACK for reviewed T0/T1, including bounded disposable keys; assume local evidence/controls untrusted, verify externally and rebuild on tamper. Baseline cross-Sprite/network/effect boundaries remain mandatory. |
| Single Rookie queue threatens six targets or benchmark | Daytime hero/sponsor priority and overnight benchmark; estimate actual remaining wall time; optional second Rookie on approved Pay As You Go only (§9.3), never Studio overflow. Whole-month billing exposure disclosed. |
| Bare container storage survives outer restore | Qualify actual inner recreation and canaries; fallback Stock rather than unsafe privileged workaround |
| Temporary API credential leaks | Least privilege, sandbox scope, no model/raw public trace, conservative sanitization, rotate/revoke, separate review; block publication if uncertain |
| Studio quota or owner lock conflict | Three-Sprite qualification early; portable starter fallback disclosed; owner explicit release; Rookie Watch continues |
| Two model runs add cost/variance | Equal budgets, frozen source/goal, named models, order/drift recorded; missing comparison explicit; avoid broad repeated experiments before core |
| Apify change event unavailable | Signed bounded approved polling/conditional fetch; nightly full run; actual provider role labeled |
| Jev access unavailable or uncertain probabilities | Rule hypotheses and deterministic acceptance; no fabricated confidence or unreviewed docs attribution |
| Box/Pinecone fail or add no value | Local archive/exact-match fallback; show actual connector evidence only |
| Public preview becomes private workspace | Safe scoped credential-free demo only; remove/private URL before owner takeover or disallow preview |
| Misleading badge or claim | Dated profile/goal-linked approved result, STALE status on change, no endorsement/ranking |
| No prize guaranteed | Unknown private/late entrants, no official weighted rubric; optimize verified execution and honest scope |

**Decide during qualification:** actual account quota/credits, whole-month billing exposure, measured queue duration and whether owner explicitly approves paid second Rookie; supported controls and STRONG/REVIEWED_FALLBACK/BLOCKED decision; Bare rootfs/image mechanism and manifest; exact six official quickstart URLs and deterministic goal fixtures; temporary-key scope/expiry/revocation; native small/large models and Jev API adapter; notification channel and Apify polling/event path; Studio private takeover method and safe public web service; hero selection by Saturday. Save `docs/architecture.md` decisions with actual receipts. The implementation is not yet verified; these unresolved dependencies are not permission to assume success.

## 22. References and source provenance

Source-derived product basis: *Day One — PRD + TRD*, supplied by the author in this conversation, 26 November 2026. Sections 0–22 supplied the original product principles, architecture, four metrics, connector design, evaluation, schedule and competition framing. v3 also incorporates the supplied fourteen-point review and v2 counterfactual/verification work. v3.1 adds the four-point follow-up review, with scoped-key and independent-evidence safeguards. It changes scope, credential publication, Studio topology, model/profile evaluation, Watch and competition presentation; no implementation is implied. References below were carried from the earlier source research; current API details are not newly live-qualified by this document.

Official platform sources cited in the earlier specifications and carried forward (source research dated 26 November 2026; current Free-plan billing and external network-policy documentation were rechecked for v3.1; actual runtime behavior is not live-qualified):

- [R1] [Fly.io Hacksgiving 2026](https://fly.io/hacksgiving/) — rules, dates, prize categories, judges and submission requirements. No weighted rubric published on the reviewed event page.
- [R2] [Run agent-generated code on Sprites](https://fly.io/run-agent-code/) — hardware isolation, externally set network allowlists, persistent filesystem and sleep/wake concepts.
- [R3] [Sprites connectors](https://docs.fly.io/sprites/concepts/connectors) — native gateway, credential injection, deny-by-default policies, provider scopes and Custom API configuration.
- [R4] [Sprites checkpoints](https://docs.fly.io/sprites/concepts/checkpoints) — writable filesystem overlay, restore behavior, checkpoint IDs, in-Sprite checkpoint interface and retention considerations. Running processes, RAM and open connections are not checkpointed.
- [R5] [Keeping a Sprite running](https://docs.fly.io/sprites/keeping-sprites-running) — Tasks API, expiring holds, heartbeat, Service behavior and suspension semantics.
- [R6] [Sprites documentation](https://docs.sprites.dev/) — reference for current CLI, API, Service and runtime details. Exact commands and account-specific behavior must be qualified before deployment.
- [R7] [Sprites ecosystem](https://fly.io/sprites/ecosystem.md) — consult current connector catalog and actual dashboard before claiming provider availability.
- [R8] [Fly.io free plan](https://docs.fly.io/about/free-plan) — consult current terms, account allowance and actual billing rather than hardcoding a guarantee.

Competitive references are linked in §17. Repository descriptions are public self-reports and have not been independently benchmarked. Judge alignment and internal weights are strategic hypotheses, not official judging criteria. New implementation proposals, acceptance thresholds, UI designs, example JSON/YAML, internal adapter contracts and evaluation targets in this document are authoring decisions, not externally verified facts. The implementation must replace all example IDs, URLs, metrics and artifacts with observed values.

---

## 23. Review traceability and final decisions

Every review point is incorporated; qualifications are deliberate, not omissions.

| Review # | Final decision | Specification location |
| --- | --- | --- |
| 1 | Six judging companies' official quickstarts P0; eight-target board target; balanced pass/fail, explicit BLOCKED/NOT_RUN | §2, §4.7, §15.4, §20 |
| 2 | Owner-approved throwaway scoped keys for reviewed showcase; separate sanitized replay after revocation/review, never raw credential artifact | §7, §14.3, §15.4 |
| 3 | Paste URL → inert preview → host/download/key/effect approval creates policy registry revision | §4.2, §10.1, §13 |
| 4 | Concrete Jev questions, probability thresholds, rules and calibration; deterministic oracle remains decisive | §11.3–11.4, §15 |
| 5 | One promise: takes your first day with a new SDK, hands you a machine where it works | Cover, §0, §18.4 |
| 6 | Five video beats; reproduced-twice badge links to actual evidence | §18.2 |
| 7 | Verified real third-party repair hero by Saturday if found; genuine pass plus labeled owned fallback otherwise | §7, §15.4, §18.1 |
| 8 | Three risk tiers; baseline security mandatory; strong in-VM separation gates non-owner T2; reviewed T1 owner requests and bounded disposable keys remain available in qualified fallback | §8, §14.1–14.2 |
| 9 | Dedicated third Studio, replay verified setup; simple owner lock, safe public web hello-world where possible | §4.4, §8, §9.4 |
| 10 | Bare default after actual container/rootfs qualification; Stock fallback, separate profile comparison | §8.4, §15 |
| 11 | Two named open-model arms, equal limits/conditions, separate from strict A/A'/B, publish missing arms honestly | §11.6, §15 |
| 12 | Work absorbed from actual trace; commands, resolved guesses, reproduced repaired dead ends | §4.4, §5, §15.3 |
| 13 | Dated per-target README badge and share card, immutable reviewed proof link and stale status | §4.7, §13, §20 |
| 14 | Apify-based approved source polling/event and nightly Watch, digest dedupe, reapproval for new privileges | §4.6, §11.5, §13 |

### 23.1 Final four-point review (v3.1)

| Item | Resolution | Locations |
| --- | --- | --- |
| 1 — Socket qualification / owner flow / keys | Authenticated approved owner URL is T1; T2 is non-owner and disabled on strong-isolation failure. Reviewed fallback permits bounded disposable T1 credentials with explicit risk acceptance and baseline controls. Trusted external bootstrap/rebuild drill; local checkpoint and evidence cannot be assumed trustworthy. | §4.2, §8.3, §9.4, §10.1, §14, T01 |
| 2 — Serial queue / budget | Default three Sprites, daytime six-target/hero priority, overnight benchmark, whole-experiment reservation. Optional fourth Sprite only with explicit owner approval of total monthly exposure and full qualification. No automatic upgrade; never Studio overflow. | §9.3, §16.3, §19, §21, T01/T02 |
| 3 — Canonical profile | `stock-sprite-v1` is the sole stock profile ID; examples and schema agree. Reject unknown IDs. | §8.4, §10.2, §13.2 |
| 4 — Final video beat | Six-company board and closing line/URL only; proof, badge, model comparison and Watch remain on live pages. | §18.2 |

**Additional v3.1 decisions:** independent Studio replay rather than cross-Sprite copying; credentials separated from handoff; distinct strict and assisted model arms; mandatory baseline containment at every tier; no anonymous arbitrary URL execution; public proof and badges derive from approved observations only; real integration availability is an implementation qualification, not a promised entitlement. These modifications protect the central product promise and evidentiary rigor without sacrificing the review's competitive hook.

---

# Appendix A — Coding-agent execution contract

Copy into the coding agent's project context:

> Build **Day One v3.1** from this final PRD/TRD, not the older documents. The user promise is one working computer: paste an SDK URL, inspect an inert approval plan, run on a real clean Rookie, autonomously find and prove a repair through A/A'/X/B with a frozen independent oracle, replay the verified setup on the separate Studio, smoke-test it, give the owner private takeover and a portable starter, and continue Watch on Mentor/Rookie. Do not copy credential-bearing overlays or overwrite OWNED Studio. Qualify three Sprites, actual checkpoint behavior, native model connector, mandatory external network/control boundaries, strong non-owner T2 worker isolation, and Bare runtime/reset before relying on them. If only strong socket separation fails, qualify reviewed T0/T1 fallback, keep reviewed owner URL and bounded disposable T1 keys enabled, disable T2, and prove trusted Rookie rebuild and independent evidence. Use canonical `stock-sprite-v1`. Default to one Rookie, reserve daytime for sponsor/hero, benchmark overnight; a paid extra Rookie needs explicit owner-approved total budget and independent qualification. Seed all six judging companies' official quickstarts as P0, attempt each safely with scoped disposable credentials when approved, and present passes and blockers fairly. Use two named open models in separate controlled comparison lanes where available, not to alter strict baseline or grade their own patch. Implement actual Jev questions/thresholds, approved Apify docs-change polling and nightly wake, Pinecone sanitized repair memory, Box approved evidence, dated share cards and badges, and show work absorbed from actual events. No secret in model input/public artifacts; no anonymous arbitrary execution; no unapproved spending or external writes. Prefer a real third-party verified repair for the five-beat video by Saturday; otherwise real pass plus labeled owned fixture. Never fabricate calls, proof, results, screenshots, claims or official judging scores. Implement vertical slice first, then expand the mandatory board and qualified features. Commit small working increments; report actual tests, evidence paths, blockers, next task and claims that must be narrowed. Do not describe features as done until their acceptance gates are verified.

## A.1 Suggested implementation tickets, in dependency order

| Ticket | Output | Acceptance / dependency |
| --- | --- | --- |
| T01 | Three-Sprite quota/control/connector and security receipts; execution-mode and capacity decision | Actual G1–G3 probes; independently test management socket, external network, cross-Sprite/control and connector denial, key scope/revocation and trusted bootstrap/rebuild; record STRONG or qualified REVIEWED_FALLBACK (T1 allowed, T2 disabled), or BLOCKED. Bare qualification or canonical Stock fallback. Measure arm/reset duration and assess queue; no fourth Sprite without explicit paid authorization. |
| T02 | SQLite, auth, per-Rookie fenced reservation and priority queue, Studio ownership lock | Idempotency, race/private-route tests, whole-experiment reservation, daytime/overnight scheduling, default one worker and optional qualified paid second worker |
| T03 | Inert URL preflight and owner policy revision approval | SSRF/redirect/host/effect/credential scope tests, seeded six official targets |
| T04 | Stateful restricted runner and profile reset | Exit/cwd/env/cleanup, canaries and profile manifests |
| T05 | Frozen source plan and independent goal oracle | True success vs fake-success tests |
| T06 | Native model repair + Jev typed adapter | Real call, bounded actions, thresholds and fallback |
| T07 | A/A'/X/B and repair packet | Actual matching failure and verified clean B, reproducible evidence |
| T08 | Independent Studio replay/claim and portable starter | Actual smoke, generation lock, work absorbed and safe web preview where supported |
| T09 | Owner dashboard and approved public replay | Real controls, private/public separation and sanitized projection |
| T10 | Watch nightly + source change/outbox | Signed wake, change trigger, dedupe, approval expansion and alert |
| T11 | Six-company board and scoped test-key runs | Actual eligible attempts, revocation/sanitization, balanced pass/fail, neutral blockers |
| T12 | Small/large comparison, Bare vs Stock and memory ablations | Same source/goal/budgets, real models and observed profile evidence |
| T13 | Held-out evaluation, Pinecone/Box/Apify proof and badge/card | Regenerated raw counts, real connector receipts, dated approved report |
| T14 | Claim audit, actual hero selection and five-beat demo | Release gates checked, live URLs, evidence package, tagged post and submission |

## A.2 Claim ledger template

| Claim | Release status | Evidence ID/path | Reproduce / inspect | Limits / reviewer |
| --- | --- | --- | --- | --- |
| Real Sprite + native model connector | NOT_VERIFIED | TBD | Qualification and run receipt | Actual provider and model required |
| Verified repair | NOT_VERIFIED | TBD | A/A'/X/B manifest | Scope, source, goal and profile only |
| Working Studio | NOT_VERIFIED | TBD | Independent Studio smoke and owner claim | Conditional if auth missing |
| Six-company observatory | NOT_VERIFIED | TBD | Actual per-target reports | Blocked/unrun stated separately |
| Two-model/Bare/Watch proof | NOT_VERIFIED | TBD | Paired arms/profile manifest/change job | No universal claims |

**Do not measure completion by lines of code. Measure it by how many critical claims can be independently verified.**
