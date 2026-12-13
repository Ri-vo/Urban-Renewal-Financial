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
The integrated review reads project spatial evidence once for the selected
catalog ID and edition. The fresh result is retained in
`sections.development.spatial_reference` and supplies reference-only rows in
the existing development table. Spatial acquisition failure leaves other
sections available. Reference geometry area and overlap sums do not feed the
legal site area or the preliminary calculation inputs.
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


## Standard User Query C+

`POST /api/ax/sessions/{session_id}/execute`의 기존 단일 `message`와 `intent` 요청을 사용할 수 있다. 복합 자연어 요청은 다음 형식이다.

```json
{"operation_id":"review-1","query_mode":"composite","message":"유사사업 공사비와 주변 시장 비교를 포함한 사전검토서를 만들고, 별도로 500세대 대안의 경제성을 검토해 줘"}
```

구조화 복합 요청은 `message` 대신 `tasks`를 전달한다. 배열 순서로 `q1`부터 ID를 부여하며 `depends_on`에는 같은 요청의 작업 ID를 사용한다. 예를 들어 `q1`이 `preliminary`, `q2`가 `diagnose`이면 `q2`에 `"depends_on":["q1"]`을 전달해 후보를 분석한다. 각 작업은 `query`, `depends_on`, `intent`로 구성한다. 구조화 요청과 답변은 모델 호출 없이 실행한다.

- `ax-composite-1` 응답의 `results`는 작업별 상태·질문·실제 executor payload를 포함한다. `context_ref`는 같은 리뷰 세션의 최신 응답을 참조한다. 후속 요청에 이 값을 보내고, 확인 질문에 답할 때는 대상 `query_id`를 `answer_to`로 함께 보낸다. 답변은 자연어 `message` 또는 해당 작업의 보완된 `answer_intent`로 전달한다. 앞서 완료한 독립 작업은 답변 처리 시 재실행하지 않는다. 유효하지 않은 참조는 409, 기존 작업의 조건을 바꾸는 typed 답변은 422를 반환한다.
- 후속 경제성 요청은 `diagnose.result_scope=candidate`로 단일 미채택 후보를 선택한다. `review.result_scope=previous_report`는 기존 `section_ids`/`table_ids`로 보존된 근거·지표·표·차트를 선택한다. `review.result_scope=previous_task`와 `reference_query_id`는 직전 작업 payload를 반환한다. 후보가 여러 개인 경우 같은 요청의 명시적 선행 작업 ID로 결속한다.
- `review`는 Standard 보고서가 생성되었거나 유효한 컨텍스트에서 참조되었을 때 기존 snapshot/report 형식으로 반환한다. `section_updates`에는 작업 ID, 갱신 여부, 보존된 데이터의 stale 여부와 이유가 있다. 미채택 후보 시나리오는 후보 hash가 일치할 때 후보 경제성 표에 연결된다. 기준안 Risk와 도급·시장 근거는 각각 해당 결과의 범위와 결속으로 처리한다.
- 후보 분석은 선행 결과의 사업지·기준일·세션·판본·수량·Finance 입력 결속을 확인한다. 기존 후보 Finance가 있으면 재사용한다. 필요 시 기존 Finance나 일정·금리 시나리오, 전체 입력을 그대로 재구성할 수 있는 기존 P33 단일 지점을 사용한다. 공고 최고가를 사용한 후보의 수입 연계 산출은 참고 범위에 머문다. 원본 기준안, detached report 계산, 미채택 후보는 기존 provenance와 별도 후보 결속으로 식별한다.
- 현재값 유지 및 숫자 고정은 지원되는 typed 필드에 한한다. 수량은 세대, 공사기간은 개월 단위다. 후보의 수량 고정은 기준안과 후보가 일치해야 한다. 자연어에서 구조를 확인할 수 없는 수치·조건, 누락된 의미, 모호한 단위 해석은 별도 확인이 필요하다.
- 자연어 분해·배치 라우팅은 기본 두 번, 개별 라우팅 보정은 최대 두 번 호출한다. 기존 ADC와 모델 설정을 유지한다. 상한은 입력 4,000자, 작업 5개, 조건 32개, soft 실행 예산 45초다. 세션당 최신 컨텍스트 하나만 보존하며 세션 결속 변경 또는 삭제 시 이전 참조는 사용할 수 없다. 동시 갱신은 이전 컨텍스트 확인으로 충돌을 반환한다.
- 지원 의존은 `preliminary → diagnose`, `review → diagnose/adjust`, 지원 계산 → 대안 조회 또는 선택 보고서다. 후보 다변수·격자 역산과 임의 Executor 간 전달은 기존 제한을 따른다.
- 같은 `context_ref`에서 보고서용 Finance 기준을 재사용한다. detached 기준은 기존 Risk 단일 지점·Finance 조건부 분석을 읽기 전용으로 실행한다. 등록이 필요한 역산과 승인에는 기존 canonical 실행 기준이 필요하다. 공사비 단가 시나리오는 기존 산정 기준이 KRW/m² 단가일 때 지원한다. 평당 850만 원은 구조화 입력 `"construction_rate_krw_m2":"2571250"`에 해당한다. 일반분양가 유지는 `"fixed":["sale_price"]`로 전달한다.
- 같은 경제 대안 확인은 `{"path":"diagnose","result_scope":"alternative"}`를 사용한다. 후보가 여러 개면 기존 확인 질문에 `alternative_index`를 보완할 수 있다. 지정된 조건과 고정 조건은 계산 결과와 함께 유지하며 기존 결과로 지표·위험·조합 부담을 읽는다. 보고서의 `risk_alternative`는 미채택 대안의 결과를 보여 준다.
- `previous_report`에서 `contract_benchmark_population`과 `contract_benchmark_cohort`를 선택하면 동일 벤치마크의 전체 집계 표본과 총연면적 최근접 최대 3건을 읽는다. `development_quantity_evidence`, `legal_observations`, `legal_constraints`, `risk_metric_gaps`는 해당 주제의 보존된 근거와 한계를 제공한다. 개별 도급·조합 근거는 지원 표 하나와 1부터 시작하는 `row_number`를 선택한다. 도급계약과 대안의 조합 부담만 표시할 때 `contract_history`, `association_burden`을 사용한다.
- 통합 테스트, 실제 Gemini 요청, 운영 검증 및 #414 UI 소비는 통합 검증 단계에서 확인한다.

## Extension AX 잔여 기능 (E7-A, E7-B, E8-A, E3-A, E3-B — 구현 완료, 미검증)

- **세션 비종속 전역 경로**: `POST /api/ax/execute`는 선택된 리뷰 세션 없이도 `discover`(자연어 `message` 또는 구조화 `intent`), `compare_projects`(구조화 `intent`), `reassess`(구조화 `intent`, 기존 워크스페이스 권한이 적용된 `ManagementService` 소비)를 실행한다. 인위적 세션을 생성하지 않는다. 기존 `POST /api/ax/sessions/{session_id}/execute`에서도 5개 경로(`discover`, `compare_projects`, `reassess`, `precedents`, `exception_alternative`)를 단일·복합 요청으로 호출할 수 있다.
- **E7-A (`services/ax/discovery.py`)**: 기존 Atlas 전국·지역 카탈로그(`atlas_catalog.py`, `source_geo_postgres.py`)와 `regional_assumptions` 세대수 해석 계약을 재사용해 시도·시군구·사업명·사업유형·추진단계/단계군·위치·계획세대수 범위/정렬을 페이지네이션 전에 적용한다. 관측/가정/누락/상충을 구분하며 시공사 선정 여부 등 미확인 조건은 `unsupported_conditions`, 분양가·공사비·수익성 등 시장/경제 조건은 `deferred_analysis_conditions`로 분리한다. 발견 후보 전체에 Finance나 통합 AX 검토를 자동 실행하지 않는다.
- **E7-B (`services/ax/project_comparison.py`)**: 명시적으로 선택된 2~5개 사업지(`session_id`, `catalog_id`, `use_current_session`)를 읽기 전용으로 비교한다. 적격 기존 Review Snapshot을 우선 재사용하고, 없는 경우 영구 세션을 만들지 않는 임시 `ProjectReview` 경로로 예산 내에서 조회한다. 단위·범위·기준이 호환되는 수치만 비교하며 종합 점수나 자동 순위를 산출하지 않는다.
- **E8-A (`services/ax/reassessment.py`)**: 기존 Management 저장소의 등록 기준선(기본 v1), 등록 의사결정(미보존 시 가용 기록으로 계속 진행), 과거 기준선 계산, 예측안·이력을 읽기 전용으로 비교한다. 9가지 변경 상태(`UNCHANGED`, `VALUE_CHANGED`, `EDITION_CHANGED`, `METADATA_CHANGED`, `NEWLY_AVAILABLE`, `NO_LONGER_AVAILABLE`, `CONFLICT`, `FETCH_FAILED`, `NOT_COMPARABLE`)와 정적 영향 매핑을 적용하며, 실제 계산 입력 변경 시에만 분리된 preview 재계산을 선택 실행한다. **E8-B(과거 AX 보고서·시장·법령·모집단의 장기 이력 보존 및 전수 변화 추적)는 범위 외로 유보(deferred)**한다.
- **E3-A (`services/ax/precedents.py`)**: 검증된 카탈로그 선례(E7-B 비교 계층 재사용), 공간·규제 관측, 일반 법령 조문 및 준공 아파트 개발규모 참고를 구분해 비교한다. 준공 아파트 기록과 정비사업 카탈로그 간 추정 매핑을 생성하지 않으며, 개발규모 관측만으로 법적 특례 적용을 단정하지 않는다.
- **E3-B (`services/ax/exception_alternatives.py`)**: 기존 `legal_retrieval`(`far_relaxation` 등)과 `preliminary_workflow`를 분리된 조건부 preview 경로로 재사용한다. 일반 기준 초과 충돌 정보를 보존하며, 용적률 산입 연면적과 총연면적을 구분하고, 용적률 가정만으로 추가 일반분양 물량을 자동 추정하지 않는다. 공공기여·기부채납·임대주택 의무 등 미산정 부담을 명시하고 `net_economic_benefit_complete=false`, `approval=null`, `rule_state=OFF_HOLD`, `needs_expert=true`, `current_legal_threshold=null`, `activation_enabled=false`를 유지한다.
- **검증 상태**: 위 5개 기능은 C1–C10 계약 결함 교정 및 구조 단순화까지 반영된 구현 완료 상태이며, 단위·회귀·통합 테스트, 실제 Gemini 호출, 운영 DB 및 프론트엔드 검증은 후속 Extension 통합 검증 단계로 이관되어 미실행(execution-unverified) 상태다.
