# Audit a local demonstration

Use the request ID from a private, approved incomplete calculator guide. The request must have a completed repair experiment, an independently verified local Studio build and an owner claim. A released Studio also records a prior claim.

From the repository root, run

```sh
uv run --locked python -m app.verifier.audit --db private/fixture.sqlite3 --request REQUEST_ID
```

Add `--packet PATH` to verify a previously downloaded repair-packet JSON against the checksum stored in the authenticated experiment receipt. The command reads one SQLite snapshot and runs the shipped calculator in fresh temporary directories. It checks the recorded baseline failure, experiment reservation, repair packet, a new A/A′/X/B replay, the independent Studio receipt, and the exported starter’s files and goal. The owner’s Studio directory stays private.

The command prints a short private JSON result. Exit code 0 identifies a verified **owned local fixture** candidate. Exit code 1 gives a reason and the checks completed before it. For submission, pair this controlled demonstration with independently observed official-target evidence and the live gates listed in the result. Release URLs, provider qualification, benchmark counts and submission receipts have their own evidence.

An unfinished native dispatch or Studio build yields an incomplete candidate and a reason that identifies the missing result. The audit requires a closed baseline reservation matching the recorded attempt, a separate closed experiment reservation, and a completed Studio build. For a native repair it also checks the original dispatch ledger and typed response. When historical Studio build evidence is unavailable, the result retains the fresh packet replay checks.
