# Review UI API contract

## Ownership and sources of truth

- **Review UI** owns requests, state, and presentation. Start with the [React entry](../../frontend/src/main.tsx), [API client](../../frontend/src/api.ts), [state selectors and restoration](../../frontend/src/state.ts), and [startup instructions](README.md).
- **Providers** own routes and wire behavior. Read [Review UI server](server.py) and [source selection](selection.py) for inspection and Site binding, then [X1 API](../x1_consumer/api.py) and [session store](../x1_consumer/sessions.py) for session and comparison behavior. X1 delegates screening and calculations to the existing services. The UI displays their results.
- **Schemas** define payloads inside the HTTP responses. [B1](../data_adapter/schema.json) covers the inspected source, [X1](../x1_consumer/schema.json) covers the session view and references B1/B2, [B2](../screening_adapter/schema.json) covers screening, and the [comparison schema](../x1_consumer/comparison.schema.json) covers comparisons. The [DEV1 exchange schema](../../urban-renewal-data/contracts/dev1-v1.schema.json) covers the engine boundary. The X1 schema only partially constrains nested requests, results, Claim, and Finance Safety. Use code and tests for route wrappers and cross-payload bindings.
- **Fixtures and checks** live in [source fixtures](../../tests/fixtures/b1/), [DEV1 fixtures](../../urban-renewal-data/fixtures/dev1/), [HTTP tests](../../tests/test_review_ui.py), [state tests](../../frontend/tests/state.integration.ts) and the [Chrome replay](../../tests/rt6_browser.py). Use these for examples and expected behavior. Approved product policy lives in [Product Specification](https://app.notion.com/p/37b605450adc8264889b818faf50a032).

## Invariants

P34의 공통 요청·Manifest·다운로드와 워크북 열 매핑은 [투자 검토 Excel 계약](INVESTMENT_EXPORT.md)에 기록한다.

P33의 세션 역산 경로와 전송 예시는 [투자조건 역산 제품 인계](../../experiments/p33-integrated/PRODUCT_HANDOFF.md)에 있다. Risk의 기존 단변량 API와 별도로 현재 X1 Run을 바인딩한 선택 기능이다.

P35의 조건 평가·프로필·P33/P34 연결 및 인계는 [기업 심사 기준 계약](CORPORATE_POLICY.md)에 있다.

- **Official evidence and assumptions.** A selected source binds Site identity and provenance. Plan and finance values retain their assumed status. Unverified identity, boundary, and approval edition stay unverified independently of scenario calculation.
- **Null and zero.** Preserve null for unknown or unsupported values. Zero represents an explicit value or a successful empty result. Keep failed or stale retrieval distinct from an empty result.
- **Stale snapshots.** Keep session, event, and result bindings aligned with current inputs and source. Edit, undo, or incompatible replies invalidate old results and comparison deltas. Restore inputs and context, then recalculate.
- **Rule OFF.** Keep unapproved real rules inactive, legal status at `needs_expert`, and unknown thresholds null. A supported assumption-based scenario can still calculate.
- **Finance safety.** Surface unsupported inputs and warnings, and suppress results when the current model cannot calculate. Scenario output carries no actual PF or distribution eligibility. See the [finance safety handoff](../x1_consumer/FINANCE_SAFETY_HANDOFF.md).

## 등록 후보와 전국 후보의 기록 사업지 검토

`GET /api/review/project-source?catalog_id=…`는 카탈로그 스냅샷과 원본 행 번호로 사업지를 조회하고
`review-source-1`의 `response.project_review`에 결과를 반환한다. PostgreSQL 모드에서는 검토된 신원
연결과 공식 사업번호로 해당 판본의 `observations` 및 `notices`를 조회한다. 관측은 금액·단위·문서·판본·
기준일·출처·검증 상태·범위를 포함하고, 도급 공시는 시공사 지분액·컨소시엄 합계·시공사 수주상황의
구분과 VAT 기준을 보존한다. 고시의 원문 확인과 문서 등록 정보 확인은 각각 표시한다.

- 상세 근거가 없는 카탈로그 행은 200 `catalog_only`를 반환한다. 등록된 공식 번호가 없으면
  `official_project_id=null`이며 `unavailable_fields`에는 확인 가능한 관측이 없는 항목을 담는다.
- 잘못된 카탈로그 식별자는 400, 존재하지 않는 행이나 연결되지 않은 등록 후보는 404, 세션 생성 시
  선택 스냅샷이 바뀌면 409, DB 조회·연결된 자료의 무결성 실패는 503이다.
- 같은 경로에서 단일 `site_id`도 조회할 수 있다. 등록 사업지는 DB의 검토된 연결을 사용하고,
  미연결 카탈로그 사업지는 `catalog:<catalog_id>`를 사용한다. 파일 모드는 카탈로그 정보만 제공한다.
- `observations`와 `notices`는 열람용이다. 기존 `spatial` 및 `finance` 출처 목록과 DEV1 시작 입력은
  이전에 지원된 두 사례의 범위를 유지한다. 신규 관측이 Finance 입력을 바꾸지 않는다.

`POST /api/review/sessions`의 기존 명시 확인 요청에 `catalog_id`를 추가하면 동일한
사업지·자료 스냅샷을 다시 확인하고 기존 X1 세션을 생성한다. 이 경로는
`source_case=recorded` 및 `use_fallback=false`를 요구하며 독립 분석 재결속을 받지 않는다.
고척4의 인가 대지·건축·총연면적은 각각 독립된 필드이며, 분양공고 세대·면적·가격은
최초 공고 범위에 한해 초기 DEV1 값이다. 신당10의 총세대·임대는 변경 계획 값이다.
필지 교차, 정비구역 면적, 획지 면적 등은 공사비 기준면적에 대입하지 않는다.
가격은 최초 공고 금액이며 계약 또는 수납 실적을 의미하지 않는다.
`catalog_id`가 없는 기존 명시 확인 요청은 과거 저장 입력의 재구성 및 회귀·호환성
호출에 사용된다. 기존 가정의 출처와 보관 판본은 그대로 비교한다.
월별 일정, 공사비 기준·지출 분해 및 금융 약정의 누락은 차단 상태와 null 결과를 유지한다.

프로젝트별 P32 자료는 검토 대상 이름을 표시하는 읽기 전용 참고 모드로 진입한다.
현재 세션에서 가격을 채택하려면 기존 P32 공식 판본·비교 표본·승인·명시 확인 조건을 만족해야 한다.

## B2 historical ratio diagnostics

`POST /api/b2/evaluate` accepts the existing `b2-screening-1` request unchanged.
An alternative request is `{ "ratio_diagnostic": { "binding": { "site_id": "…",
"site_version": "…", "source_snapshot": "…" }, "evidence": { … } } }`.
`evidence` uses the `RatioEvidence` fields in `services/screening_adapter/ratio_evidence.py`:
the site, metric, scope, definition, dated edition and source are explicit; plan limit,
approved value, gross area and FAR-counted area remain independent decimal strings or null.
Unknown fields, invalid decimal strings and non-boolean attestations are rejected with HTTP 400.

The alternative response is `b2-ratio-diagnostic-1`, with the supplied binding and evidence,
`evidence_status: caller_supplied_unverified`, independent `arithmetic` and `comparison`,
`legal_status: needs_expert`, `legal_threshold: null`, `active_real_rules: 0`, and
`legal_approval: false`. A `non_comparable` comparison has a reason and null delta;
it is not a legal violation. A numeric comparison is historical arithmetic conditional
on caller-supplied attestations; the service does not independently authenticate them,
verify the Site/snapshot, or establish a currently applicable limit. A missing FAR-counted
numerator is never replaced by total GFA. The client must bind the request and response to
its current selected Site, version and source snapshot, and discard stale, mismatched or
restricted contexts. This operation does not attach evidence to a Review session or turn
on a legal rule. The Review client only submits a uniquely matching, Site-bound ratio
from the existing historical notice packet and refuses caller claims of verified source
or resolved FAR category. It cannot request a Wondae diagnostic until an appropriately
bound Wondae evidence packet exists. Callers must preserve source-specific rights and limitations.

## BF1 handoff for DEV8

1. Create the unbound Finance session with `POST /api/x1/sessions` and `{"case":"synthetic"}`. Commit pending form edits through `POST /api/x1/sessions/{id}/commands` before preview. Capture the origin's `session_id` and current `event_version`. Preview uses the committed `view.request`; a completed origin calculation is optional.
2. Inspect `GET /api/review/source?case=recorded`. Preview the chosen record's `site_id`, `version` and display identity, and the response's `mode`, `source_version`, `snapshot_id`, freshness and limitations. Show official verification as unknown and the four values below as assumed. A failed primary source and any Recorded fallback require separate display and explicit fallback selection. Cancel locally before sending confirmation and preserve the origin session, its draft key and notes.
3. Send `POST /api/review/sessions` on confirmation with the fields below. Use a new operation ID for a new confirmation and the same ID and body to retry an uncertain response. The original five-field selection request continues to create an uncalculated Site-bound session with defaults.

```json
{
  "source_case": "recorded",
  "source_snapshot": "<snapshot_id from the inspected source>",
  "site_id": "<chosen record site_id>",
  "use_fallback": false,
  "confirm_assumptions": true,
  "rebinding": {
    "origin_session_id": "<synthetic session_id>",
    "origin_event_version": 3,
    "operation_id": "<unique confirmation ID>"
  }
}
```

| Assumed input | Path in `view.request` | Evidence status path |
| --- | --- | --- |
| General sale price in KRW/unit | `scenario.price_rows[0].price_krw` | `budget.base_evidence.general_sale.status` |
| Direct construction cost in KRW/m² | `scenario.construction_rate_krw_m2` | `budget.base_evidence.construction.status` |
| Annual interest in basis points | `finance.loan.annual_rate_bps.value` | `finance.loan.annual_rate_bps.status` |
| Building footprint in m² | `plan.areas.building_footprint_m2` | `plan.evidence_status` |

4. HTTP 201 returns `session_id`, `event_version: 0`, `view`, `source_selection` and the echoed `rebinding` object. `source_selection` echoes the five selection fields and includes `selected_mode`, `original_state`, and `mapping_verified: false`. The view includes the new request, a current `calculated` result, its input snapshot and binding, the request sequence, and the source and screening context. Use that new request and run as the Site baseline. Site-scoped Plan and Scenario IDs are derived from the selected Site and snapshot so a separately confirmed session on the same snapshot can serve as the editable alternative. All other modeled inputs come from the server's assumed template.
5. Publish the destination under a separate UI context and storage key only after validating the active confirmation token, echoed origin event/operation, selected Site and its version, source mode/version/snapshot, and the new request and run binding. Keep the origin session and its persisted inputs and notes independently accessible. Discard late replies from abandoned or superseded confirmations. A browser abort can race with server commit. If an abandoned creation succeeds and its ID is known, release only that destination with `DELETE /api/x1/sessions/{id}`.
6. Refresh with `GET /api/x1/sessions/{id}`. Validate the session and immutable context, event/revision ordering and run binding before showing results. Refresh reads the bound snapshot. When source inspection changes the snapshot, hide the result and require fresh confirmation. For edits, undo, and reattachment use the existing revision and operation ID fields. Hide the prior result on edit or undo, reattach screening for the new Plan revision, then calculate. Compare two current same-Site sessions through `POST /api/x1/compare` with `baseline_session_id`, `baseline_event_version`, `alternative_session_id`, and `alternative_event_version`. Ignore responses for a superseded pair. Cross-Site or incompatible results return `not_comparable`, a reason and null metrics/periods. Different revisions of the same Plan/Scenario lineage may be compared when each run is current and its accounting basis matches.

| HTTP status | Error codes and UI handling |
| --- | --- |
| 400 | `explicit_assumed_mapping_required`, `invalid_source_case`, `invalid_rebind_request`. Return to preview and require valid confirmation. |
| 404 | `session_not_found`. The origin or the previously created target is gone. After restart, restore inputs and notes from the independent draft, recreate the origin, and preview and confirm again. |
| 409 | `source_not_selectable`, `source_snapshot_changed`, `selected_site_not_found`, `rebind_recorded_site_required`, `rebind_origin_not_synthetic`, `rebind_origin_changed`. Refresh and require confirmation against the current context. `operation_id_conflict` means the key was already used for another confirmation. `rebind_target_changed` means a successful destination has since advanced. Refresh the known destination. `comparison_snapshot_conflict` invalidates the pair. |
| 422 | `rebind_incompatible_assumptions`, `rebind_calculation_failed`. Keep the origin and show the failure. |
| 503 / 500 | `session_capacity`, `command_capacity`, or `source_selection_failed`. Keep the origin and treat any uncertain transport outcome as unresolved until retry. |

This contract covers dated Recorded catalog identity and the shipped single-row, assumption-based Finance model. The existing Review source route has no Live Site selection contract. Mock selection remains available through the existing non-rebinding flow for fictional examples. Neither a successful rebind nor a Recorded candidate verifies official identity, legal applicability, actual project economics, or PF eligibility. Browser note/storage handling and the React workflow belong to DEV8. Session and retry records are process-local and bounded.

### DEV8 product boundary

The Recorded Site action is available within a committed, unbound Assumed Finance review. It previews the four values and explicitly selected snapshot, retries an uncertain confirmation with the same operation ID, and opens the validated reply as a separate Pipeline case. The origin and destination retain independent same-tab input records and process-local sessions. Cancelled or superseded replies release only the validated destination where its ID is known.

The ordinary Site-selection endpoint recreates a default Plan/Scenario lineage. It cannot recreate a stored rebound lineage after the original live session has expired, or independently clone a rebound Plan as an A/B baseline. Saved inputs remain viewable. The app requires a new BF1 confirmation for a new rebound context and does not treat default-lineage runs as equivalent.

## Run the checks

From the repository root with Python and Node available:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest tests/test_bf1_rebinding.py tests/test_review_ui.py services/x1_consumer/test_api.py services/x1_consumer/test_comparison.py -q
python -m tests.rt1_http_runner
```

Use an LF checkout on Windows (`git clone -c core.autocrlf=false`) because the screening adapter verifies the upstream source bytes.

The root Python suite and loopback React contracts run in CI. See the [startup instructions](README.md) to replay the built Review app in Chrome. I1 owns product-level integration.

## Pipeline Site references

- A B1 provider may attach `records[].verified_site_identity` only when authoritative records establish the official Site ID, jurisdiction, full business scope, applicable administrative edition and the links to the selected catalog record. References must identify those source documents. The attestation binds the B1 site ID, site version, source version and snapshot ID. Compute the snapshot digest with the attestation content included, omitting its `source_snapshot` backlink, then attach that digest as its backlink. Catalog field provenance keeps its existing statuses.
- X1 publishes the attestation under `claim_boundary.verified_site_identity` only for a single matching selection with current source retrieval and reference dates. In that case `official_identity` and `administrative_edition` are both `eligible`. Review source selection preserves the original snapshot when narrowing the records. React checks the claim against the selected B1 record and session binding before grouping.
- Pipeline keys its shared Site reference on the verified official ID, jurisdiction, business scope and exact administrative edition. A matching name, local code or older notice cannot link editions. No approved edition-equivalence evidence is implemented. Deal IDs, evidence, drafts and live sessions stay per deal. Stored drafts restore inputs, judgments and notes after reload. Live Runs remain available when switching between verified deals within the current app instance.
- Recorded Gocheok 4 has an observed OA-22856 catalog row. The retained Seoul project ID and dated Guro notices do not establish the selected row's controlling edition and full applicable scope in the presence of the unresolved 2026 disclosure. No verification is attached. The positive HTTP integration injects a fictional catalog at the B1 provider boundary.

## DEV10 historical notice evidence

`GET /api/review/source?case=recorded` may supply `response.legal_notice_evidence`.
An explicitly chosen Recorded fallback can carry the same field under `response.fallback`.
The existing selected-session response retains it in `view.source` for the matching Site.
The field is optional. It binds the reviewed historical association to `site_id`,
`site_version`, `source_version`, and `source_snapshot`. The original B1 snapshot
continues to identify catalog data and saved selections. The evidence `version`
digests the notice packet and its bound context so the Reader can invalidate a
comparison independently of catalog changes.

The packet carries the official project ID, official gazette URLs, publication dates,
PDF page and section locators, document SHA-256 values, and two sets of published
observations. Decimal strings retain the displayed source precision. The 2026
change record carries metadata only, with change details, effective date and current
disclosure status set to null. This evidence is separate from B1 catalog fields,
the verified identity attestation, legal rule inputs, and Finance assumptions.
Optional `history` extends the original two-element `notices` array and the
metadata-only `change_record`. The extension contains dated gazette editions,
chronological administrative events, explicit change descriptions with locators,
and calculated edition deltas. `attributed_approval` remains null for a delta
that spans approvals without a verified link. Event dates distinguish publication,
administrative listing and document production. The dated 2026 metadata records
official nonpublic access. Its change contents and effective date remain unknown.

`history.ratios` separates approved values, independent arithmetic, the published
site area, footprint, total gross floor area, and FAR-counted floor area. An optional
plan limit has its own source, edition, date, and binding to the compared edition.
Missing inputs leave the arithmetic or limit comparison unresolved. The B2
evaluation request and result contracts are unchanged.

`history.buildinghub` compares offline normalized captures with matching query scopes
and complete page coverage. Counts and record changes describe query results.
Incomplete collections suppress the whole-query difference. The November 7 capture
preserves normalized dates but lacks raw date fields. The November 22 projection
keeps page query, capture time, response digest, and the normalized IDs, area and
date fields used by the comparison. The comparison preserves null official
amendment links. The cross-source gross floor area difference stays provisional
until scope and approval edition are linked.

The Reader exposes independent historical comparison and current applicability states.
Unresolved applicability holds the legal determination with Rule OFF and a null
threshold. Assumed Finance keeps its existing eligibility rules. A stale or
mismatched binding suppresses the prior projection. Optional restricted usage
rights on the notice packet or on one of its records suppress the packet.

The Brief stores the notice references and evidence version at judgment time.
A changed evidence version requires rechecking even when the B1 snapshot matches.
Legacy Briefs without judgment evidence keep that history unavailable.

Run `python -m tests.dev10_reader_runner` for direct Review route and frontend
state coverage. Add `--http` for a loopback transport check.
Its current Reader uses the evidence bound to the current session.

## FS2 Risk over Review HTTP

The existing Review server exposes these same-origin routes under `/api/x1/sessions/{session_id}/risk`.

| Method and suffix | Request | Response |
| --- | --- | --- |
| `GET /baseline` | No query or body | Complete current RS1 baseline reference |
| `POST /run` | `baseline`, `operation_id`, `variable`, `values`, `goal` (object or null) | RS1 group in `calculating` or `finished` state |
| `POST /result` | `baseline`, `operation_id` | Same group, rechecked against the current session event |

The result lookup posts the complete reference in the body. Use the existing JSON, origin and no-store rules. The path session and body session must match. The RS1 store owns request validation, limits, replay and lifecycle errors. An unavailable session or operation returns 404. An invalidated baseline, unsupported current baseline or conflicting operation returns 409 with an explicit reason code. Retry a lost response using the same operation ID and payload. A changed request needs a fresh ID. Results are scoped to one process and current session event.

The client validates the reference against the active Site, Plan, Scenario, Run, accounting scope and horizon, and re-reads the group before display. An edit, Undo, recalculation, source or workspace change drops the current Risk display. Results are assumption-based and stay out of same-tab draft persistence and the Decision Brief. See the [RS1 input and result contract](../x1_consumer/RISK_HANDOFF.md).

### Fixed Gocheok 4 R5 example

Create an offline session with `POST /api/x1/sessions` and `{"case":"r5_gocheok_hybrid"}`, then calculate with the normal session command before requesting a Risk baseline. This opt-in example uses the pinned R5 input and a production semantic declaration for the partial scenario. Standard Recorded selection uses the existing single-row assumption model.

The fixed example returns HTTP 400 with `r5_fixed_source_or_scope_changed` if the input or archived binding differs from the pinned case, or `r5_fixed_source_unavailable` if the required fixture cannot be read. The fixed example retains partial coverage, null project profit and unverified Site identity.

## 고척4 계약 속도·수납 시차 A/B

`POST /api/x1/sessions/{session_id}/sales-timing` accepts `event_version` and `inputs` for the current recorded Gocheok 4 review. The request contains shared `funding` and separate `baseline` and `alternative` scenarios. Each scenario supplies a month-to-new-contract-count map, an assumed second-deposit month offset, a normal move-in balance month, a nullable catch-up rule and a nullable installment deferral (number, share in basis points, and months). The catch-up rule must be explicit when a nonzero cohort contracts after a payment month.

Both cases use the 2025-05 to 2028-08 monthly horizon and the pinned initial notice inventory. Cumulative whole-won rounding applies the published inventory mix proportionally to the entered counts and reconciles the residual in the balance. The service applies the notice's next-banking-day rule to the six published dates, then resolves catch-up, then defers the selected share. It reports actual model collections by month and out-of-horizon principal separately. The fixed documented dates are a versioned calendar projection. Contract-relative terms are monthly assumptions.

Shared funding supplies opening cash, a month-to-KRW construction payment map, annual basis points, and either no loan or one draw with full repayment in a chosen month. Other cash flows, including opening debt, are zero in this partial scenario. The current DEV1 engine uses exact whole-won allocation overrides for construction and sale collections. Existing run requests and bindings are compatible. Peak borrowing uses opening debt plus draw before repayment, and interest uses opening debt. The comparison cannot create an automatic draw.

The response echoes inputs, session/event and source snapshot and includes source dates and conditions, outcome metrics, both scenario ledgers and diligence items. It is read-only with respect to existing sessions. An event mismatch returns 409, invalid inputs or ineligible Site return 422, and a calculation failure returns 500. The frontend clears current timing results on edits or workflow changes. This calculation is `scenario_only` and is scoped to the A/B review and Decision Brief.

For each nonzero contracting cohort, the balance month must be at or after the second deposit and the last normal installment after banking-day adjustment and catch-up. An earlier balance returns HTTP 422 with `sales_timing_balance_before_normal_payments_baseline` or `sales_timing_balance_before_normal_payments_alternative`, which identifies the field to correct. Collection delay runs after this validation and may move installment receipts past the balance month or horizon.

Regression check: `python -m pytest tests/test_sales_timing.py -q`.

## FS6 / FS9 D11 in Deal Studio

The production Review entry passes the selected X1 session to the D11 mode. D11 uses the current-result selector, B1 snapshot binding and DEV1 `general_sale` / `construction` cost-and-revenue lines, C1 assumed GFA, and DEV1 monthly cash flow. The project values retain model scope. D11 has no cross-perspective delta. Unapplied inputs, a stale binding or an unavailable source suppress dependent amounts.

F05 is the DEV1 `lines[id=construction,side=cost]` model amount. `provenance.c1_binding` identifies the model input and `vat_basis` describes the accounting line. Neither provides a verified construction contract reference. B1 Site fields and the X1 Claim axes also provide no authorized F12 projection. A supported F05-to-F12 link requires a provider-confirmed relation from that exact cost scope to an F12 record bound to the selected Site/version and source snapshot, with the effective document edition, contract identifier/scope, parties, reference date, VAT basis, and separate value and document access decisions. There is no such endpoint or response field today. The F05 action therefore opens the existing unavailable state at the originating item and emits no contract amount or document URL. F07–F11 likewise lack an authorized rights-value projection. F02/F15 have no verified stage-to-effective-edition and permitted-document binding; the conceptual 2D stage strip and Rule OFF remain available.

The D11 contract test uses the same Review HTTP runner above. I1 owns the rendered 1440 CSS px experience, including the Close, browser Back and Escape interactions, focus restoration and preservation of inputs and notes.

## FS4 Spatial Studio Plan A/B

The production Plan editor shares the Composition building-footprint draft and submits through the existing X1 edit command. Cancel resets the local footprint, Undo uses the current session revision, and the baseline inputs are read-only. The edited footprint is a different field from the C1 construction-cost basis.

The draft footprint difference requires a common Site and Site version, source snapshot and Plan source version, supported scope and compatible area definition. The applied table consumes each session's current DEV1 result quantity only when the C1 Site, Plan ID/revision, source edition, model version and quantity input hash match that run. An independent baseline run comes from the existing A/B flow. Only compatible per-row values produce a delta, including an explicit zero. A blocked DEV1 result, unavailable C1 binding or missing affected quantity yields no affected delta. There is no standalone production endpoint for an unsaved draft's quantity or for reconstructing a rebound baseline after its originating context is unavailable.

## Administrative boundary context

`GET /api/atlas/administrative-boundaries?bbox=west,south,east,north&zoom=...` is same-origin and subject to Alpha access. It reads a single explicitly configured `ATLAS_ADMIN_BOUNDARY_EDITION` through the Source & Geo pool. Real and explicitly synthetic editions are supported and labelled. Missing edition or non-Postgres mode returns `unavailable`; database or response processing failure returns `query_failed`. Zoom selects sido below 8, sigungu below 12, and eup/myeon/dong thereafter. Results include classification, edition, provenance and reference date, with unknown geographic coverage. Viewport filtering is indexed and output is capped at 100 features and 250,000 bytes; truncation returns `partial`. Empty and outside are distinct. This context is not a redevelopment boundary, legal membership, or a complete basemap.

## Atlas parcel map

`GET /api/atlas/display-parcels?bbox=west,south,east,north&zoom=...` is the map-only delivery path. Its default minimum zoom is 15, default cap is 5,000 (configurable with `ATLAS_PARCEL_MIN_ZOOM` and `ATLAS_PARCEL_CAP`, with the latter bounded to 1–5,000), and width/height are bounded to 0.1 degrees. A capped response is `state: partial`, `coverage: partial`, `reason: feature_limit`; returned features are spatially ordered, not evidence of complete coverage. Duplicate PNUs are omitted and reported as `identity_conflict`. Features retain PNU, edition, address and original source geometry area, but omit membership and raw analytical attributes. `geometry_role: display_only` prohibits using the output geometry for area, overlap, official membership, legal or Finance/Decision analysis. At zoom 15–16 the PostGIS display path removes only exactly repeated vertices; no boundary-displacing simplification is asserted. Detailed lookup, candidate outlines and reference intersections continue to use source geometry and their existing evidence contracts. Database errors do not establish coverage.

`GET /api/atlas/parcels?bbox=west,south,east,north&zoom=...` returns active-edition parcel geometry, source editions and coverage; missing inventory and excessive results remain unavailable or zoom-required. For `state: zoom_in_required`, `reason` is `insufficient_zoom` when below `min_zoom` and `feature_limit` when the result exceeds the configured cap; older clients may continue using the unchanged state. `GET /api/atlas/candidate-outlines` returns reference candidate polygons, not an approved project boundary. `GET /api/atlas/address-search?q=...` returns lot matches or road-address candidates; the explicit `pnu` query resolves a selected candidate against the active inventory. `GET /api/atlas/parcel-details?pnu=...&edition=...` rejects a stale edition and returns map-derived area and fail-closed designation groups. No legal applicability or official area is asserted. Data are restricted to configured editions and the active inventory. The frontend validates response identity and discards superseded requests.

### Atlas Site–parcel evidence

- Parcel viewport and address-resolution features, candidate outlines, and active-edition parcel details carry additive `membership` data. The existing `site_id` is the dated registered-candidate reference crosswalk. The redevelopment overlay's `linked_site_id` remains a separate reference link and is null when its source has no independently established link.
- `GET /api/atlas/membership` accepts one or more of `site_id`, nationwide `pnu`, and `source_version` as exact filters. It reads evidence without using the parcel inventory. An evidence-only request cannot establish the active parcel edition. An unknown record is `state: missing` with an empty array. Malformed requests return 400.
- `GET /api/atlas/candidate-outlines` without parameters retains the legacy registered-candidate footprint. Its optional `site_id` selects evidence-linked PNUs, returns geometry only where the active inventory has that PNU, and echoes `queried_site_id` plus the geometry-independent lookup. The geometry response still returns 503 when the configured parcel inventory is unavailable. Successful viewport and outline responses carry `inventory_mode` (`postgis`, `file`, or explicit test-only `synthetic`).
- Each lookup returns `state` (`available`, `incomplete`, `missing`, `invalid`, `unavailable`), `mode` (`recorded`, `synthetic`, or null), and `relationships`. Each relationship identifies its Site, PNU and source version, with source kind, digest, version and URL when available. PNU identity, positive-area reference overlap, explicit schedule listing, independent official boundary evidence, derived official membership, and complete same-version parcel set each have a `status` and `reason`. An untaken or blocked check and an unavailable source are distinct from a failed check.
- Recorded summaries validate pinned report bytes and lineage. Archived source digests identify recorded inputs whose private bytes are outside this service. The R8-C archive SHA and report digest identify the Guwol source row and blocked checks. Guwol's residential table is partial. Daeheung's disjoint reference result carries no official exclusion decision. A historical PNU match never substitutes for matching the active cadastral edition. Synthetic positives are fixture-mode contract evidence only.


VWorld WMS, WFS and parcel designation requests read `v_world_api`. `VWORLD_DOMAIN` defaults to `http://localhost`. Missing credentials and provider failures do not imply a negative designation. Consumers: Atlas map and reference preview; integration owner: Review UI / I1.

Atlas reference imagery is optional. `GET /api/atlas/reference-tile-status` exposes only whether the server flag and a credential are present. `GET /api/atlas/reference-tiles/{base|zoning}/{z}/{x}/{y}.png` serves bounded VWorld WMTS Base (7–18) or VWorld WMS `lt_c_uq111` (12–18). Tiles require the regular Origin and Alpha checks, use a fixed source and CRS, and are sent with `Cache-Control: no-store`. Upstream failures return a sanitized 503. The internal WFS and WMS preview routes retain their existing access boundary.

The planning panel reads the active PostGIS planning edition. The map displays zoning and city/province boundaries at zoom 7–10, zoning and municipality/district boundaries at 11–12, and enabled planning layers and neighborhood boundaries at 13–14. Parcels appear at 15 and buildings at 17 when enabled.

`GET /api/atlas/planning?view=map&bbox=west,south,east,north&layer=...&zoom=...` accepts a zoom from 7 through 24. The server clips viewport geometry and simplifies in EPSG:5186 at 200 m, 65 m, 8 m, and 1 m for the 7, 11, 13, and 15 scale bands. Zoom 17+ uses clipped source detail. Zoning below 15 groups polygon members into GeoJSON GeometryCollections by classification and source geometry status. Scale-specific results carry `visualization_only: true`. Original source geometries remain available to parcel intersection and analytical queries. Each map layer is bounded by 2,000 features and 3 MB of geometry JSON. Source edition, repaired geometry status, partial coverage and truncation remain explicit.

The display-parcels response and the map projections of buildings and planning negotiate gzip with the requesting browser. Feature identities, source editions, partial flags and geometry semantics are identical to the uncompressed responses.

### 로컬 AL_D002 공간 인덱스

`ATLAS_PARCEL_INDEX`는 `parcels-11.sqlite`와 `parcels-41.sqlite`가 있는 디렉터리입니다. 지적 뷰포트, 주소·PNU, 필지 상세, 후보 참고 윤곽은 기존 API를 사용합니다. 뷰포트는 읽기 전용 RTree 후보를 EPSG:4326으로 변환해 실제 교차를 검사합니다. `map_area_m2`는 EPSG:5186 원천 도형 면적입니다. 공식 지적면적은 별도 필드이며 기준일 미제공 시 `reference_date: null`을 유지합니다. 주소 응답의 내부 DBF 행은 서버 인벤토리에만 보관합니다. 기존 zoom gate와 응답 상한을 유지합니다.

### AL_D010 buildings

`GET /api/atlas/buildings?bbox=west,south,east,north&zoom=...` returns a GeoJSON FeatureCollection. Each building feature has its own `building_id` (source stem and record number), nullable source A1 `source_id`, nullable A2 `pnu`, nullable source `a8` and `a9`, product-defined `category`, and `source_edition`. A1's official identity semantics and A2's relationship to independent cadastral geometry are unverified. Geometry and attributes come from the same AL_D010 record. Categories `detached`, `multifamily`, `neighborhood`, `education`, `office`, and `industrial` are display groups rather than an official codebook; missing code, missing name, and unmapped codes remain `unknown`.

`POST /api/atlas/spatial-summary` accepts `{"pnus":[...]}` with 1–1000 valid 19-digit PNUs and requires the PostgreSQL source. The equivalent GET accepts repeated `pnu` parameters. Duplicate PNU inputs are deduplicated. It returns requested and found parcel counts, missing PNUs, the sum of parcel map areas only when all requested areas are available, and mapped building geometry counts, full geometry footprint area and display-category counts. Each building source row is counted once if its interior overlaps any selected parcel with positive area; a boundary touch alone is excluded. This aggregation is independent of viewport limits. It is not a registered-entity count or official building area; source coverage and excluded invalid geometries remain limitations. Invalid selection returns 400; unavailable source returns 503.

Spatial Studio uses the existing X1 `edit` command to atomically publish the development plan and corresponding sale quantity rows. `areas.assumed_bcr_percent` and `building_footprint_m2` are mutually exclusive, as are `assumed_far_percent` and `assumed_far_gfa_m2`. Ratios require an explicit site area. An explicit FAR area can leave a separately reported unallocated balance and cannot be smaller than known components. `assumed_total_gfa_m2` must agree with a complete area partition. Edited product rows can request C1 derivation of supply and contract areas from their explicit components using `derive_areas: true`. Product rows represent general-sale products. Member (including reserved) and rental allocations are explicit plan totals. Edited split price distributions and changed product area assumptions require re-entry of a sale price. An existing compatible single unit price can be reused as an assumption on quantity changes. An explicit construction total retains priority under the existing mutually exclusive Finance pricing contract. Quantity edits invalidate the current result and use the existing history and Undo contract.

`POST /api/atlas/buildinghub` accepts `{"pnus":[...],"operation":"register_title","refresh":false}` for one to five exact PNUs. The default operation is `register_title`; callers may explicitly select `register_recap`, `register_floor`, `housing_approval`, `housing_building`, `building_permit` or `permit_building`. The backend uses `DATA_GO_KR_SERVICE_KEY` / `_FILE`, never returns the key, and fetches at most two 20-row pages per PNU and operation. Results contain page outcomes, pagination/completeness, conflicting identifiers, retrieval timestamps, source hashes and individual normalized records. Matching is exact PNU; off-parcel records are excluded and make coverage partial. Floors are source records, not a physical floor count; explicit title floor-count fields are retained. Register building age is derived only from a valid nonfuture use-approval date and labeled with the calculation date. Permit/approval records are separate from existing-building observations; different record grains are not summed. Existing DB registry observations, if available, are returned separately with their snapshot and their reduced historical field coverage; `recorded_evidence_state` identifies availability or truncation. The process-memory cache holds up to 256 queries, with 24-hour complete and 60-second partial/failure entries; refresh is explicit and repeated refreshes within 30 seconds reuse the entry. Cache entries are not durable across restarts. An external error does not prevent the independent spatial-summary request.

The response has `state` (`ok`, `partial`, `unavailable`, `query_failed`, or `zoom_in_required`), `coverage` (`unknown` or `partial`), `source_editions`, and `partial_reasons` (`index_incomplete`, `feature_limit`, `invalid_geometries_skipped`, or `index_unavailable`). Zoom below 16, or a viewport wider or taller than 0.1 degrees, requests further zoom; at most 3,000 exact-intersection features are returned. `ok` does not establish complete geographic coverage. The configured index is optional and read-only; missing data is `unavailable`, not an empty verified result. Invalid features are skipped with a partial warning. No local path is returned. Consumers validate the response and ignore superseded viewport requests.

The source PRJ WKT is used directly with `always_xy` to transform to WGS84; automatic pyproj EPSG identification has not matched the embedded 5186 declaration exactly. Source geometry alignment and edition applicability require independent validation. These polygons and use labels do not establish legal applicability or development capacity.

Atlas building and planning layer clients may request `view=map` to receive display attributes only. Building identity and planning provider identity, label, code, edition and geometry quality are included where present. Layer-level source metadata and response states remain available. Requests without `view` retain the full properties; other values return 400.

### GET /api/atlas/catalog

Read-only R6 MOLIT 15160169 historical snapshot search. Optional single parameters `q` (substring in name/province/city), `province`, `city`, `type`, `stage` (exact source values), `page` (1-based) and `page_size` (1–100, default 20). The response `atlas-r6-catalog-v1` includes `state` (`ready`, `empty`, or `stale`), source URL, SHA-256, reference and retrieval dates, total snapshot and filtered counts, pagination, and source-row keyed records. `stale` means more than 365 days after the reference date; it does not establish currency before then. Invalid queries return 400; unavailable or integrity-invalid snapshots return 503. Raw fields preserve recorded zeros and missing tokens; normalized `households` is null for missing and 0 for recorded zero. `confirmed_identity_only` is a dated, bounded identity review, not verified geometry or legal status. PNU, coordinates, geometry and legal area remain null, and legal verdict remains `needs_expert`. Records cannot create or select a finance Site.

With `include_filters=1`, the same response includes `filter_options` with sorted string arrays `provinces`, `types`, and `stages`, and `cities` entries containing `province` and `name`. These choices use the full response snapshot, irrespective of search results and page. Leading and trailing whitespace and recognized missing values are removed. An empty `province` on a city entry denotes missing parent provenance. Omit the parameter or pass `0` to retain the existing response fields. Other values return 400.

Source & Geo PostgreSQL reads share up to four connections per process. Checkout waits at most two seconds when all slots are in use. New connections retain the five-second connection timeout and use read-only transactions, a 15-second statement timeout, a three-second lock timeout, and a 20-second idle transaction timeout. Reads are rolled back between borrowers. A failed connection is discarded and a later request can establish a replacement. Existing endpoint-specific unavailable responses apply during saturation or an outage.

### GET /api/atlas/redevelopment-boundaries

Accepts `bbox` in west,south,east,north order and `zoom`. Queries VWorld NED `dt_d027,dt_d028,dt_d029` with latitude-first BBOX and validates longitude-first GeoJSON polygon coordinates. Returns `ok`, `partial`, `zoom_in_required`, `unavailable`, or `query_failed`; `coverage` and `reference_date` remain unknown. Invalid geometry is omitted and feature-cap truncation is marked partial. Credentials remain server-side. All live `linked_site_id` values remain null: linking requires an independently verified source-ID crosswalk, never name, parcel, or proximity. These are reference boundaries; edition, legal applicability and display/redistribution terms are unverified.


### Atlas reference-boundary parcel intersections

`GET /api/atlas/reference-intersections` accepts either `site_id` alone or the displayed `boundary_id`, `source_version`, `bbox`, and `zoom`. The viewport form re-reads the exact NED object using the existing boundary adapter. If its geometry/edition digest changed, the API reports `version_conflict`. Names, proximity and overlap do not assign a Site ID. The Site form has one explicit R8-supported provisional crosswalk for Guwol 3-dong, checked against the stable layer/object/management keys and archived provider version fields. Other Site IDs return `unbound`.

- NED responses include the endpoint, HTTP status, capture time, SHA-256, CRS and valid/invalid feature counts when available. The object version digest identifies the supplied polygon and provider edition fields. The local harness labels replayed responses `recorded`; the provider adapter labels a new response `live`. A response only covers the queried viewport.
- The existing cadastral inventory is queried for the **full reference polygon envelope** with a bounded result count. Only validated positive-area intersections are drawable features. `intersections` independently reports positive area, boundary touching, disjoint, and invalid parcel results with EPSG:5179 area and parcel ratio. Repeated data with identical inputs produce a sorted `candidate_pnus` set and digest.
- Cadastral edition conflicts, incomplete coverage, invalid rows, and provider partial responses prevent an `ok` coverage state. A capped parcel result returns `parcel_limit` without publishing an arbitrary subset. Provider failure, inventory failure, version conflict, and unbound selection are separate states. A recorded residential-only extract keeps coverage `unknown`.
- Returned features retain independent `membership` evidence for their cadastral edition. Geometry observation always has `official_membership_verified: false`. A provisional Guwol comparison reports matching, missing, extra and partially intersecting PNUs against the 37 residential rows, with both published areas. Its comparison cannot verify nonresidential parcels or whole-site membership.

## D11 disclosure evidence (read only)

Expected request: `GET /api/review/contract-disclosures?corp_code=00164478&start=20250101&end=20251231`.
The query identifies one company and date range, not a Site or contract match. The
response binds the same query and contains independent disclosure records. For a
successfully parsed public disclosure, `disclosed_amount_krw` is the disclosed
numeric table value as a decimal string, `amount_access` is `public`, and
`public_disclosure_url` is the official DART receipt viewer for the validated
14-digit receipt number. `document_access` is `public_disclosure`; neither raw
ZIP/XML nor a signed contract or signed-contract URL is served. The original
signed contract remains `missing_evidence`; publication of the disclosure is not
proof that a signed contract is attached or available. Unsupported documents keep
an explicit state without a manufactured value or URL.

In `d11-disclosure-3`, `attributable_amount_krw` is the same decimal string as
`disclosed_amount_krw` when the current contract notes explicitly identify that
value as the reporting contractor's share. `contractor_share_evidence` contains
the supporting excerpt from that receipt, with whitespace normalized.
`participation_ratio` is a decimal fraction string in `(0, 1]` (`0.51` means
51%) or null. Multiple work packages with different ratios and statements of
attribution without a single stated percentage keep the ratio null.
`total_amount_krw` and `contract_scope` remain null. The parser does not
calculate a total from an amount and a ratio or convert foreign currency.

Explicit `VAT`, `부가가치세`, or `부가세` with `제외`/`별도` means excluded and
`포함` means included. The parser uses the current amount table and leaves
absent, uncertain, negated, or conflicting evidence unclassified. Contract
date accepts `계약(수주)일` and `계약(수주)일자` in that table.

Corrections and initial disclosures are independent records.
`amendment_original_date` retains the related submission date printed in the
correction. `amendment_receipt_no` is the verified preceding related receipt
and may point to an intermediate correction. The lookup requires a unique
eligible dated entry in the official DART disclosure-family selector on a page
that identifies the current receipt as selected. A lookup failure, ambiguous
match, or unsupported relationship leaves the link null and keeps the amount
available. Each eligible correction adds at most one bounded keyless request,
with a three-second timeout and the existing byte cap. Evidence includes source,
receipt, retrieval time, parser version, and original disclosure SHA-256.
`unavailable_reasons` reports field-level gaps and drops the related reason
when attributable amount, percentage, or predecessor verification succeeds.

The company search additionally exposes `site_review`. Optionally supply both
`session_id` and `event_version` on the same GET to associate the search with a
Review session. An event change during the read returns 409. The search without
a session exposes Recorded catalog candidates and their snapshot.

Each assessment identifies its source receipt, project and contracting party.
Bindings carry the Site ID, Site version, catalog snapshot, reason, source
references and reference date when available. A bounded project-name signal
produces a candidate. Reviewed identity or rejection requires evidence pinned
to the Site version, catalog snapshot, receipt and document SHA-256. Multiple
plausible matches are ambiguous unless one has a unique verified relationship.

`site_review.f05` projects the current session's existing DEV1 construction
economic total, accounting basis and input fingerprint. An assumed value is
labeled as such. `site_review.assessments[].comparison` applies to one receipt.
It requires verified identity, version, scope, whole amount, VAT, period, cost
responsibility, coverage without duplicate costs and current Site snapshot.
Reviewed financial scope evidence is pinned to the DEV1 input fingerprint as
well as the reviewed binding. Comparisons use decimal text and percentage
rounding to six decimal places. A zero or missing F05 blocks the calculation.
Each check reports verified, unresolved or conflicting evidence and each
assessment exposes its own blocking reasons. The company-level `comparison`
field stays null because the search can return multiple contracts.
The server reads `DART_API_KEY` from its environment; `tools/team_review.py`
forwards the optional key. Searches are bounded to three pages and ten documents.
The API returns sanitized failures, no credentials, and `truncated` on partial
results. The official [OpenDART terms](https://opendart.fss.or.kr/intro/terms.do)
prohibit sharing authentication keys and set request limits; they do not establish
that every signed contract is public or grant blanket rights to all third-party
material. The [OpenDART introduction](https://opendart.fss.or.kr/intro/main.do)
describes use of public disclosure originals through the API.

## P32 시장 근거

Review UI는 검토된 Site의 로컬 시장 근거 스냅샷을 읽는 `GET /api/p32/market-evidence?site=<site_key>`도 제공한다. 계약과 운영 설정은 [P32 시장 근거 백엔드](../market_intelligence/README.md)를 참조한다.

P32의 필터·제품 판본 바인딩·명시적 가격 채택 및 오류 계약은 [P32-FS 통합 계약](../market_intelligence/P32_FS_VALIDATION.md)을 참조한다.

## 고정 복합 스트레스 API · Task B 인계

`POST /api/x1/sessions/{id}/fixed-stress`는 `GET /api/x1/sessions/{id}/risk/baseline`의
현재 baseline 전체를 사용한다. 요청은 정확히 `baseline`, `operation_id`, `terms`를
포함한다. operation_id는 공백이 아닌 최대 128자다.

```json
{
  "baseline": "<GET risk/baseline 전체 객체>",
  "operation_id": "stress-1",
  "terms": {
    "version": "fixed-stress-1",
    "sales_start": {"general_sale": "2026-11", "commercial": "2026-11"},
    "streams": ["general_sale", "commercial"],
    "other_revenues_unaffected": true,
    "financing_fixed": true
  }
}
```

시작월과 해당 수납 계정은 확인된 가정으로 제출한다. 현재 공유 수납 가중치의
양수 일반분양·상가 계정 전체를 포함해야 한다. 수납 없는 계정은 streams에서
제외한다. 나머지 수입이 영향을 받지 않고 조달 일정이 고정된다는 명시 확인이
필요하다. 기존 원가·수납·대출 조건, VAT 및 사업 범위는 기준 Run에서 가져온다.

응답은 `contract`, 요청과 같은 `baseline`, `operation_id`, `result`를 포함한다.
`baseline`의 세션·이벤트·Run·binding·source snapshot 및 비교 범위를 현재 화면과
대조하고, 응답 도착 후에도 현재 입력이 같은지 확인한다. 값은 해당 baseline에만
유효하다. 결과의 `run_id`는 baseline, operation 및 변형 결과를 결속한다.

- `calculating`은 같은 요청이 실행 중임을 뜻한다. 같은 요청을 재전송해 확인한다.
- `calculated`는 `baseline`, `stress`, `delta`, `monthly`, `streams`,
  `binding`, `run_id`, `terms`, `assumption_provenance`, `metric_reasons`,
  `limitations`, `unsupported`를 제공한다.
- `not_applicable`은 판매 수납이 0원인 경우다.
- `not_calculable`은 `reason`, `recovery`, `overflow`를 제공한다. 기간 초과 시
  `overflow`는 `stream`, `month`, `amount` 목록이다.
- `error`는 `calculation_failed`와 복구 안내를 제공한다. 새 operation ID로 재시도한다.

예시 응답의 핵심은 다음과 같다.

```json
{"contract":"fixed-stress-1","baseline":"<동일 baseline 객체>","operation_id":"stress-1",
 "result":{"state":"not_calculable","reason":"receipt_horizon_overflow",
           "overflow":[{"stream":"general_sale","month":"2027-04","amount":"600"}],
           "recovery":"Establish a fully specified baseline horizon covering delayed receipts and recalculate."}}
```

계산 성공 예시에서 아래는 요약 일부이며 실제 응답에는 명시한 월별 원장,
계정 배분, 전체 binding과 제한도 포함된다.

```json
{"contract":"fixed-stress-1","baseline":"<동일 baseline 객체>","operation_id":"stress-1",
 "result":{"state":"calculated","reason":null,"overflow":[],"run_id":"<64자 해시>",
           "baseline":{"project_profit":"562","first_shortfall_month":null,
                       "first_shortfall_amount":"0","maximum_cash_deficit":"0"},
           "stress":{"project_profit":"504","first_shortfall_month":"2026-11",
                     "first_shortfall_amount":"112","maximum_cash_deficit":"966"},
           "delta":{"project_profit":"-58","first_shortfall_month":null,
                    "first_shortfall_amount":"112","maximum_cash_deficit":"966"}}}
```
계산 결과의 각 metric map에는 `revenue`, `direct_construction`,
`cost_before_finance`, `project_profit`, `finance_cost`, `interest_paid`,
`first_shortfall_month`, `first_shortfall_amount`, `maximum_cash_deficit`,
`peak_debt_before_repayment`, `closing_cash`, `closing_debt`,
`maturity_unpaid_months`가 있다. 금액은 부호 있는 원화 정수의 10진 문자열이다.
부분 회계 범위의 사업이익은 null이며 `metric_reasons.project_profit`은
`partial_coverage`다. 최초 부족이 없으면 월은 null이고 금액은 "0"이다.
월과 월 배열은 YYYY-MM 문자열이다. delta는 복합−기준이며 월 및 배열에는 null이다.
`monthly`의 baseline/stress 배열은 월·월초 현금/차입·수납·지급·사업/금융/출자
현금흐름·기말 현금/차입·부족·이자·수수료·인출·상환·출자·분배·만기 미상환을
담는다. `streams`는 계정별 side, 인식 총액, 기간 내 현금 총액, 월별 배분을
제공한다. 월별 원장과 계정 금액도 문자열이며 `maturity_unpaid`는 불리언이다.
PF 적격성·실제 조달 한도·트랜치는 `unsupported`의 null과 reason으로 표시한다.

동일 baseline·operation ID·terms의 완료 응답은 재생되며 실행 중 재시도는
`calculating`을 반환한다. 동일 ID에 다른 요청은 409 `operation_id_conflict`다.
편집·Undo·재계산 및 기타 세션 이벤트는 결과를 무효화하고 이전 baseline은
409 `risk_baseline_changed`다. 다른 사업의 baseline은 거부된다. 실패한 실행은
같은 ID로 재생되므로 재실행 시 새 ID를 사용한다. 저장은 프로세스 내이며
서버 재시작 후 재계산해야 한다.

주요 비계산 reason은 `stress_confirmation_required`,
`stress_dependencies_unconfirmed`, `no_eligible_sales_cash`,
`shared_weights_cannot_isolate_stream`, `sale_start_or_link_unverified`,
`receipts_before_sales_start`, `receipt_horizon_overflow`,
`sale_start_horizon_overflow`, `shared_weight_tail_not_zero`,
`rate_precision_unrepresentable`, `calendar_overflow`,
`invalid_stress_input`, `blocked_missing_inputs`다. 비용 단가의 정확한 표현 범위를
넘거나 혼합 판매의 일부만 지연하는 경우 명시 거부한다. DEV1의 일반분양 정확 원장
override는 현재 X1 세션 계약 및 결속에서 전달하지 않으므로 자동 재분류하지 않는다.
분석기간 연장과 차입·상환 변경을 자동으로 수행하지 않는다.

### Task B 화면 연동 및 Task C 인계

Finance의 확인 입력은 스트레스 요청에만 사용하고 기준 Run을 변경하지 않는다.
`App`의 단일 `useFixedStress` 상태를 Finance와 Decision에 전달한다.
세션·이벤트·요청 순서·원천·mapping·결과 binding이 바뀌거나 편집 초안/작업
진행 중이면 결과를 숨긴다. 전달된 baseline과 operation ID, 원천 및 binding,
기간과 계정 배분 길이, 정수 문자열 delta를 검사한 후 표시한다. 네트워크 오류
등 완료 여부가 모호할 때는 같은 operation ID로 확인하고, 확정된 계산 실패는
새 operation ID로 재시도한다. 결과 금액은 문자열로 포맷하고 Number로 변환하지 않는다.

`frontend/tests/fixed-stress.test.ts`는 X1 loopback HTTP, 응답 검증, 큰 정수,
공유 화면 렌더링, 보류·재생·중복 요청, 지연 응답 무효화 및 후속 실행을 확인한다.
Task C는 실제 1440px 화면에서 시작월·대상 입력, Finance↔Decision 전환, 편집·Undo·
사업 전환 중 지연 응답, 분석기간 초과와 재시도, 정확한 원 단위 화면 및 접근성을
확인한다. Task A의 실패 재시도 HTTP 검증도 Task C에서 수행한다. 선택적 혼합 판매와
단가 정밀도 초과는 현재 미지원으로 표시한다.

### Task C 수락 및 I1/I2 인계

가정의 확인 주체는 인증된 개인 식별이 아닌 현재 세션 사용자이며, 서버가 생성한
UTC 확인 시각·가정 버전·기준 입력 hash를 결과에 기록한다. 기준 Run이 바뀌면
대상·시작월·다른 수입·고정 조달 확인을 초기화한다. 가정 편집 중에는 기존 결과가
마지막으로 확인한 가정의 결과임을 표시한다. 실행 중 같은 operation의 확인 요청을
허용하고 늦게 도착한 보류 응답은 완료 결과를 덮어쓰지 않는다.

| 원래 수락 항목 | 판정 | 근거 |
| --- | --- | --- |
| 동일 Site/Plan·가정의 결합 재계산과 기준 보존 | 충족 | 독립 유리수 oracle 기준·단일·복합 및 전체 월별 원장, 1440px 실제 요청과 기준 불변 |
| 직접 공사비 기준·반올림·수납 금액 보존 | 충족 | 단가/명시 총액, 원 단위 경계 및 계정 배분 대조 |
| 선택한 혼합 판매 일부만 지연 | 승인 범위에서 미지원 | X1 정확 수납 원장 결속 부재. 실제 화면에서 사유를 표시하고 결과를 내지 않음 |
| C1 정밀도 범위를 초과한 단가 | 승인 범위에서 미지원 | 단가를 임의 반올림하지 않고 화면에서 사유 표시 |
| 결과·차이·부족월/금액·차입·금융비 및 출처 | 충족 | Finance/Decision 동일 Run 및 원장, 큰 정수 문자열 확인. 실제 PF 적격·트랜치는 null |
| 편집·Undo·Run 교체·프로젝트 전환 및 지연 응답 | 충족 | 실제 화면 편집/Undo/재계산/제안 전환 및 지연 응답 차단, HTTP 중 기준 변경 409 |
| 기간 초과·0 판매·부분 회계·오류/재시도 | 충족 | 실제 화면의 구체적 거부/이연 금액, 부분 사업이익 null, HTTP 실패 재생 및 새 ID 복구 |
| Finance↔Decision 전환과 동일 결과 | 충족 | 실제 화면 동일 Run·수치 및 전환 중 단일 실행 요청 |
| 1440px 시각·접근성 | 부분 충족 | 실제 화면과 레이블, 월별 표 가로 스크롤 키보드 포커스 확인. 전체 키보드 경로, 스크린리더 및 명암비 전수 검증은 미수행 |
| 실제 사업·PF 및 I1/I2 출시 | 미검증 | 고척4·신당10은 명시적 연장·금융 가정을 둔 fixture. 실제 약정, 운영 환경 및 전체 제품 E2E는 별도 검증 |

재현은 `npm --prefix frontend ci`, `npm --prefix frontend run build` 후
Python Playwright와 설치된 Chrome에서 `python -B -m tests.fixed_stress_browser`를
실행한다. 캡처는 `experiments/finance-combined-stress/acceptance/`에 보관했으며
`results.json`은 fixture, 기준 binding, 결과 ID, 반례 상태 및 캡처 경로를 담는다.
고척4/신당10의 연장·가격·조달은 연구 가정이다. 1440px 캡처는 대상 섹션 이미지다.

`python -B -m pytest -q tests/test_fixed_stress.py tests/test_rs1_risk.py
tests/test_rv3_r5_risk.py tests/test_p32_adoption.py tests/test_p33_product.py
tests/test_investment_export.py tests/test_p35_policy.py tests/test_review_ui.py
services/x1_consumer/test_comparison.py services/x1_consumer/test_sessions.py
urban-renewal-data/tests/test_dev1_model.py urban-renewal-data/tests/test_c1_finance_bridge.py
urban-renewal-data/tests/test_quantity_finance_adapter.py`는 138 tests 및 33 subtests,
`npm --prefix frontend test`는 133 tests 통과했다. typecheck와 build도 통과했다.
Node 20은 설치된 Mapbox 의존성의 Node 22 이상 명시 조건을 충족하지 않는다.
이번 로컬 빌드와 오프라인 경로는 통과했으나 지원 Node 환경에서의 I1 재검증이
필요하다. react-test-renderer 폐기 예정 경고와 큰 번들 경고도 관찰됐다.

I1은 통합 환경의 지원 Node 버전, 전체 브라우저 경로, 접근성 및 회귀를 확인한다.
I2는 공식 사업·법적/금융 근거, 운영 데이터·실제 PF 주장과 배포를 별도 판정한다.
현재 권고는 조건부 시나리오 구현의 통합 검토이며 제품 출시 승인 근거는 미완료다.

Planning responses distinguish `auth_failed`, `provider_failed`, `feature_limit`, `incomplete` and `invalid_response`, alongside existing extent and empty states. Coverage remains unknown; `partial` indicates omitted geometry. The provider cap remains 500 features and the query area limit 9.5 km².

### PF 관측 검증과 금융 입력 채택

PF 조회는 관측 원문과 함께 필드별 판정, 중복 위치 및 D의 기존 시설 관계를 반환한다. R10-C4에서 같은 시설로 확인된 보고 행은 같은 reviewed exposure ID를 공유한다. 대출잔액, 보증, 유동화증권은 각각의 필드 의미를 유지하며 합산하지 않는다. 미확정 관계도 개별 참조를 차단하지 않는다. DEV1 채택은 개시 잔액 또는 약정 한도 한 칸을 교체하며 시설 합계는 제공하지 않는다.

기존 `POST /api/x1/sessions/{id}/pf-evidence/preview`의 `selection`에 `mode`와 ISO 일자 `information_cutoff`를 선택적으로 입력한다. 기존 apply 요청에 같은 selection과 확인 토큰을 전달한다.

- `project_specific`이 기본값이다. 검증된 사업지와 관측 시설이 세션의 시설과 일치해야 한다. 계산일과 관측일이 같으면 관측값으로 유지한다.
- `user_confirmed_reference`는 사업지, 시설, 차주 일치와 무관하게 용도에 맞는 단일 값을 가정으로 채택한다. 두 모드 모두 검증된 R10-A v3 운영 파서의 관측을 사용할 수 있으며, 독립 검증이 없는 판정은 부분 검증으로 남는다.
- 관측일이 계산일보다 이르면 `carry_forward_confirmed: true`로 이월을 가정할 수 있다. D에서 확인한 실행 대환이 이미 해당 시설을 대체한 경우 사업지별 이월을 차단한다. 기준일 이후 관측과 정보 기준일 이후 공표는 채택하지 않는다. 정보 기준일의 기본값은 계산일과 오늘 중 이른 날이다. 사후 분석은 실제로 정보가 가용했던 날짜를 명시한다.
- 확인한 입력은 기존 DEV1 근거의 `source_ref`와 `note`에 관측일, 공표일, 계산일, 정보 기준일, 채택 모드, 검증 판정과 사용자 확인을 남긴다. X1과 Management는 계산과 현재 결과 조회에서 참조를 재검증한다. 예전 이월 입력은 새 계약으로 다시 확인해야 한다.
# 분석 초기화 (B-1)

`POST /api/x1/sessions`의 `case`는 `manual` 또는 명시적 고급 가상 예시
`illustrative`를 지원한다. 생략하면 `manual`이다. `synthetic` 등 기존 산술
예시는 과거 입력 복원과 테스트를 위한 명시적 호환 경로다. 가상 예시의 금액은
관측치나 시장 추정치가 아니다. 사업지 없는 수동 입력과 세부 자료 없는 사업지
선택은 미확인 값으로 시작하며 계산 결과 없이 세션을 편집·보관할 수 있다.
수동 Plan의 `reference_date`는 C1 필수 형식을 위한 `2000-01-01` 식별 기준일로,
사업기간이나 관측일이 아니다. 미확인 자금 개시일·대출 기간은 null이다.

기존 4개 값 재연결은 나머지 금융 입력을 합성 fixture에서 가져오던 경로였으므로
`rebind_requires_complete_user_inputs`로 중단하고 원본 세션을 보존한다. B-2에서는
`FinanceScheduleEditor`의 null 기간/배분 초기화, `budget.revenues`/`budget.costs`의
금액·VAT·완결성 편집, `semantic_scope`의 수입 환급성 및 비용 금융 포함 범위,
`finance`의 자금·대출 조건 입력을 명시적으로 제공해야 한다. 이러한 미입력 상태는
`blocked_missing_inputs`이며 실제 사업성이나 법적 적격 판정이 아니다.
