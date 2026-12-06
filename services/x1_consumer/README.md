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

This branch consumes B2 Draft PR #12's shared service and strict transport/schema.
R2 has merged into main 848cc961cd858229340f2a2530463b332f655b07; B2 now loads that
actual engine through a verified hash, with no vendored fallback. The unused owned
engine copy was removed. Upstream engine/fixture blobs remain unchanged. PR #11 and #12
therefore overlap on those files; they are not two independent merge candidates.
No merge is authorized by this integration. Upstream B1/C1/DEV1 and shared CI are
unchanged. See B2 PROVENANCE.json for the pinned unchanged R2 dependency.

`schema.json` is a candidate consumer-view JSON Schema, referencing the actual
`urn:urban-renewal:b1-data-v1` and `urn:urban-renewal:b2-screening-1` schemas
(register services/data_adapter/schema.json and services/screening_adapter/schema.json).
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
The server binds only 127.0.0.1. The example GET routes create fresh sessions;
interactive POST routes below retain bounded in-memory sessions. Durable storage,
account authentication and actual DEV2 UI adoption remain outside this increment.

87 discovered tests: B2 32, original Session 12, Pipeline 13, schema/HTTP 5,
session store/HTTP 12, consumer ordering guard 4, and failure/recovery 9.

Current combined discovery adds V1 controls4, P6 comparison9 and HTTP comparison2:
102 tests total. V1's separate arithmetic report has334/334 field comparisons;
these counts are comparisons, not independent real-world projects or legal approvals.
HTTP tests use a real ephemeral loopback port and validate every response against
the X1 schema plus registered B1 schema. Invalid routes/queries, same-version rule
changes, null legal area, missing financial cost, edit/undo and forged screening
numbers are covered. Existing R2 38 tests were separately verified in PR #12.

### Stateful offline transport

`POST /api/x1/sessions` with `{"case":"synthetic"}` creates an attached, uncalculated
offline session; response includes session_id, event_version and view. GET/DELETE
`/api/x1/sessions/{session_id}` reads/releases it. Storage is process-local, not a
database, and resets on server restart. Limits are 128 sessions, 512 successful
commands per session and 64 outstanding jobs per session; delete to release them.

POST `/api/x1/sessions/{session_id}/commands` with an object containing operation,
operation_id (nonempty string up to 128 characters), revision (strict integer), and:

| operation | Additional fields | Behavior |
| --- | --- | --- |
| edit | request (full DEV1 input) | Advance Plan/revision, detach Screening, invalidate both results |
| restore | request (saved DEV1 input) | Like edit on a new session; saved PF/market evidence is re-verified per target, unverified evidence becomes an assumption, view gains `restore_verification` (#317) |
| undo | none | Restore prior request under a newer Plan/revision; Screening remains detached |
| attach_screening | input, rule_id, mapping | Explicitly bind legal input to current Site/Plan snapshot |
| begin | none | Capture server-owned job, return job_id and calculating/null view |
| complete | job_id | Execute pinned B2/DEV1; reject old job; return current results |
| cancel | job_id | Cancel a current pending job; reject stale jobs |
| calculate | none | Begin and execute in one command |

Revision mismatch -> HTTP 409. Invalid domain input -> 422 without exposing raw
exceptions; malformed JSON/duplicate keys/nonfinite constants -> 400; wrong media
type -> 415; missing/deleted session -> 404; capacity -> 503. JSON bodies are at
most 1 MiB. Cross-origin mutations are rejected; no CORS access is granted.
operation_id replays return the original frozen response without a second mutation;
reusing it for a different command returns 409. Validation/conflict rejections are
not cached. A completed command whose calculation failed IS cached so a replay
cannot silently recompute; retry with a fresh operation_id.

Each successful command advances event_version, independently of Plan revision
and calculation request_sequence. `client.ViewConsumer(session_id).accept(reply)`
consumes serialized responses, rejects old/duplicate/cross-session snapshots and
wrong bindings, and prevents a delayed calculating view or replay from overwriting
a newer current/edited view. Read back current state via GET after ambiguous network
failures. This is lifecycle consistency, not authenticated response verification.

The loopback API also exposes GET `/api/x1/source-schema`, GET `/api/b2/schema`,
and POST `/api/b2/evaluate` via the B2 strict transport. The direct B2 route uses
only server-owned inactive real rules; requests cannot enable synthetic or legal
rules. It accepts input, rule_id and optional nonempty string expected_site_version/
expected_plan_version. Explicit null versions and extra activation/rule fields are
rejected. Version mismatch returns stale with null numeric values.

No real network data acquisition runs in these examples or tests. Both tasks stay
in progress pending real DEV2 UI adoption, R2 legal evidence and V1 independent
validation. This increment does not silently implement or change those tasks.

### Failure, cancellation and retry

Execution exceptions no longer leave a session calculating forever. A successful
HTTP command response can carry calculation_state=error with result=null,
screening=null and calculation_error={code,retryable:true}. Codes are
calculation_failed, calculation_cancelled and calculation_snapshot_changed;
exception text/partial values are never returned. A fresh calculate command clears
the error, captures a new snapshot and can recover. Delayed replies cannot overwrite
this state because event_version advances for the terminal failure/cancellation.

Cancellation applies to staged pending jobs, not interruption of an already running
computation. Old jobs are rejected before execution/cancellation so they cannot
terminate a newer pending job. Begin captures the server's Screening binding;
Rule/input changes before execution require an explicit fresh calculation instead
of silently using a new legal snapshot under an old job.

B2 error/unknown/needs_expert can still accompany a valid assumed financial
simulation, per D02. Such a financial result is never legal approval. Fault-injection
tests distinguish whole computation failure from a separate B2 error envelope and
exercise real HTTP -> schemas -> ViewConsumer -> retry recovery.

### P5/P6 same-Site A/B candidate

`comparison.compare(baseline_view, alternative_view)` returns metrics with delta
defined as alternative minus baseline, monthly cash/debt/repayment/interest/fee
deltas, input paths changed and exact source/run identities. `comparison_current`
recomputes the pair to reject obsolete comparison snapshots after edit/recalculation.
Output scope is always scenario_only; legal status remains needs_expert. It never
produces cross-Site profitability ranking or automatic investment decisions.

Views must be current and valid against the actual request binding, same Site and
source snapshot/mode, valuation reference date, currency, month horizon/model,
quantity/accounting definitions, VAT basis, coverage and borrower/purpose. Missing
costs or stale/error/calculating runs suppress the entire numerical comparison.
Identical partial budgets may compare known cash/revenue/cost metrics, while
project_profit baseline/alternative/delta all stay null with partial_coverage.
A comparable result also returns `independent_values.{baseline,alternative}`: each
run's own summary value (integer or null). It keeps the baseline value when only the
alternative is missing a metric; the metric's suppressed delta contract is unchanged.
Unknown or Boolean numeric values never become monetary zero. Peak debt is defined
explicitly as max(opening principal + draws) before that month's repayments.

POST `/api/x1/compare` with exactly baseline_session_id, alternative_session_id,
baseline_event_version and alternative_event_version. The store locks both reads
and rejects a version conflict with409 before comparison, so an older client cannot
unintentionally compare newer inputs. Invalid requests return400; unknown sessions
404. Incompatible valid runs return200 with comparison.state=not_comparable,
reason and null metrics/periods; this is not a successful zero difference.
GET `/api/x1/comparison-schema` exposes the candidate JSON Schema.

Nine pure comparison tests and two HTTP regressions cover price/rate/timing deltas,
baseline immutability, partial/missing/stale/Boolean values, reference dates and
cross-Site/source/definition conflicts, pair invalidation and atomic event guards.
DEV3 screen/Brief adoption, tab refresh storage and notes remain their own tasks.
