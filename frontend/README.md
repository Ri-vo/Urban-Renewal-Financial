# Review React frontend

The Python Review server serves the built React app at `http://127.0.0.1:8767/`.
See the [startup and browser replay instructions](../services/review_ui/README.md).

For development, run the Python server and then `npm --prefix frontend run dev`.
Open `http://127.0.0.1:5173/`. The Vite development server and built preview
(`npm --prefix frontend run preview`, port 5174) proxy `/health` and `/api` to
the same offline Review/X1 provider. Use Node 22+ locally (CI uses Node 22)
and an LF checkout on Windows.

## Source map

- `src/main.tsx` composes the product. `src/features/` groups the workspace, site selection, screening, evidence, finance, spatial studio, redevelopment, risk, scenario comparison, decision brief, and recorded rebinding.
- `src/shared/ui/` holds UI shared by product and previews. `src/previews/` contains the design preview entry points and their shared controls; each preview uses a descriptive HTML entry point.
- `src/labs/spatial-reference/` contains the gated SP2 lab. Shared API, wire contracts, and state remain in `src/`.

## RT3 interfaces

- `src/contracts.ts` provides inferred TypeScript types and wire validators. The validators cover
  session and comparison bindings, display-critical fields, and the merged Claim and Finance
  Safety contracts. Provider-owned nested inputs/evidence remain intact for round trips. Consult
  the [Review API contract](../services/review_ui/API_CONTRACT.md) and linked schemas before using
  an opaque nested field in a screen.
- `createApiClient()` supports health, offline examples, source inspection, explicit source selection,
  session create/refresh/delete, existing X1 commands, and comparison. Retain the returned session
  as the next command base. For a failed or timed-out write, refresh before continuing. Replay
  only the same command against its original base and operation ID if recovery requires an exact
  retry. Session identity and source snapshot must match. Input revision, command event, and
  calculation sequence have separate meanings.
- `LatestRequest` publishes only the latest outcome for a slot, including errors. Keep a scope
  per source, session, or comparison operation stream. Invalidate dependent scopes when their
  source or inputs change and on unmount. Serialize writes per session. Cancellation suppresses
  late publication and may still leave a completed server operation. Apply accepted outcomes in
  the synchronous callback and clear comparison data when either session changes.
- Import `reviewState` from `src/state.ts` to reuse the Claim, Finance Safety,
  and input-only persistence rules. Call `hideResult` before dispatching edits, Undo, or
  recalculation, then use `currentResult` and `currentComparison` for renderable output.
  Null and numeric zero are distinct. Only the server computes deltas and finance outputs.
  React stores inputs, source selection/snapshot and review context under
  `urban-review-react-context`. Older same-origin saved drafts are still readable.
  Recreate sessions from restored inputs and explicit source context, then reattach
  screening and recalculate under the current versions.

## Validation

From `frontend/` run `npm run typecheck`, `npm test`, and `npm run build`.
From the repository root run the Python baseline and the RT1 fixture and HTTP suites.

```sh
python -m tools.verify root
python -m tests.rt1_http_runner
```

The RT1 suite generates the five X1 examples and eight Review source cases from the Python
providers, including the recorded Site and simulated empty/error/stale fixtures. It exercises
the React state selectors, renders components and checks the live loopback API for fallback,
conflicts, job completion, stale output and Undo.

## Atlas map handoff

- D1/D4 can place `AtlasMap` alongside the candidate list. Pass eligible marker
  props, the current candidate ID, the busy state, and the existing candidate
  selection handler. Keep the list and confirmation controls independently usable.
  Marker selection updates the candidate and clears confirmation. Only the existing
  confirm-and-connect action submits the Site ID and B1 snapshot to Review/X1.
- The inline style uses a plain background with no tile, sprite, or glyph
  provider. Geometry must be a B1 Point with explicit synthetic provenance.
  The normal offline fixtures have no displayable positions. Gocheok 4 keeps
  Unknown geometry and the explicit Recorded path. A future basemap or real-site
  overlay requires separate provider terms, data display rights and provenance.
- DEV2/I1 can replay `python -m tests.fm1_browser tmp/fm1-browser` and
  `python -m tests.rt6_browser tmp/rt6-browser` after building, with Chrome and
  Python Playwright installed. FM1 supplies two points in the test server only.
  The replay covers keyboard and pointer selection, explicit confirmation,
  context loss, an unavailable map bundle, and the existing finance boundary.
