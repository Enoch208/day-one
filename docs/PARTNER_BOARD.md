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

Historical blocked receipts remain inspectable when a source or approval changes. The totals count fetched sources, active approvals, recorded blocked requests and SDK goals with execution proof separately. The current external adapter records blocked requests. The dated live qualification reports measured results for the registered goals. Your own source reviews, approvals and requests appear in the same rows.

## Live partner qualification

On 29 November 2026, Day One fetched and hashed all six official quickstarts. All six goals passed on disposable private Fly Sprites. The [board evidence](../targets/partner_evidence.json) records the source hashes, goal digests and sanitized revocation statuses.

| Partner | Result | Observation |
| --- | --- | --- |
| Apify | PASS | The Apify Python client 3.5.1 returned the expected synthetic item through a Fly Custom API connector. The former recipient received HTTP 403 after the grant was withdrawn. [Sandbox qualification](#apify-sandbox-qualification) |
| Box | PASS | The Python SDK read the expected folder metadata. A separate upload and download round trip matched all 75 bytes of the synthetic receipt. [Box sandbox qualification](#box-sandbox-qualification) |
| Fly.io | PASS | Sprites Python SDK 0.7.2 ran the fixed calculation and returned `42`. The temporary key matched one Sprite and had a 20-minute expiry. Revocation returned HTTP 401 on the same Sprite while the trusted controller could still read it. [Fly Python SDK](https://github.com/superfly/sprites-py) |
| Ollama | PASS | One `deepseek-v4.1-flash` call used the quickstart’s Chat Completions route through the Fly gateway. The returned JSON matched the frozen schema and contained the expected integer `42`. The former recipient received HTTP 403 after the grant was removed. [Ollama quickstart](https://docs.ollama.com/quickstart) |
| Pinecone | PASS | The Python SDK wrote two synthetic records and returned one exact verified source match at score 1.0. The unrelated digest and the empty namespace both returned zero matches. [Pinecone sandbox qualification](#pinecone-sandbox-qualification) |
| TypeSafe AI | PASS | TypeSafe Python SDK 0.7.6 returned a typed probability of 0.96 for the billing question on a synthetic ticket, above the frozen threshold of 0.80. The former recipient received HTTP 403 after the grant was removed. [TypeSafe Python SDK quickstart](https://docs.typesafe.ai/sdk/python) |

The initial scoped Fly create attempt returned 403 because it included label creation. The trusted controller then provisioned and labeled the disposable target. The scoped key listed that one Sprite, ran the calculation and received 403 on the peer Sprite and the organization connector endpoint. The controller used the key outside the guest and revoked both disposable test keys through Fly’s dashboard. [Fly token revocation](https://fly.io/changelog/easier-sprites-token-revocation/)

Each connector grant named one private Sprite by its unique label and allowed only the catalog and the required inference endpoint. Fly’s outbound policy allowed the gateway host and blocked the unrelated HTTPS control. The gateway returned 403 for the differently labeled peer and for an out-of-scope path. The same inference endpoints returned 403 after the original connector policies were restored. The provider keys stayed in Fly’s connector store. Only numeric outputs, statuses and checksums were retained from the model responses. [Fly Ollama connector](https://fly.io/sprites/ollama/) · [Fly Jev connector](https://fly.io/sprites/jev/)

The fixed runs made one inference request per model provider and sent synthetic inputs only. The Fly key never entered a Sprite. All disposable Sprites were removed after verification. The tracked evidence contains the goal results, digests and sanitized revocation statuses.

### Apify sandbox qualification

The sandbox held one synthetic record with expected value `42`. Apify returned HTTP 403 for anonymous reads and for account-wide dataset listing with the dataset-only key. Fly’s built-in Apify connector rejected that key during setup and reported Apify HTTP 403. The Custom API connector accepted it and kept it outside the Sprite. [Apify scoped tokens](https://docs.apify.com/integrations/api) · [Fly connector access](https://fly.io/docs/sprites/concepts/connectors/)

The gateway grant matched one labeled private Sprite and one dataset-items path. The path returned HTTP 403 before the grant, HTTP 200 during the test and HTTP 403 after withdrawal. The connector denied the account listing path and the Sprite’s network policy blocked direct access to Apify. The official Python client independently matched the synthetic record and digest. The temporary connector and Sprite were removed.

### Pinecone sandbox qualification

The Starter project had zero indexes. The controller created one disposable serverless index with three dimensions in AWS Virginia. The native Fly connector held the project key and limited a single labeled private Sprite to the index’s upsert and query routes. The Sprite’s network policy allowed only the Fly gateway. [Pinecone API keys](https://docs.pinecone.io/admin/projects/manage-api-keys) · [Fly connector access](https://fly.io/docs/sprites/concepts/connectors/)

Pinecone SDK 10.3.0 wrote two synthetic records in one namespace. The verified source-digest filter returned the expected record at score 1.0, and the unrelated digest and empty namespace returned zero matches. The query returned HTTP 403 before the grant and after withdrawal. The account listing path returned HTTP 403 during the grant. The controller removed the index, connector and Sprite. [Pinecone quickstart](https://docs.pinecone.io/guides/get-started/quickstart)

### Box sandbox qualification

The authorized Box app used App Access Only. The local controller used a temporary developer token to confirm that the new Developer account had an empty root and create one private synthetic folder. Box issued separate short-lived permissions for folder metadata, folder uploads and download of the uploaded file. Fly held each scoped token in a separate Custom API connector. Each grant matched one private Sprite and one endpoint. [Box token downscoping](https://developer.box.com/guides/authentication/tokens/downscope) · [Fly connector access](https://fly.io/docs/sprites/concepts/connectors/)

Box Python SDK 1.17.0 verified the expected folder metadata. The upload returned HTTP 201 and its Box SHA-1 matched the input. The download through Box’s documented content host matched all 75 bytes and the frozen SHA-256. The folder listing outside the grant returned HTTP 403. Each sandbox endpoint returned HTTP 403 before its grant and after withdrawal. The revoked developer token returned HTTP 401. The controller removed the temporary folder, Fly connectors and Sprite. [Box developer quickstart](https://developer.box.com/guides/getting-started) · [Box content hosts](https://support.box.com/hc/en-us/articles/360043696434-Configuring-A-Firewall-For-Box-Applications-and-Services)

## Sharing an owned fixture result

An explicitly published calculator replay at `/r/{slug}` has a README badge at `/r/{slug}/badge.svg` and a standalone share card at `/r/{slug}/card.svg`. Both display the measured baseline, profile and date. A verified repair gets an additional label while the original failing baseline stays visible. Use the public replay as the destination when embedding an image. Replacing or revoking the publication removes its old images from the server. These images describe the owned fixture only.
