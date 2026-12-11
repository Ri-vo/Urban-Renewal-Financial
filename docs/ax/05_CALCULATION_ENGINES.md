# AX 기술 지식 기반 — 05 계산 엔진 및 지표 의존성

> PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다. [현재 구현 지도](09_AX_IMPLEMENTATION_MAP.md).

- 검토 기준: main `853fb87519cdb4d10ea3df8e85be8534e2b05373` (2026-12-09 KST).
- 범위: C1, DEV1, X1 계산·의미 검증, 일정, Risk, Fixed Stress, P33 및 비교 계약의 주요 소스 정적 검토. DB, 실제 API/운영 수치, 테스트 실행은 미검증.
- 목적: #410~412에서 기존 계산을 재사용하고 계산 불가 입력 및 지원하지 않는 업무를 정확히 구분한다. 새 계산 사양이나 법적/금융 판정 승인이 아니다.
- 먼저 [기능 지도](01_FUNCTION_MAP.md), [API 계약](02_API_CONTRACTS.md), [세션 생명주기](06_SESSION_LIFECYCLE.md)를 읽는다. 최신 코드와 [Review API 계약](../../services/review_ui/API_CONTRACT.md)이 우선한다.

## 1. 계산의 실행 계층

| 계층 | 실제 진입점 | 역할 |
| --- | --- | --- |
| C1 | [c1_engine.py](../../domain/quantity/c1_engine.py#L70) calculate(plan) | 물량·면적·배정 및 가격 산정 기초 |
| 수량-재무 연결 | [c1_finance_bridge.py](../../domain/finance/c1_finance_bridge.py) quantity_valuation(plan, scenario) | C1 및 mock_finance의 일반분양/직접공사비 가치 산정 재사용 |
| DEV1 | [dev1_model.py](../../domain/finance/dev1_model.py#L219) binding, calculate, calculate_fresh | 부분 경제수지와 월별 원장 계산 |
| 제품 계산 | [session.py](../../services/x1_consumer/session.py#L81) binding(request), calculate(request, expected) | 실제 제품 request의 일정·benchmark·의미 검증, raw model 호출, 결과 억제 |
| 실행·수락 | [pipeline.py](../../services/x1_consumer/pipeline.py#L123) Pipeline.begin/execute/accept | Screening, PF 결속, 결과 판본 및 ticket 수락 |
| 분석 | [risk.py](../../services/x1_consumer/risk.py), [fixed_stress.py](../../services/x1_consumer/fixed_stress.py), [p33.py](../../services/x1_consumer/p33.py) | 기존 기준안으로 대안 계산/민감도/역산 |

현행 C1 모델은 c1-proposal-1, DEV1 계약 dev1-financial-2.0, 모델 dev1-monthly-2.0. c1.mock_finance와 c1_finance_bridge.run의 옛 mock/ledger 경로를 제품의 현행 재무 모델과 혼동하지 않는다. 오래된 파일에 차입·상환 관련 코드가 남아 있더라도 현행 DEV1 실행 경로가 지원한다고 판단하지 않는다.

## 2. C1 개발 물량

### 2.1 입력 구조와 단위

[DevelopmentPlan validator](../../domain/quantity/c1_engine.py#L77)의 주요 필드:
- site_id, plan_id, version(양의 JSON 정수), source_version, reference_date(ISO date), area_unit=m2, scope=general_sale_notice, evidence_status(observed/assumed/derived/unknown), evidence_ids.
- products: null 또는 일반분양 주택형 행 목록(type_id, permit_type_id, units, allocation=general_sale, private_m2, common_m2, supply_m2, other_common_m2, contract_m2). type_id 중복 및 혼합 원천 판본/날짜 금지.
- total_units, allocations: general_sale, member_including_reserved, rental의 완전하고 상호 배타적인 범주.
- areas: legal_site_area_m2, building_footprint_m2, other_residential_far_m2, commercial_far_m2, above_grade_excluded_m2, below_grade_gfa_m2, observed_total_gfa_m2, observed_far_gfa_m2, assumed_bcr_percent, assumed_far_percent, assumed_far_gfa_m2, assumed_total_gfa_m2.
- area_partition: unknown / synthetic_assumed / documented_partition. construction_basis: null / total_gfa_m2 / explicit 및 construction_basis_area_m2. 선택적 사업유형/층수는 validator 참조.

면적·비율 등은 정확한 Decimal 문자열 또는 정수(내부 Decimal 허용), float/bool 거부. 음수/비유한값 및 과도한 정밀도 거부. 세대수는 JSON 정수. 대지면적은 양수. null은 미확인; 빈 목록과 null의 의미가 다르다.

### 2.2 산식과 의존성

| 산출값 | 실제 계산 | 주의 |
| --- | --- | --- |
| 주택형 공급면적 | private_m2 + common_m2 | derive_areas=true 및 assumed plan인 경우에만 누락 면적 유도; 입력 존재 시 합계 일치 |
| 계약면적 | supply_m2 + other_common_m2 | 동일 보존 검증 |
| 주택형별 합산 면적 | sum(units × 각 면적) | 모든 의존값 확보 필요 |
| general_sale_units | sum(제품 units) 또는 aggregate allocation | products=null일 때 집계 세대수는 가능하지만 주택형별 수입까지 확보된 것은 아님 |
| 세대 배정 | total_units = general_sale + member_including_reserved + rental | 모든 값 확보 시 보존 검사. 일반분양 제품/배정 일치 |
| 건축면적 | 직접 관측 또는 site × assumed_bcr_percent/100 | 가정과 직접 footprint 중복 금지, BCR 0~100, footprint≤site |
| 용적률 산입연면적 | 공급면적 합계 + 기타 주거 FAR 면적 + 상가 FAR 면적 | partition unknown이면 구성 합계 미산정 |
| 직접 FAR 면적 | observed_far_gfa_m2 또는 assumed_far_gfa_m2 또는 site×assumed_far_percent/100 | 관측과 가정 충돌 금지, 알려진 구성합계가 상한 초과 금지. 관측과 완전 구성 합계는 일치해야 함 |
| 총연면적 | FAR 산입연면적 + 지상 제외 면적 + 지하 연면적 | 관측/명시 가정 총연면적 경로 가능. FAR 산입연면적으로 총연면적 대체 금지 |
| BCR/FAR | footprint/site×100, counted GFA/site×100 | 수학적 비율이며 법정 허용 여부가 아님 |
| 공사비 기준면적 | total_gfa_m2 또는 명시 explicit 면적 | 미선택이면 null |

직접 면적 가정 및 synthetic partition은 assumed plan에서만 허용한다. 각 구성 면적 충돌/보존 조건은 실제 C1 validator를 사용한다. 결과는 values, products, issues, general_sale_coverage, evidence 및 snapshot hash, legal_status=needs_expert를 포함한다. 모든 값의 null 원인을 동일한 구체적 필드 누락으로 추정하지 않는다.

### 2.3 일반분양 가치 산정

[c1_engine.mock_finance](../../domain/quantity/c1_engine.py#L260)는 FinancialScenario의 site_id/plan_id/plan_version 결속, scenario_id/version, currency=KRW, price_rows, construction_rate_krw_m2, periods, receipt_weights/payment_weights, opening_cash_krw 등을 검증한다.

price_rows에는 row_id, type_id, floor, units, price_krw(원/세대). row_id 유일, C1에 존재하는 type_id, 주택형별 가격 행 세대수 합과 C1 세대수 일치 필요. 일반분양 수입 = sum(units × price_krw), 주택형 제품 coverage 필요. 일반분양 집계 물량만으로는 산정하지 않는다. 직접공사비 = 공사비 기준면적 × 원/㎡ 단가. 원 단위 반올림은 ROUND_HALF_UP. mock의 gross_sales_krw 및 cash_flow는 제품 DEV1 수지와 동일하지 않다.

## 3. DEV1 부분 재무 모델

### 3.1 입력/결속

[dev1_model.py](../../domain/finance/dev1_model.py#L227)의 raw request는 contract_version, model_version, plan, scenario, budget, finance. budget.coverage=partial, scope_note 필수. 현행 revenues/costs 추가 계정은 빈 계약이며 base_evidence는 general_sale 및 construction.

- 일반분양/공사비 base evidence: status, source_ref, note, as_of, vat_basis. VAT unknown이면 해당 가치 산정 차단.
- construction_total 옵션은 명시 총액 경로. 단가와 동시에 존재하면 conflicting_construction_pricing_bases.
- evidence: value, status, unit, source_ref/note, as_of. 관측/산출은 source_ref, 가정은 note 필요. ISO 기준일 및 비음수 정수 KRW/bps. unknown은 null.
- finance: opening_cash, opening_balance_date, loan, schedule. opening_balance_date는 계산 첫 월의 1일, scenario.opening_cash_krw와 finance.opening_cash 값 일치.
- loan.interest_mode는 explicit_schedule 또는 legacy opening_balance_rate. 월별 schedule의 month는 periods와 정확히 동일, interest_paid/fees_paid에 근거 단위 KRW.
- periods는 연속된 YYYY-MM. receipt/payment weights는 기간별 decimal 문자열, 비음수, 합계 1. 누락은 미산정. [allocate](../../domain/finance/quantity_finance_adapter.py#L97)는 누적 원 단위 반올림으로 총액 보존.

binding에는 계약/모델/수량 모델 버전, site/plan/source/scenario 식별자와 버전, quantity_hash, scenario_hash, input_hash가 있다. calculate(request, expected)는 완전한 예상 결속을 검증하고 calculate_fresh는 서버가 소유한 입력에서 결과와 결속을 함께 생성한다. X1 전체 input_hash는 raw model hash와 구별된다.

### 3.2 산식

R = 일반분양 주택 수입, C = 직접공사비, F = 월별 명시 이자 및 수수료 총합.

| 결과 필드 | 산식/정의 | 최소 의존성 |
| --- | --- | --- |
| revenue | R | 적격 주택형별 일반분양 가격/물량 및 근거 의미 |
| cost_before_finance | C | 적격 명시 총액 또는 단가×기준면적 및 근거 의미 |
| scoped_margin_before_finance | R-C | R,C |
| construction_cost_coverage_ratio | R/C | C>0 |
| finance_cost | sum(interest_paid+fees_paid) | 명시 일정 및 유효한 월별 비용 |
| scoped_margin_after_finance | R-C-F | R,C,F |
| construction_and_financing_cost_coverage_ratio | R/(C+F) | C+F>0 |
| additional_funding_required | max(0,C+F-R) | R,C,F; 총액 차이, 최대 월별 부족액 아님 |
| remaining_funds | max(0,R-C-F) | R,C,F; 전체 사업이익 아님 |
| duration | 기간 월수 | periods, 부분 지표에서 제공 |
| project_cf[t] | receipts[t]-payments[t] | 수입·공사비의 월별 배분 |
| cumulative_project_cf[t] | 누적 project_cf | 위와 같음 |
| pre_financing_max_cash_shortfall | max_t(max(0,-cumulative_project_cf[t])) | 위와 같음; 개시 현금과 금융비용을 포함하지 않음 |
| financing_cf[t] | -interest_paid[t]-fees_paid[t] | 명시 월별 비용 |
| closing_cash[t] | opening_cash[t]+project_cf[t]+financing_cf[t] | 유효한 전체 월별 입력, 전월 마감 잔액 |
| maximum_cash_deficit | max_t(max(0,-closing_cash[t])) | 개시 현금 및 금융비용 포함 전체 계산 |
| no_modeled_cash_shortfall | 모든 월 cash_deficit=0 | 전체 계산 |

비율은 numerator/denominator의 정확한 분수 또는 null. 전 금융비용 부족액과 금융비용 포함 현금부족액, 총액 기준 추가 필요액을 혼용하지 않는다. pre_financing_summary에는 첫 부족월, 최대 부족월, 부족 월수도 존재한다.

출처: [dev1_model._independent / _unavailable_metrics](../../domain/finance/dev1_model.py#L67), [_calculate](../../domain/finance/dev1_model.py#L265). 위 산식은 모델 설명이며 AX가 자체 재계산 엔진을 작성하라는 의미가 아니다.

### 3.3 부분 산정 및 차단

| 조건 | 현행 처리 |
| --- | --- |
| 일부 가격 행 누락 | 완전 R 미산정, 적격 priced_sale_rows는 남을 수 있음 |
| 공사비 기준면적/단가/총액 미확보 | C와 의존 지표 미산정; 독립 R 보존 가능 |
| VAT unknown | 해당 R/C 미산정 |
| 수납·지급 일정 미확보 | 월별 project_cash_flow 차단, 총액 지표 가능 |
| 이자/수수료 일부 누락 | F 및 금융 후 지표 미산정; 금융 전 독립 지표 가능 |
| opening_balance_rate | financing_cost_requires_debt_schedule; 제거된 차입 잔액 경로 필요 |
| explicit_schedule에서 연 금리만 변경 | 이자/수수료 산식에 반영되지 않음 |
| 기대 binding 불일치 | stale; 수치 결과를 현재 Run으로 사용 금지 |
| 계약 위반 | ContractError 또는 X1의 제한적 blocked 처리 |

부분 상태 blocked_missing_inputs에는 missing_inputs, scoped_metrics(유효한 값만), unavailable_metrics(지원되는 지표별 원인), priced_sale_rows, 가능한 project_cash_flow/pre_financing_summary 등이 들어간다. economics와 periods는 null. unavailable_metrics의 키 집합이 모든 가능한 UI 지표의 완전한 원인표라는 보장은 없다. #403은 이 계약을 우선 재사용한다. 완전 calculated에서는 economics, periods, closing_cash, maximum_cash_deficit, no_modeled_cash_shortfall 등을 반환한다.

전체 사업손익, 조합원 수입, 토지·권리, 이주비, 간접·세금·예비비, IRR, 자동 차입/상환/자기자본 조달, 실제 PF 또는 분양 적격 판단은 현행 DEV1 범위 밖이다. 제거된 legacy 필드나 금리 메타데이터의 존재를 지원 기능으로 오해하지 않는다.

## 4. X1 제품 의미 검증과 일정

[finance_input.py](../../services/x1_consumer/finance_input.py#L69)의 model_request는 semantic_scope, p33_construction_total, 시장/PF 채택 메타데이터, project_schedule, construction_benchmark 등을 raw DEV1 입력과 분리한다. session.calculate는 명시 공사비 총액과 general_sale_weights를 별도 인자로 전달하고, 전체 request digest를 결속에 사용한다.

semantic_scope.version=x1-finance-input-1; revenue_kinds, cost_finance, source_ref의 정확한 구조 필요. 비용 의미는 includes_finance=false, 유효한 evidence_ref, 기간, VAT 일치가 필요(비용 미확인 조건의 예외는 실제 validator). 포함 금융비용을 분리할 수 없으면 finance_inclusive_cost_unsupported, 미확정이면 finance_cost_scope_unresolved. 수입 환불 가능성 관련 기존 차단도 유지한다.

raw DEV1의 계산이 성공해도 X1에서 의미 검증 실패 시 blocked_missing_inputs로 전환한다. 독립 display_only_metrics는 표시 전용이며 scoped_metrics나 Risk/P33/비교/등록의 유효한 근거가 아니다. 기존 부분 결과에서도 오염 지표 및 일부 cash flow를 제거한다. 따라서 AX는 raw model 결과를 제품 계산으로 승격하지 않는다.

[finance_safety.py](../../services/x1_consumer/finance_safety.py#L42)는 view의 상태를 calculated / partially_calculated / missing_or_conflicting_inputs / calculation_failed / calculating / recalculation_required / not_yet_calculated로 매핑한다. support는 limited/partial/not_calculable. 실제 PF 및 분배 적격은 not_assessed.

### 일정 계약

[project_schedule.general_sale_weights](../../services/x1_consumer/project_schedule.py) 입력은 construction_start, construction_end, sale_start, payments. 월은 periods 안에 위치, 착공≤종료, 분양 전 수납 금지. payments=null이면 기존 receipt_weights 유지. 납부 행 kind=deposit/installment/balance, month, bps; 종류 및 날짜 순서, 중복 금지, 양의 정수 bps≤10000, 전체 10000. 미완성은 None weights를 반환하여 월별 산정 차단. 합계 초과/범위 위반은 오류.

공사비 기간 채택 및 지급 패턴은 [construction_benchmarks.py](../../services/review_ui/construction_benchmarks.py#L328), [session.py의 지급 패턴 검증](../../services/x1_consumer/session.py#L21)에서 재사용한다. 일정 확장 시 누락 금융비용을 자동 0으로 채우지 않는다. 공사기간 변경 대안과 전체 분석 horizon 변경의 의미는 구분한다.

## 5. Risk 단변량 민감도

[SessionStore.run_risk](../../services/x1_consumer/sessions.py#L149)와 [risk.py](../../services/x1_consumer/risk.py).

| 변수 | 실제 입력 경로 | 단위 / 지원 |
| --- | --- | --- |
| sale_price | scenario.price_rows[i].price_krw | 원/세대, 비음수 JSON 정수; row_id 없으면 첫 행, 지정 시 유일하고 양의 units |
| construction_cost | scenario.construction_rate_krw_m2 또는 p33_construction_total.value | 원/㎡ decimal 또는 원 정수, 기준안 pricing mode 유지 |
| interest_rate | finance.loan.annual_rate_bps.value | bps/year, 정의만 존재; run_point에서 단독 변경 효과 차단 |

goals는 scoped_margin_after_finance(이상) 및 maximum_cash_deficit(이하). 현재 기준안에서 PF 근거와 비교 가능성 검증, 복제 Pipeline에서 실행. 값 변경 시 일부 근거는 가정으로 명시하며 허용 변경 경로 밖의 변동을 검사한다. 금융 전/후 차이, first_shortfall_month, monthly_deficits 및 가능한 부분 지표를 반환한다. 모든 점이 유효하고 목표 지표가 단조이며 목표 충족 경계가 있으면 boundary_candidate는 두 인접 run_id를 반환한다. 정확한 최적점/연속 역산을 보장하지 않는다.

## 6. Fixed Stress

[fixed_stress.py](../../services/x1_consumer/fixed_stress.py#L43), [run](../../services/x1_consumer/fixed_stress.py#L216). version=fixed-stress-1.
- cost_only, delay_only, combined. 확장 입력 construction_increase_percent 0~200(소수 최대 2자리), receipt_delay_months 정수 0~60, mode별 양수/0 조건. 기존 기본형은 설정된 cost/delay 기본에 따라 +10% / 3개월.
- sales_start 및 streams는 general_sale만 지원, 일치해야 함. financing_fixed는 bool, 기존 금융비용 기준이 존재하면 true 요구.
- 공사비 충격: 총액 또는 단가 × (1+pct/100). 명시 근거는 기존 관측이 아닌 시나리오 가정으로 표시. 수납 지연은 기존 비중 또는 납부 행을 이동.
- 기간 밖 수납 overflow 시 차단(자동 horizon 연장 없음). 실제 분양 시작/수납 연결 검증. 일정이나 공사비 의미가 불충분하면 해당 충격 차단.
- 현재 기준안 및 일부 적격 부분 결과를 재사용. 기존 금융비용 고정 가정으로 계산하므로 금융비용의 자동 재추정, 임의 일정 최적화, 금리 역산에 사용할 수 없다.
- 결과의 before/after/delta 및 metric_reasons, overflow 등 실제 반환 계약 참조. canonical 입력 변경 없음.

## 7. P33 목표 역산

[domain/finance/p33_underwriting.py](../../domain/finance/p33_underwriting.py) 모델 p33-financial-1, [X1 wrapper](../../services/x1_consumer/p33.py).

| 변수 | 탐색 방향 | 현행 지원 |
| --- | --- | --- |
| sale_price_krw | 최소 충족값 | 원/세대, 한 price_row |
| construction_rate_krw_m2 | 최대 허용값 | 원/㎡, 단가 pricing mode일 때 |
| construction_total_krw | 최대 허용값 | 원, 명시 총액 pricing mode일 때 |
| annual_rate_bps | 최대 허용값으로 정의 | 현재 search에서 거부: rate_does_not_drive_interest 또는 financing_cost_requires_debt_schedule |

METRICS: revenue, cost_before_finance, scoped_margin_before_finance, scoped_margin_after_finance, finance_cost, construction_cost_coverage_ratio, construction_and_financing_cost_coverage_ratio, additional_funding_required, remaining_funds, pre_financing_max_cash_shortfall, maximum_cash_deficit, closing_cash, no_modeled_cash_shortfall. 부분 결과는 scoped_metrics에서 가능한 지표만 읽는다.

- lower/upper/step: 비음수 정수의 유한 격자, upper≥lower, step>0, 정확히 나누어져야 함. 최대 257 points. wrapper의 wire 정수는 최대 16자리의 정수 문자열. construction 단가도 P33 탐색 격자는 정수다.
- targets: metric/op/value(>= 또는 <=)의 AND 조건; 비율은 numerator/denominator 정수 문자열(양의 분모), no_modeled_cash_shortfall은 bool, 나머지는 정수 문자열. wrapper는 1~12 targets, price_row 0~511 및 실제 행 검증.
- 후보마다 기존 계산을 실행. 어떤 점이 unknown이면 incomplete, 모두 미충족이면 infeasible, 전체 충족 all_feasible, 일부 충족 solved; 목표 미산정 unsupported_metric. 선택값 재실행·검증. 이는 주어진 격자 내 단일 변수 탐색이지 전역/다변수 최적화가 아니다.
- 서비스 wrapper는 model_for→candidate_request→evaluate_candidate에서 제품 session.calculate를 사용한다. 독립 도메인의 forward(raw DEV1)를 제품 의미 검증 대용으로 쓰지 않는다.
- apply는 기존 기준안 수정이 아니라 검증된 별도 대안 세션 생성. API 예산(최대 120개월, 6초 checkpoint 등), candidate_hash 및 baseline은 D2 참조.

## 8. 비교·후속 구현 주의사항

[comparison.py](../../services/x1_consumer/comparison.py)는 같은 site/source snapshot 및 비교 정의, 단위, 기간 등의 결속이 맞는 현재 Run을 비교한다. 대안-기준 차이는 양쪽 유효 정수일 때만 제공. 기존 비교는 기간/원천/가격방식 변경을 차단할 수 있으므로 #411의 기간 조정 결과를 기존 동일-horizon 비교로 억지 적용하지 않는다.

| AX 이슈 | 바로 재사용할 것 | 새 검토/구현 필요 |
| --- | --- | --- |
| #410 | C1, 기존 초기화, 제품 session.calculate | 근거 기반 후보 구성, 평형/배정 보존, 법적 추천 한계; 총연면적·가격 행 미확보 시 부분 추천 |
| #411 | Risk/P33 가격·공사비, Fixed Stress, 기존 일정·배분, 제품 계산 | 사용자 고정 조건, 기간/일정 대안 및 비교 계약, 금리 효과 최소 경로, 탐색 예산 |
| #412 | ProjectAssessment, Risk/P33, 부분 지표/미산정 원인 | 취약 가정 식별 및 근거·후속 조사 설명 |

금리 효과는 #411의 신규 요구다. 검증 가능한 잔액 및 적용 기간·기준 금리, 이자/수수료 구분 등 이슈 조건을 만족하기 전에는 월별 금융비용을 산출하지 않는다. #398 등의 계약은 착수 시 최신 main에서 재확인한다. 상세 PF 엔진 복원·전체 수익률·법적 상한 확정은 제외.

## 9. 재사용 검증

구현 시 기존 C1/DEV1/X1/Risk/P33/Fixed Stress 관련 테스트와 fixture를 먼저 찾고 변경 경로만 표적 검증한다. 테스트 전수 목록과 실제 통과 여부는 이번 단계에서 검증하지 않았다.
- C1 합계·단위·판본·가격 행 일치, unknown과 explicit zero.
- R/C/F 독립 결과, VAT/금융비 포함 의미, 원 단위 배분 보존, 금융 전/후 부족액 구분.
- 비교 및 분석의 stale/부분 산정/unsupported, 고정 조건 보존, 기준안 및 Run의 비변경.
- 금리, 신규 일정 조정 등 새 경로는 기존 직접 계산과 대조 후 완료 판단.

후속 D4: 법적/공사비/시장/식별/역산 연구의 원천·검증 범위 및 기각된 접근을 정리한다. DB D5/D6은 Codex에 인계한다.

## 10. Standard 계산 조립

기존 §2~7 산식 유지. [preliminary](../../services/ax/preliminary.py), [economics](../../services/ax/economics.py), [association](../../services/ax/association.py) 우선.

- #410: 공식/고정 입력 보존. 동일 단계 전체−임대−계획 배정은 기타/보류 미확인 조건부 잔여; C1 검산. 서울 공동주택재건축 한정 동일 행 종전 가구수 대리 정책 연결(근사·가정 표시, 실 실행 미검증); 경기 유형 미분리 및 공간 대체 미지원. 적격 최초 공급 최대잔여 배분, 비교 공고 최고가는 가상 참고 수입이며 실제 Finance 수입으로 승격 금지.
- #426: 일반 조례 FAR/BCR의 결측 가정에 한해 조건부 상한 시나리오; C1 검산. 관측/사용자 값을 덮지 않고 충돌 표시, 명시 고정/요청 충돌 승인 차단. 임대/규모 비율·개별 계획·특례 미지원.
- #411/412: economics.produce 공유. P33 유한 격자 가격/공사비, Fixed Stress, 동일 horizon의 지급/수납 이동 및 공사비 지급 패턴. 최대 10개 명시 독립 대안, 복합 최적화 없음. 동일 후보 입력 해시 계산 공유.
- 금리: 명시 기준/대안 bps, 월별 잔액·연동 이자 또는 평균잔액·기간·연동 이자 필요. 기존 기준 이자 대사, 비연동 비용/수수료 보존, 총액/범위에서 월별 추정 금지. PF 관측/Macro 기준금리를 약정금리로 자동 적용하지 않는다.
- #413: 적격 비교행 R,C,F의 전후·증감을 정확한 유리수로 대조. ΔB=ΔC+ΔF−ΔR; 금융비 불가 시 ΔC−ΔR 및 finance_scope=excluded_not_zero, partial. R/C 불가 시 unavailable. 양의 사용자 확인 인원과 기타 조건 고정·전액 균등 배분 명시 시 ΔB/N 참고값. 실제 분담금/F10/전체 사업비 아님. 기본 보고서는 인원 가정 입력 없이 산출.
- #427: 최대 두 적격 대안의 기존 결과 소비. 미산정 0 대체 금지. 실제 엔진 재계산 및 비교 검증 미수행.
