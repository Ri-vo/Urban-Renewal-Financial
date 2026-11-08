# Review React frontend

The Python Review server serves the built React app at `http://127.0.0.1:8767/`.
See the [startup and browser replay instructions](../services/review_ui/README.md).

For development, run the Python server and then `npm --prefix frontend run dev`.
Open `http://127.0.0.1:5173/`. The Vite development server and built preview
(`npm --prefix frontend run preview`, port 5174) proxy `/health` and `/api` to
the same offline Review/X1 provider. Use Node 20.17+ locally (CI uses Node 22)
and an LF checkout on Windows.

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
  React stores inputs, source selection/snapshot and review context under
  `urban-review-react-context`. It can read the legacy context when available on the same
  origin. Recreate sessions from restored inputs and explicit source context, then reattach
  screening and recalculate under the current versions.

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
job completion, stale output and Undo.
