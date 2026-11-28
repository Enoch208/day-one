# Review and approve a documentation URL

Sign in through the [owner API](../README.md#private-owner-api). Use `GET /api/targets` for the six official starting points and your saved approvals. The existing calculator guide requests still work.

1. Send `{"target_id":"ollama"}` to `POST /api/preflight`, or provide a public HTTPS `url` and an observable `goal`. The response includes the redirect chain, snapshot time, content hash, numbered examples, candidate package hosts, credential names mentioned in the guide, proposed policy and execution status. Retrieve the original bytes through `GET /api/preflights/{review_id}/source`.
2. Inspect the examples as documentation. Review each execution host and effect you intend to allow. Referenced links and inferred package hosts are suggestions. The default proposed policy allows local workspace changes, zero execution hosts and zero credentials. To revise the proposal, preflight again with the desired fields.
3. Send the returned `review_id` and `revision` to `POST /api/approvals`. Optionally supply subsets of `execution_hosts` and `effects`. A new narrower approval supersedes the previous grant for new submissions. Read the saved policy with `GET /api/approvals/{revision}`, using the **approval revision** from this response.
4. Send the approval revision and an `idempotency_key` to `POST /api/requests`. Inspect the resulting record with `GET /api/requests/{request_id}`. External requests record a durable `BLOCKED` state until a suitable runner and goal check are qualified. The local worker continues to process owned fixtures.

A preflight may include explicit `redirect_hosts` for a documented cross-host redirect. Proposed execution effects are `local_workspace`, `download_dependencies` and `read_sandbox`. Optional credential metadata consists of a reviewed host, named sandbox resource, `sandbox_read` access and a timezone-qualified future expiry. Leave secrets in their credential store. An owner must explicitly set `allow_reviewed_credential` to true at approval to retain this scope.

## What changes require another review?

A new snapshot or a changed proposal for the same owner and source URL gets a new review. A stale review cannot issue a grant. Historical receipts and existing idempotent requests remain inspectable. Expired credential scopes cannot authorize new requests. Repeating an older approval cannot reactivate it after narrowing. The frozen source is used for review. Checking for upstream changes requires another fetch.

## Fetch boundaries

The fetcher reads crawl rules and a UTF-8 text document over verified HTTPS. Its resolver returns only validated numeric public addresses to the TLS connector. Each redirect must satisfy the same checks and stay within the proposed fetch hosts. The fetch uses an 18-second total deadline, at most three redirects and a 2 MiB document cap. Cookies, proxy credentials, page scripts, subresources and dependency installation are excluded. Unknown costs, credential requirements and download sizes remain explicit in the review.

## Verification

The 29 November 2026 acceptance check fetched each official source, compared the downloaded snapshot to its SHA-256 receipt, approved an empty execution scope and inspected the blocked request. The table records source hash prefixes and the example counts observed with the Markdown parser. These are documentation checks. SDK execution is tracked separately.

| Official target | SHA-256 prefix | Examples |
| --- | --- | ---: |
| [Apify](https://docs.apify.com/api/client/python/docs) | 8401f0679ca0 | 9 |
| [Box](https://developer.box.com/guides/getting-started) | ba95059c85be | 19 |
| [Fly.io](https://docs.fly.io/sprites/quickstart) | 51f882c70708 | 15 |
| [Ollama](https://docs.ollama.com/quickstart) | 2aa3f8da2107 | 17 |
| [Pinecone](https://docs.pinecone.io/guides/get-started/quickstart) | 053edaf354b3 | 35 |
| [TypeSafe AI](https://docs.typesafe.ai/sdk/python) | 062643b66b11 | 4 |
