# AX 기술 지식 기반 — 02 API 실행 계약 지도

> PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다. [현재 구현 지도](09_AX_IMPLEMENTATION_MAP.md).

- 검토 기준: main `76e706c9614c9d5b68228ed43f7fda69ba50ee48` (2026-12-08 KST).
- 범위: #407~412에 필요한 현재 Review/X1 HTTP 계약, 호출 경계 및 재사용 위치의 정적 검토. 신규 AX API 사양 아님.
- 권위: [Review API 계약](../../services/review_ui/API_CONTRACT.md), [server.py](../../services/review_ui/server.py), [X1 api.py](../../services/x1_consumer/api.py), 실제 handler/validator. [기능 지도](01_FUNCTION_MAP.md), [세션 생명주기](06_SESSION_LIFECYCLE.md)와 함께 읽는다.
- 아래 필드는 현재 구현의 핵심 wire shape이다. 선택적 필드의 전체 유효 범위·타입 및 중첩 계약은 링크된 validator를 우선한다. 실제 운영 HTTP/DB 호출은 수행하지 않았다.

## 1. 진입 경계

운영 Review 서버의 Handler는 X1 Handler를 상속한다. 특수 API는 Review에서 분기하고 나머지는 X1 handler에 위임한다. X1 자체의 offline fixture 서버를 운영 API와 혼동하지 않는다. 서버 내부 실행 계층은 인증된 workspace의 store 및 검증된 service를 재사용하는 것이 권장된다. HTTP 재호출, 모델의 직접 SQL/URL/명령 실행, 임의 raw request 채택은 필요하지 않다.

- POST는 JSON object, Content-Length 필요, 최대 1,048,576 bytes. 중복 JSON key/nonfinite 값 거부. body read timeout 5초. [X1 api.py:67](../../services/x1_consumer/api.py#L67).
- Alpha 접근 제어 및 workspace scope는 [06_SESSION_LIFECYCLE.md](06_SESSION_LIFECYCLE.md) 참고. HTTP method와 모델의 쓰기 권한은 별개다(POST recommend/preview/run도 존재).
- 세션 특수 route의 id는 32자리 소문자 hex. 서버가 반환한 값만 사용하고 외부 LLM에 내부 식별자를 불필요하게 노출하지 않는다.
- API 응답에는 금액 문자열 및 Decimal 문자열이 포함될 수 있다. 숫자 표현을 임의 통일하거나 null을 0으로 바꾸지 않는다.

## 2. 사업지 조회 및 세션 생성

| Method/path | 요청 핵심 | 응답/검증 | 구현 |
| --- | --- | --- | --- |
| GET /api/atlas/catalog | catalog query (q, edition 등은 기존 parser 참조) | PostgreSQL의 활성 전국/지역 카탈로그 또는 명시 판본. 전국 활성 미설정 시 고정 R6 DB 경로. 파일 검색 fallback 없음. 오류 400/503 | [server.py:778](../../services/review_ui/server.py#L778), [API 계약의 Atlas catalog 절](../../services/review_ui/API_CONTRACT.md#-get-apiatlascatalog) |
| GET /api/review/project-source | catalog_id 또는 site_id 중 정확히 하나 | inspection, 내부 inspect_project는 (inspection, request)를 반환. 자료 실패 503 | [server.py:960](../../services/review_ui/server.py#L960), [project_review.py](../../services/review_ui/project_review.py) |
| GET /api/review/source | case (기본 recorded) | 기존 source inspection, 잘못된 case 400 | [server.py:979](../../services/review_ui/server.py#L979) |
| POST /api/review/sessions | source_case, source_snapshot, site_id, use_fallback, confirm_assumptions; catalog_id 선택 | 201 session envelope + source_selection. catalog_id 경로는 recorded, use_fallback=false, confirm_assumptions=true 필요. 현재 source/site 불일치 409 | [server.py:517](../../services/review_ui/server.py#L517), [selection.py](../../services/review_ui/selection.py) |
| GET /api/x1/sessions/{id} | 세션 ID | session_id, event_version, view | [sessions.py:77](../../services/x1_consumer/sessions.py#L77) |

catalog 경로의 regional_assumptions와 rebinding은 별도 선택 계약이며 동시에 사용 불가. rebinding은 origin_session_id, origin_event_version, operation_id, fields를 요구하며 합성 origin과 허용된 필드만 이전한다. 일반적인 AX 세션 변경이나 사업지 전환에 재사용할 수 있다고 가정하지 않는다.

## 3. 기존 근거 탐색

| Method/path | 요청 핵심 | 의미 |
| --- | --- | --- |
| GET /api/review/contract-disclosures | mode=retained + project/party/receipt/source 중 하나 이상 | 기존 DB 검색. 최대 100 items + truncated, scope=reference. 조회 결과만으로 동일 사업 관측 채택 불가. [retained_reference_search](../../services/review_ui/disclosure_comparison.py#L47) |
| GET 같은 route (기존 OpenDART) | corp_code, start, end; session_id+event_version 둘 다 선택 가능 | 기존 provider 호출 및 site_review. session event 전후 검증. 502/503 가능. #408의 신규 외부 adapter 범위는 보류. [server.py:795](../../services/review_ui/server.py#L795) |
| GET /api/p32/market-evidence | site 또는 session_id+scenario_id, 선택 event_version/evidence_version/area_m2 및 FILTER_KEYS | 세션 조회 후 원천 로드, 동일 사업 reference/verified binding 분리. area_m2 10~500의 가상 조건. [market_intelligence/http.py](../../services/market_intelligence/http.py) |
| GET /api/p32/geographic-market | 기존 지역/위치·기간·거리·면적 필터 | 지리 기반 시장자료와 공급/입주자료. 세부 query 및 채택 계약은 [geographic.py](../../services/market_intelligence/geographic.py), [geographic_adoption.py](../../services/market_intelligence/geographic_adoption.py), Review API 계약 참조. 이 문서에서 전체 필드 미검증. |
| GET /api/pf/* | 실제 PF 하위 route 및 필터 참조 | 후보 조회와 채택을 구별. [server.py:721](../../services/review_ui/server.py#L721), [pf_evidence.py](../../services/review_ui/pf_evidence.py). 하위 route 전수 검증은 D5/D6에서 필요한 범위만 수행. |

시장·공시·PF 결과는 관측/후보/가정 구분을 유지한다. 주변 실거래가를 공식 분양가로 취급하지 않고 PF 금액을 실제 차입 잔액으로 취급하지 않는다.

## 4. 세션 명령 및 계산

POST /api/x1/sessions/{id}/commands

공통 body는 operation, operation_id, revision + 정확히 해당 operation의 추가 필드. 일반 command에서 임의 resolver를 모델이 제공하지 않는다.

| operation | 추가 필드 | 효과 |
| --- | --- | --- |
| edit | request | 기존 검증을 거쳐 입력 변경, 계산 무효화 |
| restore | request | 저장본 검증/복원; 최신 계산으로 간주하지 않음 |
| undo | 없음 | 기존 이력 복원 및 버전 갱신 |
| attach_screening | input, rule_id, mapping | 기존 Screening 연결 경로; Rule OFF 정책 유지 |
| begin | 없음 | 계산 ticket, job_id 반환 |
| complete / cancel | job_id | 유효 ticket 계산/취소 |
| calculate | 없음 | 현재 입력의 계산 실행 및 결과 수락 |

서버 내부에서는 승인 resolver가 주어진 경우 adopt_pf, adopt_market_price, adopt_construction_benchmark도 명령으로 처리된다. 일반 command HTTP에 임의 채택 resolver를 추가하거나 우회하지 않는다.

예시(body 형태만, 실제 revision/operation_id는 서버/호출자가 부여):
```json
{"operation":"calculate","operation_id":"example-calculate-01","revision":0}
```

결과는 session_id, event_version, operation_id, view 및 필요한 추가 필드. 200이라도 view.calculation_state/status 및 result를 확인한다. 계산 실패가 view 상태로 반환될 수 있다. [sessions.py:287-445](../../services/x1_consumer/sessions.py#L287), [pipeline.py:114-199](../../services/x1_consumer/pipeline.py#L114).

POST /api/x1/quantity는 {plan}을 받는 물량 계산 경로다. 제품 전체 계산 및 근거 수락을 대신하지 않는다. 대안 비교는 POST /api/x1/compare의 실제 handler와 SessionStore.compare를 사용한다(두 세션의 event 결속). 전체 중첩 payload는 원본 contract를 확인한다.

## 5. 근거 추천·채택 (S = /api/x1/sessions/{id})

| 경로(POST) | 요청 핵심 | 결과/효과 |
| --- | --- | --- |
| S/construction-benchmarks/recommend | 선택 contract_regime (기본 new_2024_2026) | 현재 view 기반 recommendation. canonical 입력 변경 없음 |
| S/construction-benchmarks/apply-cost | confirmed=true, revision, operation_id; 선택 contract_regime, percentile(기본 p50) | 서버가 현재 view에서 다시 추천을 계산하여 승인된 비용 적용 |
| S/construction-benchmarks/apply-duration | 위 공통 필드 + construction_start, duration_source(기본 p50) | 기간 및 일정 변경, 기존 계산 무효화 |
| S/market-price/preview | site, scenario_id, revision, event_version, evidence_version, house_type, exclusive_m2, sample_version, filters | 검증된 후보/차단 이유, 해당 시 confirmation_token. preview 자체는 저장하지 않음 |
| S/market-price/apply | preview fields + confirmed=true, confirmation_token, operation_id | 최신 근거/행/세션 재검증 후 명령 적용 |
| S/pf-evidence/preview | {selection: {...}} | 서버 관측 조회 및 적격성 평가, 후보/차단 상태 |
| S/pf-evidence/apply | {selection, confirmed, confirmation_token, operation_id} | 동일 관측/판본/세션 재평가. 현행 신규 적용은 409 차단 |

- 공사비/기간에는 market/PF와 같은 confirmation_token이 현재 dispatch에 없다. confirmed/revision 및 resolver 기반 재계산으로 동작한다. AX 전체 preview를 설계할 때 이 차이를 보존한다. [construction_benchmarks.py:462](../../services/review_ui/construction_benchmarks.py#L462).
- market 일반 선택은 위 9개 필드의 정확한 집합; geographic 채택은 market_query가 있는 별도 경로. [adoption.py:13-47](../../services/market_intelligence/adoption.py#L13), [dispatch](../../services/market_intelligence/adoption.py#L230).
- PF selection 필수: observation_id(64 hex), target(현재 interest_rate만), revision, event_version, carry_forward_confirmed; 선택 mode(project_specific 또는 user_confirmed_reference), information_cutoff. mode에 따라 동일 사업 연결과 참고 가정이 다르다. [pf_adoption.py:59](../../services/review_ui/pf_adoption.py#L59), [dispatch](../../services/review_ui/pf_adoption.py#L255).
- 공개 PF preview/apply는 현행 신규 금리 채택을 차단한다. opening_balance_rate는 financing_cost_requires_debt_schedule, 그 외는 interest_rate_not_used_by_current_mode를 반환 사유에 추가한다. 기존 저장 근거 검증만 별도 경로에서 허용한다. DEV1은 명시 월별 이자·수수료 비용을 사용한다. [계보 §6](04_DATA_LINEAGE.md#6-pf-공시--관측시설후보--금리-근거).

## 6. 분석 작업

| Method/path (S 동일) | 요청 핵심 | 결과/경계 |
| --- | --- | --- |
| GET S/risk/baseline | 없음 | 유효 current Run의 baseline reference, 불가 409 |
| POST S/risk/run | baseline, operation_id, variable, values, goal(없으면 null); 선택 row_id | 단변량 points, boundary_candidate, state. 현재 코드 max_jobs 이하 값 목록 |
| POST S/risk/result | baseline, operation_id | 기존 group 조회 |
| POST S/fixed-stress | baseline, terms, operation_id | 기존 복합 스트레스 결과, 금액 문자열화 |
| GET S/reverse/baseline | 없음 | baseline, variables, price rows, current impact, provenance |
| POST S/reverse/run | baseline, operation_id, variable, lower, upper, step, targets, price_row | 유한 탐색, status, 후보 및 해당 시 candidate_hash |
| POST S/reverse/result 또는 cancel | baseline, operation_id | 기존 작업 상태 조회/취소 |
| POST S/reverse/apply | baseline, operation_id, candidate_hash, confirmed=true | 기존 기준안이 아니라 검증된 **새 대안 세션** 생성 |

출처: [server.py:349-445](../../services/review_ui/server.py#L349), [sessions.py:110-286](../../services/x1_consumer/sessions.py#L110), [p33.py:113-299](../../services/x1_consumer/p33.py#L113), [P33 제품 인계](../../experiments/p33-integrated/PRODUCT_HANDOFF.md). P33 run은 targets 1~12, price_row 0~511, 최대 120개월, 6초 checkpoint budget 등 자체 제한을 갖는다. 동일 세션 running 작업 충돌 및 전역 slot 제한도 존재. 실제 계산 변수·지표·단위는 D3에서 정리한다.

## 7. 오류를 다루는 공통 원칙

| 상태 | 의미/예 | AX에서의 처리 제안 |
| --- | --- | --- |
| 400/415/411/413 | 잘못된 입력/JSON, 형식·크기 | 입력 수정, 동일 payload 무한 재시도 금지 |
| 401/403 | workspace/ingress/origin 문제 | 권한 확인, 우회 금지 |
| 404 | 세션 또는 작업/route 없음 | 현재 소유 세션 확인, 임의 ID 탐색 금지 |
| 409 | revision/event/run/source 변경, operation ID 충돌, stale workspace | 최신 세션 재조회 및 변경안 재생성/재확인 |
| 422 | 지원 계약·입력·확인 조건 불충족 | 원인 표시, 필요한 최소 조건 제시 |
| 502/503 | 외부 provider/DB/작업 용량 실패 | 제한된 재시도 또는 부분 성공, 정상 빈 결과로 처리 금지 |
| 200 + blocked/unsupported/failed 등 | 업무상 계산/채택 불가 | HTTP 성공과 업무 성공 분리 |

## 8. AX 적용 시 구분해야 할 경계 (제안)

read-only 조회, 기준안 비변경 후보 계산, 기존 승인된 mutation 세 종류를 구분한다. Risk/P33 분석은 기준안 입력 변경은 없지만 서버 작업 상태를 등록한다. `calculate` 명령은 입력을 바꾸지 않더라도 current Run/event를 변경하므로 순수 preview로 쓰지 않는다. 기존 적용 경로 중 같은 세션 변경과 새 대안 세션 생성을 명확히 분리한다.

이 지도는 tool registry/LLM API를 구현하지 않는다. API 전수 인벤토리, PF 하위 query와 geographic schema 전체, DB 구조, 실제 운영 동작은 후속 문서 및 착수 시 필요한 범위에서 확인한다.

## 9. 실제 AX HTTP 계약 (Standard)

POST `/api/ax/sessions/{session_id}/execute`: 기존 Review 인증/workspace/Origin. `operation_id`(1~96자 영숫자/하이픈/밑줄)와 `message` 또는 `intent` 중 하나만 허용. 자연어 최대 1000자 및 내부 식별자 패턴 차단, Gemini 1회 해석; ADC 기본, 명시 테스트용 API Key 모드, 실패 시 자동 키 전환 없음. 구조화 intent는 LLM 없이 실행.

| intent.path | 핵심 입력/출력 |
| --- | --- |
| evidence | 구조화 전용 catalog_id, required_fields |
| comparables | 목적별 비교, Standard market.area_comparison / construction_cost.contract_history |
| preliminary | purposes, conditions, fixed; 수량/법률/경제 후보 및 승인 참조 |
| preliminary_apply | 구조화 preview_intent, event_version, candidate_hash, scope, confirmed=true; 재검산 후 fork |
| adjust / diagnose | 기존 가격행 및 goal/goals, fixed, allowed_variables, search_bounds, alternatives 등 공통 계약. 구조화 association_assumptions 지원 |
| review | path만 허용, snapshot + report, status_scope=standard_report |

association_assumptions는 양의 정수 member_count(최대 10,000,000), source_note(1~300자), other_conditions_fixed=true, equal_allocation=true를 모두 요구. 자연어로 이 가정을 자동 확인하지 않는다. 사용자 확인 수치이며 시스템 검증 인원 아님. review 기본 호출은 이를 받지 않는다. association_burden의 finance_scope, components, per_member 및 비교 binding 유지. 금액은 정수 문자열 또는 정확한 분수 객체(numerator/denominator).

Snapshot schema_version=ax-review-standard-1; binding, sections(standard_evidence, bilateral, legal, macro, pf, economics, candidate_economics, risk 등), input_basis, retention, snapshot_hash. report는 섹션/표/차트 구조이지 Markdown 재파싱 계약 아님. 기본 보고서 승인 참조 미노출. P33 기존 reverse/result 및 reverse/apply 유지. 상세 validator 및 [서비스 README](../../services/ax/README.md) 우선하되 최신 association 소스와 상충하는 이전 미연결 설명은 역사 기록으로 본다. Standard 경제 섹션의 baseline_context는 원본 세션 결속(요청 순번 포함), Finance 실행 순번/결속, 기존 결과·보고서 격리 계산·진행 중 상태, 분석 적격성과 가정 출처를 전달한다. 보고서 경로의 기준안 및 대안은 승인에 사용할 수 없다. 보고서 반환 직전 원본 결속을 재확인하고 계산 시작 등 순번·상태 변경에도 409를 반환한다. Standard HTTP 재검증 보류.
