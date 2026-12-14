# AX 기술 지식 기반 — 04 데이터 생산·결합·소비 지도

> PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다. [현재 구현 지도](09_AX_IMPLEMENTATION_MAP.md).

- D6-B 통합 검증 완료(검토 SHA 및 범위는 §10). D6-A 초안 기준 main `ede86669482df465635547242f914d2cee3561ae` (2026-12-09 KST).
- 목적: 기존 데이터와 실행 경로로 AX 업무를 구성할 수 있도록 생산자→저장→판본→결합→조회→채택→계산을 연결한다. 신규 수집기/조인/제품 기능의 구현이 아니다.
- 근거 수준은 [D5 스키마 §1](03_DB_SCHEMA.md)과 동일. D6에서 직접 본 함수 본문/SQL은 SOURCE_VERIFIED, 기존 코드 조사 및 D1~D5의 원본 검토는 해당 문서 참조, 과거 PR의 실제 운영 및 격리 검증은 REPORTED_OPERATIONAL/REPORTED_TEST로 구분한다. PR별 수치·한계·병합 SHA는 [D5 §8](03_DB_SCHEMA.md#8-기존-검증-결과-및-pr-근거-historical)에 모아 두었다.
- D6-B 운영 확인은 마이그레이션 및 판본 메타데이터에 한정했다. 기존 연구·시험·전수 대사 및 실제 운영 API 조회는 재실행하지 않았다.

## 1. 공통 흐름

```mermaid
flowchart TD
    S[공공 원천 또는 검토된 보존본] --> I[승인된 수집·정규화·적재]
    I --> E[출처 해시·원천 행·판본 보존]
    E --> V[데이터셋별 검증 및 명시적 활성 선택]
    V --> R[기존 읽기 전용 repository]
    R --> J[사업지·필지·관측 관계 및 의미 검증]
    J --> Q[Review / Atlas / Market / PF 근거]
    Q --> A[기존 초기화·추천 또는 승인된 가정 채택]
    A --> X[X1 ReviewRequest 및 source binding]
    X --> C[C1 / DEV1 및 Risk / P33]
```

위 그림은 공통 개념이다. 모든 원천에 active pointer가 존재하는 것은 아니다. PF/계약/고시는 관측별 판본과 상태를 읽으며, benchmark는 정적 룰북, P32 검토 스냅샷은 별도 해시 선택이다. 사업지 식별과 공간 교차는 법적 동일성/공식 편입이나 금융 채택을 보장하지 않는다.

| 단계 | 기존 담당 | AX 재사용 원칙 |
| --- | --- | --- |
| 생산 | services/source_geo 및 기존 연구 파서/원천 작업 | 사용자 요청 중 수집/적재/판본 변경하지 않음 |
| 저장 | Source & Geo PostgreSQL (D5의 evidence/catalog/geo/market/pf) | 원천 ID·판본·단위·NULL·상태 보존 |
| 선택 | edition_refs.py, edition_validation.py, planning_editions.py | Active/Exact 및 기존 고정 판본의 정책을 사용 |
| 결합 | site_identity, batch_identification, 각 repository | 후보/검증 관계 분리, 실패와 정상 빈 결과 분리 |
| 소비 | Review/Atlas/Market/PF 기존 API, project_review | 읽기와 채택 분리; 공통 AX 도구는 기존 service 경계 사용 |
| 계산 | X1 SessionStore/Pipeline, C1/DEV1, Risk/P33 | D2/D3의 revision/event/Run 및 의미 검증·Undo 유지 |

## 2. 전국·지역 카탈로그와 사업지 검토

| 단계 | 데이터/기능 및 실제 경로 |
| --- | --- |
| 전국 원천 | MOLIT 15160169 molit.csv; [ingest.ingest_catalog/insert_small](../../services/source_geo/ingest.py#L35), 원천 파일 SHA 기반 snapshot. R6에서 원본 행을 보존 |
| 지역 원천 | 검토된 정규화 artifact; [regional_catalog.ingest_regional_catalog](../../services/source_geo/regional_catalog.py#L84), source_id=urf:regional-catalog, scope=catalog:regional |
| 저장 | catalog.redevelopment_projects(snapshot_id,source_row); evidence.source_records 및 source_snapshots. 지역 정규화 payload는 record_key=regional:<ordinal>, source_identifier=record_id; ordinal은 2부터 |
| 검증·선택 | [edition_validation._catalog/validate_dataset](../../services/source_geo/edition_validation.py), 지역 validate_regional_catalog; catalog와 catalog:regional 독립 판본; [source_geo_postgres.catalog_snapshot/catalog](../../services/review_ui/source_geo_postgres.py#L339) |
| 사업지 관계 | [site_identity.resolve_sites](../../services/source_geo/site_identity.py#L102), catalog.site_identity_links 및 검토 aliases; [batch_identification.load_and_identify](../../services/source_geo/batch_identification.py#L127), for_catalog/for_official |
| 조회 | GET /api/atlas/catalog, /api/atlas/projects, /api/review/project-source; [server._do_GET](../../services/review_ui/server.py#L701) |
| 검토 | [project_review.inspect_project](../../services/review_ui/project_review.py#L138), [build_project](../../services/review_ui/project_review.py#L988); POST /api/review/sessions |

SOURCE_VERIFIED(대표 함수 본문): inspect_project는 지역 ID의 exact edition을 읽고 검토된 canonical alias가 있으면 canonical 사업을 inspect한 후 지역 근거를 부가한다. canonical site/saved snapshot을 지역 행으로 바꾸지 않는다. 일반 DB 모드는 project_evidence를, 명시 파일 모드는 atlas_catalog.lookup을 사용한다. 상세 결속이 없으면 catalog_only request, site version digest 및 원천 출처를 유지한다. identity_conflict면 고시/관측/계약/공식 상세를 제거하고 catalog_only로 낮춘다. basic_information, assessment_binding, regulatory_evidence.binding은 서로 다른 계약이다.

전국 공급 예정 세대수가 양의 정수이고 기존 상세 request가 없는 경우 등 코드 조건에 따라 total_units를 초기화한다. 이는 사업 전체 계획 물량 관측이며 일반분양 세대수나 주택형 구성/매출/법적 허용량이 아니다. 지역 입력은 별도 regional_assumptions/채택 계약을 사용한다. 검토 세션 생성은 실제 source_snapshot/site_id를 재검사하며 불일치 409; 자료 조회 실패 503. build_project는 site/version/snapshot과 plan을 mapping하고 project_screening으로 기존 Pipeline을 만들며 법적 rule OFF를 유지한다.

기존 검증: #288 D/E, #338~340, #363. 전국 1,566개 초기화(운영 행 기반 루프, 전수 HTTP 아님), 격리 지역 1,689 및 대표점 1,269, 운영 검토 별칭 제외 3,250. D5 §8 참조.

전국 `project_catalog_id(site_id)`는 저장된 site 역참조가 여러 판본에 있으면 현재 전국 판본에 정확히 하나인 경우만 고른다. 없으면 404, 복수 판본에서 하나로 좁혀지지 않으면 409. 과거 판본을 조회하려면 exact catalog_id를 사용한다. 지역 `catalog_record`의 `representative_location=payload.address.location`은 대표 위치이고, 통합 목록 `_active_aliases`의 중복 억제는 선택한 전국 판본에 검토 대상 행이 실제 있을 때만 작동한다. 전국 대표점은 [atlas_projects.project_locations](../../services/review_ui/atlas_projects.py)가 선택된 parcel edition의 주소/PNU 근거로 만들며 `load_and_identify`는 `coordinates,parcel_edition,parcel_source_snapshot,parcel_sha256`를 보존한다. 결속 불가 시 위치만 누락될 수 있다.

기준 커밋 후 #238/#328/#307. [identification.project_relationships/_succession_pairs](../../services/review_ui/identification.py)는 판본별로 단일 검토 관계·동일 site key·동일 official ID·authority 비교·양쪽 raw digest 일치를 요구한다. 이전 R6/R8은 조건이 충족된 경우 `historical_references`에 `status=historical_reference,scope_revalidated=false,current_use=reference_only`로 반환한다. 현재 공식 범위·규제·금융 초기화에 승계하지 않는다. #247 이후 Atlas 카탈로그는 PostgreSQL 전용이며 DB 실패 시 파일 검색으로 넘어가지 않는다. 프로젝트 상세의 명시 오프라인 파일 경로는 [project_review.inspect_project](../../services/review_ui/project_review.py)에 남아 있다.


### 2.1 사업지 위치 미연결 원인 및 후속 연구 인계 (2026-12-11 KST)

**연구 재수행 방지용 기록.** 2026-12-04 B1/B2/M2 대화 보고를 복원하고 기존 저장소의 PR 및 계보 기록과 대조했다. B2/M2의 원본 행별 원장·재현 입력·해시는 현재 확보하지 못했다. 당시 사용자는 연구 전용으로 제품/운영 DB 변경, commit/push/PR 작업을 금지했으며 산출물은 로컬 저장하도록 했다. 현재 로컬 원본의 유실 여부는 확인되지 않았다. 아래 CONVERSATION_REPORTED는 당시 대화의 보고값이며 이번 문서 작성에서 재실행·독립 검증하지 않았다. PR에 남은 보고값(REPORTED_OPERATIONAL/REPORTED_TEST)과 구분한다.

#### A. 고정 전국 카탈로그 B1 → B2

목적: MOLIT 고정 1,566행의 지도 표시율 개선. 현행성 조사, 모집단 재구성, 신규 사업 발굴은 기존 연구 범위가 아니었다.

| 조사 시점 / 근거 수준 | 결과 | 해석·한계 |
| --- | --- | --- |
| Package F, [PR #288](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/288), HISTORICAL/REPORTED_OPERATIONAL | 원천 주소·좌표 전용 컬럼 없음; 주소 신호 186행, 유일 필지 매칭 156행, 별도 기준 필지 포함 대표 위치 157/1,566 (10.03%) | 당시 지적 활성 범위 서울·경기, 확보 위치는 서울. 주소 신호 중 유일 매칭 83.87%; 위치 누락의 전부를 알고리즘 실패로 볼 수 없음 |
| B1 [PR #326](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/326), REPORTED_TEST | 서울 워크북 정규화 주소 후보 137→174; Package E PF 등 관측 후보 변화 missing 3,063→2,773, candidate 526→996 | 주소 후보 개선은 기존 투영에 포함; PF 관측의 후보 수는 지도 위치 복구 수 아님. PR closed/unmerged, 운영 대사 미완 |
| B2, 12/04 13:15 KST 대화, CONVERSATION_REPORTED | 정확 결합 516/1,566 (32.95%, 최초 대비 +359행); 별칭·부산 대표지번 포함 669/1,566 (42.72%), 미해결 897 | 후보 포함 수치를 확정 위치 수로 승격 금지. 516건의 운영 적재·활성화는 확인되지 않음 |
| B2 경로별 보고, CONVERSATION_REPORTED | 지자체 자료 결합 301, 행정구역 대사 32, 전국 필지 조회 164; 도로명 후속 조회/OCR/Atlas 주소 추가 조회 0 | 경로별 관측값은 중복 가능성이 있어 최종 고유 사업 수로 합산 금지. 추가 주소/위치 표현 우선 148행, 잠재 회복 79–130행은 당시 추정이지 달성값이 아님 |

B1 대화의 추가 진단: Package F 주소 신호 186 = 워크북 174 + 명시 지번 12. Package B 조사에서 후보 없음 446, 단일 180, 복수 18; 추가 후보 20(단일 3, 복수 17), 지번 파서 미수용 10행이 보고됐다. 이 집계의 원장/모집단은 재확인하지 못했으므로 전국 미연결 원인별 수치로 사용하지 않는다. B1 저장 경로로 보고된 `experiments/r6-nationwide-catalog/b1-location-audit/`, `B1_additional_findings.md`, `package_b_f_offline_rows.csv`, `package_b_f_offline.py`는 복구 탐색 단서다. B2 정확한 파일명/경로는 미확인.

#### B. M2 지역 독립 카탈로그 및 잔여 420행 원인

B2 이후 지역 원천을 전국 MOLIT 행에 반드시 JOIN하지 않고 독립 카탈로그로 활용하는 방향으로 전환했다. 전국 카탈로그는 보존하며 지역 원천을 독립적으로 검토한다. 모집단/기준일이 다르므로 단순 대체하거나 이름 유사성만으로 동일 사업을 확정하지 않는다.

- 12/04 14:46~14:59 KST 대화(CONVERSATION_REPORTED): M2 1,689행 중 1,120행 위치 확보(66.31%), 추가 149행 복구 후 1,269행(75.13%), 미해결 420행(24.87%).
- [PR #338](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/338)에서 격리 DB의 1,689행/1,269 대표점을 별도로 보고했고, 지역 카탈로그와 근거의 Atlas/검토 연계를 구현했다. 다만 아래 원인별 분류는 PR에서 독립 확인되지 않았다.

| 미연결 원인 (지역 420행, CONVERSATION_REPORTED) | 행 | 비중 | 의미/향후 대응 |
| --- | ---: | ---: | --- |
| 공급자 주소 검색 결과 없음 | 161 | 38.33% | 검색에서 반환된 후보가 없음. 공급자 전체 원천 부재나 실제 사업 부재를 뜻하지 않음. 동일 주소 반복 요청보다 원문 지번·공식 고시·검증된 대체 원천 검토 |
| 지번·관할 불일치 | 129 | 30.71% | 현재 지번/법정동/관할 및 원천 주소 의미 확인; 과거 지번/행정구역 변경 가능성과 실제 불일치 분리 |
| 주소 파싱·복수 필지 | 84 | 20.00% | 주소 표현, 산/본번/부번, 복수 필지 및 대표 지번 추출을 확인; 모호 후보 임의 선택 금지 |
| 원천 주 위치 공란 | 46 | 10.95% | 위치 단서 부재. 원천 보강이 필요하며 좌표 생성 금지 |
| 합계 | 420 | 100% | 지역 연구의 해당 모집단에서만 적용 |

과거 지번/주소 이력 플래그 72행도 보고됐다. 위 420행에 추가하는 별도 원인 건수로 해석하지 않으며 현행 필지 연결 성공으로 승격하지 않는다. 원인별 분류·주소 이력 행의 원본 CSV는 미확보. OCR/도로명 후속 탐색의 당시 추가 회복 0건은 연구 조건의 결과이며 모든 공급자·공고에 대한 일반적 불가능 판정이 아니다.

#### C. 운영 반영 및 공간 커버리지와의 구분

- [PR #374](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/374) 병합 및 운영 읽기 검증 보고: 전국 1,566 + 지역 1,689 - 검토된 별칭 5 = 카탈로그 ID 3,250, 위치 있음 1,424(43.82%), 없음 1,826(56.18%). 전국/지역의 실제 동일 사업 전체 개수를 확정한 수가 아니며 B2의 516/669를 해당 분모에 더할 수 없다. 별칭 5는 검토되어 사용된 중복 억제 관계의 수이지 실제 중복 사업 전체 수가 아니다. 지역 위치를 기존 검토 별칭으로 소비한다. B2 연구 결과의 운영 적재 또는 미연결 1,826행 전체 원인 분포는 미확인.
- [PR #363](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/363) 운영 읽기 전수 검증 보고(동일 3,250 ID 모집단): 관할 확인 2,656, B2 법정동 코드 159; 위치/PNU 근거 부족 1,826. 아래 수치는 각 레이어별 독립 분류이며 레이어 간 합산 금지.

| 레이어 | 교차 확인 | 조회 범위 내 부재 | 부분 커버리지 | 위치/PNU 근거 부족 |
| --- | ---: | ---: | ---: | ---: |
| 용도지역 | 989 | 1 | 434 | 1,826 |
| 경관지구 | 23 | 967 | 434 | 1,826 |
| 고도지구 | 12 | 978 | 434 | 1,826 |
| 지구단위계획 | 551 | 325 | 548 | 1,826 |

당시 source failure 및 binding conflict는 각 0건. 부분 범위에서도 용도지역 8, 지구단위계획 56에 교차가 관측됐으나 완전 조회로 승격하지 않았다. 434행은 활성 계획자료 footprint 밖, 지구단위계획은 추가 114행이 미해결 파티션과 교차했다. 전체 사업 필지 및 사업 전역 용도지역 확정, 법적 수치 상한 비교는 당시 0건이다.

- [DB-L6 계획자료 기록](../../services/source_geo/DB_L6_PLANNING.md), [PR #345](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/345), [#397](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/397): 전국 VWorld 후보 판본은 미수집 격자로 미활성. 2026-12-10 운영 메타데이터에서 계획 active는 여전히 서울·경기 기준 2026-12-01 판본(§4.1 및 [03 §7.2](03_DB_SCHEMA.md)). 8,340 파티션, 유효 도형 27,441(원본 27,358 + 기술 복구 83), 미해결 경기 지구단위계획 92 파티션 및 격리 변형 43. 원천 attribute-only 행과 도형을 구분한다. 전국 지적/건물 확대의 DB 용량 및 원본 ZIP 제약을 VWorld 계획자료 수집 중단 원인으로 단정하지 않는다. 수집 로그의 실제 중단 사유 미확인. 전국 후보 미활성은 VWorld가 해당 지역 자료를 제공하지 않는다는 뜻이 아니다.

#### D. 재사용 및 후속 진단 원칙 (#408 / #410 / #426 / #428)

다음은 연구에서 확인된 경로를 재사용하기 위한 **후속 작업 지침**이며 신규 구현 완료를 의미하지 않는다.

1. 위치 근거 없음 → 원천 주소/PNU 자체 부재, 파싱·모호 후보, 주소/법정동/관할 불일치, 해당 지역 parcel edition 없음, 정상 범위 내 필지 매칭 실패를 분리한다. 기존 [atlas_projects](../../services/review_ui/atlas_projects.py)의 주소·PNU 경로와 지역 정규화 payload, 판본·해시·검토 별칭을 먼저 재사용한다. B2 재현이 필요하면 기존 고정 원천과 행별 판정 원장을 복구하거나 새 결과로 명시하고 당시 수치를 합격 기준으로 강제하지 않는다.
2. 위치가 있어도 계획자료 coverage 부족 → outside_dataset_footprint, unresolved_geometry, feature_limit 및 조회 장애를 분리한다. #397의 기존 수집·체크포인트·판본 검증/활성화 경로를 재사용한다. coverage 부족을 정상 no_result로 반환하지 않는다.
3. 정상 조회 범위 내 no_result → 해당 조회 geometry·layer·판본에서 교차하지 않았다는 의미만 제공한다. 용도지역 자체 부재나 사업 전역 무규제라는 결론은 금지한다. #363의 기존 검증 모집단과 분모를 유지하여 후속 대사한다.
4. 교차 확인 → 대표점/대표 PNU, 공식 부분 필지 조서, 전체 사업 경계의 근거 범위를 분리한다. 대표점 교차를 전체 사업 법적 용도지역/상한으로 확정하지 않는다.
5. 법률 수치 적용 → #426 검색·조언과 #410 개발안 제약의 소비 책임은 분리한다. 적격 공간/법률 근거와 적용 범위가 확인된 수치만 개발안 제약 또는 명시적 조건부 가정에 전달한다. 혼합 용도지역·예외·인센티브·기부채납·상충·적용일 불명 등은 자동 확정하지 않는다. 상세 적용은 승인된 AX 계약의 범위를 따르며 새 법률 판정 엔진을 뜻하지 않는다.

이 기록은 12/04 연구와 후속 PR 보고의 보존본이다. 현재 운영 DB/API, B2 원장 및 위치 회복률을 다시 검증한 문서가 아니며 미연결 원인 수를 최신 3,250건 모집단에 외삽하지 않는다.


### 2.2 OA-23112 별도 관측과 지역 카탈로그 연결 (2026-12-12 KST)

[제한 조사 결과](07_RESEARCH_INVENTORY.md#311-oa-23112-서울플랜-사업-동일성-제한-조사-2026-12-12-kst). 당시 API 보고 830행 중 보존 표본 5행만 확보; 전체 수집과 운영 적재·링크 미확인. 조사상 5건 모두 OA-22856 대응 사업을 찾았으나 자동 연결 성능은 미검증.

SOURCE_VERIFIED(조사 기준 커밋): `resolve_sites()`는 선택 판본의 저장된 관계를 조회하며 검토 관계·공식 ID·원본 digest 조건을 확인한다. 이름·관할 후보 검색은 관계 생산이 아니다. `ingest_regional_catalog()`는 검토 artifact를 적재하고 `reviewed_aliases()`는 고정된 워크북 해시·CODE·행·관할 및 전국 원본을 대조한다. `read_regional_evidence()`는 해당 지역 판본의 자체 관측을 읽고 canonical alias 또는 unresolved 및 빈 calculation_inputs를 반환한다. OA-23112 관측을 기존 사업에 부가하는 경로가 확인되지 않았다.

후속 후보(미구현): OA-23112 원천 ID·판본 → 검토된 OA-22856 대응 행 → 별도 참고 관측 → Atlas/AX 조회. 전국 MOLIT 연결은 필수 전제가 아니며 기존 확정 지역→전국 alias로 표시되는 경우 참고 관측 전달을 검토한다. 기존 evidence.source_records/판본 검증 재사용 가능성을 우선 검토한다. 계획 면적·용적률·세대수·단계는 관측 범위와 시점을 명시하고 계산 자동 채택과 분리한다. 묶음 사업의 값을 개별 구역에 귀속하지 않는다. 신규 저장·조회 경로 및 정책 변경을 승인하는 문서가 아니다.

## 3. 필지·건물·행정경계

| 단계 | 데이터/기능 및 실제 경로 |
| --- | --- |
| 원천 | AL_D002 지적/AL_D010 건물 ZIP→기존 SQLite 인덱스; SGIS 행정경계는 별도 판본 |
| 적재 | [ingest.ingest_parcels/ingest_buildings](../../services/source_geo/ingest.py#L178), [DB-L3](../../services/source_geo/DB_L3.md)의 run_batches/원본 해시·cursor 재개 |
| 저장 | geo.parcel_editions/parcels(edition,pnu); geo.building_editions/buildings(edition,source_shard,source_row); geo.administrative_editions/boundaries. 모두 EPSG:5186 |
| 판본 검증 | edition_validation._spatial: source_id·region·edition·해시·shard counts·SRID/valid/nonempty·GiST 확인; 지역별 parcel:<region>/building:<region> scope |
| 읽기 | [source_geo_postgres.spatial_inventory/parcel_refs](../../services/review_ui/source_geo_postgres.py#L155), PostGIS viewport/find_parcels/buildings; edition_refs.active_spatial_editions |
| 서비스 | Atlas /parcels, /display-parcels, /buildings, /candidate-outlines, /address-search, /parcel-details, /administrative-boundaries; /api/atlas/spatial-summary |

건물 PNU는 지적 참조이며 PK가 아니고 공식 건물/사업 동일성도 아니다. parcel edition과 source record가 일치해야 공간을 해석할 수 있다. reference intersection/대표점과 공식 site_parcel_memberships는 분리. 사용자 선택 필지 면적/형상은 전체 사업지 경계·법적 대지면적으로 승격하지 않는다. 지도 표시용 간소화/잘림과 정밀 계산용 원본 도형을 구분한다.

검증: #216 원본/DB 대사, 서울·경기 공간 9,104,418행, 실제 대표 GiST; #345 전국 SGIS 및 세종 건물 판본 적용 보고. 등록된 지역별 활성 범위는 [스키마 §7.2](03_DB_SCHEMA.md#72-운영-메타데이터-확인-2026-12-10-kst)를 참조한다. 기존 원천 ZIP 부족과 DB 용량 제약은 당시 보고 범위에서 유지한다.

[source_geo_postgres.PostgresParcelInventory.viewport/display_viewport/find_parcels 및 buildings](../../services/review_ui/source_geo_postgres.py)는 4326 viewport를 5186으로 변환해 선택 지역 edition을 제한하고, 필지는 (edition,pnu), 건물은 edition 및 공간 조건을 적용한다. 지도용 출력은 4326으로 변환하며 표시 경로에서 단순화·클리핑할 수 있다. [geographic.spatial_scope](../../services/market_intelligence/geographic.py)는 (경도,위도) 4326 좌표 또는 선택 필지들의 5186 `ST_Collect`를 기준으로 `ST_DWithin` 후보 시군구를 구한다. 개별 관측 거리(m)는 연결 필지 `ST_PointOnSurface`부터 기준 도형까지의 `ST_Distance`다. 법정 사업 경계 또는 원천 거래 단지 전체 면적은 이 계산에 포함되지 않는다.

## 4. 계획 도형·인가·법적 근거 → Screening

### 4.1 계획 도형

VWorld 4개 layer: LT_C_UQ111 용도지역, LT_C_UQ121 경관지구, LT_C_UQ123 고도지구, LT_C_UPISUQ161 지구단위계획.

- 생산: [DB-L6](../../services/source_geo/DB_L6_PLANNING.md)의 run_vworld_iap, acquire_vworld_planning 및 recover_vworld_planning.sql. SGIS 기준 격자·파티션·체크포인트를 보존. 과거 KLIP/UPIS attribute-only는 별도이며 geom 없음.
- 저장: geo.planning_zones(snapshot_id,source_key); attributes.layer/properties, geometry/status. evidence.source_records의 planning_partition 및 planning_partition_resolution; resolution record_key='resolution:' + partition record_key.
- 검증/활성: [planning_editions.validate/activate/rollback](../../services/source_geo/planning_editions.py), scope=planning. 미검증·범위 위반·충돌 판본은 전환하지 않으며 이전 활성 유지. 기준 행정경계 판본도 근거에 포함.
- 소비(SOURCE_VERIFIED): [planning_postgres.query](../../services/review_ui/planning_postgres.py#L57)는 repeatable read read-only로 활성 계획 판본과 같은 transaction의 자료를 읽고 명시 (parcel_edition,pnu) 또는 입력 4326 geometry를 5186으로 변환. 기준 행정경계의 ST_Covers 및 파티션 미해결을 확인. 원본/기술 복구 status는 vworld_spatial_unverified / vworld_spatial_repaired_reference. 지도 표시용 map_geometry_rows는 zoom별 simplify/clip, 4326 반환, 용도지역 grouping. 일반 LIMIT 500, map LIMIT 2000 및 지도 geometry bytes 제한. 지도 timeout 5초. 법률 판정에 간소화된 geometry를 쓰지 않는다.
- API: /api/atlas/planning 및 필지별 계획 교차. partial/feature_limit/미확인/정상 빈 결과를 구분하고 지도에서 서로 다른 판본을 혼합하지 않는다. 4개 레이어가 NED의 전체 지정·저촉 범위를 대체하지 못한다.

#267 운영 0006/활성 판본 및 대표 조회, #363 운영 사업지별 교차, #345 전국 수집 후보 미완 보고. 운영 active 계획 판본은 D5 §7.2에 기록했다. 전국 공간 커버리지의 확정은 UNVERIFIED다.

`planning_partition.payload`의 `layer,state,bounds`와 결속된 resolution의 `resolution`을 사용한다. bounds는 4326의 [서, 남, 동, 북]. [planning_editions.validate](../../services/source_geo/planning_editions.py)는 split의 leaf를 점검하고 success→`complete_original`, empty→`complete_original_empty`, partial→`complete_with_derived_geometry` 또는 `partial_unresolved_geometry`를 허용한다. 읽기에서 footprint 미포함, 미해결 bounds 교차, 응답 한도 초과는 각각 `outside_dataset_footprint`, `unresolved_geometry`, `feature_limit`으로 partial 처리된다. 세 조건이 없고 교차 기록이 0건일 때만 `no_result`다. 일반 조회는 원본 기준 covers/touches/overlap을 보존하고 map+zoom은 `visualization_only`다.

### 대상 격자의 NED 참조 경계

[적재 CLI](../../services/source_geo/ned_reference_ingest.py)는 통합 Atlas 카탈로그의 기존 대표점을 고정한 뒤, 대표점이 있는 0.04° 격자만 위치 수가 많은 순으로 조회한다. `dt_d027`, `dt_d028`, `dt_d029`는 기존 NED 어댑터를 사용한다. 성공 응답은 체크포인트에 보존하고 누락·실패 범위만 재시도한다. 응답 한도에 걸린 격자는 최대 세 단계까지 분할한다.

`python -m services.source_geo.ned_reference_ingest <phase> <checkpoint-dir>`를 `plan → collect → preflight → ingest --writer-role <role>` 순으로 실행한다. `plan`은 기존 Atlas 읽기 DSN, `collect`는 기존 VWorld 설정, `preflight`와 `ingest`는 승인된 유지보수 `SOURCE_GEO_POSTGRES_DSN`을 사용한다. 체크포인트에는 원천 도형이 포함되므로 승인된 보관 경로에 둔다.

2026-12-12 운영 `source_geo`에서 활성 전국·지역 통합 카탈로그 대표점 1,424개를 포함한 초기 격자 170개를 조회했다. 유효 도형 관측 2,338건 중 동일 원천 ID·버전 중복 392건을 제외해 1,946건을 적재했다. 무효 5건, 최종 실패·미수집·한도 미해결 요청은 각각 0건이다. 동일 체크포인트 재실행에서 신규 삽입은 0건이었으며 교차 집계가 일치했다. CRS 없이 전체·일치·반환 건수가 명시적으로 0인 응답 14건은 빈 결과로 확인했다. 형상이 있는 응답에는 EPSG:4326 검증을 적용했다.

동일 체크포인트의 경계만 대상으로 `ST_Intersects`를 실행한 결과, 카탈로그 사업 3,250개 중 단일 교차 935개, 복수 교차 44개, 미교차 445개, 위치 없음 1,826개였다. 교차 수는 사업당 원천 경계 ID를 중복 제거한 결과다. 교차는 후보 근거로만 해석하며 미교차는 조사 범위의 관측 결과다. 원천 판본 기준일, 공식 사업 식별, 법적 경계 및 자료 재배포 조건은 별도 근거가 필요하다.

소비 경로: PostgreSQL 모드의 `/api/atlas/redevelopment-boundaries`는 `atlas_redevelopment_postgres.query`에서 대상 NED 관측만 공간 조회한다. 프런트는 기존 비동기 지도 레이어를 사용하며, 대표점 단일 교차 및 응답 미절단인 경우에만 참고 구역을 강조한다. 동일 ID의 복수 판본은 모호로 유지하며, 빈 결과는 공식 구역 부재가 아니다. 저장 관측 판본 해시와 조회 범위 미절단 상태를 기존 단기 공간 캐시에 전달하며 전국 coverage와 구분한다. 명시 필지 교차 조회는 경계 ID·버전 필터를 한도 적용 전에 수행하고, 대상 저장 범위 밖 객체에 한해 기존 live 조회 경로를 유지한다. 운영 응답과 화면 검증은 별도 확인 필요.

### 4.2 고시/BuildingHUB/규제 근거

R2/R8 검토 패킷·공식 고시·법령·BuildingHUB 기록 → evidence.source_snapshots/source_records/legal_articles/official_notices/building_registry 및 geo.spatial_references/site_parcel_memberships → 검토된 catalog identity 및 날짜/문서/판본/면적 의미 결속 → [project_review.inspect_project](../../services/review_ui/project_review.py) → [project_regulatory.spatial_regulatory_evidence](../../services/review_ui/project_regulatory.py), [project_screening.notice_observations/project_screening](../../services/review_ui/project_screening.py), [project_regulatory_evaluation.evaluate_project_regulations](../../services/review_ui/project_regulatory_evaluation.py) → B1/B2/Screening evidence.

원천 적재 진입점: ingest.insert_small, [redevelopment_ingest.store_project](../../services/source_geo/redevelopment_ingest.py#L173), DB-L5-B 및 [DB-L5](../../services/source_geo/DB_L5.md)의 해시 고정 패킷. 실제 공식 site ID/판본 결속이 있는 경우만 해당 근거를 쓰며 대표 필지·부분 조서·동일 위치 HUB를 전체 사업으로 바꾸지 않는다. inspect_project에서 regulatory_binding(source) 및 evidence_digest를 보존. 고시의 면적/비율은 동일 판본·정의일 때만 수치 비교; R2/R8의 법적 경계는 [07](07_RESEARCH_INVENTORY.md) 및 [08](08_CAPABILITY_LIMITS.md). #363에서 3,250 운영 사업 결속 및 규제 근거별 수치가 이미 보고됐다. Rule OFF, needs_expert, 법적 상한 null, 전체 사업 필지/사업 전역 용도지역 확인 0이라는 당시 범위를 유지. #410 Legal RAG는 출처 검색/추천까지이고 현재 법령 적용 판정이나 승인 자동화를 뜻하지 않는다.

BuildingHUB 재사용은 [buildinghub_acquisition.recorded/recorded_observation](../../services/review_ui/buildinghub_acquisition.py)의 관측 PNU·operation 조회다. 대표 필지와 공식 부분 조서의 PNU를 전달하며 결과를 해당 필지의 retained 기록으로 반환한다. 조서 필지 도형이 빠지면 해당 교차는 missing 또는 unavailable을 유지한다.

Atlas·Spatial·AX·규제 검토는 [사업별 공간 근거 생산자](../../services/review_ui/project_spatial_evidence.py)의 계획 관측을 공통 소비한다. 지역 대표 PNU와 점이 활성 지적 도형에서 확인되면 지적 판본을 별도 기록한다. 저장 참고 경계가 유일하고 유효하면 이를 기준으로, 그 외에는 대표 필지 또는 점을 기준으로 네 계획 레이어를 함께 조회한다. 도형 접촉만 있는 지정은 면적 교차 근거에서 제외한다. 규제 검토는 교차 필지 물량 집계를 생략할 수 있으며, 공식 부분 조서의 독립 근거와 법적 평가 결속을 유지한다.

[project_regulatory.regulatory_binding/checked_regulatory_evidence](../../services/review_ui/project_regulatory.py)는 catalog ID/edition, site ID/version, source version/snapshot, 공식 ID 및 evidence_digest를 다시 대조한다. 공식 ID만 null이 가능하며 identity conflict에서 공식 ID는 null이다. 불일치/누락은 빈 근거와 진단을 반환한다. [project_regulatory_evaluation.evaluate_project_regulations](../../services/review_ui/project_regulatory_evaluation.py)는 각각의 규제·인가 근거의 범위, 출처와 판본을 유지한다.

## 5. 시장 거래·단지·공급·주택형

### 5.1 원천과 적재 (SOURCE_VERIFIED)

[market_ingest.normalize_transaction_row/notice_values/model_values/generated](../../services/source_geo/market_ingest.py#L61)의 실제 코드와 [edition_validation.MARKET_MEMBERS/_market](../../services/source_geo/edition_validation.py#L9)를 대조했다.

| market member | provider | 테이블/원천 및 보존 구조 |
| --- | --- | --- |
| transactions | molit:15126468:detail-capture | apartment_transactions; (snapshot_id, district:month:page, ordinal) 및 attributes.raw/correction_state. 정규화 실패 observed_unusable, 취소 정보 없으면 cancelled=NULL |
| complexes | reb:15106861 | apartment_complexes; REB 단지고유번호/원본 PNU, attributes.raw 및 address_adjusted_pnu_candidate |
| supply | applyhome:15101046 또는 urf:applyhome-supply-bundle | sale_announcements; (house_manage_no,pblanc_no), attributes 원천 CSV 또는 API 출처 |
| housing_models | applyhome:15101047 | housing_models; 공고키+model_no, attributes.raw/normalized. CSV 주택형·일반/특별 공급세대수·공급면적·분양최고금액을 normalize_model로 전달 |
| competition | applyhome:15098905:competition-capture | subscription_competition; label:requested_page:ordinal, raw/normalized/capture/response_sha256/retrieved_at. 일반·특별 및 재조회 분리 |
| occupancy | reb:15111714:occupancy | occupancy_records; source_row 및 raw, 예정월 첫날 또는 NULL |

regional_unsold는 별도 market 테이블/보존 관측이며 현재 위 6개 member의 필수 구성원이 아님. 원천 거래의 dealAmount 만원과 price_krw 원, exclusive_m2와 공급면적의 구분은 D5/DB-L4 계약.

[market_ingest.notice_values/model_values](../../services/source_geo/market_ingest.py), [supply.normalize_notice/normalize_model](../../services/market_intelligence/supply.py), [competition.normalize_general/normalize_special](../../services/market_intelligence/competition.py)의 소비 필드다.

| 데이터 | 값·단위·결측 |
| --- | --- |
| 거래 | `dealYear/dealMonth/dealDay` 계약일, `dealAmount×10,000` 원, `excluUseAr` 전용㎡, `aptSeq` 문자열, `dealingGbn` 중개/직거래. 파싱 불가 시 observed_unusable과 NULL 날짜·면적·가격. 취소 필드 쌍이 빠지면 cancelled=NULL이며 분석의 `IS FALSE`를 통과하지 못한다. |
| 공고 | CSV `attributes`는 원천 키(공급위치/주택명/공급규모/주택구분명/입주예정월 등)를 보존한다. CSV 정규화는 공급세대수, 모집공고일 및 청약 접수일 일부를 매핑한다. API normalizer는 계약 시작·종료일, 입주 예정월(YYYY-MM), 원천 event label도 읽는다. 빈 날짜·월 또는 잘못된 물량은 null. 청약·계약 기간과 계약금/중도금/잔금 일정은 별개다. 회차·정정·취소를 병합한 사업별 최신 공급은 이 조회에서 산출하지 않는다. |
| 주택형 | `normalized.key`는 (house_manage_no,pblanc_no,model_no) 숫자 문자열. `general_units,special_units`는 세대수, `exclusive_m2`는 `HOUSE_TY` 소수 면적, `supply_m2`는 `SUPLY_AR`, `max_advertised_price_krw=LTTOT_TOP_AMOUNT×10,000` 원. 미상은 null. 최고가를 실수납액 또는 타입별 전체 매출로 쓰지 않는다. |
| 경쟁률 | 일반은 모델키+순위+거주지, `competition_supply_units,applications,rate`를 보존. `rate`는 ratio/shortfall/not_published/unavailable, △는 부족 세대수다. 특별은 공고키+HOUSE_TY, 유형별 배정·지역별 신청 및 기관추천/이전기관을 분리한다. 특별 MODEL_NO가 null일 수 있고, 재조회 행은 독립 공급량으로 더하지 않는다. |
| 입주 | `attributes.아파트명/주소/세대수/사업유형`, `planned_month`는 예정월 첫날 또는 NULL. 별도 스냅샷의 공급/거리 후보로만 사용한다. |

거래 capture의 page_evidence는 source_records.record_key='page:'+district:month:page, payload={district,contract_month,page,row_count,total_count,response_sha256,retrieved_at,endpoint,outcome}. 신규 원천 manifest와 범위 preflight, 해시 대사 및 배치 체크포인트는 DB-L4 참조. 적재는 공개 필드가 같은 행도 삭제하지 않는다.

[market_supply.ingest/validate](../../services/source_geo/market_supply.py): 현행 supplement artifact는 {file_edition,api_capture}. 정확한 공고 번호 필터·한 페이지·한 관측 및 200/해시를 검증하며 원본 파일에 이미 같은 공고가 있으면 거절. 기존 공급 행을 새 bundle snapshot으로 복제하고 신규 한 행을 API provenance와 추가, 전체 keyed record 대조. 이는 범용 자동 공고 수집기가 아니다.

### 5.2 판본 선택 (SOURCE_VERIFIED)

_market은 artifact에 정확히 members, counts, districts, district_months를 요구. 6개 member key 및 observed source_id:sha256, 각 테이블 행 수, 성공/empty 거래 페이지의 구·월, 공고와 주택형/경쟁률 키 관계를 검증한다. reviewed_transactions capture의 metadata.pages/rows/district_months도 확인. 미검증 member/누락/공고 불일치 시 bundle validation 거절. market scope의 activation은 별도다.

[geographic.query](../../services/market_intelligence/geographic.py#L442)는 PostgreSQL mode의 repeatable read read-only, 활성 market의 validation.members를 읽어 각 raw 판본을 선택. 활성 미설정이면 기존 고정 SOURCES, 설정됐는데 member가 누락되면 market_edition_incomplete. 선택 필지의 실제 edition/hash 및 source member/기간/필터/지역/context는 sample_version digest에 사용된다.

[repository.get_snapshot/_database_snapshot](../../services/market_intelligence/repository.py)의 별도 P32 경로는 `URF_P32_SNAPSHOT_SHA256`로 `p32:reviewed-snapshot:<sha>`의 observed `document`를 고정한다. source_id/record identifier/SHA, 원문 바이트, schema_version, 개별 `_evidence_version`을 대조한다. `http` 및 `adoption`의 후보/채택이 이 경로를 소비하고 geographic은 별도 시장 bundle을 소비한다. PostgreSQL 모드에서 DB 오류 시 새 파일 fallback은 없고, 동일 (DSN,digest)의 이미 검증된 메모리 캐시만 재사용될 수 있다. `P32_MARKET_SNAPSHOT`은 명시 오프라인 파일 모드다. 운영 등록 판본은 [스키마 §7.2](03_DB_SCHEMA.md#72-운영-메타데이터-확인-2026-12-10-kst)에 기록한다.

### 5.3 거래→지적→단지→가격 통계 (SOURCE_VERIFIED)

[geographic.transaction_analysis](../../services/market_intelligence/geographic.py#L233):
1. apartment 및 지원 공간 context, 구·월 수집 증거를 확인. 기간은 선택 원천의 마지막 성공 월 기준(현재 날짜로 무조건 대체하지 않음).
2. 선택 transaction edition, 지역/기간/면적/거래유형 필터로 SQL 조회.
3. 공개행 식별 불가능 그룹은 통계에서 그룹 전체 제외하고 indistinguishable_rows를 기록. DB 원천 행 보존과 분석 표본 제외는 별개.
4. lot_pnu(raw)→선택 parcel edition의 PNU/대체 PNU 검증 경로→거리 계산. 반경 조회에서 미연결/반경 밖 행 제외. 행의 원천 PNU와 location_pnu가 다르면 구분해 기록.
5. [complex_metadata](../../services/market_intelligence/geographic.py#L210)는 선택 REB 판본의 observed 아파트(원천 단지종류='1') PNU/alias/부번 후보를 조회한다. [market.match_complex](../../services/market_intelligence/market.py)는 apt_seq, 유효 PNU, 단지명을 요구한다. 같은 필지의 후보에서 현재 또는 거래연도에 적용 가능한 옛 단지명, 도로명+번지, 사용승인연도와 거래 buildYear까지 맞는 유일 REB ID만 사용한다. 누락/불일치는 REB 결속 없음이다. REB ID↔MOLIT apt_seq가 관측 집합에서 일대일이 아니면 REB 결속 해제. 거래 apt_seq 그룹은 그대로 사용.
6. 단지 포함/제외 필터와 가격/전용㎡ 통계. 구·월 불완전/미연결/중복 제외→partial, 단지 소표본→sparse, 정상 빈 결과와 unsupported/unavailable 구분. 거래 기반 가격은 신축 분양 공식가 아님.

#288 G 및 P32의 보존 표본, #345 거래 확장 적용은 D5 §8/07 참고. #409 유사사례는 이 표본과 근거/한계를 소비. 별도 시장 조회나 예측 모델을 재구축하지 않는다.

### 5.4 공급 공고→주택형·경쟁률·입주 (SOURCE_VERIFIED)

[geographic.regional_observations](../../services/market_intelligence/geographic.py#L348)는 선택 supply/occupancy edition의 주소(공급위치/주소)와 지역 패턴, 날짜 조건으로 조회한다. 불완전한 지역 capture는 partial 또는 no_matching_observations. 공급 공고의 (house_manage_no,pblanc_no) 키로 선택 member snapshot의 주택형 및 경쟁률 attributes.normalized를 연결하여 models/competition을 반환. 입주 예정은 별도 행·예정월·주소·세대수. 공간 context가 있으면 resolve_regional_addresses/annotate_regional을 통해 거리 등 참조를 붙인다.

**일반 경로.** 사업 ID→market 공고의 공식 crosswalk는 이 구현에서 확보되지 않았다. [supply.candidate_rows/occupancy_match](../../services/market_intelligence/supply.py)의 이름과 지번 비교는 strong/partial 후보 신호이며, 지역/공간 조회도 같은 사업을 확정하지 않는다. 공고를 확인한 뒤에는 기존 공고 키로 모델을 읽을 수 있다. #409/#410에서 다른 사업의 타입 구성을 제시하려면 별도 검토된 사업–공고 결속과 회차/일반·특별·재공급 범위를 확보한다. 전국 실제 연결률은 UNVERIFIED.


**기존 회차 연구와 재사용 경로 (HISTORICAL/SOURCE_VERIFIED).** [P32-V-B 통합 검증](../../experiments/p32-v-b/IMPLEMENTATION_READINESS.md)에서 일반 APT 모집 endpoint `getAPTLttotPblancDetail` 359행과 무순위·재공급 등 endpoint `getRemndrLttotPblancDetail` 390행을 제한 기간에 실제 수집했다. 각각 ID 결측·복합키 중복 0건이었다. 보존 CSV의 공고–주택형 결합은 미연결 0/13,210, 주택형 없는 공고 0/2,594였다. 고척4·초량3의 독립 원문 대조는 TP 3/FN 0/해당 현장 FP 0, 여의도 주소 불일치 후보 자동 연결 0/6이었다. 전체 정량 근거 및 범위는 [07 §5.1](07_RESEARCH_INVENTORY.md#51-p32-v-b-공급-결합회차-연구의-정량-근거-historical)을 참조한다.

[reference_cases.json](../../experiments/p32-v-b/reference_cases.json) 및 [prepare_backend.py](../../experiments/p32-v-b/prepare_backend.py)는 검토된 사업의 공고 복합키·별칭·주소·회차를 별도 결속한다. [official.official_evidence](../../services/market_intelligence/official.py)는 검토 키의 공고/모델을 조회하여 원천 endpoint와 명시된 event kind를 사용하며, [supply.active_supply_events/supply_balance](../../services/market_intelligence/supply.py#L121)는 이미 분류·검토된 회차를 입력받아 정정·취소 관계를 처리하고 최초 공급 합계를 보존한다. 고척4 최초 576과 잔여 39, 철산10·11 최초 393과 재공급 2, LH 대전대동2 잔여 705→687 정정이 기존 실물 사례다. 이 함수들은 미분류 공고의 최초 회차를 자동 판별하는 엔진이 아니다.

**일반화의 남은 공백.** DB 적재의 [market_ingest.notice_values](../../services/source_geo/market_ingest.py#L72)는 CSV 정규화에 `follow_up=False`를 전달하지만 이를 독립적인 최초 공급 검증으로 취급하지 않는다. 일반 모집 endpoint 자체도 최초 회차의 충분조건으로 확인되지 않았다. 과거 API 749개 목록과 활성 DB 교집합은 후속 V1에서 1개로 보고됐다([03 §12](03_DB_SCHEMA.md#12-일반분양-물량-생산-후속-가용성-확인-2026-12-11-kst)). 전국 회차 판별 성능은 UNVERIFIED이며, 기존 [운영 집계 §11](03_DB_SCHEMA.md#11-pr-434-market-공고주택형-운영-집계)의 최초 회차 확정 0건을 변경하지 않는다. 전국 공고 회차 식별은 별도 근거 확보 과제이며 검증된 복합키 JOIN과 기존 회차 처리 로직을 재연구할 필요는 없다.

**검토된 고척4 경로.** 사업지 → §2의 검토 패킷 → `project_review.finance`의 `general_sale_nominal_total` 관측 → [finance-evidence-model.initialSaleEvidence/saleGroups](../../frontend/src/features/finance/finance-evidence-model.ts) → 고정 [공고 가격행](../../services/review_ui/data/gocheok4_initial_sale_dataset.json). 공고의 SHA-256·URL·기준일·합계가 [검증 메타데이터](../../services/review_ui/data/r5/official_pdf_check.json)와 모두 일치해야 원본을 출력한다. 출력 단위는 `row_id,type_id,floor,units,price_krw`; 같은 층 그룹이라도 서로 다른 원천 행은 보존한다. [gocheok_notice.notice](../../services/source_geo/gocheok_notice.py)는 고정 공고의 세대수·명목 총액·6개 중도금 조건을 별도로 대조한다. 원본 미일치 시 세션 `scenario.price_rows`는 별도 후보로 읽고, observed/derived base evidence의 URL·기준일과 완전한 행의 명목 합계가 일치할 때만 해당 UI의 `original` 플래그가 참이다. 이 분기는 범용 market 공고 조인이 아니다.

REPORTED_OPERATIONAL · #404의 2026-12-09 보고는 운영 DB를 읽는 로컬 실제 API/브라우저에서 고척4 33행·7개 타입·576세대·명목 584,993,500,000원을 확인했다. 신당10 가격행은 미제공이었다. 이 표본은 일반분양 공고의 층별 명목 금액과 물량이다. 운영 배포 화면 및 실제 수납은 확인 범위 밖이었다. [운영 자료 대조](../evidence/finance-404/live-validation-20261209.md).

### 5.5 제품 소비 및 채택

GET /api/p32/geographic-market 및 /api/p32/market-evidence는 별개 근거 계약. [market_intelligence/http.py](../../services/market_intelligence/http.py), [adoption.py](../../services/market_intelligence/adoption.py), [geographic_adoption.py](../../services/market_intelligence/geographic_adoption.py) 및 D2 참조. 선택된 주택형/시나리오 행, 근거·표본 판본·현재 revision/event를 대조한다. 기준 커밋 이후 #299는 [price_target.price_row_target](../../services/market_intelligence/price_target.py)을 공유한다. P32 승인 증거는 finance_row_id, geographic은 명시 row_id로 목표 가격행을 결속한다. 복수 가격행의 첫 행을 임의로 선택할 근거가 없다. 과거 P32 파일/해시 승인과 현재 geographic 후보의 승인 계약을 섞지 않는다. 사용자에게 비교 데이터/가정으로 제시하고 모델이 실제 분양가를 단정하거나 입력을 직접 변경하지 않는다.

## 6. PF 공시 → 관측·시설·후보 → 금리 근거

| 단계 | 데이터/기능 및 경로 |
| --- | --- |
| 원천/파싱 | 보존 R10 연구 및 기존 OpenDART 원문 수집/파서, [PF_EVIDENCE](../../services/source_geo/PF_EVIDENCE.md); pf_ingest.retained_batches/original_batch |
| 저장(SOURCE_VERIFIED) | [pf_ingest.ingest](../../services/source_geo/pf_ingest.py#L330): source_id=pf:<track>:<receipt>, snapshot_id=source_id:sha, disclosure, 시설 identity, 관측 원본 payload, site link, 선택적 사건/시설 관계. 같은 키 변경 충돌은 immutable 거절 |
| 관측 키 | observation_id=key(snapshot_id,field,parser_version,source_row_id,source_location,record_line,column,table,as_of_date,event_date,period,parse_issue의 reasons); site link ID도 관측·site·status·evidence 결속. 시설 없는 관측도 가능 |
| 결합 | bind_site, site_identity.pf_official_links, batch_identification 후보. 후보/지원/공식 확인 분리; 원문 위치·차주·관할/공식 사업지 관계 검증 |
| 읽기 | /api/pf/search, /api/pf/sites/{id}/candidates 및 시설/공시 상세; [pf_evidence.py](../../services/review_ui/pf_evidence.py) |
| 채택(SOURCE_VERIFIED) | [pf_adoption.lookup/TARGETS](../../services/review_ui/pf_adoption.py): observation_id 및 verified site link의 official/catalog link 검증, identity 충돌 보호; TARGETS={'interest_rate'}는 선택 스키마. 현행 신규 채택은 아래 차단 계약을 따른다 |

#288 I의 운영 3,420 관측·99 시설·70 공시와 공식 사업별 채택 가능 0 보고는 당시 판본의 기록이다.

**현행 읽기와 채택.** [pf_validation.assess](../../services/review_ui/pf_validation.py)는 원천 위치, 공시일·관측일·정보 cutoff, 정정/상충, 원단위 및 검증 상태를 검사한다. `pf_adoption._evaluate`는 동일 세션 revision/event, 프로젝트·공식 site·시설·차주 및 관측 당시 관계를 검사한다. 사용자 확인 참고 모드는 공식 결속 요건이 다르며 성공하는 과거 결속에서도 assumed 근거다. 스키마의 금리 단위 percent는 100을 곱해 정수 `bps_per_year`로 변환한다.

**CONFLICT → 현재 코드로 정정.** 공개 `evaluate`는 project_specific·user_confirmed_reference 모두 신규 금리 채택을 차단한다. `opening_balance_rate`에서는 `financing_cost_requires_debt_schedule`, 그 외에서는 `interest_rate_not_used_by_current_mode`가 추가된다. `allow_disabled_adoption=True`는 [validate_bound_target](../../services/review_ui/pf_adoption.py)의 기존 저장 근거 확인에만 쓰며 `ACTIVE_CALCULATION_TARGETS`는 빈 집합이다. 즉 `interest_rate`는 남아 있는 선택 스키마이며, 현재 제품에서 지원되는 신규 적용이 아니다. 과거 #288 H/I와 PF/P33의 개시부채·약정한도·만기·금리/상환 채택은 HISTORICAL이다. DEV1은 검증된 월별 이자·수수료 비용 및 explicit schedule을 소비하며 금리 표시나 조달액만으로 비용을 생성하지 않는다. #408은 기존 PF 검색, #411은 명시 비용·일정 및 현재 지원 지표를 사용한다.

## 7. 도급공시 및 공사비·기간 → Finance

### 7.1 도급공시 원천 및 읽기

DART/KIND 단일판매·공급계약 등 → [opendart.py](../../services/review_ui/opendart.py) 파서 및 보존 결과 → [redevelopment_ingest.ingest_opendart_disclosures](../../services/source_geo/redevelopment_ingest.py#L339) → evidence.source_snapshots/evidence.contract_disclosures. source_id=opendart:contract-disclosures, record_key=receipt_no, attributes=parsed record. 신규 snapshot 적재 transaction에서 기존 observed snapshot을 superseded로 바꾸고 이력 유지. DB-L4의 derived_report_only OpenDART 16건은 원문 공시가 아니다.

[disclosure_comparison.RETAINED_CONTRACTS](../../services/review_ui/disclosure_comparison.py#L24) 직접 확인: snapshot status observed, classification termination 제외, COALESCE(is_latest_valid,true)로 누락 메타데이터를 조회상 허용. **조회 적격성은 자동 채택 적격성과 다르다.** #355의 최신 유효 설명을 그대로 strict true SQL로 오해하지 않는다. retained_project_contracts는 관계의 (edition,record_id)로 가져오고 relationship 상태를 반환. retained_reference_search는 project/party/receipt/source 문자열 필터, 최대 100행+truncated, reference-only 응답. /api/review/contract-disclosures?mode=retained의 기존 경로 활용. identity conflict/날짜/판본/범위/VAT/JV/금융 포함 여부를 검증한다.

[opendart.parse_disclosure](../../services/review_ui/opendart.py)의 보존 attributes에는 `disclosed_amount_krw,total_amount_krw,attributable_amount_krw,derived_total_amount_krw`(원 문자열), `participation_ratio`(0~1 비율), `contractor_share_evidence,vat_basis,contract_scope`가 있다. 검증된 전체액과 지분 금액을 구분한다. 지분 역산 총액은 derived이며 명시 전체액보다 근거 우선도가 낮다. `contract_start_date,contract_end_date,construction_duration_months,duration_basis`는 날짜·개월 및 원천 의미를 유지한다. `disclosure_date,contract_date,amendment_original_date,amendment_receipt_no`와 `public_disclosure_url,source_sha256,parser_version`을 보존한다. 서명 계약서 미확보, VAT/범위/지분 불명, 정정 선행 건 미확인은 별도 제약이다. 적재된 artifact의 `is_latest_valid`와 이전 snapshot superseded는 다른 수준의 이력이다.

#353→#355→#356의 파싱·매칭·최신 유효 및 운영 API 보고를 재사용. 405행 중 321 최신 유효라는 당시 결과를 최신 데이터 수로 확정하지 않는다. #356의 candidate 사용자 확인 가정과 #366/385의 검증된 직접 자동 초기화는 구별한다.

### 7.2 결정론 benchmark 및 초기 입력

[domain/finance/construction_benchmarks.py](../../domain/finance/construction_benchmarks.py), [consolidated_lookup_rules_v1.json](../../domain/finance/data/consolidated_lookup_rules_v1.json), [review_ui/construction_benchmarks.py](../../services/review_ui/construction_benchmarks.py) → recommend_for_session 및 기존 cost/duration 채택 경로. 직접 비용 근거, supported_benchmark, reference_only, insufficient_data 분류와 지역/세대수/총연면적/층수·계약 regime을 보존. KICT 2026-10 기준, VAT 별도, 지하 포함 총연면적 기준, 착공~사용승인 물리 기간을 유지. #365 연구는 미병합, #366/#385 실제 구현 병합. 별도 ML 학습 불필요.

[project_review.initialize_project_finance](../../services/review_ui/project_review.py#L702) 직접 확인: identity_conflict는 변경하지 않고 복사 request 사용. 기존 총액/단가가 있으면 비용 초기화 보존; 적격 직접 총액이면 p33_construction_total 및 budget.base_evidence.construction에 KRW/근거/VAT/판본/문서/기준일 기록, 기존 단가는 null, 의미 범위의 금융비 포함 여부를 임의 확정하지 않는다. 적격 단가 및 supported P50 fallback은 D1/D3와 #385의 후속 보고 참조. 자동 초기화는 기존 제품 경로이며 AX의 사용자 승인 이후 적용과 구분. 기간 추천은 비용과 독립. #408 #409 #410이 동일 근거 선별/초기화 경로를 새로 구현하지 않는다.

[select_best_construction_cost_evidence](../../domain/finance/construction_benchmarks.py)는 먼저 `select_direct_contracts_from_project`와 `select_direct_unit_rate_from_project`로 적격 후보를 정리한다. 외부 공시 자동 후보는 observed/disclosure_available, 명시 `is_latest_valid=true`, initial/corrected/amendment, 검증 관계와 출처를 요구한다. 총액은 양의 정수 원과 VAT included/excluded 및 전체 계약 또는 지분 역산 근거가 필요하다. 관계 후보는 unconfirmed로 반환된다. 검토 패킷의 reviewed/derived 총액은 별도 경로이며 최신 플래그 누락을 허용하되 명시 무효/종료/이전 판본을 제외한다. 단가는 검토된 원/평 또는 원/㎡ 관측과 기준일·URL을 요구하고 원/평에 0.3025를 곱해 원/㎡로 환산한다. 연면적 기준이 미상인 예비 단가와 명시 비호환 기준을 구분한다.

기존 입력을 우선 보존한다. 직접 총액과 단가가 함께 있으면 동일 URL·기준일의 총액을 우선하고, 한 쪽만 명시 정정이며 더 최신이면 그 근거를 선택한다. 그 외 해소되지 않은 충돌은 `unresolved_total_unit_rate_conflict`로 남기고 supported P50을 시도한다. 적격값이 없으면 unknown을 유지한다. 기간은 별도 직접 근거→supported P50을 적용하며 시작/종료월을 채우지 않는다. 수동 채택은 [construction_benchmarks.dispatch/build_cost_adoption_request/build_duration_adoption_request](../../services/review_ui/construction_benchmarks.py)의 명시 확인·revision·operation ID 및 재추천을 사용한다. `reference_only` benchmark는 사용자 확인으로 채택 가능한 경우가 있으나 자동 초기화 대상에서 제외된다.

## 8. 근거에서 계산 결과까지

| 입력 필요 | 먼저 조회/재사용 | 전달 및 의미 제한 |
| --- | --- | --- |
| 사업 유형/단계/지역 | catalog + inspect_project | Site/source binding; 관측과 법적 유형 구별 |
| 전체 세대수·면적 | 공식 고시/검토 패킷, 지역 근거, initialize_development_plan | DevelopmentPlan, C1; FAR 산입/총연면적/부지 범위 구별 |
| 일반분양·타입 배분 | 직접 공고/검토된 물량 및 #409 적격 비교 | products/allocations. 전체 세대수를 일반분양으로 사용 금지 |
| 분양가 | P32/geographic 시장 후보 및 공고 관측 | 개별 가격 행/원 단위와 사용자 가정 승인 |
| 공사비·기간 | 직접 관측, benchmark | 총액/단가 상호배타 및 기간 의미 보존 |
| 수납·지급 일정 | validated published_sale_schedule 및 기존 project_schedule, 승인된 지급 패턴 | 기존 수납 입력이 비어 있고 sale_start·모든 월이 시나리오 기간 안에 있으며 합계 10,000bps 및 general_sale_weights 검증을 통과할 때 연결. 누락은 unknown |
| 금융비용 | 실제 검증된 비용/명시 월별 이자·수수료, PF 금리 참고 | explicit_schedule, 금리만 바꿔 재무 결과를 생성하지 않음 |

inspect_project는 적격 관측을 initialize_development_plan 및 initialize_project_finance에 연결하고 source view/request를 반환. 사용자가 선택을 확인한 뒤 POST /api/review/sessions에서 source_snapshot과 site_id 재검사 후 workspace SessionStore에 등록. build_project → Pipeline → X1 session.calculate 및 C1/DEV1. 실제 계산/의미 안전성과 상태는 [D3](05_CALCULATION_ENGINES.md), 승인/command 및 stale/Undo는 [D2](02_API_CONTRACTS.md), [세션](06_SESSION_LIFECYCLE.md). 현재 Run의 지원 지표만 Risk/Fixed Stress/P33에 전달한다. 데이터 변경·활성화와 이미 계산된 기존 세션의 재결속은 별개이며 새 관측을 기준안에 조용히 덮어쓰지 않는다.

## 9. AX 이슈별 빠른 재사용 경로

| 이슈 | 우선 lineage | 확인해야 할 신규 공백 |
| --- | --- | --- |
| #407 공통 실행 | §2/5/6/7 read, §8 session/calc | typed registry/권한·예산·후보 preview 및 승인 orchestration |
| #408 데이터 보완 | §2/4/5/6/7 existing DB-first | 필요한 입력의 실제 적격 후보 및 근거 누락; 신규 외부 수집 제외(현재 queue) |
| #409 비교 | §2/3/5/7 | 목적별 코호트, 공고-사업지 결합 및 충분한 실제 공급 타입 표본 |
| #410 초기 개발안 | §2/3/4/5/7/8 | 부지 단독 시작의 추천 가능 범위, Legal RAG의 근거/가정 구분, C1 검산 |
| #411 자금수지 조정 | §5/6/7/8 | 지원 지표와 금리→금융비용의 실제 산식 연결, 변경된 일정의 검증 |
| #412 비판/민감도 | §4/5/6/7/8 | 근거의 누락/상충, 지원 변수 및 임계값 |
| #414 AX 화면 | §8 및 D2 | 실제 작업 진행·근거·승인·부분 실패/수동 경로 |

이는 D7 전의 탐색 표이며 이슈의 DoD나 확정 구현 범위를 바꾸지 않는다.

## 10. D5-B/D6-B 통합 검증 결과

검토 기준 main `207ad9ccf70a5b13681f79123785eeb4c3078219` (2026-12-10 KST). [스키마 §10](03_DB_SCHEMA.md#10-d5-b-검증-결과)과 같은 작업 결과다. §9는 D7의 이슈별 구현 지도를 작성할 때의 출발점이다.

| D6 | 공통 G | 확인·정정 및 남은 경계 |
| --- | --- | --- |
| L01 저장·판본 | G01/G07 | SOURCE_VERIFIED · §3~5 및 스키마 §7. 읽기 전용 확인으로 0008 및 active/previous·market manifest 기록 확보. 배포 프로세스 설정, 미활성 판본 전수는 UNVERIFIED. |
| L02 사업지/공식 근거 | G02/G03 | SOURCE_VERIFIED · §2. #247 DB 전용, #238/#307/#328 exact 역참조 및 과거 참고 경계 갱신. 이름·위치 후보는 검토 관계를 대체할 수 없다. |
| L03 시장 원천·단위 | G04 | SOURCE_VERIFIED · §5.1. 표준 공고→범용 납부 일정과 완전한 공급 이력은 MISSING. 고척4의 고정 사례는 §5.4. |
| L04 비교 결합 | G05 | SOURCE_VERIFIED · §5.3~5.5. 정비사업 ID→공고 일반 결속 MISSING, 전국 가용성 UNVERIFIED. #404 고척4 단일 사업과 신당10 미제공 사례 REPORTED_OPERATIONAL. |
| L05 PF·도급 | G06/G09 | SOURCE_VERIFIED · §6~8. 현행 PF 신규 채택 불가 및 PF/P33 역사 차이 CONFLICT/HISTORICAL. 도급 조회·수동·자동과 개별 eligibility 구분. |
| L06 공간·규제 | G08 | SOURCE_VERIFIED · §3~4. 쿼리·미해결 파티션·정상 빈 결과, 사업지/판본/해시 결속. 현재 전국 및 법적 포괄성은 UNVERIFIED. |
| L07 권한·기타 | G10 | 범위 제외 · 기존 X1 workspace와 Source & Geo reader 경계 사용. Business 상세·Vector DB의 운영 설정은 UNVERIFIED. |

기존 PR 및 연구의 전수 대사와 운영 표본은 [스키마 §8](03_DB_SCHEMA.md#8-기존-검증-결과-및-pr-근거-historical)의 당시 판본과 검증 수준을 유지한다. 추가 운영 조회는 [스키마 §7.2](03_DB_SCHEMA.md#72-운영-메타데이터-확인-2026-12-10-kst)의 읽기 전용 메타데이터에 한정했다.

## 11. PR #434 Market 비교자료 생산 범위

**운영 실측 (2026-12-11 KST).** 공고와 주택형을 각각 활성 Market 구성원 스냅샷으로 고정하고 원천 공고 복합키로 결합했다. 최초 회차의 확정 근거를 확보한 공고는 0건이었다. 회차 확인 전 관측에서는 물량 일치 공고 2,550건, 주택형 완비 공고 2,549건, 유효 주택형 13,133개가 확인됐다. [판본 및 지역별 집계](03_DB_SCHEMA.md#11-pr-434-market-공고주택형-운영-집계)

**비교자료 적격 조건.** 기존 출처·회차에서 최초 공급이 확인된 공고 중 관측 주택형이 하나 이상 있어야 한다. 모든 관측 주택형의 `general_units`, `special_units`가 0 이상의 정수이고 그 합계가 양수인 공고 `공급규모`와 같아야 한다. 주택형별 유효 조건은 양수 전용면적, 전용면적 이상인 공급면적, 양수 공급세대수, 양수 분양 최고가격(원)이다. 모든 관측 주택형이 유효할 때 공고를 완비로 집계하며, 일부 주택형만 유효한 물량 일치 공고에서는 개별 유효 주택형만 센다.

**향후 구현 범위.** 최초 회차 증거가 확보되면 이 경로로 지역별 관측 공고의 주택형 구성과 공고상 최고가격 비교자료를 계산할 수 있다. 사용 단위는 공고와 주택형이다. 정비사업 카탈로그에서 동일 사업지를 식별하는 JOIN은 §5.4의 별도 계약이며, 비교자료 생성과 개별 사업 귀속은 별도의 판단이다.

## 12. 일반분양 잔여 물량 추정 확장 연구

2026-12-11 KST V1/V2 및 NEW 01의 사용자 제공 운영 보고는 [03 §12](03_DB_SCHEMA.md#12-일반분양-물량-생산-후속-가용성-확인-2026-12-11-kst)에 기록했다. 기존 최초 공고 직접 관측 경로(§5.4, §11)는 유지한다. 정비닥터의 공개 공급계획 [통계](https://www.jbdoctor.com/zone-stats/supply) 및 [고척4 사례](https://www.jbdoctor.com/r/373)를 참고하여 **분양 전 사업의 계획 잔여 물량 추정**을 별도 연구 후보로 둔다. 공개 수치에서 역추론한 방식이며 외부 서비스 내부 구현을 검증한 것이 아니다.

- 직접 관측: 동일 사업 범위의 공식 일반분양 물량을 우선한다. 일반분양은 일반공급+특별공급이며 후속 잔여·재공급 물량을 더하지 않는다.
- 계획 추정 A: 전체 − 조합원 계획 배정 − 임대 − 기타 배정(보류지 등, 중복 차감 금지). 실제 배정 확보 시 인원 대리변수보다 우선.
- 대리 추정 B/C: 배정 세대수 부재 시 조합원 수 또는 토지등소유자 수를 명시적 가정으로 검토한다. 인원과 세대수는 서로 다른 지표다. 기타 배정 미확인 상태의 단순 잔여는 확정 일반분양으로 승격하지 않는다.
- 기존 지역 `raw_source` → 원천 헤더/단위/판본 검증 → 추가 필드 정규화 후보 → 기존 regional evidence/assumptions 및 C1 allocations 검토 → 사용자 확인·기존 세션 채택 경계 → C1/DEV1. **당시 제안 경로. 현재 구현과 차이는 §13 참조.** 새로운 계산 엔진을 전제하지 않는다. C1 집계 물량은 주택형별 가격·물량 또는 매출의 확보를 뜻하지 않는다. 기존 [C1 계약](05_CALCULATION_ENGINES.md#2-c1-개발-물량) 유지.

| 상태 | 연구 | 범위 |
| --- | --- | --- |
| 완료 | V1/V2 | 보존 API/활성 Market 교집합 1/749, 일반분양 비율 적격 2개 사업; 기존 결합 반복 금지 |
| 완료 | NEW 01 | 지역 1,689행 원천 필드 가용성; 경기 191행 추정 후보, 서울 415행 전체+임대 |
| 미착수 | NEW 02 | 서울 정보몽땅의 조합원/배정 자료 우선, 경기 온누리 등은 기존 미관측 필드만; 보류지·기타 배정 및 면적별 부족분 필요에 따라 소규모 확보 |
| 미착수 | NEW 03 | HUG 사업장별 분양이력의 동일 사업 전체/일반분양/조합원/임대 비교표본 및 범위 검증 |
| 미착수 | NEW 04 | 계획 배정·조합원 인원·토지등소유자 대리 방식의 산정 가능률, MAE/상대오차/편향; 동일 사업·범위·기준시점의 독립 정답과 비교 |

NEW 02~04는 후속 연구 계획이며 제품 구현/수집·적재 승인이 아니다. 기존 191행의 유효 산정률 및 오차는 미검증. 보류지 등 기타 배정 미확인을 0으로 처리하지 않으며 관측 0과 결측을 분리한다. 기존 회차 조건을 완화하거나 전국 대표 비율을 채택하는 정책 변경은 없다.

## 13. Standard 생산 → 전달 → 소비

| 생산 | 전달 | 소비 / 제한 |
| --- | --- | --- |
| P32 district 거래 및 reviewed initial supply | market.area_comparison (ax409-market-1) | #409/#427; 5㎡ 구간, 21년 이상/0~5년, 분포 최소 3건, 실제 종전 평가 아님 |
| 도급공시 및 retained supersession | construction_cost.contract_history (ax409-contract-history-1) | #427; 관계·VAT·금액기준 적격, 명목 증감과 범위 보정 분리 |
| 지역 동일 단계 raw_source | regional_planned_allocations → fill_regional_allocations | #410 C1/Finance; 전체−임대−계획 배정 또는 서울 공동주택 재건축 종전 가구수 조건부 잔여 |
| R8/DB legal_articles + 공간 관측 | retrieve → legal_constraints | #410 apply_legal_constraints → C1/Finance; #427 근거와 반영 결과 |
| 기존 Run/P33/Risk/X1, PF 참고 | economics.produce → diagnose | #411/412/#427; 금리/일정 적격 명시 입력, Macro 미연결 |
| 적격 기준/대안 경제 비교행 | association.association_burden | #413 → preliminary/adjust/diagnose/review; 금융비 제외 범위와 실제 분담금 구분 |
| 위 typed 결과 | review → Live Snapshot/report | #414/#428~430 후속 소비; 영속 보존 미검증 |

§12는 과거 연구. 지역 계획 배정 잔여와 서울 공동주택재건축의 종전 가구수(11열) 대리 잔여를 구현했다. 별도 적격 배정이 우선하며 동일 행 계획 전체와 명시 임대가 필요하다. 경기 유형 미분리 및 공간 대체 경로는 미지원. 실제 실행 미검증. 임대 관측 0/결측 구분, 행/단계/판본 혼합 금지. 사업지→공고 귀속 공백 유지. 대리 세대수를 실제 조합원 수로 사용하지 않는다.


## 한국은행 ECOS 전국 참고금리

[한국은행 ECOS Open API](https://ecos.bok.or.kr/api/)의 `StatisticItemList`에서 일별(`D`)·연 %(`연%`)를 확인한 뒤 `StatisticSearch` 응답을 [ecos_ingest.py](../../services/source_geo/ecos_ingest.py)에서 `macro.interest_rate_observations`와 `evidence.source_snapshots`에 적재한다. 두 지표의 적재는 단일 트랜잭션으로 처리한다. 스냅샷은 통계표·항목·주기별 날짜와 금리 쌍을 정렬해 해시하고, 키가 빠진 API 주소와 관측 건수를 기록한다. 같은 관측일의 값이 그대로면 건너뛰고, 정정된 값은 해당 응답의 스냅샷에 연결한다.

| 지표 | 통계표 / 항목 | 운영 초기 적재 | 관측 기간 |
| --- | --- | ---: | --- |
| 한국은행 기준금리 (`bok_base_rate`) | `722Y001` / `0101000` | 363건 | 2025-12-13 ~ 2026-12-10 |
| CD(91일) (`cd_91_day`) | `817Y002` / `010502000` | 244건 | 2025-12-15 ~ 2026-12-11 |

2026-12-12 KST에 요청한 초기 조회 범위는 2025-12-13~2026-12-12다. ECOS가 반환한 관측일만 저장한다. 두 지표는 공사계약 예비 사업성 검토용 전국 참고금리다. 사업별 약정 PF 금리는 별도 근거를 요구한다. AX 연계와 Standard 통합 검증은 후속 범위다.

운영자는 `SOURCE_GEO_POSTGRES_DSN`과 환경 또는 `.env`의 `ECOS_API_KEY`를 사용한다. 저장소 루트에서 `python -m services.source_geo.ecos_ingest --mode initial`은 최근 12개월, `--mode incremental`은 KST 당일을 포함한 최근 14일을 조회한다. 별도 환경 파일은 `--env-file`로 지정할 수 있다.

## 14. 공유 분양가 기준가 (Shared Sale Price Benchmark) 계보 및 정책

- **진입점**: [sale_price_benchmark.py](../../services/market_intelligence/sale_price_benchmark.py) (`resolve_project_sale_price_benchmarks`, `populate_sale_price_benchmarks`, `adopt_expanded_sale_price_benchmark`, `dispatch`)
- **우선순위 (L0–L5 단계적 폴백, 연구 근거: Draft PR #477)**:
  - **L0**: 기존 유효 사용자 입력·명시 P32 채택 가격 보존(`preserved`) 또는 선택 사업지의 검증된 최초 일반분양 공고 가격(`official_project_sale_notice`, `value_kind='observed'`)
  - **L1 (자동 채택)**: 동일 행정구(시군구)·최근 12개월·준공 0–5년·5㎡ 전용면적 구간의 면적 환산 거래 중위가(`comparable_new_apartment_transactions`, 거래 ≥ 3건 및 독립 단지 ≥ 3개 필수). L1 미충족 시 기존 동일 행정구·5㎡ 유사 최초 분양공고(`comparable_initial_sale_notices`, 독립 유사 사업 ≥ 3개) 경로를 유지한다.
  - **L2 (참고 전용)**: 준공 0–5년 · 10㎡ 전용면적 구간 (`comparable_expanded_area_transactions`, 거래 ≥ 3건 및 독립 단지 ≥ 3개)
  - **L3 (참고 전용)**: 준공 0–10년 · 5㎡ 전용면적 구간 (`comparable_expanded_age_transactions`, 거래 ≥ 3건 및 독립 단지 ≥ 3개)
  - **L4 (참고 전용)**: 준공 0–10년 · 15㎡ 전용면적 구간 (`comparable_expanded_age_area_transactions`, 거래 ≥ 3건 및 독립 단지 ≥ 3개)
  - **L5**: 미확인 (`unavailable` / `ineligible`, `price_krw=None` 유지, 0원 대체 금지)
- **단일 조회 및 경계 분리**:
  - `geographic.transaction_analysis(..., include_area_breakdown=True)`가 단일 행정구 거래 조회에서 L1 `area_price_breakdown`과 L2–L4 `progressive_cohorts`를 함께 집계한다. 상위 레벨이 적격이면 하위 레벨을 계산·적용하지 않는다.
  - **Finance 경계**: L1(및 공식·유사 최초 공고)만 자동 채택한다. L2–L4는 `sale_price_benchmarks.references`에만 저장하며, 사용자가 명시적으로 채택(`POST /sale-price-benchmarks/adopt`)할 때만 `eligibility_status='adopted_reference'`, `confirmation='explicit_user_adoption'`으로 시나리오에 반영된다(L1으로 재분류 금지).
  - **Risk 전용 임시 기준**: Risk 1D/2D 민감도 분석에서 사용자가 확장 참고 분양가 적용(`use_expanded_sale_references=True`)을 명시 선택하면, 서버는 분리된 임시 `Pipeline` 기준선(`prepare_expanded_reference_baseline`)에서만 미입력 행을 채워 계산하며 Finance 시나리오·계산 결과·저장본·AX 기준선을 변경하지 않는다.
  - **Spatial / AX**: Spatial은 적용가와 미적용 `참고 분양가`를 구분 표시하며, AX `preliminary_workflow`는 L2–L4를 `sale_price_reference_alternatives`(`applied_to_baseline=False`)로만 제시한다.
- **워크스페이스 데이터 흐름**:
  `Atlas 사업지·행정구` → `Spatial 개발안(주택형·전용면적·세대수)` → `Session._edited` / `initialize_project_finance` → `sale_price_benchmark` → `scenario.price_rows` + `sale_price_benchmarks` → `C1/DEV1 calculate` → `Finance (HousingPrices)` → `Risk (1D/2D 민감도)` → `AX (preliminary_workflow / standard_economics.review_baseline)`
- **출처 분리 및 무효화**:
  - 자동 기준가는 `request['sale_price_benchmarks']`에 서버 소유로 저장하며, 명시 사용자 승인 채택(`p32_price_adoptions`)과 분리한다.
  - 일부 행이라도 시장 기반 가정이면 행별 공식 출처는 보존하되 총 분양수입(`budget.base_evidence.general_sale`)은 `assumed`로 분류한다(`sync_general_sale_evidence`).
  - 거래·공고 관측 시점이 개발안 기준일(`plan.reference_date`) 이후를 포함하면 자동 채택하지 않는다(`market_period_after_reference_date`).
  - 주택형 `private_m2` 변경 시 해당 행의 자동 기준가만 무효화·재해석하고, 세대수·공사비 변경 시 기존 단가와 출처를 보존하며, 복수 층 행은 `row_id`/`floor` 구조를 유지한 채 `uniform_across_floors=True`로 표시한다.
  - 거래·유사공고·공식공고 판본 변경 시 자동 기준가를 `stale`로 식별하며, `/sale-price-benchmarks/refresh`는 대체 근거 부재 시 기존 값을 명시적 `stale_assumption`으로 보존하고 변경이 없으면 무효화 없이 no-op 반환한다. 저장본 복원(`restore`) 시에도 `verify_applied_benchmark`로 재검증하며 실패 시 `unverified_restored` 시장 가정으로 유지한다.
