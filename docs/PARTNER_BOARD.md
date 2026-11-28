# Six-partner evidence board

Sign in and call `GET /api/board` to inspect the six official SDK goals for the current owner. Reading the board uses saved evidence and performs no network requests. Each row contains the seed URL and goal, latest saved source hash and fetch time, current approval status, count of blocked requests and the latest blocked receipt. Follow a row’s `request_id` through the private request API.

| Next action | What the row needs |
| --- | --- |
| `PREFLIGHT_SOURCE` | Send the seed ID to the preflight API to fetch and freeze the official source. |
| `PREFLIGHT_OFFICIAL_GOAL` | Preflight the seed ID with its registered goal. The latest review used this URL for a different goal. |
| `REVIEW_APPROVAL` | Review the latest snapshot and approve a bounded policy. |
| `RENEW_SCOPE` | Review and approve a fresh expiry for the sandbox scope before another submission. |
| `RECORD_REQUEST` | Submit the current approval revision with an idempotency key to record the request and its execution status. |
| `QUALIFY_RUNNER_AND_GOAL` | Complete the row’s Rookie and goal-check prerequisites, then obtain a measured execution receipt. |

Historical blocked receipts remain inspectable when a source or approval changes. The totals count fetched sources, active approvals, recorded blocked requests and SDK goals with execution proof separately. The current external adapter records blocked requests. Native connector calls, calculator results and documentation snapshots do not establish an official SDK result.

## Sharing an owned fixture result

An explicitly published calculator replay at `/r/{slug}` has a README badge at `/r/{slug}/badge.svg` and a standalone share card at `/r/{slug}/card.svg`. Both display the measured baseline, profile and date. A verified repair gets an additional label while the original failing baseline stays visible. Use the public replay as the destination when embedding an image. Replacing or revoking the publication removes its old images from the server. These images describe the owned fixture only.
