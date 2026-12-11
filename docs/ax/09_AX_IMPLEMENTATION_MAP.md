# AX 구현 지도 — Minimal / Standard

PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다. [PR #444](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/444) Draft, 미병합. [Minimal 실제 검증](10_MINIMAL_AX_INTEGRATION_VALIDATION.md)은 #434 당시 범위만 인정. 실제 validator/코드/승인 이슈 우선.

## 1. 업무별 실행 및 잔여

| 이슈 | 실제 구현 | 상태/잔여 |
| --- | --- | --- |
| #407 | workflow.execute, gemini.interpret, 기존 Review 권한 | ADC 기본; 구조화 fallback. Standard 해석 미검증 |
| #408 | evidence.evidence | 기존 DB 우선, 외부 탐색 미지원; Minimal 검증 기록 있음 |
| #409 | comparables.collect, standard_comparisons | 시장/도급 비교 생산 및 보고서 전달 구현, 실제 데이터 미검증 |
| #410 | preliminary_workflow, apply_conditions, fill_regional_allocations, apply_legal_constraints, apply_preliminary | 가정/검산/승인 fork 및 서울 공동주택 재건축 종전 가구수 대리 구현; 실 실행 미검증 |
| #411 | economics.produce, P33/X1 | 목표/고정, 가격/공사비/조건부 일정·금리 구현; Macro 미연결 |
| #412 | diagnose.diagnose, economics.produce | 위험/민감도/역산/조사 우선순위 및 보고서 소비 구현 |
| #413 | association.association_burden | 기존 적격 비교행의 순부담 증감 및 명시 인원 환산 구현; F10 별도, 실제 검증 미수행 |
| #426 | legal_retrieval.retrieve / _development_constraints | 검색 및 조건부 FAR/BCR → #410 구현; 전체 원문 0/17, 임대/규모 비율·개별 계획 상한 미지원 |
| #427 | review.review/report/economic_alternatives | ax-review-standard-1, 8개 섹션, 최대 2 대안; 조합 부담 연결, Macro 미연결, 실제 보고서/보존 미검증 |
| #414 | 별도 UI | #444 UI 변경 없음; 업무 흐름/렌더링 확인 후속 |

## 2. 생산·전달·소비

```mermaid
flowchart TD
  A[사업지 / Review 세션] --> W[AX workflow: 구조화 intent 또는 Gemini 1회]
  W --> E[#408 근거]
  W --> C[#409 비교]
  W --> D[#410 개발 후보]
  L[#426 법률 근거·조건부 FAR/BCR] --> D
  C --> D
  D --> Q[C1 / Finance]
  W --> R[#411 / #412 경제조건·진단]
  P[PF 참고 관측] --> R
  Q --> B[#413 부분 순부담 변화]
  R --> B
  E --> V[#427 Review]
  C --> V
  L --> V
  Q --> V
  R --> V
  B --> V
  M[Macro 미연결] -.-> V
  V --> S[Live Snapshot / typed report]
  S --> U[#414 UI 및 #428~430 후속 소비]
```

후보는 원본 세션 유지, 명시 승인 후 fork. 기본 보고서 승인 참조 없음. 기존 동일 조건/결속 계산 결과 재사용. #428 후보 발굴/비교, #429 변경 영향, #430 문서 지원은 후속 소비이며 이 PR 완료로 간주하지 않는다.

## 3. 실질적 잔여 / 정책 차이

- #410: [승인 정책](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/410)에서 공동주택 재건축에 한해 일반분양 근사량=계획 전체−임대−종전 가구수를 허용. regional_planned_allocations 및 fill_regional_allocations에서 서울 공동주택재건축(원천 9열)·종전 가구수(11열)·계획 전체(24열)·임대(26열)의 동일 행 근사 경로를 추가했다. 기존 배정 우선, 임대 결측 차단, 명시 0 허용, 가정 상태·대리 근거 유지. R2 보존 연구 문서 11_R2_VWORLD_SPATIAL_COVERAGE.md의 열 정의와 기존 R6 유형 기록을 재사용했다. 경기 공동주택 여부 미분리로 대리 경로 미지원; 공간 대체 경로 및 실제 DB/HTTP 검증 미완료.
- #411: Macro 관측(기준/시장금리, 출처·기준일) 실제 생산자 연결; 약정금리 자동 대입 금지.
- #413: ΔB=ΔC+ΔF−ΔR 및 금융비 제외 부분 변화 구현. 사용자 확인 인원/출처 메모와 기타 조건 고정·균등 배분 명시 시만 ΔB/N. 시스템이 인원을 검증한 것이 아니며 실제 F10 분담금 아님. 기본 보고서에는 별도 인원 입력 없음. 적격 비교가 없으면 unavailable. 최신 서비스 README의 이전 #413 미연결 표현보다 association.py와 review.py 최신 코드가 우선.
- #426: P0 전체 원문 0/17(발췌 6, 메타데이터만 3, 미확보 8), 권한 있는 기존 적재 및 실제 공간/조례 조회. Rule OFF/HOLD, needs_expert, current_legal_threshold null 유지. 임대/규모 비율은 근거/분모 확보 후, 특례/공공기여는 Extension.
- #427: 실제 사업지 결과 수치/표/차트와 실무 가독성 확인; 일부 상태/사유 한국어 매핑은 존재. Live Snapshot 전체 보존 및 #428~430 실제 소비 미검증.
- #414: 별도 업무 화면 연동 및 담당자 렌더링 확인.

## 4. 통합 검증 계획 (미실행)

근거 풍부/부족 사례에서 구조화 및 자연어, 직접 생산 결과와 보고서 대조, 법률 제약 정상/충돌/결측, 일정·금리 조건부 비교, 조합 부담 양/음/0·금융비/인원 결측, 승인 전 비변경 및 승인 후 fork 재계산, 판본/세션 차단, Gemini 장애 구조화 fallback, 실제 보고서 가독성을 확인한다. 미확인 값을 0이나 가짜 수치로 채우지 않는다. 기존 연구 및 전수 검증 반복 금지.

## 5. 관련 문서

[기능](01_FUNCTION_MAP.md) · [API](02_API_CONTRACTS.md) · [DB](03_DB_SCHEMA.md) · [계보](04_DATA_LINEAGE.md) · [계산](05_CALCULATION_ENGINES.md) · [세션](06_SESSION_LIFECYCLE.md) · [연구](07_RESEARCH_INVENTORY.md) · [한계](08_CAPABILITY_LIMITS.md) · [Minimal 검증](10_MINIMAL_AX_INTEGRATION_VALIDATION.md) · [법률](LEGAL_RETRIEVAL_STANDARD.md).
