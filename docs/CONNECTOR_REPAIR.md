# Qualify the Ollama repair connector

Run this check from a checkout on the authorized Mentor Sprite once its Fly organization, paid usage limit and Ollama connection are ready. It tests the actual gateway and the owned calculator fixture. Each experiment permits one model call. The fixture arms use fresh directories on the service host. Dedicated Rookie resets and the separate Studio Sprite have their own qualification gates.

## Prepare the service

1. In Fly's Sprites dashboard, add an Ollama connection. Store the provider key with Fly, grant access to the intended Mentor Sprite, and check reachability there. Copy the connection ID and select a model available to that Ollama account. The gateway authenticates the originating Sprite. [Ollama connector setup](https://ollama.com/blog/fly-io-sprites)
2. In the checkout on Mentor, run `uv sync --locked`. Export `DAY_ONE_OLLAMA_CONNECTION_ID` and `DAY_ONE_OLLAMA_MODEL` in the shell starting the API. The application reads these environment variables from the service process. The qualification client uses an owner credential.
3. Create a local Day One owner with `uv run python -m app.auth qualification` if needed. Save the generated credential privately. Start the API with `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`.

## Run and inspect

From a second terminal on Mentor, run the command below. It prompts for the Day One owner credential, previews the controlled incomplete guide, approves that exact revision, executes the baseline, and requests a native repair. The command prints the request ID and experiment receipt as JSON. Redirect stdout to a private file if desired.

```sh
uv run --locked python -m app.qualify_connector --request-key ollama-qualification-1
```

A successful check exits with status 0. Inspect the connector model, HTTP status, input digest, typed decision and timing. The A and A-prime arms should show the same import failure on separate runs. The X and B arms should have distinct IDs and the same patched revision, and B must pass the original output check. An abstention, denied gateway call, timeout or invalid reply leaves the experiment unresolved or inconclusive. The endpoint preserves that outcome.

Repeat the command with the same key to retrieve the saved result. If the worker stopped after reserving the model call, inspect the request before authorizing a fresh key. Another key permits another call. Use a new request when switching between the fixture rule and the native connector.

The authenticated API also accepts `{"allow_fixture_install":true,"repair_mode":"fly-ollama"}` at `POST /api/requests/{request_id}/experiment`. After a verified result, the existing handoff endpoint can independently rebuild the fixture. The local fixture mode remains the default for existing callers.
