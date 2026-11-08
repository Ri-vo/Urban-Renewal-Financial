# DEV2 / DEV3 offline review UI

Run from repository root with the X1 PR15 dependencies present:

```powershell
python -m services.review_ui.server --port 8767
```

Open http://127.0.0.1:8767/ in the same computer's browser. No build or external CDN is required.
This independent consumer adds no edits to production B1/C1/DEV1/R2 or existing UI code.

## RT5 Candidate / Screening cutover

The default server opens the complete legacy UI at `/`. For an offline cutover run, build
the React assets and enable the loopback server option:

```sh
npm --prefix frontend ci
npm --prefix frontend run build
python -m services.review_ui.server --port 8767 --react-candidate
```

With the option enabled, `/` opens `/candidate/` for React Candidate / Screening.
`/legacy/` remains available at the same origin. Composition, Finance, A/B and Decision
Brief continue there. The full Vite preview remains available for independent validation.

After choosing a candidate, explicitly continue to legacy to start a new review. This
replaces the previous saved inputs and notes with the selected candidate's inputs and exact
source snapshot. Reconstruct the session in legacy before editing or recalculating. The
new sessions have their own revisions. Previous run IDs, results, comparison deltas and
Undo history do not cross the entrypoint. Use the separate legacy link to return to the
previous saved review without committing the new candidate.

To roll back the server, restart it on the same origin without `--react-candidate`.
Open `/` in the same tab, reconstruct the saved inputs, and recalculate. Re-add the
option to enable React Candidate / Screening again. Tab storage does not transfer
across ports or origins. This option is for offline review.

With Chrome and Python Playwright installed, run the browser replay from the repository root
after building:

```sh
python -m tests.rt5_browser tmp/rt5-evidence
```

The replay uses the existing offline provider, restarts the server on the same port, and
writes screenshots to the requested directory.

DEV2: select a named contract fixture; inspect B1 provenance, unknown fields and explicit mapping;
edit alternative price/construction/interest/footprint assumptions; Undo; explicitly reattach the
unverified screening fixture and recalculate using actual X1/B2/C1/DEV1 services. Only current
financial results render. No verified parcel geometry or real legal approval is fabricated.

DEV3: server-calculated same-Site baseline/alternative summary and monthly deltas, changed input
paths, Decision Brief, manual continue/revise/hold with notes and review Undo. sessionStorage
contains input requests and review context only. Refresh restores no session/run/results;
reconstruct both sessions explicitly, then recalculate. Source/model/contract mismatches fail
closed through the server. Corrupt context is ignored. No permanent DB/export/auth is claimed.

## DEV2 explicit source selection

Inspect recorded/mock Sites, select a Site and confirm the explicit assumption checkbox,
then choose Plan/Finance connection. POST /api/review/sessions accepts exactly source_case,
source_snapshot,site_id,use_fallback,confirm_assumptions=true. The server re-reads the source,
rejects changed snapshots, nonselectable states, missing Sites, false acknowledgement and
injected fields. Actual Site ID/version/snapshot is retained into Plan/Scenario and calculated
binding. All numeric Plan/Finance terms remain assumed; observed housing_total is not copied
into planned sale units. Selected raw Site evidence remains visible and geometry stays null.
Explicit fallback retains the original error in selection context and recorded snapshot.

Source context is stored with inputs for same-tab recovery. Rebuilding validates the snapshot
again; stale source inputs are not silently reused. Edits/Undo require explicit screening
reattachment and recalculate using the existing X1 lifecycle. No real-rule activation,
verified cadastral membership or actual-source financial semantics are inferred.

The interface is a provisional functional layout, not completion of D1/D2/D4 design tasks.
The financial numbers start from assumed fixtures. A separate source inspector consumes B1's
actual recorded Site evidence and explicit offline empty/auth/timeout/failure/stale/version-change
fixtures. Error fixtures offer recorded data only after an explicit click; original error, dates,
scope and Unknown fields remain visible. Recorded financial values are never copied automatically;
the user can explicitly bind Site identity to an otherwise assumed financial scenario.
No live fetch or actual-site financial output. gocheok_hold means actual legal fixture + unverified synthetic finance mapping.
Existing legal/HOLD state is preserved. Official atlas polygons remain hidden pending evidence.
Whole-product integration/release belongs to I1/I2.

Validation:

```powershell
node --check services/review_ui/app.js
node --test services/review_ui/state.test.cjs
python -m unittest discover -s tests -q
```

Browser rendering/interactive verification must be recorded separately from these state and
HTTP tests; a transport test is not visual QA or full UI E2E.
