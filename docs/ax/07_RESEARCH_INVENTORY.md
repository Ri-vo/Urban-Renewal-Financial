# AX 기술 지식 기반 — 07 연구 및 검증 자산 지도

> PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다. [현재 구현 지도](09_AX_IMPLEMENTATION_MAP.md).

- 검토 기준: main `e4cea1e3c60fe76171e401e5119d13c336a3c11e` (2026-12-09 KST), #408의 2026-12-08 인계 코멘트.
- 목적: 기존 연구/검증을 반복하지 않고 #407~412에서 실제로 재사용할 자산을 찾는다. 과거 실험의 성공, 현재 제품 코드, 운영 검증은 서로 다른 증거다.
- 범위: AX에 직접 관련된 대표 원본과 현행 소비 경로의 정적 검토. 전체 연구 원장/원문/운영 DB 전수 재검증은 하지 않았다. 법령 원문의 현재 시행 상태도 새로 확인하지 않았다.
- 전체 연구 목록과 재현 진입점은 [docs/README.md](../README.md). 계산의 현행 계약은 [D3](05_CALCULATION_ENGINES.md), 기능 한계는 [D4 limits](08_CAPABILITY_LIMITS.md).

## 1. 연구별 탐색 지도

| 자산 | 원본 | 현재 우선 재사용 경로 | AX |
| --- | --- | --- | --- |
| R2 Screening | [RULE_MATRIX](../../experiments/r2-screening-rules/reports/RULE_MATRIX.md), 같은 연구의 evidence/source_manifest.json | [B2 screening adapter](../../services/screening_adapter/README.md), [regulatory evaluation](../../services/review_ui/project_regulatory_evaluation.py) | #410/#412 |
| R8-A 공간·토지이용 | [r8-api-transfer README](../../experiments/r8-api-transfer/README.md) | [DB-L5](../../services/source_geo/DB_L5.md), 기존 Atlas/Spatial 및 Review | #408/#410 |
| R8-B 인허가 | [FEASIBILITY_BOUNDARY](../../experiments/r8-legal-api/FEASIBILITY_BOUNDARY.md), [BUILDINGHUB](../../experiments/r8-legal-api/BUILDINGHUB.md), [ADMINISTRATIVE_CROSSWALK](../../experiments/r8-legal-api/ADMINISTRATIVE_CROSSWALK.md) | [project_regulatory_evaluation.evaluate_project_regulations](../../services/review_ui/project_regulatory_evaluation.py#L439) | #408/#410 |
| R6 카탈로그 | [r6 README](../../experiments/r6-nationwide-catalog/README.md) | [source_geo_postgres](../../services/review_ui/source_geo_postgres.py), [project_review](../../services/review_ui/project_review.py) | #408/#409 |
| 배치 사업지 식별 | [BATCH_IDENTIFICATION](../../services/source_geo/BATCH_IDENTIFICATION.md) | [site_identity](../../services/source_geo/site_identity.py), 기존 후보 관계 | #408 |
| R10 PF 근거 | [PF_EVIDENCE](../../services/source_geo/PF_EVIDENCE.md) | [pf_evidence](../../services/review_ui/pf_evidence.py), [pf_validation](../../services/review_ui/pf_validation.py), [pf_adoption](../../services/review_ui/pf_adoption.py) | #408/#411/#412 |
| DART/KIND 계약 | [dart-cost-duration-integration README](../../experiments/dart-cost-duration-integration/README.md) | [disclosure_comparison](../../services/review_ui/disclosure_comparison.py), 기존 공사비 직접 근거 선택 | #408/#409 |
| 공사비·기간 benchmark | [현행 rule book](../../domain/finance/data/consolidated_lookup_rules_v1.json), [domain resolver](../../domain/finance/construction_benchmarks.py), #365/#366/#385 | [review_ui recommend](../../services/review_ui/construction_benchmarks.py), [project initialization](../../services/review_ui/project_review.py) | #408/#409/#410 |
| P32 거래·공급 | [market README](../../services/market_intelligence/README.md), [FOLLOWUP](../../experiments/p32-v-a-market/FOLLOWUP_VALIDATION.md), [HOUSING](../../experiments/p32-v-a-market/HOUSING_PRICE_VALIDATION.md), [FS validation](../../services/market_intelligence/P32_FS_VALIDATION.md) | [market http](../../services/market_intelligence/http.py), [geographic](../../services/market_intelligence/geographic.py), [adoption](../../services/market_intelligence/adoption.py) | #409/#410 |
| P33 역산 | [PRODUCT_HANDOFF](../../experiments/p33-integrated/PRODUCT_HANDOFF.md) | [domain p33](../../domain/finance/p33_underwriting.py), [X1 p33](../../services/x1_consumer/p33.py); 현행 D3 우선 | #411/#412 |

위 표의 링크는 탐색 진입점이다. 각 연결 문서의 모든 파일과 원자료가 현재 접근 가능한지 전수 확인한 것은 아니다. R3(public data validation)와 공사비 연구에서 쓰인 R1~R3 명칭을 동일 연구로 오인하지 않는다.

## 2. 법적 연구: R2/R8

R2 Rule Matrix(2026-11-05)는 국토계획법/시행령, 건축법/시행령, 도시정비법, 서울 조례 및 개별 고시를 검토한 역사적 연구다. BCR/FAR 산식은 지원하되 실사업지 법적 규칙 활성은 당시 0건, 상한 null, needs_expert. 서울 조례 일반치와 개별 인가계획 수치는 별개의 관측이다. 접도, 상세 높이/주차/일조, 중첩 계획, 권리/참여 및 PF 판정은 별도 검토.

고척4 사례: 2014-87 최초 고시와 2025-134 변경인가, 2026 조례의 의미/시점이 다르다. 연구에서 대지 33,672.80㎡와 구역 42,207.9㎡를 구분했고 총연면적 147,240.4031㎡를 FAR 분자로 사용하지 않았다. 2025 고시는 인가계획 수치이지 일반 법정 허용 상한표가 아니다. HWP와 구보의 번호 및 본문을 교차 확인한 연구를 재사용하며 HTTP 성공이나 첫 첨부만으로 정확한 고시를 선정하지 않는다.

R8-B의 세 사업지 패킷은 공식 사업-고시 관계, 정확한 지번 및 HUB provider 내부 parent-child를 검증한 제한 표본이다. 고척에서는 29 housing children의 footprint 6,820.3287㎡가 고시와 일치했으나 총연면적 차이 +16.3370㎡의 원인은 미해결이다. 같은 지번/날짜/면적은 공식 사업-인허가 판본 결속의 증명이 아니다. HUB 세 API Swagger의 검토 범위에는 보편적인 정비사업 FK나 승인변경 이력/과거 기준일 조회 계약이 없었다. 2026 결정 metadata는 공개 본문/첨부 접근 불가. 다른 권한 있는 경로는 시험하지 않았다.

재개 조건: 관할기관 공식 연결 문서, 특정 판본 이력 또는 식별자, 동일 판본의 법정 면적표/경계, 권한 있는 원문 접근. 동일 지번·generic 날짜 질의 반복은 기존 연구에서 중단했다. #410은 공식 근거/관측과 유사사업 기반 가정을 구분한 개발안 추천까지만. 현재 법령 최신성, 실제 법적 적용, 전국 정답 정확도, Rule ON은 보장하지 않는다.

## 3. 카탈로그·식별·PF·공시 (기존 검증 재사용)

### 3.1 전국/지역 카탈로그

R6 보존 원본 1,566/1,566행, 17개 시도 표시(전국 사업 완전성 미확인). 공급 예정 세대수 결측 68, 명시 0 364. 동일 관할/이름 반복 17개 그룹 중 16개 상충. 서울 이름·관할 exact 후보 141/644(후보이지 공식 검증 아님). 대구 대명3지구/봉덕1동 충돌 예시는 자동 병합을 기각했다. 원본 필드, 행 번호, 판본, 값의 의미를 유지한다.

#408 인계(12/08)의 후속 검증 요약: 지역 1,689행, 대표점 1,269개. 국가 1,566+지역 1,689-확인 별칭 5=3,250개 ID. #363의 12/05 운영 읽기 전용 전수 확인에서 결속 3,250, B2 근거 1,428, 행정구역 2,656, 참고 PNU 1,424, 인가·고시 이력 7, 원문 2, 역사 면적 채택 2, 공식 전체 필지 입력 0. 이력 없음은 해당 조회 경로의 결과이며 다른 관측 전체 부재가 아니다. 현재 활성 판본 수가 아님.

### 3.2 배치 식별 (BATCH_IDENTIFICATION 및 #408)

| 평가 단위 | 과거 시작 | 동일 판본 개선 후 |
| --- | ---: | ---: |
| 전체 관측 후보/지원 | 774/3,837 | 1,067/3,837 |
| PF 관측 후보 | 377/3,420 | 666/3,420 |
| PF 후보 카탈로그 행 | 15 | 53 |
| 공식 검증 | 0 | 0 |
| 전체 미연결 | 3,063 | 2,770 |

관측 197개에서 오염 후보 링크 731개 제거. 조합 법정명과 관할 내 번호 구역명 정규화, 원문 및 시설 단위 독립 단서, 검토된 PFV 사례, 보존 공고/CODE 관계를 사용. 시설 ID/접수번호/사례 ID 일괄 전파, 지번·동·반경 확대, 유사 문자열/일반 차주 자동 확정은 기각. 잔여 중 독립 단서·시설 ID 부족 1,564, 다른 유형/범위 656, 원문 차단/불일치 260. 전체 분류와 판본 재생은 원본 참조. 전국 정확도, 신규 후보 전수 정답 미확인.

PF_EVIDENCE 문서의 검색 경로(/api/pf/search, sites/{id}/candidates 등)는 기존 근거 검색에 활용하되 **그 문서의 과거 채택 target(opening_debt, loan_limit, maturity)은 현행 코드와 다르다.** D2의 현재 pf_adoption.TARGETS는 interest_rate만이다. 공시 제출자 필드(contractor 검색)는 실제 시공사와 동일함을 보장하지 않음. 시설 종료/차환/상환을 관측 소멸로 추론하지 않는다. PF 후보는 실제 차입 잔액·실제 금융조건 확정이 아니다.

### 3.3 도급공시

연구 README 기준 23개 상장 건설사(2023-01-01~2026-12-05), 탐색 2,346건, 정비사업 405건(최신 321, 이력 84).
- 파싱 계약금액 405/405, VAT 373/380, JV 127/136, 기간 393/404.
- 전국/지역 고유 매칭 142/111, 당시 공사비 채택 가능 40/33(중복 가능). 이후 Finance 의미 계약 변경 가능.
- #408 인계: 원문에 JV/단독 여부 미기재 269, VAT 미기재 25, 지역 범위 밖 49, 카탈로그 사업유형 범위 밖 83.
- #355 운영 API에서 압구정2·3·5 최신 유효 반환을 확인했다는 기존 인계가 있음. 이번에는 운영 API를 재호출하지 않음.

추출 성공은 해당 사업 총액·VAT·시공 지분 의미의 적격성을 보장하지 않는다. 기존 parser/retained_reference_search/직접 관측 검증을 재사용하고 원문 전수 재수집 및 파싱은 하지 않는다.

## 4. 공사비·공사기간 benchmark

현행 룰북 `urf-r3-consolidated-lookup-rules-v1`은 no_ml_no_regression=true, no_unsupported_multiplicative_factors=true. 기존 결정론 lookup을 재사용한다. 연구의 모든 표본 원장 및 검증 산출물은 별도 열람하지 않았다. [#365 연구 PR](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/365)은 미병합이며 연구 결과의 실제 제품 연동은 병합된 [#366](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/366) 및 [#385](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/385)에서 확인한다.

현재 resolver가 명시한 기준:
- 공사비: 2026-10 KICT 주거용 CCI 136.31(2020=100, 잠정), total_gfa_m2(지하 포함), VAT 별도. 2024~2026 신규 계약과 amended legacy 구분.
- 기간: 건축물대장 착공~사용승인, 서울 완료 아파트 2015~2026 n=1,044 및 최근 2020~2026 n=593 민감도. 이주/철거 및 준공 이후 기간은 미포함(이주·철거 관련 관리처분~착공 과거 중앙값 21.0개월은 공사기간에 더할 자동 계수 아님).
- resolver의 분류: direct_contract_evidence > supported_benchmark > reference_only > insufficient_data. 초기 입력 자동 연결은 사용자 값 보존 → 적격 직접 총액 → 적격 직접 단가 → supported_benchmark P50. #408 queue의 reference_only/insufficient_data/prior 자동 채택 금지 유지.

입력 지역/사업유형/세대수/총연면적/층수와 계약 regime 및 fallback trace, 지원 표본 및 한계를 반환한다. 비용·기간 룰의 전체 구간/표본 수는 JSON과 resolver에서 확인하며 새 회귀 모델을 만들지 않는다.

## 5. P32 시장·공급 연구

2026-11-26 최초/후속 검증:
- 상세 거래 초기 수집 127/360 구-월 완전 확보, 반복 429에서 중단. REB 단지 API 초기 401, 공식 CSV 대체; 후속 제한 probe는 성공. 따라서 영구 API 불가로 단정하지 않는다.
- 같은 유효 거래 24,868건에서 공간 연결 18,462(74.24%) → 24,223(97.41%), 미연결 645. 명시 주소 부번 복구, 공식 이름 이력, 일대일 관계와 지적 주소 대조. 확장 표본 55,599 중 53,541(96.30%). 이는 공간 연결률이고 가격 예측 정확도/전체 모집단 검증률이 아니다.
- 반경/전용면적/준공연도/기간·단지 표본 조건 및 구-월 수집 범위에 따라 결과 변화. 단지 중앙값을 거래 중앙값으로 합성하지 않는다. 여의도시범 24개월 1km 조건 8거래/1단지에 불과. 단지 3개 미만의 주택형 추정은 비우고 관측 분포만 표시하는 당시 연구 계약.
- 기존 주택형 연구는 1km, ±5㎡, 24개월, 2000년 이후 조건과 완화 조건/holdout을 비교했다. OLS 등 연구 후보도 검토했으나 신축 프리미엄/공식 분양가 예측으로 외삽하지 않았다. #409는 기존 구조화 비교를 우선하며 이 연구 모형을 새로 학습할 필요 없다.
- 공급 공고 회차/정정/취소, 최초 공급과 잔여/재공급, 전체 사업 세대수와 분양공급 구별. 경쟁률 분모/분자와 공급 공고값 다를 수 있음.
- 11/27 FS validation: Python 통합 57, V-A/B 17, Node 110, typecheck/build 및 로컬 Chrome의 참고 조회/필터/기준 입력 불변 검증이 기록됨. 당시 실제 승인 중앙값 및 검증된 제품 교차표 부재, 합성 승인 테스트는 실제 승인 아님. 이후 geographic 및 DB 활성화는 최신 소스·판본에서 확인.

#408 인계에 포함된 과거 대화 보고: 거래 75,703→376,875행, 공급 2,594, 주택형 13,210; 지역 대표점 1,269 중 1km/12개월/59~85㎡/중개 거래 연결 283→492(22.30→38.77%). 후속 PR 본문 검토(2026-12-09): 병합된 [#345](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/345)는 376,875 거래행의 운영 DB 판본 적용을 보고한다. 이는 과거 운영 검증 보고이며 현재 활성 market 포인터·전국 거래 완전성 및 공급 주택형-정비사업 결합률은 미확인이다. [D5-A §8](03_DB_SCHEMA.md#8-기존-검증-결과-및-pr-근거-historical)의 PR 근거를 참조한다. D5/D6에서 확인할 실제 데이터 조건이지 현재 수치 단정이 아니다.


### 5.1 P32-V-B 공급 결합·회차 연구의 정량 근거 (HISTORICAL)

2026-11-25~26 보존 연구의 [최초 검증](../../experiments/p32-v-b/README.md), [통합 검증](../../experiments/p32-v-b/IMPLEMENTATION_READINESS.md), [결과 JSON](../../experiments/p32-v-b/results.json), [replay.py](../../experiments/p32-v-b/replay.py)를 대조했다. 아래는 당시 연구 결과이며 2026-12-11 운영 재조회나 전국 회차 분류 성능이 아니다.

| 검증 단위 | 당시 관측 결과 | 해석 한계 |
| --- | --- | --- |
| 보존 CSV 공고 2,594행 및 주택형 13,210행 | 공고 복합키 중복 0그룹, 주택형 복합키+모델 중복 0그룹, 공고 미연결 주택형 0/13,210, 주택형 없는 공고 0/2,594 | 같은 파일 판본의 키 결합 100%; 사업 동일성·회차·물량 일치 또는 최신 운영 결합률과 다름 |
| 독립 공고 ID를 판독한 고척4·초량3 | TP 3, FN 0, 해당 두 현장의 FP 0; 정밀도 3/3, 재현율 3/3 | 사전 명칭·주소 및 원문으로 검토한 목적 표본; 전국 사업–공고 식별 정확도가 아님 |
| 여의도 오인 후보 | 주소가 다른 6건 중 자동 연결 0건 | 특정 음성 사례; 전국 오탐률 아님 |
| 일반 APT 모집 API / 무순위·재공급 등 API | 각각 359건(200+159), 390건(200+190); 각 목록 필수 ID 결측·복합키 중복 0건 | 공고일 2025-11-28 이상 제한 수집; 관측 상한 각각 2026-11-20, 2026-11-25. 두 목록 합계 749는 목록별 관측 합계이지 고유 공고 수·최초 회차 정답 수·DB 일치율이 아님 |
| 일반·특별 경쟁률 관측 | 고척4·초량3의 일반 44행, 특별 11행 전부 기존 11개 모델에 결합(55/55행), 표본 복합키 중복 0건 | 해당 두 사례의 모델 결합 검증; 경쟁률은 계약률이 아님 |

회차 처리의 실물 검증은 고척4 최초 576/잔여 39, 철산10·11 최초 393/재공급 2, LH 대전대동2 잔여 705→정정 687이다. 초량3 최초 236은 공식 사업·공고·4개 모델로 대조했다. 과천4 최초 공고 287과 철산의 브랜드·주소는 독립 문서를 대조했지만 숫자 공고 키는 API에서 읽었으므로 위 3/3 점수에서 제외했다. 신당10·여의도시범 미연결은 공고 부존재의 정답이 아니다. 실제 취소 문서 검산은 없으며 취소 동작은 합성 검사였다.

일반 모집/후속 공급 endpoint, 검토된 공고 키 및 발행기관 명시 정정 관계는 기존 [공급 구현](../../services/market_intelligence/supply.py)에서 재사용한다. 일반 endpoint 소속, 공고번호 패턴, 제외 문구 부재만으로 최초 회차를 확정하는 일반화 규칙은 검증되지 않았다. 후속 V1 보고에서 로컬 보존 원본을 확인했으며 749개 고유 키 중 활성 DB 일치는 1개였다([03 §12](03_DB_SCHEMA.md#12-일반분양-물량-생산-후속-가용성-확인-2026-12-11-kst)). 전국 회차 분류 정확도는 UNVERIFIED. 2026-12-11 활성 DB의 회차 확정 0건 및 회차 조건 전 물량/필드 집계는 [03 §11](03_DB_SCHEMA.md#11-pr-434-market-공고주택형-운영-집계)에 별도로 유지한다.


## 6. P33 및 검증 재사용

과거 [PRODUCT_HANDOFF](../../experiments/p33-integrated/PRODUCT_HANDOFF.md)는 유한 격자, 현재 Run 결속, 후보 재실행, 명시 승인, 대안 세션, 취소·재시도, 257점/120개월/6초 budget의 근거다. 당시 Python 52+하위 28, Node 110 및 로컬 HTTP/Chrome 검증, 2개 동시 작업 wall 약 2.936초 보고. 현재 성능/SLA 보증이 아니다.

과거 문서의 profit_margin, maturity_unpaid, 부채/상환, 연 이율 탐색은 현행 단순화 DEV1과 충돌한다. 현행 지원 지표/금리 차단은 D3와 실제 p33_underwriting.METRICS/search가 우선. 과거 검증 수를 현재 main 통과 결과로 인용하지 않는다.

## 7. #408 queue 범위 및 재검증 정책

직접 확인한 [12/08 데이터 인계](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/408#issuecomment-7514723299) 및 [후속 범위 축소](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/408#issuecomment-7515794184)가 우선한다. 앞 코멘트의 외부 원천 보완 제안을 뒤 코멘트가 축소했다.

- 기존 DB로 필요한 세대수, 일반분양, 주택형, 가격, 공사비/기간 후보를 검색. 직접 관측이 없으면 적격 benchmark와 #409 유사사례 가정 활용.
- 이번 #408 queue에서 신규 외부 adapter, 범용 웹 검색/파서, 전국 재수집/재적재, 심층 동일사업 공시/PF 복원, LLM API/agent loop, #414 화면 제외.
- 기존 조회/채택/초기화와 중복 구현 금지. 부족한 근거는 상태 및 후속 확인 항목으로 남긴다. 외부 탐색 원 목표가 전체 완료된 것으로 단정하지 않는다.
- D5/D6 또는 구현 시 활성 판본/관련 변경분만 읽기 전용 확인하고 필요 표본을 대조. 기존 3,250건 규제 전수 검증, PF 배치, 405 공시 재검증을 자동 반복하지 않는다.
- 대표 표본: 압구정 계약, 자양5 PF 후보, 고척4/신당10 고시 및 실패·충돌 사례. 선택된 실제 업무 흐름과 변경 경로의 회귀만 재검증.

연구 원본에는 실행·키 설정·원자료 위치가 포함될 수 있으나 이 지도는 실행 지시나 데이터 재수집 승인이 아니다. 제한 원자료/자격정보를 문서 또는 외부 모델 입력으로 전송하지 않는다.

## 8. 일반분양 물량 생산 후속 연구 (2026-12-11 KST)

[운영 보고 및 원천별 집계](03_DB_SCHEMA.md#12-일반분양-물량-생산-후속-가용성-확인-2026-12-11-kst), [확장 연구 경로](04_DATA_LINEAGE.md#12-일반분양-잔여-물량-추정-확장-연구)를 우선 참조한다.

V1/V2 완료: 보존 API 원본 확인 및 활성 Market 일치 1/749; 일반분양 비율의 검토 사례 고척4 576/983, 초량3 236/432 두 건만 재사용 가능(54.63~58.60%, 둘 다 재개발). 기존 [관리처분계획 검토](../../urban-renewal-data/notes/management_plan_review.md)는 고척4의 토지등소유자 배정 253세대, 보류지 6, 임대 148, 일반분양 576을 보존한다. 사람 수와 배정 세대수는 구분한다.

NEW 01 완료: 기존 지역 원천 1,689행에서 미활용 조합원/토지등소유자/임대/계획 배정/면적 구간을 점검. 경기 계획 배정 187행 및 인원만 추가 4행(총 191행 후보, 두 지표 동시 163행), 서울 전체+임대 415행. 실제 확정 배정·보류지 등은 지역 원천에서 미확인. 전국 CSV에는 추가 필드가 없다. 별도 원천 호출이나 재수집 없이 기존 보존 자료를 활용한 성과이며 검증 정답이나 생산 구현 완료가 아니다.

후속 NEW 02(신규 부족 필드만 소규모 수집), NEW 03(HUG 독립 비교표본), NEW 04(잔여 물량 추정 성능)는 미착수. P32 회차/공고 결합, V1/V2, NEW 01 집계는 반복하지 않는다. 정비닥터 공개 방법론 참고는 기존 #408 queue의 승인 범위를 자동 변경하지 않는다.

## 9. Standard 연구 인계

R2/R8·P32·도급 benchmark·P33 연구 수치는 당시 표본/판본 보존. 실제 소비는 [09](09_AX_IMPLEMENTATION_MAP.md), [법률 계약](LEGAL_RETRIEVAL_STANDARD.md). CBR 재학습/신규 PF 엔진/벡터 검색 연구 반복 금지.

[#410 승인 정책](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/410)의 12/11 Approximation 절이 인용한 로컬 R2 문서 11_R2_VWORLD_SPATIAL_COVERAGE.md는 검토 HEAD의 docs/ax에서 발견되지 않았다. 원문·행 단위 수치는 독립 확인하지 않았다. 동일 단계 계획 배정 잔여만 구현, 종전 가구수 대리 필드 미연결. 기존 NEW 02~04 연구 및 운영 데이터 확보가 완료된 것은 아니다.
