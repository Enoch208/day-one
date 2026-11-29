# Interface plan

## Two entry points

The Observatory at `/` serves a visitor assessing the evidence. Its first screen explains the product, lets the visitor inspect the three machine roles and leads into the six-target registry. Each row discloses the evidence available for that technology. Show the tested profile, time and reproducible result when a reviewed record exists.

The local workspace at `/app` serves the person preparing an SDK. **Prepare a technology** opens `/app/requests/new`. The draft captures a documentation URL, an observable goal, the Stock Sprite profile and a Watch preference. Saving, reopening, editing or discarding a draft works in the current browser.

## Next screens in build order

| Screen | User decision | Evidence required to enable the action |
| --- | --- | --- |
| Review plan | Approve, narrow or decline the proposed work | Frozen source, goal, hosts, commands, credential scopes, budget and enforced permissions |
| Run detail | Inspect the first run and any proposed repair | Timestamped events, linked source steps, trace and independent goal check |
| Studio handoff | Take over a working setup | Independent Studio replay, passing smoke test and authenticated owner session |
| Watch | Review a change or renew approval | Dated baseline, observed change and any newly requested permission |

## Visual and interaction rules

Use white panels on fine dotted gutters, square controls, and a twelve-column desktop grid. Set the desktop hero headline at 7.6% of its container width, capped at 104px, and the mobile headline at 56px. Use locally served DM Sans for headings and body text, and Geist Mono for technical labels. Keep one primary action per screen. Expose status in text and pair evidence with the claim it supports.

Review desktop and narrow mobile layouts, keyboard navigation, visible focus, form errors, and restoration of saved drafts. Keep empty, pending, blocked, failed and verified states understandable without color. Enable takeover only once the backend records a successful independent Studio check.
