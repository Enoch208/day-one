# Monitor an approved documentation URL

After signing in, preflight and approve the URL. Save the **approval revision** returned by `POST /api/approvals`. Use the Watch control on its private request page, or send that digest as `{"revision":"…"}` to `POST /api/url-watch`. Enrollment binds the owner, source URL, approved review and reviewed redirect hosts. The response includes the watch ID. [URL approval guide](URL_PREFLIGHT.md)

Configure the trusted scheduler with `DAY_ONE_ORIGIN` and the same `DAY_ONE_WATCH_SECRET` as Mentor. To request a check, run

```sh
uv run --locked python -m app.watch_wake "$WATCH_ID" source_change --url-watch
```

The wake authenticates the exact route, timestamp, nonce and body. The default fetcher reads robots rules and approved HTTPS documentation with the same redirect, content, size and timeout limits as preflight. Each watch accepts up to 24 signed wakes per hour. Ordinary checks within five minutes coalesce. Outbound attempts are limited to four per watch per WAT day and twelve per owner per rolling hour. A new explicit enrollment or pause supersedes an in-flight response.

If the controller stops during a fetch, the owner can inspect its receipt after restarting. A fetch has a 60-second reservation. A fresh signed wake can retry an expired fetch once on the same enrolled revision, even inside the five-minute interval. The private history links the retry to the original event with `retry_of`. Both attempts count toward the network limits. If the retry also stops, the next attempt waits for the regular interval. An old response arriving after expiry, pause or replacement cannot overwrite a newer review or a completed receipt.

Inspect `GET /api/url-watch/{id}` for recent receipts and private alerts. `UNCHANGED` confirms the same bytes, media type and route. `COSMETIC` covers UTF-8 BOM or CRLF normalization on the same route. An accepted material change stores a new version in the owner's review history, records `AWAITING_APPROVAL`, and identifies changes in examples, hosts or credential names. Further wakes hold until the owner reviews and enrolls the current approval. An unapproved redirect produces `REDIRECT_REVIEW_REQUIRED` and stops at the existing boundary.

To review the candidate, inspect `GET /api/url-watch/{id}/review` and its source at `GET /api/preflights/{review_id}/source`. Send the confirmed `review_id` and source `revision` to `POST /api/approvals`, then enroll the resulting approval revision. A new candidate starts with the previously approved execution hosts and effects. Temporary credential metadata requires a fresh explicit preflight. The monitor stores review candidates and executes zero examples. Its alerts remain private by default. An operator can enable [owner-scoped webhook delivery](WATCH.md#deliver-alerts-to-an-owner-controlled-webhook).

Pause with `DELETE /api/url-watch/{id}`. Already-started reads may finish within their timeout. A paused or superseded generation cannot change the review head. The earlier [Fly Watch qualification](FLY_QUALIFICATION.md#verified-fly-watch-wake-and-alert-delivery) used the owned calculator.

## Use an approved Apify dataset

Grant only the trusted Mentor access to a Fly Custom API connection for `https://api.apify.com`. Keep the dataset-scoped read key in Fly and allow just `/v2/datasets/{dataset_id}/items`. Use one restricted dataset for the approved source. Its writer appends a Markdown snapshot with the exact canonical source URL in `url` and its text in `markdown`. [Fly connector setup](https://fly.io/docs/sprites/concepts/connectors/) · [Apify dataset items](https://docs.apify.com/api/v2/dataset-items-get)

Configure one owner and source binding on Mentor through `DAY_ONE_APIFY_WATCH_OWNER`, `DAY_ONE_APIFY_WATCH_URL`, `DAY_ONE_APIFY_WATCH_CONNECTION_ID` and `DAY_ONE_APIFY_WATCH_DATASET_ID`. The authenticated owner enrolls that source with `{"revision":"…","transport":"apify"}` at `POST /api/url-watch`. Subsequent enrollments that omit `transport` keep the existing binding. A changed binding requires an explicit Apify enrollment, and `"transport":"direct"` selects the built-in fetcher.

Send the same signed `source_change` wake. Apify polling reads one latest item over the pinned gateway path, with an 18-second deadline and a 2 MiB response limit. Redirects, unexpected URLs and malformed snapshots produce `FETCH_FAILED`. A missing or changed configuration produces `APIFY_UNAVAILABLE`. The selected transport appears in the private Watch history. The monitor’s only provider operation is a dataset read. Candidate examples remain subject to owner approval.

### Live Fly qualification

On 29 November 2026, a scheduler outside Fly sent signed HTTP wakes over a private tunnel to a temporary Fly Mentor. The scoped gateway read two synthetic Markdown revisions from a restricted Apify dataset. The first wake returned `UNCHANGED` and a second wake inside the normal cooldown returned `COALESCED`. An unsigned request returned HTTP 401. Reusing the first nonce returned HTTP 409 both before and after a Mentor restart.

After the normal five-minute cooldown, four concurrent wakes produced one new review in `AWAITING_APPROVAL` and one private alert. A later wake held for approval. The persisted ledger counted two reviews including the baseline, one alert and zero execution requests. After the owner approved the second revision and the Fly grant was withdrawn, the gateway returned HTTP 403 and the next wake recorded `FETCH_FAILED`. The temporary connector and Mentor were removed.

The two Markdown digests were `4cb430e4fe19436d288d2565334b7ab92caa78f00834e81a977a186c1de697d1` and `51f7a7d475459c4dd83e6c799215e48f4ffc8af362153c26c25dee02b374aac2`. This qualification used a one-shot scheduler run and synthetic dataset updates.
