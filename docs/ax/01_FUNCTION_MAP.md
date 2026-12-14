# AX 기술 지식 기반 — 01 기능 구현 지도

> PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다. [현재 구현 지도](09_AX_IMPLEMENTATION_MAP.md).

- 검토 기준 main: `284a784ca12fb09e25ca352b5c12312f7f46783c` (2026-12-08 KST).
- 상태: 핵심 경로의 정적 소스 검토. 전체 저장소 인벤토리, 운영 DB 및 실제 API 실행 검증은 아님.
- 목적: #407~#412 및 #414 착수 시 반복적인 코드 탐색과 중복 구현 방지. 이 문서는 탐색 인덱스이며 실제 코드와 [Review API 계약](../../services/review_ui/API_CONTRACT.md)이 우선한다.
- 아래 줄 번호는 검토 시점의 위치이며 최신 main에서 함수명으로 재확인한다. 새로운 AX 도구 명칭/계약을 확정하는 문서가 아니다.

## 1. 진입점 및 소유권

| 기능 | 실제 소스 / 진입점 | 입력 → 출력 및 주의 |
| --- | --- | --- |
| Review HTTP 라우팅 | [server.py](../../services/review_ui/server.py) `Handler.do_POST` (517), `_do_GET` (701) | 같은 origin의 요청 → JSON/상태코드. Review 핸들러가 X1 API를 상속하고 특수 라우트를 분기한다. |
| X1 세션 명령 HTTP | [api.py](../../services/x1_consumer/api.py) `Handler.do_POST` | `/api/x1/sessions/{id}/commands` → SessionStore.command. 독립 오프라인 핸들러와 운영 Review 서버를 혼동하지 않는다. |
| 사업지 검토 시작 | [server.py](../../services/review_ui/server.py) `do_POST`의 `/api/review/sessions` | catalog_id, site_id, source_snapshot, 명시 확인 등의 선택 계약 → 세션. snapshot/site 불일치 409, 자료 조회 실패 503. |
| 워크스페이스 접근 | [alpha_access.py](../../services/review_ui/alpha_access.py) `AlphaAccess.authorize` (124), [server.py](../../services/review_ui/server.py) `Handler.store` (275) | 서명된 workspace credential과 scope 검증 → 소유자별 SessionStore. 모델에 쿠키/내부 키를 전달하지 않는다. |
| UI 소비 계약 | [frontend/src/api.ts](../../frontend/src/api.ts), [frontend/src/main.tsx](../../frontend/src/main.tsx), [frontend/src/state.ts](../../frontend/src/state.ts) | 기존 API 파싱, 세션 갱신·복원·무효화 경로. 세부 UI 흐름과 최신 스키마는 D2에서 확인. |

## 2. 사업지·근거·자동 초기화

| 기능 | 실제 소스 / 진입점 | 재사용 방법과 제한 |
| --- | --- | --- |
| 사업지 원천 조회 | [project_review.py](../../services/review_ui/project_review.py) `inspect_project(catalog_id)` (130) | inspection 및 초기 request 반환. `/api/review/project-source`와 세션 생성이 사용한다. 사업지 동일성과 판본 확인을 유지. |
| 개발안 초기화 | 같은 파일 `initialize_development_plan(source, request)` (503) | eligible official field를 빈 입력에 연결. identity conflict/assumed plan 보호, 충돌 면적 제외, C1 검산. 기존 가정 덮어쓰기 금지. 기존 초기화와 #403을 우선 재사용. |
| 재무 초기화 | 같은 파일 `initialize_project_finance(source, request)` (694) | 기존 입력 우선 → 적격 직접 공사비 총액/단가 → 지원 benchmark → 미확인. 관측값의 VAT·금융비 포함 의미 및 근거 상태 유지. 기존 초기화 로직을 새로 구현하지 않는다. |
| 지역 관측 및 초기 후보 | 같은 파일 `regional_project_evidence` (105), `regional_assumptions` (945), `adopt_regional_assumptions` (969), `build_project` (980) | 지역 근거와 가정 채택의 기존 경계. 채택 조건은 최신 본문/계약 검토 후 사용. |
| 자료 준비도·근거 상태 | [project_assessment.py](../../services/review_ui/project_assessment.py) `assess_project(project, binding, ...)` (19) | 근거별 상태/출처와 범위 반환. 정보 부족을 사업 부적격 또는 정상 빈 결과로 변환하지 않는다. |
| 기존 도급공시 검색 | [disclosure_comparison.py](../../services/review_ui/disclosure_comparison.py) `retained_reference_search(query, ...)` (47) | query string: mode=retained 및 project/party/receipt/source 필터. parameterized SQL, 필터 100자 이하, 최대 100행과 truncated 상태. 결과는 reference이며 동일 사업 채택 보장이 아님. |
| 연결된 공시 및 검토 | 같은 파일 `retained_project_contracts` (35), `review_site_evidence` (177) | edition/record_id에 기반한 관계와 검토 근거. 이름 유사성만으로 동일 사업 확정 금지. |
| 규제 근거 평가 | [project_regulatory_evaluation.py](../../services/review_ui/project_regulatory_evaluation.py) `evaluate_project_regulations(source)` (439) | 기존 규제·고시·면적 근거 평가. 법적 허용 상한 확정·전문가 판정 대체 금지. 세부 적용 범위는 D4에서 확인. |

## 3. 시장·공사비·기간

| 기능 | 실제 소스 / 진입점 | 재사용 방법과 제한 |
| --- | --- | --- |
| 시장 근거 조회 | [market_intelligence/http.py](../../services/market_intelligence/http.py) `dispatch`, [geographic.py](../../services/market_intelligence/geographic.py) `dispatch` | `/api/p32/market-evidence`, `/api/p32/geographic-market`. 기존 필터/표본/단위·시점·판본 활용. 주변 거래는 해당 사업 공식 분양가가 아님. 세부 내부 조회/DB 경로는 D5/D6에서 확인. |
| 시장가격 preview/apply | [adoption.py](../../services/market_intelligence/adoption.py) `selection`, `evaluate` (66), `verify_applied` (149), `apply_candidate` (217), `dispatch` (230); [geographic_adoption.py](../../services/market_intelligence/geographic_adoption.py) | 대상 행, 근거, 현재 revision/event, 확인 토큰 검증. preview는 저장하지 않는다. 적용은 기존 명령 경로를 사용하며 행별 출처 보존. |
| 공유 분양가 기준가 | [sale_price_benchmark.py](../../services/market_intelligence/sale_price_benchmark.py) `resolve_project_sale_price_benchmarks`, `populate_sale_price_benchmarks`, `verify_applied_benchmark`, `dispatch` | `/api/x1/sessions/{id}/sale-price-benchmarks/refresh`. 기존 P32 지리 거래·#409 구간 비교·검토 공급 공고를 재사용해 기준일 호환 적격 누락 일반분양 단가를 자동 가정 채움(`sale_price_benchmarks`). 명시 승인 채택(`p32_price_adoptions`)과 분리하며 전역 세션 락 밖에서 시장 근거를 선조회한다. |
| 공사비/기간 추천 | [construction_benchmarks.py](../../services/review_ui/construction_benchmarks.py) `recommend_for_session(view, *, contract_regime=...)` (188) | 현재 source/request에서 지역, 사업유형, 세대수, 총연면적, 층수 추출 → 직접 계약 또는 benchmark와 inputs_used 및 미확정 후보 반환. 용적률 산입면적을 총연면적으로 대체 금지. |
| 공사비/기간 채택 | 같은 파일 `build_cost_adoption_request` (253), `build_duration_adoption_request` (328), `dispatch` (462) | 기존 확인/적용 계약 사용. 추천값을 공식 관측값으로 승격하지 않는다. |
| 유사사업 비교 | 카탈로그/시장/benchmark 경로를 소비하는 #409 | 목적별 후보 선정 및 근거 묶음은 신규 작업. 주택형-사업지 결합 가능성·표본 규모는 미검증. 신규 DB·학습 모델을 전제하지 않는다. |

## 4. 결정론적 계산 및 독립 대안

| 기능 | 실제 소스 / 진입점 | 재사용 방법과 제한 |
| --- | --- | --- |
| C1 개발 물량 | [c1_engine.py](../../domain/quantity/c1_engine.py) `calculate(plan)` (70) | DevelopmentPlan → 물량 계산 결과. 단위/배정/면적 계약 유지. 세부 산식 및 필드별 의존성은 D3에서 확인. |
| DEV1 재무 | [dev1_model.py](../../domain/finance/dev1_model.py) `binding` (219), `calculate` (253), `calculate_fresh` (260) | 기존 재무 입력 및 binding → 지원되는 부분 수지와 월별 결과. LLM이 직접 계산하지 않는다. |
| 제품 계산 진입 | [session.py](../../services/x1_consumer/session.py) `binding(request)` (81), `calculate(request, expected)` (89); [finance_input.py](../../services/x1_consumer/finance_input.py) | C1/DEV1 연계 및 현행 입력 계약. raw DEV1 호출만으로 제품의 모든 의미 검증을 대체하지 않는다. |
| 독립 대안 계산 참고 | [p33.py](../../services/x1_consumer/p33.py) `model_for` (50), `candidate_request` (60), `evaluate_candidate` (70), `impact` (76) | 복사된 모델/기준 request → 기존 session.calculate 및 영향 결과. AX 범용 preview 계약은 아직 별도 검토 필요. P33 전용 변환을 무조건 범용화하지 않는다. |
| 민감도 | [sessions.py](../../services/x1_consumer/sessions.py) `run_risk` (149), [risk.py](../../services/x1_consumer/risk.py) `AXES`, `GOALS`, `run_point` (124), `boundary_candidate` (244) | 유효한 current baseline, operation_id, 지원 변수, 유한 값 목록, 선택 목표/행 → 결과. baseline 변경 차단. |
| 복합 스트레스 | [sessions.py](../../services/x1_consumer/sessions.py) `run_fixed_stress` (218), [server.py](../../services/review_ui/server.py) `fixed_stress_request` (406) | 기존 조건과 지원 범위 내 실행. 세부 변수는 D3 확인. |
| 역산 | [p33.py](../../services/x1_consumer/p33.py) `ReverseOperations.baseline` (113), `dispatch` (130), `apply` (160), `run` (225) | 현재 baseline 기준 run/result/cancel/apply. 기존 후보 해시 및 확인 검증 유지. |

#411의 금리 단독 민감도는 신규 요구사항이며 기존 경로가 지원한다고 가정하지 않는다. #398 계약과 검증 가능한 잔액·기간을 확인한다. 전체 조합 수익률·상세 차입/상환 엔진 및 자동 법적 판단은 AX 범위 밖이다.

## 5. 세션과 쓰기 경계

| 기능 | 실제 소스 / 진입점 | 재사용 방법과 제한 |
| --- | --- | --- |
| 세션 소유·조회·비교 | [sessions.py](../../services/x1_consumer/sessions.py) `SessionStore.create`, `rebind` (49), `get` (77), `compare` (96) | 워크스페이스 내부 세션과 이벤트를 사용. 다른 workspace의 세션이나 소스를 임의 결합하지 않는다. |
| 명령 실행 | 같은 파일 `command` (287), `_command` (315) | operation_id, revision, operation별 strict fields. 중복 요청 fingerprint, 충돌 409, 제한 초과 503. edit/restore/undo/calculate 및 resolver가 있는 승인된 채택 동작. |
| 기준안 검사 | 같은 파일 `risk_baseline` (110), `_check_risk_baseline` (119) | 계산 유효 상태, event_version 및 run binding 검증. 미산정/변경 기준안은 409. |
| 입력 및 결과 상태 | [session.py](../../services/x1_consumer/session.py) `view` (285), `_check` (310), `edit` (314), `restore` (506) | request, result, quantity_result, revision, snapshot, calculation_state/status 등. plan identity 보호, 출처/채택 검증. |
| 채택 및 Undo | 같은 파일 `adopt_pf` (563), `adopt_market_price` (581), `adopt_construction_benchmark` (599), `_record_edit` (619), `undo` (625) | 서버 검증 후보만 적용. revision 증가와 계산 무효화; 기존 Undo 이력 유지. 직접 속성/DB 수정 금지. |
| 계산 스냅샷 | [pipeline.py](../../services/x1_consumer/pipeline.py) `_execution_snapshot` (114), `begin` (123), `execute` (139), `accept` (157) | 계산 입력 격리, Undo history 제외. 기존 명령은 lock 밖 계산 후 현재 ticket 재검증하여 결과만 반영. AX용 read-only 대안 실행에 재사용 가능한지 D2 검토. |

## 6. #407 착수 전 요구사항과 기존 기능의 경계 (역사 기록)

기존 도구 호출·검증을 연결하는 좁은 AX 계층이 목표다. 도구 registry/typed I/O, 업무 단위 실행 예산·실패 처리, 외부 LLM 최소 전송, 복수 변경 후보 preview/승인 결속이 필요한 부분이다. AX 전용 구현과 LLM provider는 이전 탐색에서 발견되지 않았으나 저장소 전수 부재를 확인한 것은 아니다. 구현 전 최신 main/진행 중 PR과 대조한다.

- 읽기: 기존 소유권·원천 검증된 service 조회. 모델에 DB, 임의 URL, shell 권한 미부여.
- 대안: 기준안과 분리된 request를 기존 계산 엔진으로 검산. 결과는 후보, 승인 전 기준안/Undo/기존 current Run 변경 금지.
- 적용: 사람이 확인한 후보만 현재 session/revision/event/source에 재결속하여 기존 검증·채택·계산 경로로 반영.
- 새 API·DB·세션·계산 엔진의 생성은 이 지도 자체에서 승인하지 않는다.

## 7. 착수 당시 다음 조사 범위 (역사 기록)

D2: 실제 route payload, 반환 상태, operation lifecycle, preview/apply 및 workspace 권한 계약을 세부 확인한다.
D3: C1/DEV1/Risk/P33 입력·출력·미산정 의존성을 확인한다.
D4: 연구 및 검증 자산과 실패/기각 접근을 인덱싱한다.
D5/D6: DB 물리 스키마, 결합 키, 판본, 수집 및 소비 경로는 아직 검증하지 않았다. 추측으로 채우지 않는다.

관련 선행 이슈: [#403](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/403), [#398](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/398), [#399](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/399), [#405](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/405). 별도 Phase 1 실행 대상이 아니며 AX에서 소비할 최신 계약만 확인한다.

## 8. 실제 AX 기능 지도 (Standard)

§6~7은 착수 전 기록. 현재 업무별 함수와 잔여는 [09](09_AX_IMPLEMENTATION_MAP.md) 참조.

| 업무 | 진입점 |
| --- | --- |
| #407 | [workflow.execute / WORKFLOWS](../../services/ax/workflow.py), [gemini.interpret](../../services/ax/gemini.py) |
| #408 | [evidence.evidence](../../services/ax/evidence.py) |
| #409 | [comparables.collect](../../services/ax/comparables.py), [standard_comparisons.market_comparison / contract_history](../../services/ax/standard_comparisons.py) |
| #410 | [preliminary.preliminary_workflow / fill_regional_allocations / apply_legal_constraints](../../services/ax/preliminary.py), workflow.apply_preliminary |
| #426 | [legal_retrieval.retrieve / _development_constraints](../../services/review_ui/legal_retrieval.py) |
| #411/412 | [economics.produce](../../services/ax/economics.py), [diagnose.diagnose](../../services/ax/diagnose.py), 기존 X1/P33 |
| #413 | [association.association_burden](../../services/ax/association.py), 기존 적격 비교 결과 소비; F10 별도 |
| #427 | [review.review / report / economic_alternatives](../../services/ax/review.py) |
| Macro | 생산자 미연결; 보고서 unavailable |

신규 범용 agent/DB/계산 엔진 없음. 실제 실행 별도 검증.
