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
Screening remains needs_data / needs_expert until the B2 contract is integrated;
no legal pass is inferred. DEV2 browser/UI/transport and V1 independent validation
are not complete. B2 work is parallel and preserves R2 real-rule HOLD.
X1 task remains in progress. Do not merge this draft increment as a completed X1.
