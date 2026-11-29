# Monitor an approved documentation URL

After signing in, preflight and approve the URL. Save the **approval revision** returned by `POST /api/approvals`. Use the Watch control on its private request page, or send that digest as `{"revision":"…"}` to `POST /api/url-watch`. Enrollment binds the owner, source URL, approved review and reviewed redirect hosts. The response includes the watch ID. [URL approval guide](URL_PREFLIGHT.md)

Configure the trusted scheduler with `DAY_ONE_ORIGIN` and the same `DAY_ONE_WATCH_SECRET` as Mentor. To request a check, run

```sh
uv run --locked python -m app.watch_wake "$WATCH_ID" source_change --url-watch
```

The wake authenticates the exact route, timestamp, nonce and body. The fetcher reads robots rules and approved HTTPS documentation, with the same redirect, content, size and timeout limits as preflight. Each watch accepts up to 24 signed wakes per hour. Ordinary checks within five minutes coalesce. Outbound attempts are limited to four per watch per WAT day and twelve per owner per rolling hour. A new explicit enrollment or pause supersedes an in-flight response.

If the controller stops during a fetch, the owner can inspect its receipt after restarting. A fetch has a 60-second reservation. A fresh signed wake can retry an expired fetch once on the same enrolled revision, even inside the five-minute interval. The private history links the retry to the original event with `retry_of`. Both attempts count toward the network limits. If the retry also stops, the next attempt waits for the regular interval. An old response arriving after expiry, pause or replacement cannot overwrite a newer review or a completed receipt.

Inspect `GET /api/url-watch/{id}` for recent receipts and private alerts. `UNCHANGED` confirms the same bytes, media type and route. `COSMETIC` covers UTF-8 BOM or CRLF normalization on the same route. An accepted material change stores a new version in the owner's review history, records `AWAITING_APPROVAL`, and identifies changes in examples, hosts or credential names. Further wakes hold until the owner reviews and enrolls the current approval. An unapproved redirect produces `REDIRECT_REVIEW_REQUIRED` and stops at the existing boundary.

To review the candidate, inspect `GET /api/url-watch/{id}/review` and its source at `GET /api/preflights/{review_id}/source`. Send the confirmed `review_id` and source `revision` to `POST /api/approvals`, then enroll the resulting approval revision. A new candidate starts with the previously approved execution hosts and effects. Temporary credential metadata requires a fresh explicit preflight. The monitor stores review candidates and executes zero examples. Its alerts remain private by default. An operator can enable [owner-scoped webhook delivery](WATCH.md#deliver-alerts-to-an-owner-controlled-webhook).

Pause with `DELETE /api/url-watch/{id}`. Already-started reads may finish within their timeout. A paused or superseded generation cannot change the review head. The check uses the built-in documentation fetcher. The [Fly Watch qualification](FLY_QUALIFICATION.md#verified-fly-watch-wake-and-alert-delivery) uses the owned calculator. The Apify transport awaits qualification.
