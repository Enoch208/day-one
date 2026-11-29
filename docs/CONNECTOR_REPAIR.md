# Qualify the Ollama repair connector

Run this check from a checkout on the authorized Mentor Sprite once its Fly organization, paid usage limit and Ollama connection are ready. It tests the actual gateway and the owned calculator fixture. Each experiment permits one model call. The fixture arms use fresh directories on the service host. Dedicated Rookie resets and the separate Studio Sprite have their own qualification gates.

## Prepare the service

Before provisioning Mentor, check the selected organization from the operator checkout.

```sh
uv run --locked python scripts/connector_readiness.py --org "$FLY_ORG"
```

The command reads Fly's connector inventory and reports the number of Ollama connections. Exit 0 means one is configured. Exit 1 means none or several were found. Exit 2 indicates that the inventory could not be read. With several connections, identify the intended one in the dashboard. Inference access is tested on the authorized Mentor. [Fly connector inventory](https://docs.fly.io/sprites/api/connectors/list-connectors)

1. In Fly's Sprites dashboard, add an Ollama connection. Store the provider key with Fly, grant access to the intended Mentor Sprite, and check reachability there. Copy the connection ID and select a model available to that Ollama account. The gateway authenticates the originating Sprite. [Ollama connector setup](https://ollama.com/blog/fly-io-sprites)
2. In the checkout on Mentor, run `uv sync --locked`. Export `DAY_ONE_OLLAMA_CONNECTION_ID` and `DAY_ONE_OLLAMA_MODEL` in the shell starting the API. The application reads these environment variables from the service process. The qualification client uses an owner credential.
3. Create a local Day One owner with `uv run python -m app.auth qualification` if needed. Save the generated credential privately. Start the API with `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`.

## Run and inspect

From a second terminal on Mentor, use the same database as the API (`DAY_ONE_DB` or `--db PATH`). The command prompts for the Day One owner credential, previews the controlled incomplete guide, approves that exact revision, checks the baseline and requests a native repair if needed. Its JSON result includes the request ID and qualification verdict. Redirect stdout to a private file if desired.

```sh
uv run --locked python -m app.qualify_connector --request-key ollama-qualification-1
```

A successful check exits with status 0 after matching the returned native receipt against the stored dispatch, reservations, frozen input and typed patch, then independently replaying the repair packet. A and A-prime must reproduce the missing SDK. X and B must pass the original output check. The command prints an inconclusive qualification when required evidence is absent. Inspect the experiment receipt for an abstention, denied call or invalid reply.

Repeat the command with the same key to retrieve the saved result. If the worker stopped after reserving the model call, inspect the request before authorizing a fresh key. Another key permits another call. Use a new request when switching between the fixture rule and the native connector.

An HTTP 200 from `/api/tags` establishes gateway reachability. An inference HTTP 402 indicates a funding problem when the account has a zero usage credit balance. After adding credits, rerun with a fresh request key because the prior result is saved. Use exact endpoint paths for a narrow policy. [Recorded Fly check](FLY_QUALIFICATION.md#ollama-gateway-reachability) · [Fly connector access](https://fly.io/sprites/ollama/)

The funded Mentor check verified a live `deepseek-v4.1-flash` repair on 29 November. If an operator script downloads artifacts from loopback HTTP, forward the returned session cookie explicitly as the qualification command does. The cookie keeps its Secure attribute for browser sessions. [Native repair evidence](FLY_QUALIFICATION.md#verified-native-ollama-repair)

The authenticated API also accepts `{"allow_fixture_install":true,"repair_mode":"fly-ollama"}` at `POST /api/requests/{request_id}/experiment`. After a verified result, the existing handoff endpoint can independently rebuild the fixture. The local fixture mode remains the default for existing callers.

## Qualify Jev through Fly

Add a TypeSafeAI connector in the Fly dashboard using a key from the funded TypeSafe organization. Grant the private Linux Mentor a unique Sprite label and allow the exact paths `/v1/models` and `/v1/systemone`. Export `DAY_ONE_JEV_CONNECTION_ID` before starting the loopback Mentor API. Fly adds the provider credential at its gateway. [Fly Jev connector setup](https://fly.io/sprites/jev/)

Run the qualification from the same private Mentor release and SQLite database as the API. The command reproduces the incomplete calculator guide, obtains a fresh deterministic repair trace and requests one Jev assessment through the owner API. It verifies the stored receipt, all five applicable Linux questions and the existing deterministic oracle. Repeating the command with the same request key reuses the saved result. A fresh key permits another call.

```sh
uv run --locked python -m app.qualify_jev --request-key jev-qualification-1 --allow-jev-call
```

The optional `--db` path must refer to the service database. `VERIFIED_FLY_JEV_JUDGMENT` marks a successful typed receipt. If the credential or service is unavailable, the local rule remains unscored and the qualification records `INCONCLUSIVE`. HTTP 402 requires funding before retrying under a fresh request key. [TypeSafe payment status](https://help.typesafe.ai/articles/5505198974-what-s-a-402-error-and-how-can-i-add-more-credits)

The 29 November check accepted five typed answers and recovered the same judgment after a Mentor restart. [Live Jev evidence](FLY_QUALIFICATION.md#verified-live-jev-judgment)
