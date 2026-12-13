# AX 구현 기술 지식 기반

목적: 기존 PEAK 백엔드, 데이터, 계산 및 연구 자산을 LLM 작업자가 빠르게 찾아 재사용하도록 한다. 사용자 업무 대행 AX의 기술 및 구현 인계 문서이며 자체적으로 제품 기능 구현이나 신규 수집을 승인하지 않는다.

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
| D5-A | [03_DB_SCHEMA.md](03_DB_SCHEMA.md) | 주요 DDL 및 기존 PR 운영/격리 검증 근거 보강 완료 | Chat |
| D5-B | [03_DB_SCHEMA.md §10](03_DB_SCHEMA.md#10-d5-b-검증-결과) | G01~G10 검증 결과 및 미검증 경계 기록 완료 | Codex |
| D6-A | [04_DATA_LINEAGE.md](04_DATA_LINEAGE.md) | 기존 생산·결합·소비 경로 및 추가 소스 검토 완료 | Chat |
| D6-B | [04_DATA_LINEAGE.md §10](04_DATA_LINEAGE.md#10-d5-bd6-b-통합-검증-결과) | L01~L07 통합 검증 및 소비 경로 기록 완료 | Codex |
| D7 | [09_AX_IMPLEMENTATION_MAP.md](09_AX_IMPLEMENTATION_MAP.md) | Standard 정적 구현 지도 완료; 실행 검증 미수행 | Chat |

미착수 문서명은 제안 경로이며 존재를 가정하지 않는다. 범위가 커지면 단계 내 독립 커밋으로 분리한다. D5/D6은 기존 문서 및 확인 가능한 실제 코드로 Chat에서 A단계 초안을 먼저 작성하고, Codex는 B단계에서 누락·상충·미검증 및 관련 변경분을 표적 검증한다. SOURCE_VERIFIED는 DDL/소스 확인이며 운영 실측이 아니다. HISTORICAL/UNVERIFIED/CONFLICT/MISSING을 구분하고, 기존 PR의 운영 확인(REPORTED_OPERATIONAL)과 격리/로컬 시험(REPORTED_TEST)은 당시 보고 범위에서만 재사용한다. 전수 재조사 및 실측 추정은 하지 않는다.

### 재개 지점

**D7 AX 구현 지도 작성 완료.** 다음은 착수 당시 인계 기록이다. D5의 G01~G10과 D6의 L01~L07은 같은 검증 결과이며 두 문서의 §10을 함께 참조한다. D7은 공통 실행·권한·승인 계약에서 각 이슈의 기존 경로와 남은 구현을 연결한다. 아래 D7 인계의 검증 범위를 유지한다.

D5-B/D6-B 검증 범위: main `207ad9ccf70a5b13681f79123785eeb4c3078219`의 DDL 및 사업지·시장·PF·공시·공간 생산/소비 코드, 선행 커밋 이후 #247·#238/#307/#328·#299·#404 관련 변경을 대조했다. 조회용 Source & Geo DB에서 0001~0008, scoped registry의 active/previous 및 market 6개 member, View 메타데이터만 확인했다. 배포 환경설정, 전국 커버리지·실제 공급 결합률, 공식 법적 적용, Business/Vector 운영 세부는 미검증이다.

D7에서 우선 사용할 경계는 고척4의 검증된 공고 가격행과 범용 사업 ID→시장 공고 결합 공백, 역사 자료의 현재 판본 비승계, PF 신규 금리 채택 차단과 명시 월별 금융비용이다. 운영·격리 표본은 [스키마 §8](03_DB_SCHEMA.md#8-기존-검증-결과-및-pr-근거-historical)의 판본과 한계를 보존한다.

D6-A 검증 범위: main `ede86669482df465635547242f914d2cee3561ae` 기준 대표 수집/적재 함수, market bundle manifest 및 6개 member, 거래-PNU-REB, 공고-주택형/경쟁률, PF 관측 키, 도급공시 조회 게이트, 사업지 검토와 세션 결속, 계획 조회 코드 및 기존 PR 보고. 운영 DB/API/테스트 재실행 및 전체 JSON·join 대조는 미수행. 정비사업 ID→공급 공고 직접 결합은 미검증. D5의 G 항목에 D6의 추가 확인 범위를 연결했다.

D5-A 검증 범위: main `e959cb21ef21392fab0289f7941709c7ed573f41`의 Source & Geo migration 0001~0008 원문, 대표 조회/판본/지역 카탈로그 코드 및 기존 DB-L2(README)/L3/L4/L5/L6 기록, Management 일부 DDL. 실제 운영 DB, 전체 migration 목록, JSON 내부 필드 및 모든 논리 결합은 미검증. DB-L1 원본 위치 미확인; D5-B의 G01~G10에 공백 기록.

D5-A PR 보강(2026-12-09): #216/217/267/288/338~340/345/353/355/356/363/365/366/385 본문·병합 상태 확인. #345의 376,875 거래행 운영 판본 적용 보고와 #363의 3,250개 운영 결속 및 필드별 가용성을 반영. #365는 미병합 연구, #366/385는 실제 병합 구현. 03 §8 및 07 연구 지도의 근거 갱신과 G01~G10 잔여 검증 범위 축소. 운영 DB·PR 시험 재실행 및 전체 diff 대조는 미수행. D6-A에서 이를 재사용하며 과거 보고와 현재 상태를 구분한다.

D4 검증 범위: main `e4cea1e3c60fe76171e401e5119d13c336a3c11e`의 대표 R2/R8, R6, 배치 식별, PF, DART/KIND, benchmark 룰북/resolver, P32, P33 문서와 #408 12/08 코멘트 검토. 연구 수치는 당시 범위, PF/P33의 과거 계약은 현행 코드 우선. 법령 최신성, 원자료 전수, 운영 DB/API, 연구 및 테스트 재실행은 미검증/미수행.

D3 검증 범위: main `853fb87519cdb4d10ea3df8e85be8534e2b05373` 기준 C1 물량/가격, DEV1 부분 수지/월별 원장, X1 의미 검증, 일정, Risk, Fixed Stress, P33 및 비교 경로 정적 검토. 실제 실행, DB, 운영 수치, 전체 테스트 목록 및 실행 결과는 미검증.

D2 검증 범위: main `76e706c9614c9d5b68228ed43f7fda69ba50ee48` 기준 주요 route, 세션 명령, workspace 격리, revision/event/run, 채택 및 P33 fork, 실패/용량 계약 정적 검토. API 하위 전체 필드, 실제 운영 호출·DB·frontend 복원 상세, 테스트 실행은 미검증.

D1 검증 범위: 고정 main의 주요 파일/함수 위치 확인 및 사전 조사에서 확보한 관련 함수 본문과 API 계약 확인. 운영 DB/API 실행, 테스트, 전체 저장소 전수 검사 미수행.

### D7 인계 — 공통 Review Snapshot 및 변경 영향 분석 (2026-12-10, LIMITED)

연구 기준 main `8f4c45fc66803e93c662c855476575e1f0da454b`. 방법론 연구는 사용자 승인으로 종료하고 실제 제품 검증을 해당 이슈에 이관한다. 이 연구의 완료 범위에는 D7 작성이 포함되지 않는다. D5-B/D6-B 검증 결과는 위 진행표와 두 문서의 §10에 기록했다.

| 책임 | 소유/참조 |
| --- | --- |
| 기존 업무 실행·권한·binding·preview/apply 및 재사용 적격성 | [#407](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/407) |
| 공통 Review Snapshot 계약 및 통합 결과 생산 | [#427](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/427) |
| 기존 검토 결과 소비 및 복수 사업지 비교 | [#428](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/428) |
| 정규화 Diff·정적 업무군 영향 매핑·선택적 재검토 | [#429](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/429) |
| 읽기 전용 LLM 실무 문서 작성 | [#430](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/430) |
| 미등록 검토 저장/복원, 기존 관리 화면, AX UI | #405, #392, #414 (기존 책임 유지) |

- Live Review는 기존 X1 세션/AX 결과에서 구성하며 Archived Review는 기존 Management의 등록 판단·기준판본·과거 계산 및 source edition을 우선 활용한다. [ManagementService.capture_decision/baseline_calculations](../../services/management/service.py), [MB1 계약](../../services/management/MB1_CONTRACT.md), [등록 판단 테스트](../../services/management/test_registration_decision.py), [SessionStore](../../services/x1_consumer/sessions.py), [Pipeline 실행 snapshot](../../services/x1_consumer/pipeline.py), [판본 참조](../../services/source_geo/edition_refs.py)를 출발점으로 사용한다. 세션/실행 snapshot은 영속 기록이 아니며, 기존 기록의 필수 보존 공백만 확인 후 보완한다. 미등록 장기 보존·시장/법률/유사사례/Risk/P33 전체 보존 및 운영 DB는 미검증.
- 공통 계약은 사업지·제안·세션/판본·기준시점·근거별 값/단위/정의/상태/출처·적용/가정/고정 입력·섹션 결과/binding·미산정 사유·판단 조건을 연결한다. 참조의 실제 재조회 가능성과 현재 재사용 적격성을 검증한다. 다른 사업지/판본의 기존 X1 비교 및 Run 결속을 완화하지 않는다.
- #429는 값 변경/판본/메타데이터/신규 확보/소실/상충/조회 실패/비교 불가/무변경을 구분하고 기존 엔진을 업무군 단위로 선택 실행한다. DEV1 내부 계산은 그대로 유지하며 Risk/P33은 요청/기존 분석 범위에 한정한다. 신규 DB·범용 DAG·이벤트 소싱·전역 캐시·감시 시스템을 선제 도입하지 않는다.
- 합성 검증: 고척4·신당10 구형 DEV1 1.0 fixture에서 지원 입력 필드만 추출, 8가지 변화씩 동일 모의 함수/사전 지정 영향군 비교. 전체 96회 → 선택 54회, 16/16 결과 일치. 이는 실제 제품 성능·의존성 완전성·실제 엔진/DB 검증이 아니다. #429의 직접 엔진 대조 및 #407/#427의 결속/보존 표적 검증으로 이관한다.
- 구현 순서: #407 실행 계약 → #427 공통 결과 → #428/#430 소비 → #429 통합 재검토. 순수 Diff/Impact Map은 병행 가능. 후속 업무 완료를 #407의 완료 선행조건으로 추가하지 않는다. 기존 보존 범위가 충족되는 조건에서 #428/#429 복잡도 2~3/5를 잠정 목표로 하되 실측/확정치로 쓰지 않는다.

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
| [#408](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/408) 근거 보완 | D1 사업지/공시, 기존 코멘트, [D4 연구](07_RESEARCH_INVENTORY.md), [D5 스키마](03_DB_SCHEMA.md)/[D6 계보](04_DATA_LINEAGE.md) |
| [#409](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/409) 유사사업 | D1 시장/benchmark, [D5 스키마](03_DB_SCHEMA.md)/D6 결합 가능성 |
| [#410](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/410) 개발안 추천 | D1 초기화/계산, [D3 계산](05_CALCULATION_ENGINES.md), [D4 한계](08_CAPABILITY_LIMITS.md) 및 [D5](03_DB_SCHEMA.md)/[D6](04_DATA_LINEAGE.md) |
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

문서화 과정에서 기능 수정·리팩터링·신규 수집으로 범위를 확대하지 않는다. 현재 구현 상태는 09 및 최신 PR 기준으로 확인한다.

## PR #434 Market 운영 조회

2026-12-11 KST, Source & Geo 운영 DB의 활성 Market 공고·주택형으로 물량과 가격 필드의 비교 가능 범위를 확인했다. 최초 회차를 확정할 수 있는 공고는 0건이었다. [조회 판본·지역별 집계](03_DB_SCHEMA.md#11-pr-434-market-공고주택형-운영-집계), [생산 범위·적격 조건](04_DATA_LINEAGE.md#11-pr-434-market-비교자료-생산-범위), [확인된 범위와 남은 한계](08_CAPABILITY_LIMITS.md#pr-434-market-비교자료에-대한-운영-확인)

## 일반분양 물량 생산 후속 연구 현황 (2026-12-11 KST)

- **완료 — V1/V2:** 보존 API 고유 키 749개 중 활성 Market 일치 1개, 일반분양 비율 적격 검토 사례 2개(고척4·초량3).
- **완료 — NEW 01:** 지역 카탈로그 1,689행의 보존 원천 가용성 확인. 경기 191행의 추정 입력 후보(계획 배정 187 + 인원만 추가 4), 서울 415행의 전체+임대 관측 확보. 전국 대표 비율이나 실제 추정 정확도는 미검증.
- **미착수 — NEW 02~04:** 부족 필드만 신규 확보, HUG 비교표본 확인, 잔여 물량 추정 검증. 기존 연구 반복 금지. 제품/DB 변경 없음.

[운영 보고·상세 집계](03_DB_SCHEMA.md#12-일반분양-물량-생산-후속-가용성-확인-2026-12-11-kst) · [후속 데이터 생산 방법](04_DATA_LINEAGE.md#12-일반분양-잔여-물량-추정-확장-연구) · [연구 현황](07_RESEARCH_INVENTORY.md#8-일반분양-물량-생산-후속-연구-2026-12-11-kst) · [한계](08_CAPABILITY_LIMITS.md#일반분양-물량-추정-후속-연구의-한계-2026-12-11-kst).

## 현재 구현 기준 — Standard

PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다.

[09_AX_IMPLEMENTATION_MAP.md](09_AX_IMPLEMENTATION_MAP.md)를 현재 작업 진입점으로 사용한다. 01~08의 Standard 보충 절을 우선하며 [Minimal 실제 검증](10_MINIMAL_AX_INTEGRATION_VALIDATION.md)은 #434 당시 범위만 인정한다. #413 조합 측 부담 변화는 최신 코드에 연결되었다. 잔여 핵심: #410 종전 가구수 근사 정책과 구현 차이, #411 Macro 연결, #426 승인 원문 확보/적재, #427 실제 산출물/통합 검증, #414 UI 및 #428~430 후속 소비. 기존 연구 반복 금지.

- [12 Standard AX 통합 검증](12_STANDARD_AX_INTEGRATION_VALIDATION.md) · 운영 Source & Geo와 Gemini ADC 검증 결과, 사업지별 Markdown 및 Standard 종료 판단.
