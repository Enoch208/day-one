# First live Fly qualification

On 29 November 2026, three temporary, organization-authenticated Fly Sprites ran the Mentor, Rookie and Studio checks. All three were Linux x86_64 with kernel `6.12.119-fly`, eight visible CPUs, a configured 8192 MB memory limit and autoscaling disabled. The initial tool inventory returned Python 3.13.17 and uv 0.13.7. The Rookie restore sampler subsequently reported Ubuntu 26.04 and CPython 3.14.4. Mentor explicitly selected its staged Python 3.12.13 interpreter.

| Role | Measured result | Scope |
| --- | --- | --- |
| Mentor | The release at `1cc75c0` passed on CPython 3.12.13. A forced service exit occurred after the API acknowledged the approved calculator request. The next service process recovered the owner session, reused the submission ID, executed once and returned 42. Retrying returned the identical receipt. | Two clean installations passed, one using an online locked dependency sync and one using 30 checksum-verified wheels offline. The initial automatic Python installation timed out. |
| Rookie | All 20 marker restores passed across two series of ten. In the second series, the runtime manifest matched before and after every restore and the same Linux boot ID persisted across all ten. The restore-to-marker times across the two series were 3.45 to 4.24 seconds. | A real Fly filesystem rollback. A fresh boot identity and full worker isolation are still open. |
| Studio | Rookie and Studio independently rendered the pinned markdown-it-py 4.3.0 quickstart. Both returned the exact expected HTML, including the trailing newline. The downloaded Studio starter reproduced the same result on the controller in isolated Python. | One upstream SDK operation, independently checked against the frozen expected output. The owner claim was qualified separately on the calculator below. |

The output SHA-256 for the Markdown render was `837697bd3f6d1e6dc9e6ea25ce2a482822e30a9a8bf2c9b6f3c167fc08e77bb4`. The private starter archive and full receipts are retained in the operator workspace. [Pinned upstream quickstart](MARKDOWN_QUICKSTART.md) · [Mentor release procedure](MENTOR_RELEASE.md)

## Budget and cleanup

The owner approved **$8 total for this qualification run**. The creation and cleanup window was 01:14:08 to 01:23:27 WAT (9 minutes 19 seconds). The final inventory returned zero running, warm or cold Sprites. The run made zero model calls and started no subscription.

A conservative full-capacity scenario for the run is **about $0.27 before tax**. It assumes all three Sprites used eight CPUs, 8.6 GB of memory and 110 GB of hot storage continuously for the entire window, rounded up from the observed limits and nominal disk size. The per-Sprite meter had yet to post usage when the test ended. The final invoice determines the actual amount. The $8 was an operator budget for these temporary resources. [Fly Sprites metering and rates](https://fly.io/sprites/#pricing)

## Reproduce on a disposable deployment

Use an exclusively held, newly created private Rookie with name `dayone-q-RUN-rookie`. Supply its original provider ID and the labels `dayone-qualification`, `run-RUN` and `role-rookie`. Checkpoint restore replaces the entire writable filesystem on that Sprite. Use a separate private Studio for the Markdown run. The commands below assume these two Sprites already exist and are covered by the operator’s budget.

```sh
uv run --locked python scripts/rookie_checkpoint.py --org "$ORG" --run-id "$RUN" \
  --sprite "dayone-q-$RUN-rookie" --expected-id "$ROOKIE_ID" --rounds 10
uv run --locked python scripts/studio_markdown_smoke.py --org "$ORG" --studio "$STUDIO" \
  --export-starter ./markdown-starter.zip
```

The Studio command checks the exact organization, private URL setting and Sprite ID before transfer. It loads the committed quickstart, verifies the two wheels against the lockfile and checks all five starter files against the digests from the qualified Markdown starter. Use `--wheelhouse DIRECTORY` to supply the two locked wheels from disk. The guest runs the starter in a new private directory and hashes each file after execution. The controller compares those hashes and the returned HTML with its frozen expectations.

With `--export-starter`, the controller rechecks the private Sprite ID after the smoke and builds a local ZIP from the matching controller files. The JSON receipt includes the source commit, Studio ID and directory, file hashes, archive path, size, SHA-256 and assembly source. The destination directory must already exist. Repeating the export reuses a byte-identical file and preserves any conflicting destination. Without the export option the smoke returns the Studio receipt only.

To replay the exported starter offline with Python 3.11 or later, extract it into a fresh directory and run the included launcher. The same launcher runs inside the private directory named in the remote receipt.

```sh
mkdir markdown-starter-replay
python3 -m zipfile -e ./markdown-starter.zip ./markdown-starter-replay
python3 -I -S ./markdown-starter-replay/run.py
```

## Open gates

The platform decision below covers owned-fixture execution. Target-specific external execution, the Bare profile, and the signed cold wake have separate qualification gates. [Connector setup and qualification](CONNECTOR_REPAIR.md)

## Ollama gateway reachability

On 29 November 2026, release `e48a68c` ran on a temporary private Mentor Sprite with CPython 3.12.13 and checksum-verified offline dependencies. The saved Ollama connection granted access to a unique Mentor label and the exact paths `/api/tags` and `/v1/chat/completions`. The model catalog returned HTTP 200. An earlier endpoint rule with a regex suffix returned HTTP 403. Fly supports exact paths and trailing wildcards. [Fly Ollama quickstart](https://fly.io/sprites/ollama/)

The two clean calculator runs reproduced the missing SDK. The one `deepseek-v4.1-flash` request through the working gateway returned HTTP 402 in 649 ms. The account showed a $0 usage credit balance, zero requests and $0 of model usage. The qualification recorded `INCONCLUSIVE`. [Ollama credit pricing](https://ollama.com/pricing)

All temporary Mentors were removed, and the connector returned to its original deny-all policy. Final Fly inventory showed zero Sprites. Across the four staging and reachability attempts, the total temporary allocation window was about 131 seconds. Applying the earlier full-capacity Fly estimate to that window gives about $0.03 before tax. The invoice determines the actual amount. [Fly Sprites pricing](https://fly.io/sprites/#pricing)

## Verified native Ollama repair

After $5 in one-time Ollama credits posted, release `b3241c6` ran on a private Mentor over the scoped Fly gateway. The catalog returned HTTP 200, and one `deepseek-v4.1-flash` inference returned HTTP 200 in 1,344 ms. The typed answer inserted `install-sdk` before `calculate`. The original arms A and A′ reproduced the missing SDK. Fresh X and B arms both returned `42`. The qualification command verified the stored dispatch and independently replayed all four arms, returning `VERIFIED_NATIVE_REPAIR` on the owned calculator.

The frozen repair packet has SHA-256 `1e44408614f6e73070cb8190311840577dfd3dcdf0b16daeb24e206b563164ac`. The operator’s loopback export client did not forward the secure session cookie on its download request. The private controller reconstructed the packet from the saved native receipt, matched the recorded digest, and rebuilt a starter ZIP that independently returned `42`. The reconstructed ZIP has SHA-256 `9cc115ee19bf6689f8b63795f81262237db541e3659e0f8570f1ec8a375fac7c`.

The funded check ran from 01:58:52 to 01:59:27 WAT. The temporary Mentor was removed and the original deny-all connector policy was restored. The final organization inventory showed zero Sprites. Estimated full-capacity Fly usage for this check was less than $0.01 before tax, separate from the prepaid Ollama credit. [Fly Sprites pricing](https://fly.io/sprites/#pricing)

## Verified live Jev judgment

On 29 November 2026, release `689c284` ran on a temporary private Linux Mentor. The funded TypeSafeAI connector allowed only the Mentor’s unique label and the exact paths `/v1/models` and `/v1/systemone`. The catalog returned HTTP 200. One `jev-1.14.0` inference returned HTTP 200 in 338 ms and reported 698 input tokens and 180 output tokens. [Fly Jev connector](https://fly.io/sprites/jev/)

| Question | Validated answer |
| --- | --- |
| Fault | `ENVIRONMENT_MISMATCH` with 0.51 class probability and 0.45 provider confidence |
| Newcomer | 0.79 probability of yes |
| Severity | 3.72 of 5 with 0.38 provider confidence |
| Success | 0.53 probability of yes |
| Human step | 0.07 probability of yes |

The policy abstained on attribution and kept `ORACLE_PASS` from the verified calculator proof. The owner API’s repeated POST and GET returned the same judgment, and a service restart returned the byte-identical qualification receipt for the same request key. The CLI verified the stored receipt and proof digests before reporting `VERIFIED_FLY_JEV_JUDGMENT`. The final qualification SHA-256 is `bfc84bf96320b2e8919845340343b570fd1f8b4bc7c6d69cb19b40fc8c83a258`. This single sampled fixture qualifies the typed adapter. Held-out calibration remains pending.

The run took about 29 seconds, from 02:16:03 to 02:16:32 WAT. The temporary Mentor was removed, the connector returned to deny-all, and the final organization inventory showed zero Sprites.

## Prepare a private Fly Studio for calculator handoff

Use a dedicated, already authorized private Sprite with the `role-studio` label. Run the controller on a trusted operator host with the authenticated Sprites CLI. Set `DAY_ONE_STUDIO_ORG`, `DAY_ONE_STUDIO_NAME` and `DAY_ONE_STUDIO_ID` before starting Day One. Use `DAY_ONE_STUDIO_PYTHON` for an absolute Python executable on the Sprite if `python3` has a different version from the frozen plan. The controller checks the Sprite instance and private URL before and after rebuild and before a claim.

The owner prepares and claims through the normal request detail. A successful build stages only the fixed calculator inputs in a fresh directory and records the observed output and file hashes. A claim returns the work directory on the private Sprite. Use the verified Fly account and the shown `sprite console` command to open it. The controller leaves the workspace intact while it is held and after explicit release. The verified starter comes from the frozen plan and receipt, so later owner edits stay out of the download.

## Verified private Fly Studio handoff

On 29 November 2026, the owner API from release `6c809ec` ran on the trusted local controller and drove a separate private Fly Studio. A fresh Linux workspace with pinned CPython 3.12.13 ran `install-sdk` and `calculate`, returning `42` against the original oracle. The receipt recorded one successful setup action, one resolved intervention and one verified dead end from the deterministic calculator repair. The unauthenticated Sprite URL redirected to Fly sign-in. The calculator is a terminal fixture.

Three concurrent claims from the authenticated test owner returned the same generation and workspace. The API rejected anonymous access, a second owner’s claim and a stale generation. The test owner ran `example.py` and edited a file through the authenticated Sprites CLI. After the controller restarted, the workspace and owner file persisted. The second owner remained blocked until explicit release. The successor generation used a fresh directory and the original file still matched.

The owner API returned byte-identical starter downloads. The three-file archive matched the Studio hashes and ran independently on the controller with output `42`. The archive SHA-256 is `1bb4d9e0af82c1f076ad03f44e851abe0ee43c980d7da23164c3c493a80cc4fc`. The successful run took about 30 seconds and used zero model calls. The temporary Studio was removed after the disposable check, leaving zero Sprites. A persistent Mentor deployment and restricted Rookie dispatch were outside this test.

## Prepare restricted Fly Rookie dispatch

Use one trusted controller for an exclusively assigned private `role-rookie` Sprite. Install the same pinned CPython 3.12 version on both hosts. On Rookie, use a root-owned installation that the restricted worker can read and execute. Write a known marker to root-owned `/var/lib/dayone-rookie/baseline`, with the directory mode `0700`. Create the baseline checkpoint while `/var/lib/dayone-rookie/used` is absent. Set the Fly network policy to the single deny rule for `*` and confirm that connector grants exclude this Sprite. [Fly network policy API](https://docs.fly.io/sprites/api/network-policy/set-network-policy)

Set `DAY_ONE_ROOKIE_ORG`, `DAY_ONE_ROOKIE_NAME`, `DAY_ONE_ROOKIE_ID`, `DAY_ONE_ROOKIE_PYTHON`, `DAY_ONE_ROOKIE_CHECKPOINT` and `DAY_ONE_ROOKIE_BASELINE_SHA256` on the controller. The runtime requires the Sprites CLI on the controller and `sudo`, `setpriv` and `libseccomp.so.2` on Rookie. Run the owned calculator through the existing approval and request endpoints. The controller checks identity, network and connector access, restores the pinned checkpoint and accepts only a result bound to the active reservation. A boundary failure terminates the dispatch without a local execution fallback.

## Verified restricted Fly Rookie

On 29 November 2026, the owner API from release `2a32420` dispatched the owned calculator baseline and all four repair arms from a trusted local controller to a disposable private Rookie. The controller restored the same pinned checkpoint before each of the five dispatches. A protected marker verified that the previous dispatch state was gone. The baseline and A/A′ reproduced the missing SDK. X and B installed the bundled SDK in fresh directories and returned `42`. Retrying the baseline or experiment returned the saved result.

The fixed interpreter was CPython 3.12.13 on x86-64 Linux. The stateful install and calculation shared the fresh workspace. The worker ran as UID 65534 with zero effective and bounding capabilities, `no_new_privs` enabled and the supervisor marker inaccessible. The worker could not create IPv4, IPv6 or Unix sockets. Each calculator observation reported a cleared process group, a five-second step limit and a 256 KiB output limit. The controller also verified private identity, deny-all Fly network policy and zero matching connector grants. A routine HTTPS probe reached HTTP 200 before the network policy and returned no HTTP response after it was applied. [Fly network policy](https://docs.fly.io/sprites/api/network-policy/get-network-policy)

The repair packet SHA-256 is `dc8e079dda6fa5e83d30d2e48cdbe35d2b84828df205f631fe8ddc46e55b2c29`. The run took 110 seconds, used zero model calls and left zero Sprites after teardown. This qualifies the fixed, credential-free calculator. The separate T01 check below verified cross-Sprite control, credential revocation and trusted rebuild.

## Verified platform boundaries and Rookie rebuild

On 29 November 2026, the trusted controller used release `e48002e` to provision private Mentor, Rookie and Studio Sprites. Peak simultaneous capacity was three. A temporary Fly token restricted by the original Rookie name prefix and a one-Sprite limit listed exactly one Sprite. Fly returned `200` for the original Rookie and `403` for Mentor, Studio and the organization connector inventory. The same token returned `403` for the replacement Rookie. The dashboard revoked the token, and a repeat API request returned `401`. The scoped credential was used only from the trusted controller. [Fly scoped-token guide](https://mcp.fly.io/)

Access to the saved Ollama connector was limited to the uniquely labeled Mentor and the `/api/tags` catalog endpoint. The catalog returned `200` on Mentor and `403` on Studio and both Rookie generations. This probe made zero model calls. The actual inference evidence for G1 is the [recorded Ollama repair](#verified-native-ollama-repair) and [live Jev judgment](#verified-live-jev-judgment). The controller restored the original deny-all Ollama policy at teardown.

The controller retired the first Rookie before provisioning a replacement. It built a new, private instance from the checksum-pinned CPython archive and a fresh checkpoint, then rechecked deny-all network policy and connector exclusion. The old-generation canary was absent from the replacement, and the Mentor and Studio files matched their original canaries. Both restricted calculator runs returned `42`. Initial bootstrap plus verified run took 63.5 and 60.7 seconds. With a checkpoint in place, restore and dispatch took 15.3 and 16.1 seconds. The 20 earlier marker restores supply G2’s reset evidence. The four disposable instances across the two generations were removed by the end of the check.

The platform profile is `stock-sprite-v1` with a pinned interpreter for the calculator. The supported capacity is one active Rookie alongside Mentor and Studio. The recorded G3 outcome authorizes the fixed, credential-free T0 fixture within the measured boundaries. T1 and T2 external execution remain `BLOCKED` pending per-target effect and credential scope and the applicable execution-tier controls. The fixed Bare profile contrast and its limits are recorded below.

## Verified Fly Watch wake and alert delivery

On 29 November 2026, release `6d00e53` ran on a temporary Mentor Sprite with a registered Fly Service and CPython 3.12.13. Only the signed wake route for the enrolled test was exposed through ingress. The owner session and Watch history stayed behind that boundary. A second temporary Sprite hosted the controlled HTTPS alert receiver.

- At 02:56 WAT, the external scheduler sent a signed nightly POST to the suspended Mentor. The request returned HTTP 200 in 960 ms. Four concurrent follow-ups shared its request ID. The same nonce returned 409, and a forged signature returned 401. One worker invocation during the WAT window ran the queued calculator and recorded `PASSED`.
- A controlled change added a placeholder host to the calculator guide. Four concurrent signed change wakes returned `AWAITING_APPROVAL` and opened one approval alert. The original run remained the only baseline. The receiver committed the alert before returning 503 on the first attempt. The second attempt carried the same idempotency key and returned the expected acknowledgement. The receiver held one durable record.
- After a controlled checkpoint restore, Fly reported Mentor as `cold`. The next signed HTTPS POST returned 200 in 726 ms and retrieved the same completed request. The Mentor process started after the request was sent. The Linux boot ID stayed the same. The shipped scheduler command then returned the same request on a second Fly-reported cold wake. The database still held one passing request, and the receiver still held one alert with two attempts.

The qualification used a one-shot external scheduler, an operator-invoked worker and an owned fixture. Recurring production scheduling and Apify remain open. Both temporary Sprites were removed after checking the persistent receipts. [Fly wake and Services behavior](https://docs.sprites.dev/working-with-sprites/) · [Watch setup](WATCH.md)


## Verified partner goals and scoped access

Five fixed partner goals passed on 29 November 2026. The Apify Python client read the expected dataset item, the Sprites SDK returned the expected calculation, the Ollama completion matched the expected JSON, the Pinecone SDK returned the exact verified source match, and the TypeSafe SDK returned the expected typed judgment. The revoked Fly test key returned HTTP 401. Four connector gateways returned HTTP 403 after grant withdrawal. Box still needs folder-scoped sandbox access. [Partner board](PARTNER_BOARD.md#live-partner-qualification)


## Bare and Stock profile contrast

On 29 November 2026, the same frozen calculator example and omitted setup step ran in fresh workspaces on one disposable Fly Rookie. Both profiles used the x86-64 Fly kernel `6.12.119-fly` and a deny-all external network policy. The example SHA-256 was `43962f4c4b29d6253c89f44233b7ebf2f1aab31f1758ffb2359ab592f26fbb1c`.

| Profile | Runtime and tools | First blocked step |
| --- | --- | --- |
| `stock-sprite-v1` | Ubuntu 26.04, dash, apt 3.2.1 and preinstalled Python 3.13.17 | The calculation started and exited 1 because `day_one_calc` was missing. The separate model comparison pinned Python 3.12.13 for both trials. |
| `bare-linux-v1` | Alpine 3.24.3 minirootfs with BusyBox 1.37.0, apk-tools 3.0.8 and the CA bundle | The same command exited 127 because the rootfs had no Python. |

The Alpine archive matched the publisher’s SHA-256 `f8e1cafba9b1b283b5d30d06f9885c8d2bc161ffe9083ade8e2e157813a53407`. The guest used unprivileged user, mount, PID and network namespaces. The tested rootfs rejected writes, the inner network contained only loopback, and the control socket was absent from the mounted filesystem. The workspace was recreated from the pinned inputs in each round. Ten Fly checkpoint restores cleared both a canary written inside the workspace and a canary written outside it. Restore and verification took 3.667–4.977 seconds. [Alpine release and checksum](https://dl-cdn.alpinelinux.org/alpine/v3.24/releases/x86_64/)

Stock remains the default. The Bare result covers the fixed profile probe and filesystem reset. Running a Python goal there requires an explicitly provisioned interpreter. General Bare dispatch needs separate runner and isolation qualification. Both temporary Sprites were removed, and the original connector policy was restored. [Live model comparison](MODEL_RECEIPTS.md#live-two-model-comparison-on-fly)
