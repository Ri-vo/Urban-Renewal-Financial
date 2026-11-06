# DEV2 / DEV3 offline review UI

Run from repository root with the X1 PR15 dependencies present:

```powershell
python -m services.review_ui.server --port 8767
```

Open http://127.0.0.1:8767/ in the same computer's browser. No build or external CDN is required.
This independent consumer adds no edits to production B1/C1/DEV1/R2 or existing UI code.

DEV2: select a named contract fixture; inspect B1 provenance, unknown fields and explicit mapping;
edit alternative price/construction/interest/footprint assumptions; Undo; explicitly reattach the
unverified screening fixture and recalculate using actual X1/B2/C1/DEV1 services. Only current
financial results render. No verified parcel geometry or real legal approval is fabricated.

DEV3: server-calculated same-Site baseline/alternative summary and monthly deltas, changed input
paths, Decision Brief, manual continue/revise/hold with notes and review Undo. sessionStorage
contains input requests and review context only. Refresh restores no session/run/results;
reconstruct both sessions explicitly, then recalculate. Source/model/contract mismatches fail
closed through the server. Corrupt context is ignored. No permanent DB/export/auth is claimed.

The interface is a provisional functional layout, not completion of D1/D2/D4 design tasks.
The finance path uses mock synthetic fixtures only. A separate source inspector consumes B1's
actual recorded Site evidence and explicit offline empty/auth/timeout/failure/stale/version-change
fixtures. Error fixtures offer recorded data only after an explicit click; original error, dates,
scope and Unknown fields remain visible. This never maps recorded data into finance automatically.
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
