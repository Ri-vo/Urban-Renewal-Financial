# Minimal AX (#407)

`POST /api/ax/sessions/{session_id}/execute`는 기존 Review API의 인증, 워크스페이스, Origin 및 세션 범위를 사용한다. `/ax`는 #414의 독립 화면 경로로 예약한다.

```json
{"operation_id":"ax-84-coverage","message":"84㎡의 직접공사비를 충당하는 최소 분양가를 찾아줘"}
```

Gemini를 거치지 않고 같은 경로를 실행하려면 `message` 대신 `intent`를 보낸다.

```json
{"operation_id":"ax-84-coverage","intent":{"path":"adjust","housing_type":"84㎡","lower":"500000000","upper":"1500000000","step":"100000000"}}
```

- `housing_type`은 가격행의 유형 코드 또는 전용면적이다. 유형에 여러 가격행이 있으면 정확한 `floor` 값으로 하나를 지정한다. 선택한 행의 분양가 외 조건은 현재 값으로 고정한다.
- 범위는 세대당 원화 정수 문자열 `lower`, `upper`, `step`을 함께 지정한다. 생략하면 기준가의 10%를 내림한 값(최소 1원)을 간격으로 사용하고, 기준가에서 5간격 아래(최소 0원)부터 10간격 위까지 탐색한다. 명시 범위는 P33의 유한 격자 제약을 따른다.
- 응답은 P33 상태, 기준 분양가와 충당률, 평가 격자의 최소 적격 분양가와 충당률, 목표 충족 여부, 탐색 범위, 확인 가능한 누락 사유를 담는다. `target_met: null`은 충족 여부 미확정을 뜻한다.
- `operation`을 기존 `POST /api/x1/sessions/{session_id}/reverse/result`에 보내면 P33 원본 결과를 조회할 수 있다. 사용자가 적용을 승인한 경우에만 `approval`에 `confirmed: true`를 더해 기존 `reverse/apply`에 보낸다. P33이 검증 후 새 대안 세션을 생성한다.
- 기본 인증은 `AX_GEMINI_AUTH_MODE=adc` (생략 가능)이며 Gemini Platform의 ADC를 사용한다. `GOOGLE_CLOUD_PROJECT`를 설정하고 `GOOGLE_CLOUD_LOCATION`은 생략 시 `global`이다. Windows 로컬에서는 Google Cloud SDK 기본 ADC 경로 또는 `GOOGLE_APPLICATION_CREDENTIALS`를 활용한다. 운영 VM은 연결된 최소 권한 Service Account를 사용하며 개인 ADC 파일을 배포하지 않는다. `GEMINI_API_KEY`가 함께 존재해도 ADC가 기본이다. 테스트에서만 `AX_GEMINI_AUTH_MODE=api_key`와 `GEMINI_API_KEY`를 명시하여 Gemini Developer API를 사용한다. ADC 실패 시 API Key로 자동 전환하지 않으며 잘못된 모드 또는 누락된 키는 차단한다. `google-auth`는 루트 및 운영 해시 고정 의존성에 포함한다.
- `AX_GEMINI_MODEL` 기본값은 `gemini-3.5-flash-lite`다. 자연어 요청당 모델을 한 번 호출하며 해석 지시와 사용자 요청문만 보낸다. 요청문에는 자격증명이나 비공개 사업 정보를 넣지 않는다. 인증 또는 모델 호출이 실패하면 동일한 HTTP 경로에 구조화 `intent`를 보낼 수 있다.
- 후속 업무는 `workflow.py`의 `WORKFLOWS`에 실제 구현 함수를 등록하고 해당 입력 검증과 Gemini 허용 경로를 함께 갱신한다.

## 증거 조회 (#408)

`evidence`는 구조화 입력 전용이다. 현재 세션의 정확한 `catalog_id`와 필요한 필드를 전달한다.

```json
{"operation_id":"evidence-1","intent":{"path":"evidence","catalog_id":"<현재 세션의 catalog_id>","required_fields":["development_plan","construction_contract","supply_announcements","housing_models"]}}
```

ProjectReview의 `EVIDENCE_FIELDS`와 `supply_announcements`, `housing_models`를 지원한다. 응답은 세션·원천 snapshot 결속, ProjectReview와 지역 근거, 공시 검색 결과, 공고 및 주택형 후보, 상충·비교 불가, 미충족 및 미지원 필드를 포함한다. 기존 공시 검색은 사업명으로 조회하며 결과는 모두 미확인 후보이다. 시장 검색은 현재 활성 또는 기존 고정 Market 판본에서 해당 지역의 최대 5페이지를 읽는다. `count`, `searched_rows`, `truncated` 및 판본을 확인해야 하며 자료 범위 자체도 부분적이다. 공급 후보는 이름과 주소의 기존 매칭 결과이며 주택형 조인은 공고 식별자 기준이다. 후보는 사업지 관계를 확정하거나 누락 필드를 충족시키지 않는다.

세션의 사업지와 요청 사업지가 다르거나 조회 중 세션이 바뀌면 요청을 거절한다. 원천 snapshot이 바뀐 경우 상충 목록에 표시한다. 조회는 세션을 변경하지 않으며 기존 채택 및 승인 계약을 대체하지 않는다. 외부 원천 검색과 신규 수집은 지원하지 않는다.

## 목적별 비교와 초기 검토

`comparables`와 `preliminary`는 구조화 `intent` 또는 단일 Gemini 해석으로 실행한다. 공사비, 기간, 규모, 시장은 목적별로 조회하며 분양수입은 `preliminary`에서 요청한다. `conditions`는 전체·일반분양 세대수, 기존 주택형별 수량, 명시 면적 가정을 받는다. `fixed`에는 보존할 지원 필드를 지정한다.

규모 참고는 연구판의 2020년 이후 서울 총괄표제부/표제부 결합 준공 표본을 사용한다. 동일 지역과 규모에서 충분한 표본을 확보하면 세대당 연면적 중앙값을 개략 가정에 사용한다. 공사비 비교에는 연구판에서 이미 CCI로 정규화한 단가가 포함된다.

공급 배분은 검토된 최초 공고의 일반·특별공급을 합산하고, 확인된 일반분양 총량을 최대잔여법으로 배분한다. 비교 공고의 최고 공시가격을 사용하는 경우 별도의 상한 시나리오로 표시한다. VAT와 정식 가격 채택은 별도 근거가 필요하다.

후보는 복사본에서 검산하며 세션 이벤트와 revision을 반환한다. 후보를 적용하는 일반 개발안 승인 경로와 #426 검색은 연결되어 있지 않다. 실제 자료를 이용한 통합 검증은 별도 수행한다.

`notice_price_ceiling_revenue_krw`는 비교 공급 공고의 최고 공시가격을 적용한 가상 수입 시나리오다. 대상 사업지의 검증된 분양가, 법적 가격 상한, 실제 분양수입 예측 또는 승인된 Finance 수입 입력이 아니다. VAT 기준도 미확정이다.


## AX-06 diagnosis (#412)

`{"operation_id":"diagnose-1","intent":{"path":"diagnose"}}` uses the current review.
No current eligible Run is required for assumption/evidence diagnosis; current financial
metrics, sensitivity and reverse search require the existing validated Run.
Optional `goal` uses the P33 target format for supported coverage, scoped margins,
funding and cash-deficit metrics. Without a user goal, no acceptance threshold or P33 search is introduced. The standalone default diagnosis uses limited hypothetical sensitivity results, including the existing +10% cost shock. The integrated Standard review has the separate reference policy below.
Optional `price_row_id` and `sale_price_krw` (exact KRW string per dwelling) specify
one hypothetical price change; other price rows are fixed. Multiple eligible rows
are not implicitly selected for reverse search. Existing Fixed Stress cost-only
+10% is used with financing held fixed as an automatic AX analysis assumption,
not user confirmation. The stored stress result carries `ax_default_scenario`
provenance; the direct Fixed Stress API retains its existing contract. P33 searches
a bounded baseline-centered 16-point integer grid; the best grid point is not
a global optimum. Stable child operation IDs reuse identical existing engine
results on the same binding. Existing apply contract is required for any adoption.
Reference notice maxima remain reference-only; no inferred contract rate or VAT.
Priorities use X1's available per-metric missing_inputs and preserve global missing
inputs separately. AX-411's common producer is reused by diagnosis and the review. Current session observations are used without a
new disclosure search. Related missing inputs on evidence findings are aliases
to the existing engine's recorded gaps, not a second dependency graph or assurance
that a single evidence check resolves a metric. Equal eligible comparison values
are `reference_match`, not differences.
The diagnosis `status` is scoped to implemented, selected analyses: `supported`
means the selected calculations and core metrics are available, `partial` means
some usable evidence or metrics exist but selected work is incomplete, and
`blocked` means neither usable comparison/conflict evidence nor financial metrics
is available. Each analysis also reports `analysis_status`; a completed P33
infeasible grid is a supported analysis, not a satisfied target. Price scenarios
not available remain explicit. Default price sensitivity uses one eligible row (largest quantity, stable row ID tie break; duplicate row IDs block selection). It is not an all-price shock.
No PF balance or contractual feasibility is inferred.
Structured assumption findings, sensitivity/reverse results, priorities and
review conditions are intended for #427/#429/#430 consumption.
Implementation only; runtime, regression, actual data and Gemini checks are
deferred to Minimal AX integration. No automatic approval or session mutation.

## Integrated preliminary bid review (#427, Standard)

`{"operation_id":"review-1","intent":{"path":"review"}}` generates the fixed
report for the current selected session; natural language can select the same
path. No additional conditions are accepted in this default review path. The response
contains `snapshot` (ax-review-standard-1) and `report` (fixed section order,
tables and page-scoped chart data). The snapshot is a live, content-hashed,
read-only result, not an archived record. Session, source and input binding are
retained; fresh discovery from a different source snapshot is reference-only.
Current eligible Finance results and unadopted preliminary candidates remain
separate, with explicit unavailable metrics; candidate notice maxima are not
approved revenue. Existing comparisons are shared with diagnosis and reused by
preliminary only for an identical request and complete purpose set. Existing
risk analysis uses the current session, not the candidate. PF candidates are
bounded reference observations, not applied rates. No LLM explanation call,
new persistence, UI, export engine or new calculation model is introduced.
Standard tables consume #409 district age/area comparison and linked contract history,
#410 unadopted development quantities and price inputs, #426 legal references and
conditional constraints, and #411/#412 existing eligible comparison rows. The review
selects at most two comparable alternatives without rerunning their calculations.

C5 reference policy (`standard-economic-reference-1`) applies only to the
default integrated review, with an eligible current Run. It does not alter
explicit diagnosis or legacy single-row adjust. Default independent shocks are
+10% construction cost (existing Fixed Stress), +10% supported total financing
cost or explicit monthly interest amounts (fees fixed), and +1 month sale shift
or construction duration when the existing horizon and payment pattern permit.
Rate changes still require an explicitly linked balance/period/interest basis;
amount shocks do not imply a rate change. Range-only financing costs are not
collapsed to a point for compensation.

Cost boundaries use the existing P33 finite-grid evaluator, with separate 100%
construction and construction-plus-financing coverage references where eligible.
The supported cost capacity centres a narrow integer grid when possible; an
upper-grid endpoint is not a global or contractual maximum. The review does
not register P33 approval operations. For each eligible positive cost shock,
the original supported partial margin is the compensation target; all priced
general-sale rows are scaled by the same factor (rounded up to whole won),
quantities and plan remain fixed. The changed cost is held at the shock value;
Finance recalculation must reproduce the cost basis and meet the original
margin. If financing cost is unavailable on both sides, only the pre-financing
margin can be restored, explicitly excluding rather than assuming zero financing.
The result is an unadopted hypothetical comparison, not a demand forecast,
bid approval threshold or entire-project profit. Multiple shocks are evaluated
independently, not optimized jointly. Missing baseline/price/cost/schedule
inputs block the affected analyses rather than creating assumptions.

The defaults above are bounded hypothetical analysis choices, not empirical
stress percentiles. The P0 current-Run dependency and actual-case execution
validation remain open.
Current and candidate legal evidence is shared only for matching site/date/topics.
Macro rates and #413 association burden remain explicitly unavailable; no substitute
rate, member count or burden calculation is introduced. The live snapshot adds
standard_evidence, bilateral, input_basis and retention metadata while preserving
existing raw sections, hashes and binding. Existing Management registration is
required for archived decisions; complete Standard evidence retention is unverified.
Runtime, actual-data, #414 rendering and #428–430 consumption verification are deferred
to Standard service integration. This does not close #427.

The report contract exposes candidate development inputs, C1 quantities and
provenance separately from the canonical `sections.candidate_economics`.
Raw candidate Finance, top-level revenue and economic outcomes are not exposed
through `development.candidate`. Notice maximum-price hypotheses remain
reference-only; dependent finance cost, margins, coverage and cash results
are not supported in that case. The report includes flat C1 development and
construction reference rows, section-to-table IDs, and source-scoped follow-up
items from AX-408/410/412. No new producer calculation is introduced.


### #409 Standard evidence

The `comparables` and `review` paths request Standard evidence explicitly; preliminary/diagnostic collection stays on the existing Minimal contract unless shared results are supplied. `market.area_comparison` (`ax409-market-1`) provides full selected P32 district transactions in half-open 5 m² bands, ages 21+ and 0–5 at transaction time, source/period/coverage, and reviewed initial notice models/price maxima and public-sale composition. Three transactions are required for distributions; sparse complex coverage remains explicit. Sample version and up to five example observation IDs per cohort identify the selected capture without copying all transaction IDs into the snapshot. Direct existing-property identity is not established by this path. `construction_cost.contract_history` (`ax409-contract-history-1`) preserves explicit predecessor links or retained supersession corroborated by original filing date, issuer/project/party and publication order. It distinguishes observed whole amounts, evidence-backed derived whole amounts and same-share issuer-only changes. Unknown lineage, VAT or amount basis blocks nominal changes. Retained supersession is not newly verified official lineage. Rates require matching receipt URL and document hash in the retained research edition; no new CCI correction. A nominal difference is not a scope-adjusted construction-cost change. The Standard review carries both structures and exposes separate report tables. The December 12 integration run verified market transactions and retained contract evidence; positive comparable supply and actual linked contract changes remain open. No adoption or storage changes.


## AX-05/06 Standard common producer (draft integration)

The existing structured `adjust` path with a P33 `goal` or `goals` array delegates
to the same producer as `diagnose`; legacy housing-type adjust is unchanged.
`fixed` contains named current inputs to retain, `allowed_variables` restricts
the variable families (sale_price, construction_cost, schedule, interest_rate),
and optional `search_bounds` maps P33 variable IDs to lower/upper/step KRW
integer strings. Default grids are explicitly hypothetical and not market feasibility.
An eligible row must be unique or explicitly identified. Explicit cost alternatives use
`construction_total_krw` or `construction_rate_krw_m2` (integer string, matching the current basis).
A monthly shortfall goal permits up to four same-horizon independent schedule alternatives
when not fixed. For explicit adjust/standalone diagnose, no user goal means
no acceptance condition or reverse search. The integrated review's C5 reference policy is not a user goal.

`alternatives` contains at most 10 independent, same-horizon conditional
scenarios; no combinations, no debt roll-forward or automatic adoption:
- sale_shift: months (signed integer, nonzero, at most 12).
- payment_transfer: from_index, to_index, bps (positive integer), using current
  explicit payment rows. Existing schedule validation remains authoritative.
- construction_payment: pattern (uniform or mid_concentrated), optional
  construction_end within the existing horizon. Fixed duration is respected.
- interest_rate: baseline_rate_bps, alternative_rate_bps, source_note and basis.
  monthly_balance_assumption requires monthly_balances with month, balance_krw,
  linked_interest_krw per affected month; average_balance_assumption requires
  average_balance_krw, months, linked_interest_krw and an existing total/range
  cost assumption. All amounts/rates in these scenario terms are integers.
  The basis is an explicit conditional user assumption, not a PF observation.
  Linked baseline interest must reconcile; fees and unlinked costs are unchanged.
  Total/range remains total/range. No imputed monthly allocation.

Scenarios use existing X1 binding/calculate, compare supported metrics, keep
range endpoints separate and retain missing reasons. Equal candidate input
hashes share the same calculation within one request. P33 and existing Risk
retain their own stable operation identities. A P33 grid point is not rerun by
Risk just to repeat target metrics. The report receives the diagnosis result
and the same PF reference lookup (no second query). Macro reference remains
unconnected: the current repository tree and search did not identify a verified
Macro rate producer. Standalone schedule/rate previews with changed supported
results retain a server-owned candidate in the existing P33 result/apply
lifecycle; the existing confirmed apply route forks and recalculates, verifies
full supported impact, and never changes the original. Default reports do not
register or expose these approval references. Runtime approval verification remains pending. No runtime/production validation
has been performed in this draft.

Optional fixed_values checks current construction duration (months), total
units or general-sale units against the user-stated integer. Unknown or mismatched
values block economic adjustment instead of silently changing them. Natural-language
schema can express explicit alternatives and multiple goals; the structured server
contract remains authoritative. Actual Gemini interpretation is unverified.

Default reports do not rerun #410 candidate Finance. Compatible candidate and
current results are compared using the existing comparison-basis definition;
notice-maxima dependent metrics stay suppressed. AX diagnosis exposes current
engine metric gaps with scope/range/missing-input distinctions; any additional
#403 production path is not duplicated. No Macro source is invented.

## Standard 통합 검증 (2026-12-12)

[검증 보고서](../../docs/ax/12_STANDARD_AX_INTEGRATION_VALIDATION.md)에 운영 DB 및 Gemini ADC를 사용한 실사업지 보고서와 로컬 승인 검증을 기록했다. 사업지 선택 직후에는 기준안 계산에 의존하는 경제조건 증감과 위험 결과가 미산정이다. 고척4는 명시 계산 후 일부 비교가 산출됐다. Standard 종료는 보류 상태다.


## Standard User Query C+ — Phase 1 (opt-in)

`POST /api/ax/sessions/{session_id}/execute` accepts
`{"operation_id":"review-multi-1","query_mode":"composite","message":"유사사업 공사비와 주변 시장가격을 비교하고 현재 위험을 검토해줘"}`.
The existing message/intent wire contracts stay unchanged until #414 consumes the composite response.
No heuristic silently bypasses decomposition within composite mode.

- Two role-specific structured model calls normally; at most two individual routing repairs for missing/duplicate/invalid routes. ADC/model configuration unchanged. No automatic approval, model-selected tool calls or arbitrary identifiers.
- Limits: 4,000 characters, five tasks, 32 conditions, 2,048/4,096 generated token limits, 45-second soft admission budget. A synchronous in-flight provider/engine call can outlast that budget. No hard cancellation or new persistence.
- Each task returns its existing executor result/status, or out_of_scope / unsupported / needs_clarification / failed / blocked. Whole-session binding is checked before/after work. Independent tasks continue on local failures. Dependencies are explicitly blocked until typed result adapters exist; do not analyze an unadopted candidate on the current baseline.
- Conditions and source quotes are preserved in the response; fixed current conditions must appear in the typed intent; explicit condition fields require a corresponding typed field. Explicit numeric fixed-value and read-only condition binding are conservatively unsupported in this phase. Semantic omission and exact unit interpretation are not guaranteed by structural validation. No automatic coalescing of independent tasks, continuation storage, partial report refresh, or candidate-to-P33 routing yet.
- Single structured intents and explicit apply remain on the existing route. C+ is not a replacement for existing manual/structured execution. No A/B/C comparative API experiment; actual model acceptance, frontend consumption and remaining integration are unverified.
