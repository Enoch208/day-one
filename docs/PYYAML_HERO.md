# PyYAML tutorial repair on Fly

On 29 November 2026, Day One followed the first example in the official [PyYAML tutorial](https://pyyaml.org/wiki/PyYAMLDocumentation) on clean Fly Sprites. The page calls `yaml.load()` without a `Loader` and documents the output `['Hesperiidae', 'Papilionidae', 'Apatelodidae', 'Epiplemidae']`. PyYAML 6 requires the `Loader` argument, so the example fails as written on the current release.

| Arm | What ran | Result |
| --- | --- | --- |
| A | Documented example on a clean Rookie Sprite | FAIL · `TypeError: load() missing 1 required positional argument: 'Loader'` |
| A′ | Same example after a checkpoint restore | FAIL · same error |
| X | One-line change proposed by `deepseek-v4.1-flash` through the Fly Ollama connector | PASS · documented output |
| B | Fixed example after another checkpoint restore | PASS · documented output |
| Studio | A separate Studio Sprite rebuilt the fix, then replayed the exported starter | PASS · documented output |

The model received the program, the expected output, the installed version and the recorded error. It could replace one line or abstain. The controller rejected changes to the YAML input lines, multi-line text and calls such as imports, `eval` or file access. The accepted change was:

```diff
-result = yaml.load("""
+result = yaml.safe_load("""
```

## Boundaries

- The controller fetched the page once and recorded its SHA-256. It extracted the doctest and the documented output from that snapshot; neither was written by hand.
- PyYAML 6.0.4 came from a hash-pinned PyPI wheel. The Rookie and Studio Sprites ran with network denied. The page's own install section still points to a PyYAML 5.1 source tarball, so the run used the current PyPI release.
- Every arm started from the same restored checkpoint with no working directory. Pinned CPython 3.12.13 ran each step.
- The Ollama grant named one temporary Mentor Sprite and one endpoint. The gateway returned HTTP 403 before the grant and after withdrawal. One model call was made, using 1,205 tokens.
- All three temporary Sprites were destroyed and the connector policy returned to empty.

The sanitized receipt is [targets/hero/receipt.json](../targets/hero/receipt.json). The starter at `/proof/pyyaml-starter.zip` is served only when its SHA-256 matches the reviewed evidence. This is one example on one package version; it does not certify the rest of the PyYAML documentation.

## Watch recheck on Fly

On November 29 a signed Watch on the existing Mentor fetched the official tutorial over HTTPS. Its baseline came from the March 2019 upstream revision. The fetched bytes matched the November 2019 revision, which changed a cookbook link. Watch opened a private review. After source-only approval, a separate operator controller extracted the previously qualified example from the saved snapshot and dispatched it to a private Rookie. The example predates the link change. [Upstream diff](https://github.com/yaml/pyyaml.org/compare/93f52b9e57e267d8f1c50d36eb343a2c22620686...797d709cc7639b1851ceaf9cdd1e6db5a7149ce4)

Both clean baseline arms reproduced the missing Loader. One scoped Ollama request proposed `yaml.safe_load` and used 567 tokens. Both repaired Rookie arms passed. A separate Studio rebuilt the example and replayed the starter. An operator then wrote a second program in Studio and ran it before and after another signed source check. Both executions printed `['first', 'next']`, and the file hashes matched. Watch used an isolated rehearsal database. The operator used the private Studio console for the follow-up.

Both temporary Sprites were removed. The connector returned HTTP 403 before the grant and after withdrawal. [Sanitized receipt](../targets/hero/pyyaml-watch.json)

## Authenticated owner takeover

A signed-in owner submitted the official URL in mobile Chrome against a local Mentor, approved workspace access, and claimed the tutorial on a separate private Fly Studio. The Studio unpacked the checksum-pinned offline distribution into a fresh directory and reproduced the documented list with Linux CPython 3.12.13. The private starter download matched the independently checked distribution. The owner opened the returned directory through the Fly CLI with existing organization access and added a second program. After enabling Watch, opening the source review and returning to the request, the program checksum and its two-item output matched. Another signed-in owner received HTTP 404 for the private download. The owner confirmed release, and the temporary Studio was removed after 38.6 seconds. [Sanitized takeover receipt](../targets/hero/pyyaml-takeover.json)

The public Sprite offers the portable starter. A hosted claim requires a configured private Studio, current workspace approval and an exact match to the reviewed tutorial. The request retains its own baseline verdict.
