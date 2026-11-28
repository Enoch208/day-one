# Day One

Day One aims to take the first day with a new SDK for you and hand you a machine where it already works. The local interface includes the First Run Observatory, an interactive machine diagram, and a workspace for drafting requests. Drafts are stored in the current browser.

## Run locally

From this directory, with uv installed, run the following commands.

```sh
uv sync --locked
uv run uvicorn app.main:app --reload
```

Open the [Observatory](http://127.0.0.1:8000/) or [local workspace](http://127.0.0.1:8000/app). Run `uv run pytest` to check the service.

## Start building

Read the [project guide](docs/START_HERE.md), [build plan](docs/ROADMAP.md) and [UI/UX plan](docs/design/interface.md).

The [final v3.1 specification](docs/PRD_TRD.md) defines the project layout in §13.4, the stack in §16.1 and the ticket order in Appendix A.1. The first ticket is to qualify the Mentor, Rookie and Studio environments and record the results. Cloud provisioning, SDK trials and Studio handoff are pending.
