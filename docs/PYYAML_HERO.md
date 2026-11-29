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
