# RT1 React foundation

From the repository root, install the Python test dependencies and start the existing Review server.

```sh
python -m pip install -r requirements-dev.txt
python -m services.review_ui.server --port 8767
```

In another terminal, run the parallel React entry point.

```sh
cd frontend
npm ci
npm run dev
```

Open the legacy Review UI at http://127.0.0.1:8767/ and the React foundation at
http://127.0.0.1:5173/. The React page reads Python health and the synthetic X1 example via a
loopback-only proxy, then shows the example's Rule OFF status. No session is allocated.
`npm run build` writes `dist/`. `npm run preview` serves that build on port 5174 with the same
local Python proxy. The build expects same-origin `/health` and `/api` routing if served elsewhere.
Use Node 20.17+ locally (CI uses Node 22) and an LF checkout on Windows.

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
- Import `reviewState` from `src/browser-state.ts` to reuse the legacy Claim, Finance Safety,
  and input-only persistence rules. Call `hideResult` before dispatching edits, Undo, or
  recalculation, then use `currentResult` and `currentComparison` for renderable output.
  Null and numeric zero are distinct. Only the server computes deltas and finance outputs.
  Storage key and migration belong to RT3. Recreate sessions from restored inputs and
  explicit source context, then reattach screening and recalculate under the current versions.
- RT3 owns screen migration and disclosure of evidence, assumptions, and unsupported inputs.
  The demo uses offline fixtures. Its Rule OFF and scenario-only outputs carry no legal,
  actual-project PF, or distribution approval.

## Validation

From `frontend/` run `npm run typecheck`, `npm test`, and `npm run build`.
From the repository root run the Python baseline and the RT1 fixture and HTTP suites.

```sh
python -m pytest tests -q -p no:cacheprovider
node --test services/review_ui/state.test.cjs
python -m tests.rt1_http_runner
```

The RT1 suite generates the five X1 examples and eight Review source cases from the Python
providers, including the recorded Site and simulated empty/error/stale fixtures. It runs
the same session fixtures through the actual legacy state helpers and React adapters. The
HTTP sequence uses the same offline server as the legacy flow and covers fallback, conflicts,
job completion, stale output and Undo. Browser smoke can be reproduced by opening both
URLs, checking the React connection message, and selecting and calculating the legacy
synthetic case.
