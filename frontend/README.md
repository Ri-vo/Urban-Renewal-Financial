# Review React preview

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

Open the legacy Review UI at http://127.0.0.1:8767/ and the parallel React preview at
http://127.0.0.1:5173/. Both use the same offline Review/X1 provider. React allocates a session
when a candidate is selected or saved inputs are explicitly reconstructed.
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

## RV2 independent browser handoff

Run the legacy server and `npm run build && npm run preview`, then use the two loopback pages.
Use separate browser contexts for clean runs and preserve a single tab for reload checks.

| Screen | Replay on legacy and React |
| --- | --- |
| Candidate / Screening | Inspect all eight source cases. Distinguish successful empty, failed, stale, and changed-version responses. Open recorded fallback explicitly after a failure, confirm the assumption mapping, and check Site ID/version, source snapshot, dates, original state, the seven Claim axes, Unknown fields, and Rule OFF. Replay contradictory flags per [#48](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/48). |
| Composition | Edit the four fields using their displayed units. Verify native validation, explicit 0 bps, revision and event changes, Undo, and suppression of prior output on edit/Undo. Interrupt a write and verify refresh before another mutation. |
| Standalone Finance | Compare every synthetic monthly row, including zero. Replay missing legal area and verify scenario-only calculation remains distinct from legal eligibility. Inject refundable rental principal and finance-inclusive construction cost through the existing edit request and confirm warnings and suppressed rows. |
| Same-Site A/B | Verify both sides of the binding-mismatch regression in [#49](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/49) before any comparison cutover. Check cross-Site, stale, unsupported and valid current pairs. |
| Decision Brief / Restoration | Check manual decision and note Undo. Reload the tab and verify notes return, results remain hidden, explicit fallback restores the exact Site/snapshot, and calculation is required. Inject a changed saved snapshot and a contradictory refresh reply. Compare the Observed, Assumed, Derived and Unknown disclosures. |

The preview uses offline fixtures. Its Rule OFF and scenario-only outputs carry no legal,
actual-project PF, or distribution approval. RV2 owns independent screen validation, RT5
owns cutover and legacy cleanup, and I1/I2 own end-to-end and release verification.
