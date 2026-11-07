# Frontend API Consumer Contract — review_ui (v0.0.1)

> Scope: **documented from code**, not a new API specification or a production-readiness certification. Reviewed 2026-11-08 against default-branch `services/review_ui/{app.js,state.js,server.py,selection.py,sources.py}`, `services/x1_consumer/{api.py,sessions.py,CLAIM_HANDOFF.md}`, `services/review_ui/{README.md,CLAIM_QA.md,DEV2_QA.md}`. The repository may change after this review. Recheck against the PR merge SHA before relying on it. No test suite was executed as part of this documentation-only audit.

## Ownership and authority

- **Service request validation / response behavior**: Python `services/x1_consumer/api.py`, `sessions.py`, `pipeline.py`; source selection: `services/review_ui/server.py` and `selection.py`.
- **Actual frontend field consumption**: `services/review_ui/app.js`, `state.js`. These are stronger evidence for current use than task prose.
- **Schema authorities**: `services/x1_consumer/schema.json`, `comparison.schema.json`, `services/data_adapter/schema.json`, `services/screening_adapter/schema.json`, plus finance-input contract. Use the live `GET /api/x1/{schema,comparison-schema,source-schema}` and `GET /api/b2/schema` introspection routes for source definitions. This file is deliberately a *consumer map*, not a duplicate full schema.
- **Product meaning**: Notion Product Specification/P9; do not convert an unknown official area/edition/legal answer or assumed finance into a verified claim.

## Runtime and transport

`python -m services.review_ui.server --port 8767` starts a **loopback, same-origin offline UI**, not an authenticated production service. `server.Handler` subclasses X1 `ApiHandler`. JSON POST body required with `Content-Type: application/json`; X1 rejects malformed/duplicate-key/non-finite JSON and bodies over 1 MiB, and restricts Origin when present. Responses have JSON `error` on failure; the frontend `api()` throws on non-2xx. Non-GET mutation requests should not be treated as safely retryable without the documented operation key. The in-memory `SessionStore` does not survive server restart.

## API inventory — code-confirmed

| Method / path | Frontend caller / purpose | Required or allowed request | Successful response / use | Server authority |
| --- | --- | --- | --- | --- |
| GET `/api/review/source?case=...` | `app.js` inspectSource; display recorded/mock and failure fixtures | one `case` only; `mock,recorded,empty,auth_error,timeout,source_failure,stale,version_changed` | inspect wrapper with `response`, `fixture_case`, `simulated`; underlying `response.state/mode/records/snapshot_id/freshness`, optional explicit `fallback` | `review_ui/server.py,sources.py` |
| POST `/api/review/sessions` | create baseline and alternative from explicitly selected Source | **exactly** `source_case:string`, `source_snapshot:string`, `site_id:string`, `use_fallback:boolean`, `confirm_assumptions:true` | HTTP 201 `{session_id,event_version,view,source_selection}` | `review_ui/server.py,selection.py` |
| POST `/api/x1/sessions` | create fixture session without selected Source | optional `case:string` (default synthetic); other keys rejected | HTTP 201 `{session_id,event_version,view}` | `x1_consumer/api.py,sessions.py` |
| POST `/api/x1/sessions/{id}/commands` | edit, undo, attach Screening, calculate | exact base keys `operation,operation_id,revision`; `edit` adds `request`, `attach_screening` adds `input,rule_id,mapping`, `undo`/`calculate` no extras. Server additionally supports `begin`, `complete`, `cancel` | `{session_id,event_version,operation_id,view}` plus `job_id` for begin | `x1_consumer/sessions.py` |
| POST `/api/x1/compare` | compare baseline/alternative | exactly `baseline_session_id,alternative_session_id,baseline_event_version,alternative_event_version` | `{comparison,baseline:{session_id,event_version},alternative:{session_id,event_version}}` | `x1_consumer/api.py,sessions.py` |
| GET `/api/x1/sessions/{id}` | refresh current session | path ID | `{session_id,event_version,view}` | `x1_consumer/api.py,sessions.py` |
| DELETE `/api/x1/sessions/{id}` | close previous sessions after re-create | path ID | `{deleted:true}` | `x1_consumer/api.py` |
| GET `/api/x1/{schema,comparison-schema,source-schema}`, `/api/b2/schema` | introspection, **not currently a browser app.js call** | none | full source JSON schemas | `x1_consumer/api.py` |
| GET `/health`, `/api/x1/examples?case=...` | diagnostics / offline examples, **not main app workflow** | optional example case | status or sample view | `x1_consumer/api.py` |
| POST `/api/b2/evaluate` | service transport, **not directly called in app.js** | Screening transport request | B2 evaluation | `x1_consumer/api.py` |

### UI field consumption / parsing map

| UI region or behavior | Exact consumed response path(s) (representative) | Notes |
| --- | --- | --- |
| Source inspector | `inspect.response.state/mode/records[]/snapshot_id/freshness.reference/freshness.retrieval/limitations`; `records[].fields.*.{value,evidence}`; `evidence.{status,reference_date,retrieved_at,spatial_scope}` | Fields are iterated dynamically. A field's null is rendered Unknown, not 0; optional `response.fallback` only on explicit selection. |
| Source identity/metadata after creation | `session.view.source.records[0].fields`, `source.source_version`, `source.freshness`, `view.mapping.site_id`, `view.mode`, `view.source_state`, `view.snapshot_id` | Selected source establishes identity/context only; does **not** populate financial quantities/prices. |
| Finance input controls | `view.request.plan.areas.building_footprint_m2`, `view.request.scenario.price_rows[0].price_krw`, `view.request.scenario.construction_rate_krw_m2`, `view.request.finance.loan.annual_rate_bps.value` | Inputs interpreted with their schema units: KRW, m², basis points. UI converts input strings/numbers; consult actual finance schema before changing type/precision. |
| Session lifecycle | `session_id`, `event_version`, `view.revision`, `view.request`, `view.calculation_state`, `view.source_state` | Commands use UUID `operation_id` and current revision; replies accepted only for same session and increasing `event_version`. |
| Finance periods | `view.result.status`, `view.result.binding.{site_id,plan_version,scenario_version,model_version}`, `view.result.periods[].{month,receipts,payments,debt_draw,principal_repayment,interest_paid,closing_cash,closing_debt,cash_deficit}` | Money fields are displayed in KRW; figures hidden unless `ReviewState.current()` passes. `result.quantity.values.total_gfa_m2` is displayed as m² or uncalculated. |
| A/B and Brief | `compare.comparison.state`, `comparison.metrics.maximum_cash_deficit.alternative`, `comparison.metrics.closing_cash.delta`, returned `baseline/alternative.event_version` | Compare only when both runs current and response versions match. No actual PF eligibility or distributable amount inferred. |
| Claim display | `view.claim_boundary.{version,source_snapshot,plan_version,axes,mode,source_state,usage_rights,legal_rule_active,legal_threshold,missing_inputs}`; each `axes[k].{state,reason,as_of,scope,next_action}` | Fixed axes: catalog, official_identity, spatial, administrative_edition, legal_applicability, finance_input, scenario. Claimed states: eligible, limited, blocked, unknown, not_tested. Missing/version-mismatched claim renders contract-not-connected. |
| Finance safety | `view.finance_safety.{version,semantic_validation,support,reason,unsupported,warnings,next_action,distribution_eligibility,actual_pf_eligibility}` | `state.js` recognizes `x1-finance-safety-1`, semantic validation `not_assessed`, and explicitly **not_assessed** distribution/actual PF eligibility. Unsupported/refundable input semantics must not become a valid financial conclusion. |
| Same-tab recovery | frontend `sessionStorage`: `case,baseline,alternative,decision,note,sourceSelection,version` | Persists **input and review context only**. No previous Run, calculation or original source rows. Restore re-creates sessions and must recalculate/revalidate snapshot. |

**Important:** `app.js` reads some optional properties via optional chaining and renders backend numeric fields using `num()`. This consumer map does not assert that every listed field is mandatory across all service modes. Source-level required/nullable/precision rules remain with JSON schemas and request validators.

## Errors, freshness, invalidation

- `api()` rejects HTTP errors by extracting `error` from JSON. Representative validated codes: `json_required` (415), `content_length_required` (411), `body_too_large` (413), `origin_not_allowed` (403), `invalid_command` (400), `revision_conflict` (409), `comparison_snapshot_conflict` (409), `session_not_found` (404), `source_snapshot_changed` (409), `source_not_selectable` (409), `selected_site_not_found` (409), `session_capacity` (503), `invalid_session_input` (422). See validators for exhaustive codes.
- `ReviewState.accept()` rejects cross-session, duplicate or older event replies. `ReviewState.current()` requires current calculation, matching binding Plan/Scenario/Site, acceptable source state, and compatible Claim/finance-safety versions when present.
- On edit, Undo and calculate the UI clears prior result/comparison/Brief **before** awaiting the API; stale numbers must not reappear after failure or restore.
- `No Data`, actual zero, normal filter-empty, auth/timeout/source failure, legal Rule OFF, scenario-only, model unsupported and unassessed finance semantics are **not interchangeable**.
- `sourceSelection` requires explicit confirmation; selection re-reads server-owned source and rejects mismatched snapshots. A recorded fallback does not erase the original source error.
- Authenticated production roles, permanent multiuser sessions, live official data and actual-site PF/legal eligibility are not claimed.

## Validation evidence and open verification

Read directly: `app.js`, `state.js`, `server.py`, `selection.py`, `sources.py`, `api.py`, `sessions.py`. Prior recorded tests: `services/review_ui/DEV2_QA.md`, `CLAIM_QA.md`, `services/review_ui/state.test.cjs`, `tests/test_review_ui_flow.py`; schema and pipeline/comparison/failure tests in existing services. **Not rerun during this documentation pass.**

Before PR acceptance, run `node --check services/review_ui/app.js`, `node --test services/review_ui/state.test.cjs`, `python -m unittest discover -s tests -p 'test_review_ui*.py' -v`, then inspect a real composed browser runtime for selected-source → assumed finance → A/B → Brief. A pure HTTP/DOM double test is not browser E2E.

### Documentation gaps / risks to investigate, not automatically implementation defects

1. There was no single, versioned frontend consumer map spanning review source selection, X1 sessions, Claim and finance-safety — this file fills that documentation gap.
2. `app.js` combines network transport, response mapping and rendering. Before adding screens, decide whether a small typed/validated consumer adapter is warranted; **do not refactor solely for documentation**.
3. Confirm that `CLAIM_HANDOFF.md`'s DEV4-A and `CLAIM_QA.md`'s DEV5 versioned response projections are available on the **same merged, deployed runtime**. Their recorded PR-sha compatibility is not by itself release proof.
4. Confirm null/missing fields and status values for *all actual runtime modes* against authoritative JSON schema and negative fixtures; some view projections and error codes are validated in Python rather than one shared OpenAPI document.
5. Existing offline source inspector fixtures are **not** national live coverage or proof of official geometry/approval.

## Change policy

When changing a frontend-consumed API field, update the server schema/validator and fixtures/tests first, then this endpoint/field map and the relevant app.js/state.js consumer in the **same PR**. Describe whether the change is additive or breaking, any existing snapshots it invalidates, and the test + actual browser result. Notion should link this document and own milestones/decisions only; do not paste and fork JSON contracts into Notion or Wiki.
