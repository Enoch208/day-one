# Public quickstart acceptance

Checks on November 29, 2026. Times are WAT. Each result below identifies the environment and observation. A hosted staging run used the same public web Sprite, private controller and dedicated Rookie as the judging path, through a separate staging process. A local test used isolated state and doubles where indicated.

| Requirement | Evidence |
| --- | --- |
| Python and allowlisted sources | The public inspector returned HTTP 422 for an unlisted HTTPS host. The gate accepts reviewed official hosts, Read the Docs subdomains, GitHub and PyPI. An additional library documentation host requires configuration or a matching PyPI project link. Explicit shell blocks accept only supported pip setup. Local regression tests cover non-Python fences. |
| Redirects and SSRF | The existing fetcher checks DNS addresses and each redirect before fetching it. A staged preflight refused the synthetic private redirect. Resolver and HTTP redirect behavior have separate local tests. |
| Global queue and position | The web service holds one site worker lock. The controller independently grants one durable lease. The local FIFO test held the site worker, observed position 1, then released it. An isolated database on the deployed web Sprite also showed one waiting position with another job active. The 90-second run clock starts on dispatch. |
| Three per visitor per rolling hour, forty site-wide per WAT day | At 15:23:34 WAT the production endpoint returned HTTP 429 to the same visitor. An isolated web-Sprite database exercised the fourth and forty-first request. Four judging admissions are held at both the web and controller gates. An invited visitor still has the same hourly limit. Budget gates can close earlier. The live service keeps its actual counters during qualification. |
| Five-dollar budget | Each attempt checks the reported organization usage at Fly’s published compute and storage rates. The hosted judging configuration includes the full campaign from the start of November 29 WAT and reserves five cents for every controller admission, including interruptions. A hosted isolated check injected $5 and stopped before restoring a worker. Missing or partial readings prevent execution. The absolute campaign limit is 18. Fly’s aggregate usage lags activity, so the estimate and invoice are distinct. |
| Dedicated Rookie, clean checkpoint each attempt | The PyYAML, XGBoost and LunarLander hosted receipts each have two restores of v2. The two standard-library passes needed one restore each. The trusted controller checks identity, checkpoint code hashes, grants and network policy. |
| 90 seconds, 512 KiB aggregate, no stdin | Each attempt shares its run deadline and remaining byte allowance, including installation output and stderr. The controller deadline includes cold connection time. Live Rookie probes verified stdin EOF and output truncation by refusal. Local process tests exercised a deadline and a smaller byte cap. |
| PyPI-only installation and credential-free guest | Hosted boundary checks verified the two-domain egress policy, empty guest environment of credentials, absent control path, process restriction and offline example execution. Installation requires wheels and hashes each selected file. An sdist-only release was refused. |
| Reviewed code and independent comparison | The web service and controller each fetch and hash the source. The controller re-derives the plan. Local tests reject changed snapshots, nonzero exits and literal mismatches. All five acceptance pages were fetched again and their selected programs compared with the hosted receipts before this switch. |
| No-output label | XGBoost returned “ran without errors, no documented output to compare” after adding the scikit-learn extra. Its receipts carry no claim about prediction values. |
| API key, service, GUI | Local whole-page tests return a specific BLOCKED reason. Known runtime connection and credential errors stop repair. An observed display diagnostic returns BLOCKED. The selected LunarLander example actually produced the documented output. |
| Repair choices and cap | The model can add a named wheel requirement including an extra, change one method on one line, or abstain. Two repair attempts are allowed after baseline. Regressions cover rejected actions, exhaustion and output tampering. |
| FIXED and starter ZIP | A fresh successful run must match the page before FIXED. The final staged PyYAML check restored in 5.238 s and 5.869 s and showed the specific method change. Successful examples include example.py, hash-pinned requirements.txt and README.md. Standard-library starters need no wheels. |
| Privacy and memory | Public HTML, JSON, ZIP and errors use private/no-store and noindex. Only the submitting session can access its receipt and temporary download. Reviewed blocks and archives stay in memory. Durable visitor data consists of private receipts and admission accounting. Source Watch links only a qualified guide with the same source, snapshot and selected blocks. |
| Five real pages | Hosted acceptance produced PyYAML FIXED, XGBoost the no-output label, LunarLander FIXED, hashlib PASS and reprlib PASS. The generic package install was baseline setup. The LunarLander program hashes before and after installing the extra match. |
| Hostile inputs | Hosted preflight refused restricted system/network and process imports, an unbounded loop, oversized literal output, an unlisted URL and a private redirect. The Rookie separately enforced a process limit and output cap and refused a package without a wheel. These were refusals and bounded probes. No destructive fork bomb was launched. |
| Connector lifetime | Model grants are restricted to the controller identity and endpoint and cleared after the call. The Rookie’s zero-grant check runs before and after restore. Tests exercise ambiguous revocation and avoid overriding another operator’s grant. |
| Hosting, expiry, rollback and freeze | Fly runs the web site, private judging service and dedicated Rookie independently of the Mac. Judging credential expiry is December 2 at 09:15 WAT. Admission closes with enough time to finish cleanup. The release includes PyYAML 6.0.4. The previous bundle and private configuration are retained. Code freeze is November 29 at 20:00 WAT. |

[Public quickstart](https://day-one-bvetf.sprites.app/quickstart?guide=pyyaml) · [Recorded fallback](https://day-one-bvetf.sprites.app/proof/quickstarts/pyyaml) · [Claim ledger](claims.md) · [Fly rates](https://fly.io/sprites/#pricing)

## Public browser verification

On November 29 a clean Chrome session followed **Run PyYAML live** from the public home page. The site selected blocks 1, 8 and 9. The first attempt to submit at 15:23:34 WAT received HTTP 429. The same browser waited for the actual hourly slot.

| Observation | Public result |
| --- | --- |
| Run button | 15:39:34.396 WAT |
| Original attempt | Checkpoint v2 restored in 6.550 s, exit 1, TypeError from the missing Loader argument |
| Repair | One method change from yaml.load to yaml.safe_load |
| Fresh attempt | Checkpoint v2 restored in 5.147 s, exit 0, exact documented list |
| FIXED visible | 15:40:53.549 WAT, 79.153 s after Run |
| ZIP complete on the client | 15:41:05.209 WAT, 90.813 s after Run. The receipt appeared before the browser finished its extra integrity check and download. |
| Independent replay | The ZIP opened cleanly. The verified PyYAML 6.0.4 wheel installed by hash from a local wheelhouse in an offline Linux/amd64 CPython 3.12.13 container. The program reproduced the exact output digest. |
| Reopening and isolation | The original session reopened its receipt. A new browser context saw no saved runs and received HTTP 404 for the receipt and ZIP. Chrome reported zero page errors. |
| Capacity immediately afterward | 9 of 18 controller admissions remained. Four were reserved for the judging invitation and five were available publicly. The controller had no active lease and Ollama had an empty grant. |

The earlier cold-controller check observed FIXED after 41.453 s. The new run missed the 60-second presentation target. The 90-second execution deadline covers the admitted job. The browser can finish polling or downloading later. The ZIP SHA-256 was `9827fedd7aa16a826b11a830ab7612bb00fcdb37bdc7603c66f2f27eaea5c913` and the reproduced stdout SHA-256 was `e1ed08642ca84597200f3db329a8701dfad2bb6fc09781fbf9fbfdcfc43e3db2`.

## Hosted real-page receipts

| Reviewed page | Baseline exit | Final exit | Restores on the dedicated Rookie | Result |
| --- | ---: | ---: | --- | --- |
| PyYAML tutorial | 1 | 0 | 5.238 s, 5.869 s | FIXED on the acceptance candidate |
| XGBoost Get Started | 1 | 0 | 4.844 s, 5.093 s | Ran without errors, no documented output to compare |
| Gymnasium LunarLander | 1 | 0 | 5.681 s, 4.867 s | FIXED with the Box2D extra and unchanged program |
| Python hashlib | 0 | 0 | 4.532 s | PASS on the original |
| Python reprlib | 0 | 0 | 4.648 s | PASS on the original |

The last four rows are the earlier hosted rehearsals. The candidate matched their reviewed source, setup, program and expected-output digests before the switch. This reused the existing measurements and preserved judging admissions.

The staged LunarLander starter also reproduced offline on a separate Linux/amd64 Python 3.12.13 container. All seven published wheel hashes matched, the program digest matched the hosted receipt, and stdout SHA-256 was `38b740574ed9171e25645fd917edb87ba4814df71dc3e34f318014fd5f3c978f`. The container allowed the dynamic loader to map installed native extensions and had no network during installation or execution. The hashlib and reprlib downloads each reproduced the documented output offline without third-party dependencies.

## Two previously unscored guides

Before reading their outcomes, the check selected the built-in picker’s first suggestion on the official Python bisect and ipaddress pages. Neither guide appears in the frozen evaluation or the twelve-guide catalog. The extracted source was inspected before running in a fresh, offline Linux/amd64 CPython 3.12.13 container. These checks used the original blocks and no model. They measure parser coverage separately from the live Fly trials.

| Source | Selected example | Observed |
| --- | --- | --- |
| [bisect](https://docs.python.org/3/library/bisect.html) | Block 3, snapshot `cc57ca62fd55` | Both documented outputs matched. Prefixes ending at steps 9 and 12 each exited 0. |
| [ipaddress](https://docs.python.org/3/library/ipaddress.html) | Block 1, snapshot `f2e944c9bbac` | The first expression raised NameError because the example assumes the module was imported. The picker offered this block without that context. Adding an undocumented import would change the experiment. |

The pair yields one clean match and one unresolved example. It cannot estimate success on arbitrary documentation. The frozen 13/14 result keeps its original denominator.

## Operational checks

The deployed web manifest is `4f1e7dd1a786`. The hosted controller runs `17033c607f65`. The changes between those commits affect the web quota and responsive presentation. The previous web tree `f61d314b916d`, the original web config, and the PyYAML starter were present on the host during the rollback check. Actual rollback is reserved for a service fault. The operator’s recovery instructions and judging invitation are kept outside Git.

The Fly dashboard showed both judging credentials expire on December 2 at 09:15 WAT. Its organization cost explorer displayed $0.02 for November 23–29 when inspected. That is a reporting-period organization figure. The campaign usage endpoint still showed zero metered compute despite observed execution. Exact B-only infrastructure charges, model charges and the final invoice remain unverified.

At 15:57:48 WAT, a manually dispatched GitHub Actions job reached the production web Sprite and checked all twelve curated sources. All twelve matched their reviewed snapshots. The public picker displayed a fresh source-check timestamp on each row. This verifies the signed hosted path and the published result. [Production Watch job](https://github.com/Enoch208/day-one/actions/runs/46275676289)

A second manual production wake at 17:18:47 WAT reported zero fresh checks. The first wake had already covered that WAT day. A repeated delivery therefore leaves visitor capacity and the reviewed results intact. [Repeat production Watch job](https://github.com/Enoch208/day-one/actions/runs/46283268327)

The GitHub repository is private. The working release passed [GitHub Actions](https://github.com/Enoch208/day-one/actions/runs/46273121629). Public visitors can use the demo and recorded fallback without repository access.

By 18:45 WAT, GitHub had recorded two successful manual production wakes and zero schedule-triggered runs, including the launch-day verification windows. The default branch requests wakes at 02:15 and 16:53 WAT. The Mac can be off for either. Delivery time and unattended monitoring remain unverified. To confirm the first automatic wake, match a GitHub Actions run with event `schedule` to its signed wake log and the public picker’s source timestamps. If a source changes, review its new snapshot before claiming the example still works.

At 18:32:07 WAT the private controller still showed nine admissions used, zero active leases, five general slots available and four reserved judging slots. The provider usage endpoint continued to report zero metered campaign usage despite completed runs. The final Fly bill remains outstanding.

The subsequent [evening release checks](claims.md#november-29-evening--hosted-timer-and-live-pyyaml-latency) measured two public PyYAML runs below 32 seconds and confirmed that a dedicated Fly Machine can deliver signed production wakes unattended.
