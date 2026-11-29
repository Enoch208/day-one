# Held-out evaluation on Fly

On 29 November 2026, commit `1ef9901` ran the frozen [23-case suite](../eval/heldout/suite.json) on a disposable private Fly Mentor with Linux, CPython 3.12.13 and Node 24.22.1. The four owned fixture families cover a Python library, a Node module, a shell CLI and a loopback HTTP app. Cases used new workspaces for the original, reproduction, assisted retry, verification and independent replay whenever those arms were eligible. The operator harness used fixed local operations and an exact-output oracle. Repairs came from bounded rules and Jev scored observations separately.

The frozen suite digest was `3eb0582549d05154a8142a555fca56754b13a9e5f82303ce78670cab130a83d4`. The private controller verified 75 distinct arm IDs, matched the Jev request digests against the frozen questions and sanitized observations, and regenerated the same report from the sealed receipts.

## Measured counts

| Check | Result |
| --- | --- |
| Clean passes | 4 / 4 |
| Planted defects detected and reproduced | 13 / 14 |
| Defects localized among reproduced defects | 13 / 13 |
| Correct rule classification | 13 / 14 planted defects |
| Assisted recoveries | 13 / 14 |
| Verified recoveries with independent replay | 13 / 14 |
| False certifications | 0 / 13 independently replayed certifications |
| Clean cases proposed for docs-fault review | 0 / 4 |

The Python wrong-result case exited zero and returned `21` against the oracle’s expected `42`. The oracle rejected it and the rule abstained on cause. That case accounts for the miss in detection, classification and recovery. Five other cases remain outside the planted-docs denominator. The harness rejected false-success text, distinguished simulated HTTP 401 and 503, and blocked the ambiguous and external operations before dispatch.

## Jev calibration

`jev-1.14.0` accepted 15 of 21 eligible observations. Six HTTP 200 replies failed the typed-response validator and are excluded from the probability bins. Two policy-gated cases made zero provider calls. Among the 19 nonclean cases, 11 returned a typed fault answer and eight were unscored.

| Top fault probability | Correct / scored |
| --- | --- |
| Below 0.50 | 4 / 8 |
| 0.50 to below 0.85 | 1 / 2 |
| 0.85 or above | 1 / 1 |

The thresholds and bins were frozen before the run. These counts describe this synthetic suite. The scoped Fly grant was withdrawn, the same inference route then returned 403, and the temporary Mentor was removed. [Prior Jev qualification](FLY_QUALIFICATION.md#verified-live-jev-judgment)

## Dated evidence and provider access

A synthetic owner approved the reviewed calculator projection through the normal API. The resulting badge and share card both displayed the run date and verified-repair status. Both returned HTTP 404 after revocation. The full held-out ledger stayed private. The case receipts and header were copied to a local archive and checked against all 24 files.

| Provider | Qualification | Measured fallback |
| --- | --- | --- |
| Apify | Signed Fly Watch read a restricted Apify dataset and recorded one new review and one alert for a synthetic source change. | A signed source-only wake fetched the approved public Ollama quickstart through the built-in fetcher and matched its preflight digest. [Live Apify Watch](URL_WATCH.md#live-fly-qualification) |
| Pinecone | The SDK wrote two synthetic records through Fly and returned the one verified source match at score 1.0. The unrelated digest and empty namespace returned zero matches. | The T12 memory run used an exact-source match against a verified repair. [T12 memory result](MODEL_RECEIPTS.md#live-two-model-comparison-on-fly) · [Live Pinecone qualification](PARTNER_BOARD.md#pinecone-sandbox-qualification) |
| Box | The SDK read approved folder metadata on Fly. Separate scoped upload and download requests matched the frozen synthetic evidence file byte for byte. | The local archive matched every source receipt byte for byte. [Live Box qualification](PARTNER_BOARD.md#box-sandbox-qualification) |

T13 passed with the sealed holdout recount, dated badge and share card, and live Fly receipts for Apify, Pinecone and Box.

## Recount the sealed run

```sh
uv run --locked python -m app.verifier.holdout report "$RUN_DIR/receipts" \
  --expect-sha256 49655626e84801bd991720aeea955d55d7f3286f4d3b4e6cec538c7041f37c82
```

The `report` command reads the existing receipts and checks the ledger digest. A missing case stays in the eligible denominator. Use a separate development set for changes to the rule, thresholds or cases.

## Separate wrong-output evaluation

On November 29 the local macOS run used markdown-it-py 4.3.0. Three authored input/output examples discriminate among enabling emphasis, headings, and code spans. Each candidate changes one parser setting. Only a unique candidate matching all development outputs proceeds. The verifier then uses every example in the corresponding three sections of CommonMark 0.31.2. A separate Python process repeats all 172 comparisons. The source suite digest fixes the examples and expected HTML before candidate selection. [CommonMark specification by John MacFarlane](https://spec.commonmark.org/0.31.2/) · [Scenario records](../targets/hero/markdown-profile-check.json)

| Starting configuration | Result |
| --- | --- |
| Standard settings | Matched all 172 upstream outputs |
| Emphasis disabled | Recovered, 172/172 outputs matched twice |
| Headings disabled | Recovered, 172/172 outputs matched twice |
| Code spans disabled | Recovered, 172/172 outputs matched twice |
| Emphasis and headings disabled together | Abstained after all three single edits failed development checks |

This evaluates controlled configuration errors on one real SDK. The three faults were introduced for evaluation. The original Fly suite and its unresolved Python case remain recorded above.

```sh
curl -fsS https://spec.commonmark.org/0.31.2/spec.json -o /tmp/commonmark-0.31.2.json
uv run --locked python -m app.verifier.output_repair --spec /tmp/commonmark-0.31.2.json
```

### All 652 CommonMark examples

A second run verified the same candidates against all 26 published sections. The standard renderer and each selected one-rule change matched 649 of 652 expected HTML strings. Examples 218, 239 and 240 expect a newline between the opening and closing tags of an empty blockquote. The pinned SDK omits it. The exact-output oracle abstained for all five scenarios. For the double fault, none of the candidates passed development checks. [Full results](../targets/hero/markdown-conformance.json)

Add `--all-sections` to the command above to regenerate this record. The three-section evaluation remains available separately.

## Retesting the original missed case

The local follow-up reproduced the exit-zero, output-21 mismatch in the frozen Python case. A bounded command edit removed the optional `legacy` argument, with the program, SDK and input file held fixed. The selection checks used 21 and 5. Fresh workspaces verified six additional inputs (−9, 0, 1, 13, 32 and 101) and repeated the results independently. The original case subsequently returned its required 42. This is a retrospective regression check informed by the published miss. [Recorded witnesses](../targets/hero/python-wrong-result-regression.json)

Run `uv run --locked python -m app.verifier.wrong_result_regression` to reproduce the local record. The original sealed evaluation still measures 13/14.
