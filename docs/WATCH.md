# Watch an approved calculator fixture

An owner can enroll either shipped calculator guide after approving its current revision. The private Watch records signed wakes, baseline requests, source digests and incidents in Mentor’s SQLite database. All execution uses the Rookie queue. The source-change check reads the local guide and bundled SDK.

1. Set `DAY_ONE_WATCH_SECRET` to the same high-entropy secret of at least 32 bytes on Mentor and the scheduler. Set `DAY_ONE_ORIGIN` on the scheduler to the operator-controlled Mentor origin. The default is `http://127.0.0.1:8000`. Remote origins require HTTPS.
2. Sign in through the private owner API, preflight and approve the fixture, then send `{"revision":"<approved revision>"}` to `POST /api/watch`. Keep the returned `watch_id`.
3. Send one wake from the scheduler environment. Both commands print the Mentor receipt. A fresh signed nonce identifies each invocation.

```sh
uv run python -m app.watch_wake "$WATCH_ID" nightly
uv run python -m app.watch_wake "$WATCH_ID" source_change
```

4. Run `uv run python -m app.fixture_cli --db "$DAY_ONE_DB" work` against the Mentor database during the Watch window, 02:00 until 03:00 WAT. Higher-priority eligible work runs first. An authenticated owner can inspect `GET /api/watch/{watch_id}` and follow a request ID to `GET /api/requests/{request_id}`.
5. Pause with `DELETE /api/watch/{watch_id}`. This cancels waiting Watch runs. A running fixture may finish. Posting the current approved revision to `/api/watch` enables the subscription again.

The receiver verifies HMAC-SHA256 over the timestamp, nonce, method, route path and canonical JSON body, separated by newlines. It accepts timestamps within five minutes and consumes each nonce once. Nightly and change wakes for one revision share an outstanding run. Up to two runs per WAT day and 24 accepted wakes per hour can be recorded for each watch. A changed revision requires fresh owner approval and enrollment. Source formatting alone produces a cosmetic receipt on the change path.

After a previously passing run, the same known calculator failure twice on one revision opens one private outbox item with links to the last pass and both failures. Missing-SDK diagnostics and the known incorrect answer of 21 have distinct signatures. Generic withheld output stays in the run history. A comparable passing run closes the incident. Owner approval requests are recorded separately. The test suite exercises the workflow using a controlled fixture change. The [Fly qualification record](FLY_QUALIFICATION.md#verified-fly-watch-wake-and-alert-delivery) records the measured wake and delivery results. The [documentation Watch guide](URL_WATCH.md) covers opt-in source checks for approved URLs.

## Deliver alerts to an owner-controlled webhook

Set these variables on Mentor to enable delivery for one owner. Leave all three empty to keep alerts in the private Watch views.

| Variable | Value |
| --- | --- |
| `DAY_ONE_WATCH_ALERT_OWNER` | The ID used when creating the owner |
| `DAY_ONE_WATCH_ALERT_URL` | The fixed HTTPS receipt endpoint controlled by the owner |
| `DAY_ONE_WATCH_ALERT_TOKEN` | A separate high-entropy bearer token with at least 32 characters |

Mentor posts an alert's `collection`, `watch_id`, `alert_id`, `kind` and `delivery_id`. The receiver can use those identifiers to tell the owner which private Watch view needs attention. The alert evidence stays with Mentor. The receiver authenticates the bearer token, durably deduplicates by the `Idempotency-Key` header and returns a 2xx with the matching `X-Day-One-Delivery-ID` header after recording the notification. It returns the same acknowledgement for a key it has already recorded.

Mentor records `delivered_at` as a Unix timestamp after it receives that acknowledgement. An unacknowledged attempt retains the same ID and backs off between retries. A process interruption releases the delivery lease after 60 seconds. Pending delivery resumes when the service is running. The receiver's idempotency is required to handle a delivery saved just before the acknowledgement is lost.
