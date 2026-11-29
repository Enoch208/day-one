# Compare recorded model repair decisions

After two separately consented native calculator experiments have finished, run the following on the controller with the request IDs. Choose the small and large labels using the model configurations selected for those runs.

```sh
uv run --locked python -m app.verifier.model_comparison --db private/fixture.sqlite3 --small-request SMALL_ID --large-request LARGE_ID
```

The command reads one SQLite snapshot. It returns the recorded model names, served model identifiers, dispatch times, typed decisions, HTTP outcomes, arm IDs and timings. A STOP decision remains an abstention. Incomplete and unavailable results retain their exclusions. Exit status 0 means the two repair decisions have comparable recorded controls, 1 means the pair was excluded, and 2 means the database or inputs could not be read.

Matching controls cover the frozen source, oracle, dependency revision, runner manifest, normalized model context, typed actions, model parameters, request limits and implementation hashes. Both receipts must come from independent closed native reservations for the same owner. New receipts include a digest over the request ID and saved proof. Older receipts may lack a served model identifier or recorded budgeting information and appear as excluded.

This comparison measures the model decision in the X repair stage after two observed failures. The report records zero blind-assisted first-run pairs and zero live-qualified pairs because local database records alone cannot establish live connector provenance. Section 11.6 requires independent blind-assisted starts and external qualification. The live comparison below uses independent first attempts and records each model’s own intervention.

If one receipt is incomplete or malformed, the report keeps the other slot’s recorded outcome. A dispatch with no final receipt appears as `DISPATCH_WITHOUT_RECEIPT`. A verified patch requires matching A/A′ failures and complete X/B observations for its frozen operation. A stored abstention requires a STOP decision and both original arms. Historical records missing dispatch or reservation evidence stay excluded.


## Live two-model comparison on Fly

On 29 November 2026, a private Mentor called Ollama’s live catalog and ran `gpt-oss:20b` and `gpt-oss:120b` in that family’s 20B and 120B configurations. A seeded draw selected 120B first. The same restricted Rookie restored its checkpoint before each first attempt and retry. Each trial used its own reservation and the same frozen calculator source, bundled SDK, CPython 3.12.13, empty workspace, denied egress and exact-output oracle. Only Mentor could reach the gateway. [Ollama model card](https://ollama.com/library/gpt-oss) · [Fly connector](https://fly.io/sprites/ollama/)

| Requested and served model | Initial result | Model decision | Clean retry | Gateway time | Start to verified result | Input / output tokens |
| --- | --- | --- | --- | --- | --- | --- |
| `gpt-oss:120b` | Missing SDK | Insert bundled SDK step | PASS, `42` | 0.754 s | 36.657 s | 221 / 55 |
| `gpt-oss:20b` | Missing SDK | Insert bundled SDK step | PASS, `42` | 0.948 s | 43.747 s | 221 / 57 |

A trial allowed one model call, one typed action and two executions. Both used 512 maximum output tokens, temperature 0, requested seed 408 and low reasoning effort. Receipts were eligible within a 120-second wall budget per trial. The model context used the source, permitted operations and that trial’s own missing-module diagnosis. It excluded repair history and the other trial’s response. Both used one intervention and zero human hand-holds during the trial. Each model version is the alias returned by the gateway. The pair includes one development fixture and one sample per model.

The separate memory ablation used `gpt-oss:20b` twice under the same budgets. Both fresh first attempts hit the same missing module. Without the hint, the model inserted the SDK and the clean retry returned `42` in 37.069 s from trial start. With a source-matched hint from a verified retry, the model returned STOP in 20.380 s from trial start. This produced one pass and one abstention. The hint used exact matching on the owned source. Vector retrieval awaits its own evidence.

The four calls consumed 942 input and 291 output tokens, or about $0.00019 at the published rates. The final provider charge and Fly compute bill were unavailable during verification. The former Mentor received HTTP 403 after the connector grant was withdrawn. [Ollama pricing](https://ollama.com/pricing)

The controller verified all seven distinct execution IDs and four reservation fences. It reconstructed each request digest from the frozen inputs and checked each retry against the independent `42` oracle. The source SHA-256 was `06595a12dc118b33755f3d8feea4191acaaa3fc6d375a83384c7749208110759` and the exact plan SHA-256 was `481c4ee845f3172e101f634b3e4d32cab59be609f91bfd279ab2d037e0e437c8`. Private trial receipts are retained in the operator workspace.

Recheck the saved receipts in a fresh local process with the recorded CPython patch version.

```sh
uv run --locked --python 3.12.13 python -m app.verifier.assisted_comparison "$RUN_DIR/small.json" "$RUN_DIR/large.json"
uv run --locked --python 3.12.13 python -m app.verifier.assisted_comparison "$RUN_DIR/memory-off.json" "$RUN_DIR/memory-on.json"
```
