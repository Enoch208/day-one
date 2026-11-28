# Start here

Day One starts with one question from its owner. Can I get this SDK to do one specific thing on a clean machine? The first milestone ends when the owner can take over a separate Studio where the same operation has passed an independent check.

## Current checkout

Run `uv sync --locked` and `uv run uvicorn app.main:app --reload`. Open the Observatory at `/`, then choose **Prepare a technology**. The form saves a draft in this browser. The six registry rows are untested. The [private owner API](../README.md#private-owner-api) supports local fixture runs. Fly execution and Studio handoff are pending.

## Working documents

- The [v3.1 PRD and TRD](PRD_TRD.md) defines product scope, architecture and acceptance criteria. Appendix A.1 contains the numbered implementation tickets.
- The [roadmap](ROADMAP.md) groups those tickets into reviewable milestones and names the next decision.
- The [interface plan](design/interface.md) describes the owner journey, public evidence and design review checks.
- The [claim ledger](claims.md) records what can be reproduced.

## First working session

1. Run the [owned fixture](../README.md#run-the-local-fixture), inspect its stored evidence through the [private owner API](../README.md#private-owner-api). The current UI is a mock pending owner design review.
2. Confirm the Fly organization and spend ceiling before provisioning. Record actual Sprite and connector availability under T01.
3. Implement one complete request through handoff before expanding the public registry. Update the claim ledger when a milestone has reproducible evidence.
