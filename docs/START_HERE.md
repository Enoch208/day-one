# Start here

Day One starts with one question from its owner. Can I get this SDK to do one specific thing on a clean machine? The first milestone ends when the owner can take over a separate Studio where the same operation has passed an independent check.

## Current checkout

Run `uv sync --locked` and `uv run uvicorn app.main:app --reload`. Open the Observatory at `/`, then choose **Prepare a technology**. Guests can draft a request locally. Owners can sign in to approve a fixture or review an external source. The six partner goals await live qualification. The [private owner API](../README.md#private-owner-api) supports fixture verification and local Studio handoff.

## Working documents

- The [v3.1 PRD and TRD](PRD_TRD.md) defines product scope, architecture and acceptance criteria. Appendix A.1 contains the numbered implementation tickets.
- The [roadmap](ROADMAP.md) groups those tickets into reviewable milestones and names the next decision.
- The [interface plan](design/interface.md) describes the owner journey, public evidence and design review checks.
- The [claim ledger](claims.md) records what can be reproduced.

## First working session

1. Run the [owned fixture](../README.md#run-the-local-fixture), inspect its stored evidence through the [private owner API](../README.md#private-owner-api). The private dashboard runs this workflow. Visual polish remains open for owner review.
2. Confirm the Fly organization and spend ceiling before provisioning. Record actual Sprite and connector availability under T01.
3. Repeat the verified local handoff on the qualified Sprite before claiming a live handoff. Update the claim ledger when a milestone has reproducible evidence.
