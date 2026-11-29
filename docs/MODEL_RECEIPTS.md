# Compare recorded model repair decisions

After two separately consented native calculator experiments have finished, run the following on the controller with the request IDs. Choose the small and large labels using the model configurations selected for those runs.

```sh
uv run --locked python -m app.verifier.model_comparison --db private/fixture.sqlite3 --small-request SMALL_ID --large-request LARGE_ID
```

The command reads one SQLite snapshot. It returns the recorded model names, served model identifiers, dispatch times, typed decisions, HTTP outcomes, arm IDs and timings. A STOP decision remains an abstention. Incomplete and unavailable results retain their exclusions. Exit status 0 means the two repair decisions have comparable recorded controls, 1 means the pair was excluded, and 2 means the database or inputs could not be read.

Matching controls cover the frozen source, oracle, dependency revision, runner manifest, normalized model context, typed actions, model parameters, request limits and implementation hashes. Both receipts must come from independent closed native reservations for the same owner. New receipts include a digest over the request ID and saved proof. Older receipts may lack a served model identifier or recorded budgeting information and appear as excluded.

This comparison measures the model decision in the X repair stage after two observed failures. The report records zero blind-assisted first-run pairs and zero live-qualified pairs because local database records alone cannot establish live connector provenance. Section 11.6 requires independent blind-assisted starts and external qualification. Bare/Stock and memory-on/off comparisons also require their own experiments.

If one receipt is incomplete or malformed, the report keeps the other slot’s recorded outcome. A dispatch with no final receipt appears as `DISPATCH_WITHOUT_RECEIPT`. A verified patch requires matching A/A′ failures and complete X/B observations for its frozen operation. A stored abstention requires a STOP decision and both original arms. Historical records missing dispatch or reservation evidence stay excluded.
