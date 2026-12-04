# Peak Management API — `management-p0-1`

[OpenAPI 3.1 schemas](openapi.json) define the routes, required and optional
fields, nullability, response envelopes and version constants. Structural DEV1
schemas are based on [`dev1-v1.schema.json`](../../urban-renewal-data/contracts/dev1-v1.schema.json);
the existing runtime additionally checks semantic, cross-field and version rules.
Dates are ISO `YYYY-MM-DD`, months are `YYYY-MM`; JSON unknown keys are rejected
where requests have fixed fields. Business status and category strings are
caller-defined, not a claim that the product has approved a status taxonomy.

The service is offline and **not configured by default**. The Review HTTP server
returns `503 {"error":"management_storage_unconfigured"}` until a service is
explicitly injected. The memory repository is a test double; `store.py` remains an
unconnected SQLite prototype, not an approved production database. No authentication
or production persistence is provided.

## Routes

All paths are under `/api/management/projects`; all mutation bodies are JSON.

| Method and suffix | Purpose |
| --- | --- |
| POST `/` | Explicit proposal registration; identical retry returns 200, initial registration 201; divergent retry 409. |
| GET `/` or `/?proposal_id=...`; GET `/{id}` | List, proposal lookup, retrieve. |
| GET `/{id}/baselines/{version}` | Historical immutable snapshot and milestone dates. |
| GET `/{id}/baselines/{version}/calculations` | `{baseline, calculations}`: the baseline above plus historical calculations bound to that baseline version with `0 < forecast_version <= current`, input equal to the baseline `finance_input` and `calculated` status, newest forecast first. Server narrowing only; clients re-apply their binding checks and treat results as historical context. |
| POST `/{id}/baselines` or `/{id}/forecast` | Explicit baseline or forecast revision, with expected version and reason. |
| POST `/{id}/milestones` or `/{id}/milestones/{milestone_id}`; GET the ID path | Create, edit, or retrieve a milestone; edits return explicit downstream impacts. |
| POST `/{id}/risks` or `/{id}/risks/{risk_id}`; GET the ID path | Create, edit, close, or retrieve a business risk/action; closing requires resolution evidence. |
| POST `/{id}/actuals` | Store monthly actuals separately; confirmed zero, missing and unsupported are distinct. |
| POST `/{id}/calculations`; GET `/{id}/calculations/{calculation_id}` | Run supported version-bound X1/DEV1 scenario or retrieve current result. `?historical=1` explicitly retrieves historical context. |
| GET `/{id}/history` | Historical field changes, including calculation context; do not treat history as current output. |
| GET `/{id}/financial-comparison` | Monthly baseline, actual and forecast comparison plus version-bound DEV1 metrics. |
| GET/POST `/{id}/pf-schedule` | Read the two explicit PF dates or update one date atomically with the linked risk. |
| GET `/{id}/registration-decision` | Read the immutable registration decision or an explicit unsupported state. |

[MB1 contract](MB1_CONTRACT.md) defines the comparison rules, PF schedule and
registration decision reference. POST registration accepts an optional
`decision_reference` resolved by the server against a current X1 session.
An unknown session returns 404 `session_not_found`. A mismatched or already
claimed reference returns 409 `decision_reference_conflict`. A historical
calculation remains available via `?historical=1` after the forecast changes.
POST actuals accepts optional per-account `comparison_basis` without changing
the original actual response. Invalid comparison basis and invalid planned
ledger input return 400 `invalid_comparison_basis` and `invalid_monthly_ledger`.

Registration example (all identifiers synthetic and caller asserted):

```json
{"proposal_id":"proposal-1","site":{"id":"synthetic"},"plan_ref":"AB",
 "scenario_ref":"DEV1-synthetic-benchmark","source_snapshot":{"source_version":"synthetic-AB-v1"},
 "provenance":{"source":"synthetic"},"management_start_date":"2026-06-01",
 "baseline":{"assumptions":"synthetic"},"owner":null}
```

Actual request and response example (the request additionally includes
`expected_version` and `reason`):

```json
{"month":"2026-06","values":{"receipt":{"status":"confirmed","value":0},
 "payment":{"status":"missing","value":null}},"evidence":null}
```

Errors use `{"error":"code"}`. Examples: 400 `invalid_input` or
`invalid_dependency`; 404 `not_found`; 409 `version_conflict`, `stale_result`,
`finance_binding_mismatch` or `baseline_revision_required`; 422
`unsupported_calculation`, `invalid_finance_input`, or an X1 semantic reason;
405 `method_not_allowed` with an `Allow` header; 503 `management_storage_unconfigured` or `management_operation_failed`. Unknown routes return 404. For recognized routes, unconfigured storage returns 503 before method validation.

## Baseline and milestones

Registration creates immutable baseline v1. Creating a milestone requires
`baseline_date: null`; it does not retroactively change an existing baseline.
An explicit `POST /{id}/baselines` accepts `expected_version`, `snapshot`,
`reason`, optional `evidence` and optional `milestone_dates` mapping milestone
IDs to dates or null. A revision appends a baseline and versioned milestone date
entries, retaining earlier entries. Omitted milestone IDs carry forward their
previous value. The milestone response identifies `baseline_version` and includes
`baseline_history`; before its first revision this version is null. Forecast and
actual dates are separate. A stale revision or unknown milestone is rejected
atomically. Historical retrieval returns only milestones assigned by that version.
Change history records the revision and each milestone baseline date transition. A changed date records its downstream milestone, linked risk, and linked finance impacts; the revision response returns the deduplicated `impacts` and `review_required`. Unchanged dates produce no impacts. These are review flags, not automatic schedule changes or legal conclusions.

Milestone dependencies are explicit and acyclic. Updates identify downstream
milestones and linked risks/finance references for review; they do not reschedule
items or assert legal causality. Frontends should refresh the versions after each
mutation and handle 409 by reloading before retrying.

## Finance boundary

The supported model is `dev1-monthly-1.0` with the existing
`dev1-financial-1.0` request and `x1-finance-input-1` semantic scope. Save the
exact request as forecast `finance_input` before calculating. Management invokes
X1's semantic validation and X1 calculation path, checks the registered Site ID,
Plan ID, Scenario ID and `source_snapshot.source_version` against its binding.
For a Recorded Review site, an assumed Plan may use X1's
`assumed-plan@<source_version>` token when the saved judgment evidence
matches the registered Site ID, source version and 64-character snapshot.
The calculation retains the Plan token and remains scenario-only. The service
and records project, baseline, forecast, source, model and input hashes. Prior
unclassified `explicit_monthly_ledger_0.1` requests are unsupported (422).
Missing required values yield the existing blocked result; confirmed zero stays
zero. Unsupported classifications do not reach the engine. Results are scenarios,
not verified actuals, legal conclusions, PF approval or distribution eligibility.
Historical results remain available only as explicitly historical context.

## Persistent-backend follow-up

`Repository.transaction()` requires serializable isolation and atomic commit or
rollback. A future approved implementation must enforce unique proposal identity,
immutable baseline versions, reference integrity and version consistency across
processes. Run persistent-backend restart, concurrent registration and revision,
rollback, cross-project isolation, migration and recovery tests after that choice.
The synthetic tests here do not establish production persistence, real-project
financial correctness, legal applicability or release readiness; the overall task
must not be marked Done on this evidence.
