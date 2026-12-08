# AX 구현 기술 지식 기반

목적: 기존 PEAK 백엔드, 데이터, 계산 및 연구 자산을 LLM 작업자가 빠르게 찾아 재사용하도록 한다. 사용자 업무 대행 AX(#407~#412, #414)의 사전 문서화이며 제품 기능 구현이나 신규 데이터 수집이 아니다.

기준 조사: main `284a784ca12fb09e25ca352b5c12312f7f46783c` (2026-12-08 KST). 문서별 검토 SHA/범위를 별도로 남긴다. 현재 문서는 최신 main을 대신하는 사양이 아니다. [AGENTS.md](../../AGENTS.md) 및 실제 코드, 승인된 계약·이슈가 우선한다.

## 1. 작업자가 읽는 순서

1. 이 문서에서 현재 완료 범위와 담당 문서를 확인한다.
2. [01_FUNCTION_MAP.md](01_FUNCTION_MAP.md)에서 필요한 실제 파일/함수/기존 실행 경로를 찾는다.
3. 관련 계약 및 원본 코드만 최신 main에서 재확인한다. 전체 저장소, 전국 DB, 연구를 무조건 재조사하지 않는다.
4. 해당 이슈의 최신 본문/코멘트와 이미 반영된 PR을 대조한 후 구현한다. 이슈의 미완료 조건을 임의 삭제하지 않는다.
5. 검증 시 실제 변경 경로의 핵심 회귀를 확인하고 완료/미완료/미검증 및 다음 착수 지점을 분리 기록한다.

## 2. 문서화 진행표

| 단계 | 예정 산출물 | 상태 | 권장 실행 |
| --- | --- | --- | --- |
| D1 | README, [01_FUNCTION_MAP.md](01_FUNCTION_MAP.md) | 핵심 기능 지도 작성 완료 (정적 검토) | Chat |
| D2 | [02_API_CONTRACTS.md](02_API_CONTRACTS.md), [06_SESSION_LIFECYCLE.md](06_SESSION_LIFECYCLE.md) | 주요 API 및 세션 실행 계약 작성 완료 (정적 검토) | Chat |
| D3 | [05_CALCULATION_ENGINES.md](05_CALCULATION_ENGINES.md) | 주요 계산 엔진 및 지표 의존성 작성 완료 (정적 검토) | Chat |
| D4 | [07_RESEARCH_INVENTORY.md](07_RESEARCH_INVENTORY.md), [08_CAPABILITY_LIMITS.md](08_CAPABILITY_LIMITS.md) | 주요 연구 자산 및 지원 한계 작성 완료 (정적 검토) | Chat |
| D5 | 03_DB_SCHEMA.md | 미착수 | Codex |
| D6 | 04_DATA_LINEAGE.md | 미착수 | Codex |
| D7 | 09_AX_IMPLEMENTATION_MAP.md | 미착수 | Chat |

미착수 문서명은 제안 경로이며 존재를 가정하지 않는다. 범위가 커지면 단계 내 독립 커밋으로 분리한다. D5/D6은 광범위한 DDL, SQL, 수집기, 활성 판본, 결합 경로 검토가 필요하므로 Codex에 별도 인계한다. 현재 단계에서 DB 스키마나 실측 수치를 추정하여 작성하지 않는다.

### 재개 지점

다음은 **D5: DB 스키마 및 결합 구조 (Codex 인계)**이다. 실제 DDL/migration, schema·table·column·PK/FK/논리 키, 단위/좌표계, active edition, source/record identity와 SQL/service 진입점을 조사하여 03_DB_SCHEMA.md를 작성한다. D6 데이터 계보는 그 다음 독립 단계다. 기존 [D4 연구 지도](07_RESEARCH_INVENTORY.md)와 [한계 및 재검증 조건](08_CAPABILITY_LIMITS.md)을 먼저 사용한다. 운영 DB는 필요한 경우 승인된 읽기 전용 변경분 확인만 수행하고, 전국 재수집·전수 검증·마이그레이션·제품 코드 변경은 제외한다. D5/D6 완료 후 D7을 Chat에서 통합한다.

D4 검증 범위: main `e4cea1e3c60fe76171e401e5119d13c336a3c11e`의 대표 R2/R8, R6, 배치 식별, PF, DART/KIND, benchmark 룰북/resolver, P32, P33 문서와 #408 12/08 코멘트 검토. 연구 수치는 당시 범위, PF/P33의 과거 계약은 현행 코드 우선. 법령 최신성, 원자료 전수, 운영 DB/API, 연구 및 테스트 재실행은 미검증/미수행.

D3 검증 범위: main `853fb87519cdb4d10ea3df8e85be8534e2b05373` 기준 C1 물량/가격, DEV1 부분 수지/월별 원장, X1 의미 검증, 일정, Risk, Fixed Stress, P33 및 비교 경로 정적 검토. 실제 실행, DB, 운영 수치, 전체 테스트 목록 및 실행 결과는 미검증.

D2 검증 범위: main `76e706c9614c9d5b68228ed43f7fda69ba50ee48` 기준 주요 route, 세션 명령, workspace 격리, revision/event/run, 채택 및 P33 fork, 실패/용량 계약 정적 검토. API 하위 전체 필드, 실제 운영 호출·DB·frontend 복원 상세, 테스트 실행은 미검증.

D1 검증 범위: 고정 main의 주요 파일/함수 위치 확인 및 사전 조사에서 확보한 관련 함수 본문과 API 계약 확인. 운영 DB/API 실행, 테스트, 전체 저장소 전수 검사 미수행.

## 3. 권위 있는 기존 자료

- [Review API 계약](../../services/review_ui/API_CONTRACT.md): HTTP, source/finance/market 등 제품 계약.
- [X1 세션 스키마](../../services/x1_consumer/schema.json): 세션 view의 구조. 중첩 필드 및 교차 binding은 실제 코드/테스트도 확인.
- [Source 스키마](../../services/data_adapter/schema.json), [Screening 스키마](../../services/screening_adapter/schema.json): B1/B2 계약.
- [R2 Rule Matrix](../../experiments/r2-screening-rules/reports/RULE_MATRIX.md), [R8 Feasibility Boundary](../../experiments/r8-legal-api/FEASIBILITY_BOUNDARY.md): 법적 검토 연구. 연구 결과는 법적 확정이나 Rule ON 승인이 아니다.
- [P33 제품 인계](../../experiments/p33-integrated/PRODUCT_HANDOFF.md): 역산 계약의 시작점. 최신 구현과 대조.
- [#408 기존 데이터 검증 인계](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/408#issuecomment-7514723299), [최신 Queue 범위 조정](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/408#issuecomment-7515794184): 과거 검증 재사용, 기존 DB 우선, 외부 adapter 및 LLM API 제외 범위. 과거 수치와 최신 운영 수치 구분.

## 4. AX별 탐색 출발점

| Issue | 우선 확인 |
| --- | --- |
| [#407](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/407) 공통 실행 | D1의 진입점/세션/독립 계산 및 [D2 API](02_API_CONTRACTS.md) / [세션](06_SESSION_LIFECYCLE.md) |
| [#408](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/408) 근거 보완 | D1 사업지/공시, 기존 코멘트, [D4 연구](07_RESEARCH_INVENTORY.md), D5/D6 |
| [#409](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/409) 유사사업 | D1 시장/benchmark, D5/D6 결합 가능성 |
| [#410](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/410) 개발안 추천 | D1 초기화/계산, [D3 계산](05_CALCULATION_ENGINES.md), [D4 한계](08_CAPABILITY_LIMITS.md) 및 D5/D6 |
| [#411](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/411) 자금수지 조정 | D1 계산/세션, D2/[D3 계산](05_CALCULATION_ENGINES.md); #398 금융비용 계약 |
| [#412](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/412) 가정 검증 | D1 assessment/Risk/P33, D2/D3/D4 |
| [#414](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/414) 사용자 경험 | D2 API 및 세션 계약, D7 통합 지도 |

#403/#398/#399/#405 등은 별도 AX 선행 Phase 1로 수행하지 않는다. 필요한 계약만 최신 구현과 조율한다.

## 5. 유지 규칙

- 각 문서에 검토 commit SHA, 실제 소스 경로/함수/근거 및 검증 범위를 명시한다. 줄 번호는 변경될 수 있으므로 함수명을 우선한다.
- 관측값·산출값·가정·미확인·범위 제외·명시적 0을 구분한다. 현재 활성 데이터 규모는 실제 검증 시점 없이는 단정하지 않는다.
- DB 스키마는 DDL/마이그레이션과 실제 query를 대조한다. 테이블·키·단위·좌표계·판본의 미검증 사항은 그대로 표시한다. 필요한 경우 제한적인 승인된 읽기 전용 검증만 수행한다.
- 기존 연구는 원본 위치, 적용 범위, 실패/기각 가설, 재검증 조건을 기록한다. 기존 전국 전수 검증이나 원문 수집을 반복하지 않는다.
- API/DB/계산/세션 변경 PR은 영향을 받는 지도만 갱신한다. 문서가 오래되었으면 코드와 계약을 확인하고 차이를 명시한다.
- 비밀키·접근 자격·비공개 원자료를 문서에 기록하지 않는다. 이 문서는 새 제품 사양, 도구 실행 권한, 임의 DB 수정, 법적 판정 승인을 부여하지 않는다.
- 작업 중단 시 이 진행표의 단계/산출물, 실제 반영 커밋, 마지막 확인 위치, 미완료·미검증·차단 이유를 보고한다.

## 6. 적용 원칙

현재 작업은 문서화만 수행한다. AX 구현은 #407부터 시작하는 기존 계획을 유지하며, 문서화 과정에서 기능 수정·리팩터링·신규 수집으로 범위를 확대하지 않는다.
