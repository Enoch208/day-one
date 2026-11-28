# Day One build plan

The local interface is available for review. The next engineering milestone is platform qualification. Ticket IDs below refer to [Appendix A.1](PRD_TRD.md#a1-suggested-implementation-tickets-in-dependency-order).

| Order | Work | Acceptance |
| --- | --- | --- |
| 1 · T01 | Qualify Mentor, Rookie and Studio in the chosen Fly organization. Record the supported runtime, connector access, reset behavior, cost and capacity. | A dated qualification record names the usable execution mode and any blockers. |
| 2 · T02–T03 | Add owner authentication, durable requests, a single-worker reservation, inert source inspection and versioned approval. | The owner can review and approve a bounded plan. Duplicate requests are harmless and a changed permission requires another review. |
| 3 · T04–T07 | Run one supported quickstart from a clean baseline. Capture the source, expected outcome and observed result. Verify any proposed repair on a fresh baseline. | Another run can reproduce the pass or the documented failure. Every displayed result links to evidence. |
| 4 · T08–T09 | Rebuild the verified setup in Studio, validate it independently and connect real run events to the owner screens. | The owner can take over a verified environment. A public replay contains only reviewed evidence. |
| 5 · T10–T14 | Add Watch, expand the six-target registry, evaluate controlled comparisons and assemble the demo. | Published rows distinguish measured results and blockers. The demo, claim ledger and evidence agree. |

## Owner input

Local design and development can proceed with the v3.1 specification. Before paid cloud work, record the intended Fly organization and approved spending cap. A preferred demo SDK is optional. The default candidate should support a credential-free first operation with a deterministic check.
