# D4 TSX preview v1 — version-sensitive handoff

Task/decisions: https://app.notion.com/p/c33974d21a6d839dac7481cf1960b7cd . Research, visual critique and acceptance disposition live there; this file describes only the runnable source boundary.

## Run

`npm --prefix frontend ci`, `npm --prefix frontend run dev`, then open `http://127.0.0.1:5173/d4.html`. Production build emits `frontend/dist/d4.html`. `?layout=a` starts the existing A structure; `?layout=b` starts the structural experiment. The original product entry and API/session/calculation flows are untouched.

## Owned source and upstream

- `frontend/src/d4/`: typed synthetic view fixtures, presentation components, provisional v0.7 CSS and React entry.
- `frontend/d4.html`, one additional Vite entry, dedicated browser workflow and tests.
- Baseline main: `dacb9c3765bdb188a3c389c21ec26c73219e642e` / approved HTML A v0.7.
- Does not include or require the unmerged HTML/Pipeline changes in #93/#94. Those PRs remain independent and are not bypassed by this new preview.
- Does not import product CSS or change product API/wire enums. `sourceProjection` is a typechecked shape example using the existing `Source` type, not a live adapter or mapping verification claim.

## Consumer mapping

| Design projection | Existing product boundary | Consumer action |
| --- | --- | --- |
| Candidate id/name/type/date | Source records `site_id/version/fields.*.value/evidence` | FM2-B must pass validated provider fields; do not use fixtures as production defaults |
| Independent seven axes | Session `claim_boundary.axes` | Consume state/reason/source/as_of/scope/next_action independently |
| State messages | Source state + request lifetime | Keep Loading local; successful empty distinct from failure; outside is synthetic-only here |
| Document area | field value + explicit evidence unit | Preserve null/0, unit and stale invalidation; do not infer legal area |
| Evidence dialog | Existing evidence/source context | Preserve Site/version/snapshot binding, clear invalid context |
| Finance guidance | Existing explicit assumptions + D9 session flow | This preview does not create sessions, save inputs or calculate |

A keeps list/Inspector parallel on desktop and separate detail at 390px; Screening uses independent-axis table plus next actions. B uses full-width list → independent dossier → facts/constraints/actions sequence with expandable axis details. B is an unapproved experiment; CSS palette inherits A and is not a new brand decision.

## Validation and open handoff

Local typecheck/build, existing frontend tests and `node --import tsx --test tests/d4-model.test.ts` (inside frontend). Dedicated CI runs built React in Chromium at 390/768/1440 for both layouts, keyboard focus/dialog/Escape/table scroll, source errors/empty/stale/unknown/zero/search exclusion and axe WCAG tags. JSON/screenshots are uploaded even on failure. Do not infer real NVDA speech from DOM or axe.

D13 approved tokens/components are not yet received: provisional values are clearly marked. P26 matrix is not yet supplied; the D4 page records proposed observation questions rather than claiming P26 acceptance. FM2-B must record actual receipt/Gap disposition and retain existing production data/session logic. Product integration/Release remains FM2-B/D4-B/I1; this design preview does not complete those tasks.
