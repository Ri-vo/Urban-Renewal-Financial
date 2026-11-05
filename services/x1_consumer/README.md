# X1 candidate actual consumer

Task: https://app.notion.com/p/b31fdcc06fc7825dbc1d8117cfa38f3e

Contract tag: x1-session-candidate-1. Upstream dependencies are read-only:
B1 b1-data-v1, C1 c1-proposal-1, DEV1 dev1-financial-1.0 / dev1-monthly-1.0.
Base main: 0711526dd44a3f0d42db82ea0f1c16b6f7c4d0f8.

`source_view(response)` consumes the actual B1 response contract. It preserves
mode, source state, freshness, snapshot, records (null versus empty), and separate
fallback. It never selects fallback implicitly or treats missing PNU/geometry as
legal clearance. Source selection is blocked for stale, failed and version-changed
responses.

`Session(response, request, mapping)` binds exactly one B1 Site to an explicit DEV1
request. Mapping requires exact Site ID/version, response snapshot, Plan site_id,
and a nonempty basis explaining the identity association. It is a caller assertion,
not an independently validated cadastral mapping. No B1 statistical area, housing
count, parcel or reference price is copied into C1/DEV1 input automatically.
Recorded observed Site metadata can accompany an assumed scenario; DEV1's
actual_project_verified=false remains visible.

The session owns copied snapshots. Edits require its integer revision, preserve
Site/Plan identity, advance C1 plan version and invalidate current/pending results.
Undo creates a new monotonic revision. Begin captures actual DEV1 binding plus B1
snapshot, mapping, sequence and revision. Execute calls actual DEV1.calculate.
Accept rejects old, duplicate, cross-snapshot and cross-binding responses.
This is in-process consistency, not HTTP authentication or DB concurrency control.

Run from repository root:

```
python -m unittest services.x1_consumer.test_session -v
```

12 tests cover actual B1 Mock/Recorded → C1/DEV1 calculation, immutable provenance,
unknown geometry/explicit zero, missing cost, stale/failed source states, fallback,
edit/undo/version conflict and out-of-order/duplicate responses. Synthetic expected
economics (562 KRW) and final cash (192 KRW) come from DEV1's tabulated benchmark,
not a real Gocheok project. No live acquisition is run.

## Contract impact and open work

This adopts the listed B1/DEV1 contracts inside this candidate consumer without
changing the upstream sources or Product Specification. It adds no shared CI
edits. A dedicated X1 state schema and visible UI integration are follow-ups.
The integrated Pipeline below now consumes B2; no legal pass is inferred.
DEV2 browser/UI adoption and V1 independent validation are not complete.
B2 preserves R2 real-rule HOLD.
X1 task remains in progress. Do not merge this draft increment as a completed X1.

## Integrated B1 / B2 / DEV1 pipeline

`pipeline.Pipeline` extends the actual Session with a server-owned
`ScreeningService`. `attach_screening(revision, input, rule_id, mapping)` requires
an explicit association of B1 Site ID/version/snapshot, DEV1 Plan ID/version, and
original R2 Site/Plan version labels. It never rewrites those legal labels or
substitutes statistical/GIS areas for legal areas. The mapping is explicitly
unverified; evidence is supplied independently, with its own original provenance.

Begin/execute/accept now bind both results in one request. The consumer rejects
late/duplicate/mismatched replies and rechecks current server Rule snapshots.
Edit/undo invalidate BOTH results and detach screening inputs: explicit new
association is required before calculation. A B2 synthetic precheck_pass does not
approve a project or unlock missing financial costs. Financial scenarios may be
computed with needs_expert/unknown legal results; they remain assumed simulations.

This branch incorporates the exact ten new files from B2 Draft PR #12, commit
bf0f996ae3daa7b1aad1d6f2832b8d3a63fa2930, without modifying them. PR #11 and #12
therefore overlap on those files; they are not two independent merge candidates.
No merge is authorized by this integration. Upstream B1/C1/DEV1 and shared CI are
unchanged. See B2 PROVENANCE.json for the pinned unchanged R2 dependency.

`schema.json` is a candidate consumer-view JSON Schema, referencing the actual
`urn:urban-renewal:b1-data-v1` schema (register services/data_adapter/schema.json).
It does not replace domain-owned B1/B2/DEV1 schemas or approve shared Product Spec.

### Local offline consumer API

From repository root (install existing requirements-dev.txt for schema tests):

```
python -m services.x1_consumer.api --port 8766
python -m services.x1_consumer.api --example gocheok_hold
python -m unittest discover -s tests -v
```

GET `/health`, `/api/x1/schema`, `/api/x1/examples?case=synthetic`.
Cases: synthetic, missing_area, gocheok_hold, edited, undo. Always offline Mock B1
plus an assumed financial scenario. gocheok_hold reuses the original Gocheok R2
fixture with explicit unverified cross-fixture mapping; it is NOT a verified
Gocheok financial model. HTTP Decimal values are exact decimal strings, null stays
null and B1's retrieval/reference freshness object is preserved. No CORS, account
data, credential use, production deployment or frontend modification is included.
The server binds only 127.0.0.1. These read-only examples create fresh sessions per
request; session persistence, authentication and interactive edit transport are not
implemented. Domain edit/undo lifecycle is tested through Pipeline itself.

47 discovered tests: B2 17, original Session 12, Pipeline 13, schema/HTTP 5.
HTTP tests use a real ephemeral loopback port and validate every response against
the X1 schema plus registered B1 schema. Invalid routes/queries, same-version rule
changes, null legal area, missing financial cost, edit/undo and forged screening
numbers are covered. Existing R2 38 tests were separately verified in PR #12.
