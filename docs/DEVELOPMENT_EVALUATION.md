# Calculator development evaluation

From the repository root, run the following command with a new private directory.

```sh
uv run --locked python -m app.verifier.evaluation run private/calculator-eval-01
```

The command signs into an isolated local instance of the owner API for each guide, requests the baseline and fixture-mode experiment, and reads the unscored rule judgment. It independently replays a verified patch and requests a Studio smoke test for eligible cases. Both the calculator and Studio use disposable local workspaces. The suite has one clean guide and one deliberately missing prerequisite in the same development family. Held-out cases and provider receipts are reported separately.

The directory retains the frozen suite configuration, source revisions and private observations for each case. Each file has a SHA-256 checksum. Save the reported `ledger_sha256` with the run record. To regenerate the counts and check the evidence against that digest, run the following with its actual value.

```sh
uv run --locked python -m app.verifier.evaluation report private/calculator-eval-01 --expect-sha256 DIGEST
```

The report lists both cases, their strict and assisted outcomes, the result of independent verification, and the numerator and denominator for each metric. A missing case stays in the eligible denominator. A certified case without a conclusive independent replay is counted separately. A recorded independent oracle failure counts as a false certification. The measured arm times describe this host and run.

The local fixture rule provides the assisted repair in this suite. Separate live results cover [small and large models](MODEL_RECEIPTS.md#live-two-model-comparison-on-fly) and [Bare and Stock](FLY_QUALIFICATION.md#bare-and-stock-profile-contrast). The [frozen held-out evaluation](HELD_OUT_EVALUATION.md) records the four fixture families, false-certification count and live Jev calibration. The three remaining provider receipts are tracked there.
