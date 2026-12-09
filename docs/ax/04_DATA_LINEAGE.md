# AX 기술 지식 기반 — 04 데이터 생산·결합·소비 지도

- D6-A 초안. 기준 main `ede86669482df465635547242f914d2cee3561ae` (2026-12-09 KST).
- 목적: 기존 데이터와 실행 경로로 AX 업무를 구성할 수 있도록 생산자→저장→판본→결합→조회→채택→계산을 연결한다. 신규 수집기/조인/제품 기능의 구현이 아니다.
- 근거 수준은 [D5 스키마 §1](03_DB_SCHEMA.md)과 동일. D6에서 직접 본 함수 본문/SQL은 SOURCE_VERIFIED, 기존 코드 조사 및 D1~D5의 원본 검토는 해당 문서 참조, 과거 PR의 실제 운영 및 격리 검증은 REPORTED_OPERATIONAL/REPORTED_TEST로 구분한다. PR별 수치·한계·병합 SHA는 [D5 §8](03_DB_SCHEMA.md#8-기존-검증-결과-및-pr-근거-historical)에 모아 두었다.
- 실제 운영 DB/API 호출, 기존 연구/시험 재실행, 전체 함수/JSON schema/DDL의 완전한 대조는 하지 않았다. G01~G10 잔여 항목은 D5-B와 D6-B의 공통 확인 대상으로 삼는다.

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
| 검토 | [project_review.inspect_project](../../services/review_ui/project_review.py#L130), [build_project](../../services/review_ui/project_review.py#L980); POST /api/review/sessions |

SOURCE_VERIFIED(대표 함수 본문): inspect_project는 지역 ID의 exact edition을 읽고 검토된 canonical alias가 있으면 canonical 사업을 inspect한 후 지역 근거를 부가한다. canonical site/saved snapshot을 지역 행으로 바꾸지 않는다. 일반 DB 모드는 project_evidence를, 명시 파일 모드는 atlas_catalog.lookup을 사용한다. 상세 결속이 없으면 catalog_only request, site version digest 및 원천 출처를 유지한다. identity_conflict면 고시/관측/계약/공식 상세를 제거하고 catalog_only로 낮춘다. basic_information, assessment_binding, regulatory_evidence.binding은 서로 다른 계약이다.

전국 공급 예정 세대수가 양의 정수이고 기존 상세 request가 없는 경우 등 코드 조건에 따라 total_units를 초기화한다. 이는 사업 전체 계획 물량 관측이며 일반분양 세대수나 주택형 구성/매출/법적 허용량이 아니다. 지역 입력은 별도 regional_assumptions/채택 계약을 사용한다. 검토 세션 생성은 실제 source_snapshot/site_id를 재검사하며 불일치 409; 자료 조회 실패 503. build_project는 site/version/snapshot과 plan을 mapping하고 project_screening으로 기존 Pipeline을 만들며 법적 rule OFF를 유지한다.

기존 검증: #288 D/E, #338~340, #363. 전국 1,566개 초기화(운영 행 기반 루프, 전수 HTTP 아님), 격리 지역 1,689 및 대표점 1,269, 운영 검토 별칭 제외 3,250. D5 §8 참조. G02/G03: 현재 상세 관계별 JSON·key 및 대표점 경로 보완. #408/#409는 신규 사업지 식별 엔진 대신 이 경로를 재사용한다.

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

검증: #216 원본/DB 대사, 서울·경기 공간 9,104,418행, 실제 대표 GiST; #345 전국 SGIS 및 세종 건물 판본 적용 보고. 현재 전국 지역별 활성 범위는 G07, 세부 선택/거리/좌표 경로는 G03/G08. 지역 원천 ZIP 부족/DB 용량 제한은 기존 보고를 보존하고 재수집하지 않는다.

## 4. 계획 도형·인가·법적 근거 → Screening

### 4.1 계획 도형

VWorld 4개 layer: LT_C_UQ111 용도지역, LT_C_UQ121 경관지구, LT_C_UQ123 고도지구, LT_C_UPISUQ161 지구단위계획.

- 생산: [DB-L6](../../services/source_geo/DB_L6_PLANNING.md)의 run_vworld_iap, acquire_vworld_planning 및 recover_vworld_planning.sql. SGIS 기준 격자·파티션·체크포인트를 보존. 과거 KLIP/UPIS attribute-only는 별도이며 geom 없음.
- 저장: geo.planning_zones(snapshot_id,source_key); attributes.layer/properties, geometry/status. evidence.source_records의 planning_partition 및 planning_partition_resolution; resolution record_key='resolution:' + partition record_key.
- 검증/활성: [planning_editions.validate/activate/rollback](../../services/source_geo/planning_editions.py), scope=planning. 미검증·범위 위반·충돌 판본은 전환하지 않으며 이전 활성 유지. 기준 행정경계 판본도 근거에 포함.
- 소비(SOURCE_VERIFIED): [planning_postgres.query](../../services/review_ui/planning_postgres.py#L65)는 repeatable read read-only로 활성 계획 판본과 같은 transaction의 자료를 읽고 명시 (parcel_edition,pnu) 또는 입력 4326 geometry를 5186으로 변환. 기준 행정경계의 ST_Covers 및 파티션 미해결을 확인. 원본/기술 복구 status는 vworld_spatial_unverified / vworld_spatial_repaired_reference. 지도 표시용 map_geometry_rows는 zoom별 simplify/clip, 4326 반환, 용도지역 grouping. 일반 LIMIT 500, map LIMIT 2000 및 지도 geometry bytes 제한. 지도 timeout 5초. 법률 판정에 간소화된 geometry를 쓰지 않는다.
- API: /api/atlas/planning 및 필지별 계획 교차. partial/feature_limit/미확인/정상 빈 결과를 구분하고 지도에서 서로 다른 판본을 혼합하지 않는다. 4개 레이어가 NED의 전체 지정·저촉 범위를 대체하지 못한다.

#267 운영 0006/활성 판본 및 대표 조회, #363 운영 사업지별 교차, #345 전국 수집 후보 미완 보고. 전국 활성화 여부는 G07. 정확한 partition payload 및 최신 상세 status/제한은 G08.

### 4.2 고시/BuildingHUB/규제 근거

R2/R8 검토 패킷·공식 고시·법령·BuildingHUB 기록 → evidence.source_snapshots/source_records/legal_articles/official_notices/building_registry 및 geo.spatial_references/site_parcel_memberships → 검토된 catalog identity 및 날짜/문서/판본/면적 의미 결속 → [project_review.inspect_project](../../services/review_ui/project_review.py) → [project_regulatory.spatial_regulatory_evidence](../../services/review_ui/project_regulatory.py), [project_screening.notice_observations/project_screening](../../services/review_ui/project_screening.py), [project_regulatory_evaluation.evaluate_project_regulations](../../services/review_ui/project_regulatory_evaluation.py) → B1/B2/Screening evidence.

원천 적재 진입점: ingest.insert_small, [redevelopment_ingest.store_project](../../services/source_geo/redevelopment_ingest.py#L173), DB-L5-B 및 [DB-L5](../../services/source_geo/DB_L5.md)의 해시 고정 패킷. 실제 공식 site ID/판본 결속이 있는 경우만 해당 근거를 쓰며 대표 필지·부분 조서·동일 위치 HUB를 전체 사업으로 바꾸지 않는다. inspect_project에서 regulatory_binding(source) 및 evidence_digest를 보존. 고시의 면적/비율은 동일 판본·정의일 때만 수치 비교; R2/R8의 법적 경계는 [07](07_RESEARCH_INVENTORY.md) 및 [08](08_CAPABILITY_LIMITS.md). #363에서 3,250 운영 사업 결속 및 규제 근거별 수치가 이미 보고됐다. Rule OFF, needs_expert, 법적 상한 null, 전체 사업 필지/사업 전역 용도지역 확인 0이라는 당시 범위를 유지. #410 Legal RAG는 출처 검색/추천까지이고 현재 법령 적용 판정이나 승인 자동화를 뜻하지 않는다.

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

regional_unsold는 별도 market 테이블/보존 관측이며 현재 위 6개 member의 필수 구성원이 아님. 원천 거래의 dealAmount 만원과 price_krw 원, exclusive_m2와 공급면적의 구분은 D5/DB-L4 계약. JSON normalized의 정확한 가격·면적/물량 단위는 G04의 추가 확인 대상.

거래 capture의 page_evidence는 source_records.record_key='page:'+district:month:page, payload={district,contract_month,page,row_count,total_count,response_sha256,retrieved_at,endpoint,outcome}. 신규 원천 manifest와 범위 preflight, 해시 대사 및 배치 체크포인트는 DB-L4 참조. 적재는 공개 필드가 같은 행도 삭제하지 않는다.

[market_supply.ingest/validate](../../services/source_geo/market_supply.py): 현행 supplement artifact는 {file_edition,api_capture}. 정확한 공고 번호 필터·한 페이지·한 관측 및 200/해시를 검증하며 원본 파일에 이미 같은 공고가 있으면 거절. 기존 공급 행을 새 bundle snapshot으로 복제하고 신규 한 행을 API provenance와 추가, 전체 keyed record 대조. 이는 범용 자동 공고 수집기가 아니다.

### 5.2 판본 선택 (SOURCE_VERIFIED)

_market은 artifact에 정확히 members, counts, districts, district_months를 요구. 6개 member key 및 observed source_id:sha256, 각 테이블 행 수, 성공/empty 거래 페이지의 구·월, 공고와 주택형/경쟁률 키 관계를 검증한다. reviewed_transactions capture의 metadata.pages/rows/district_months도 확인. 미검증 member/누락/공고 불일치 시 bundle validation 거절. market scope의 activation은 별도다.

[geographic.query](../../services/market_intelligence/geographic.py#L442)는 PostgreSQL mode의 repeatable read read-only, 활성 market의 validation.members를 읽어 각 raw 판본을 선택. 활성 미설정이면 기존 고정 SOURCES, 설정됐는데 member가 누락되면 market_edition_incomplete. 선택 필지의 실제 edition/hash 및 source member/기간/필터/지역/context는 sample_version digest에 사용된다. P32 reviewed snapshot 별도 선택 및 최신 활성 여부는 G07.

### 5.3 거래→지적→단지→가격 통계 (SOURCE_VERIFIED)

[geographic.transaction_analysis](../../services/market_intelligence/geographic.py#L233):
1. apartment 및 지원 공간 context, 구·월 수집 증거를 확인. 기간은 선택 원천의 마지막 성공 월 기준(현재 날짜로 무조건 대체하지 않음).
2. 선택 transaction edition, 지역/기간/면적/거래유형 필터로 SQL 조회.
3. 공개행 식별 불가능 그룹은 통계에서 그룹 전체 제외하고 indistinguishable_rows를 기록. DB 원천 행 보존과 분석 표본 제외는 별개.
4. lot_pnu(raw)→선택 parcel edition의 PNU/대체 PNU 검증 경로→거리 계산. 반경 조회에서 미연결/반경 밖 행 제외. 행의 원천 PNU와 location_pnu가 다르면 구분해 기록.
5. [complex_metadata](../../services/market_intelligence/geographic.py#L210)는 선택 REB 판본의 observed 아파트(원천 단지종류='1') PNU/alias/부번 후보를 조회한다. 정규화 단지명·도로명·사용승인연도 및 match_complex로 후보 대조. REB ID↔MOLIT apt_seq가 관측 집합에서 일대일이 아니면 REB 결속 해제. 거래 apt_seq 그룹은 그대로 사용.
6. 단지 포함/제외 필터와 가격/전용㎡ 통계. 구·월 불완전/미연결/중복 제외→partial, 단지 소표본→sparse, 정상 빈 결과와 unsupported/unavailable 구분. 거래 기반 가격은 신축 분양 공식가 아님.

#288 G 및 P32의 보존 표본, #345 거래 확장 적용은 D5 §8/07 참고. #409 유사사례는 이 표본과 근거/한계를 소비. 별도 시장 조회나 예측 모델을 재구축하지 않는다.

### 5.4 공급 공고→주택형·경쟁률·입주 (SOURCE_VERIFIED)

[geographic.regional_observations](../../services/market_intelligence/geographic.py#L348)는 선택 supply/occupancy edition의 주소(공급위치/주소)와 지역 패턴, 날짜 조건으로 조회한다. 불완전한 지역 capture는 partial 또는 no_matching_observations. 공급 공고의 (house_manage_no,pblanc_no) 키로 선택 member snapshot의 주택형 및 경쟁률 attributes.normalized를 연결하여 models/competition을 반환. 입주 예정은 별도 행·예정월·주소·세대수. 공간 context가 있으면 resolve_regional_addresses/annotate_regional을 통해 거리 등 참조를 붙인다.

**공고→주택형의 관계는 실제 구현되어 있지만, 위 지역/공간 공고 검색은 특정 정비사업 ID와의 공식 결합이 아니다.** #410에서 신축 타입 구성·세대배분을 추천할 때 실제 정비사업의 적격 비교 사례를 확보할 수 있는지 G05로 남긴다. 공급/잔여/재공급 구분, 공고 총 공급과 사업 전체 물량, 전용/공급 면적·가격 기준은 G04의 정규화 계약 대조 필요.

### 5.5 제품 소비 및 채택

GET /api/p32/geographic-market 및 /api/p32/market-evidence는 별개 근거 계약. [market_intelligence/http.py](../../services/market_intelligence/http.py), [adoption.py](../../services/market_intelligence/adoption.py), [geographic_adoption.py](../../services/market_intelligence/geographic_adoption.py) 및 D2 참조. 선택된 주택형/시나리오 행, 근거·표본 판본·현재 revision/event에 맞춘 preview/apply만 사용. 과거 P32 파일/해시 승인과 현재 geographic 후보의 승인 계약을 섞지 않는다. 사용자에게 비교 데이터/가정으로 제시하고 모델이 실제 분양가를 단정하거나 입력을 직접 변경하지 않는다.

## 6. PF 공시 → 관측·시설·후보 → 금리 근거

| 단계 | 데이터/기능 및 경로 |
| --- | --- |
| 원천/파싱 | 보존 R10 연구 및 기존 OpenDART 원문 수집/파서, [PF_EVIDENCE](../../services/source_geo/PF_EVIDENCE.md); pf_ingest.retained_batches/original_batch |
| 저장(SOURCE_VERIFIED) | [pf_ingest.ingest](../../services/source_geo/pf_ingest.py#L330): source_id=pf:<track>:<receipt>, snapshot_id=source_id:sha, disclosure, 시설 identity, 관측 원본 payload, site link, 선택적 사건/시설 관계. 같은 키 변경 충돌은 immutable 거절 |
| 관측 키 | observation_id=key(snapshot_id,field,parser_version,source_row_id,source_location,record_line,column,table,as_of_date,event_date,period,parse_issue의 reasons); site link ID도 관측·site·status·evidence 결속. 시설 없는 관측도 가능 |
| 결합 | bind_site, site_identity.pf_official_links, batch_identification 후보. 후보/지원/공식 확인 분리; 원문 위치·차주·관할/공식 사업지 관계 검증 |
| 읽기 | /api/pf/search, /api/pf/sites/{id}/candidates 및 시설/공시 상세; [pf_evidence.py](../../services/review_ui/pf_evidence.py) |
| 채택(SOURCE_VERIFIED) | [pf_adoption.lookup/TARGETS](../../services/review_ui/pf_adoption.py): observation_id 및 verified site link의 official/catalog link 검증, identity 충돌 보호; 현재 TARGETS={'interest_rate'}. pf_validation.assess 및 D2 preview/apply 사용 |

#288 I 운영 PF 3,420 관측/99 시설/70 공시와 누락/상충, 공식 사업별 채택 가능 0 보고. 과거 격리 reference 적격률과 현재 금리만 지원하는 계약은 다르다. 명목 차주/시설명·관측 소멸을 사업별 실제 잔액/차환/상환의 증명으로 사용하지 않는다. #408은 기존 검색 우선. #411에서 금리 가정을 채택해도 명시 이자 비용이 자동 변하는 것은 아니다. 검증된 잔액·기간에 대한 신규 이자 계산 연결이 필요하며 전체 PF 모델 복원은 범위 밖. G06/G09의 필드·정보 기준일 및 최신 채택 적격성 검토에 집중한다.

## 7. 도급공시 및 공사비·기간 → Finance

### 7.1 도급공시 원천 및 읽기

DART/KIND 단일판매·공급계약 등 → [opendart.py](../../services/review_ui/opendart.py) 파서 및 보존 결과 → [redevelopment_ingest.ingest_opendart_disclosures](../../services/source_geo/redevelopment_ingest.py#L339) → evidence.source_snapshots/evidence.contract_disclosures. source_id=opendart:contract-disclosures, record_key=receipt_no, attributes=parsed record. 신규 snapshot 적재 transaction에서 기존 observed snapshot을 superseded로 바꾸고 이력 유지. DB-L4의 derived_report_only OpenDART 16건은 원문 공시가 아니다.

[disclosure_comparison.RETAINED_CONTRACTS](../../services/review_ui/disclosure_comparison.py#L24) 직접 확인: snapshot status observed, classification termination 제외, COALESCE(is_latest_valid,true)로 누락 메타데이터를 조회상 허용. **조회 적격성은 자동 채택 적격성과 다르다.** #355의 최신 유효 설명을 그대로 strict true SQL로 오해하지 않는다. retained_project_contracts는 관계의 (edition,record_id)로 가져오고 relationship 상태를 반환. retained_reference_search는 project/party/receipt/source 문자열 필터, 최대 100행+truncated, reference-only 응답. /api/review/contract-disclosures?mode=retained의 기존 경로 활용. identity conflict/날짜/판본/범위/VAT/JV/금융 포함 여부를 검증한다.

#353→#355→#356의 파싱·매칭·최신 유효 및 운영 API 보고를 재사용. 405행 중 321 최신 유효라는 당시 결과를 최신 데이터 수로 확정하지 않는다. #356의 candidate 사용자 확인 가정과 #366/385의 검증된 직접 자동 초기화는 구별한다.

### 7.2 결정론 benchmark 및 초기 입력

[domain/finance/construction_benchmarks.py](../../domain/finance/construction_benchmarks.py), [consolidated_lookup_rules_v1.json](../../domain/finance/data/consolidated_lookup_rules_v1.json), [review_ui/construction_benchmarks.py](../../services/review_ui/construction_benchmarks.py) → recommend_for_session 및 기존 cost/duration 채택 경로. 직접 비용 근거, supported_benchmark, reference_only, insufficient_data 분류와 지역/세대수/총연면적/층수·계약 regime을 보존. KICT 2026-10 기준, VAT 별도, 지하 포함 총연면적 기준, 착공~사용승인 물리 기간을 유지. #365 연구는 미병합, #366/#385 실제 구현 병합. 별도 ML 학습 불필요.

[project_review.initialize_project_finance](../../services/review_ui/project_review.py#L694) 직접 확인: identity_conflict는 변경하지 않고 복사 request 사용. 기존 총액/단가가 있으면 비용 초기화 보존; 적격 직접 총액이면 p33_construction_total 및 budget.base_evidence.construction에 KRW/근거/VAT/판본/문서/기준일 기록, 기존 단가는 null, 의미 범위의 금융비 포함 여부를 임의 확정하지 않는다. 적격 단가 및 supported P50 fallback은 D1/D3와 #385의 후속 보고 참조. 자동 초기화는 기존 제품 경로이며 AX의 사용자 승인 이후 적용과 구분. 기간 추천은 비용과 독립. #408 #409 #410이 동일 근거 선별/초기화 경로를 새로 구현하지 않는다. G06/G09에서 최신 직접 관측 eligibility, 단가 환산, 선택자 및 기간/스케줄의 구체적 필드만 대조.

## 8. 근거에서 계산 결과까지

| 입력 필요 | 먼저 조회/재사용 | 전달 및 의미 제한 |
| --- | --- | --- |
| 사업 유형/단계/지역 | catalog + inspect_project | Site/source binding; 관측과 법적 유형 구별 |
| 전체 세대수·면적 | 공식 고시/검토 패킷, 지역 근거, initialize_development_plan | DevelopmentPlan, C1; FAR 산입/총연면적/부지 범위 구별 |
| 일반분양·타입 배분 | 직접 공고/검토된 물량 및 #409 적격 비교 | products/allocations. 전체 세대수를 일반분양으로 사용 금지 |
| 분양가 | P32/geographic 시장 후보 및 공고 관측 | 개별 가격 행/원 단위와 사용자 가정 승인 |
| 공사비·기간 | 직접 관측, benchmark | 총액/단가 상호배타 및 기간 의미 보존 |
| 수납·지급 일정 | validated published_sale_schedule 및 기존 project_schedule, 승인된 지급 패턴 | 완전한 기간/합계 검증, 누락을 0으로 치환 금지 |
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

## 10. D5-B/D6-B 통합 검증 인계

D5 §10 G01~G10를 공통 backlog로 사용한다. 아래 L 번호는 별도 중복 과업이 아니라 동일 G 항목의 D6 소비 경로를 가리킨다. Codex는 먼저 현재 main의 관련 변경분과 아래 직접 확인한 source를 읽고 **이미 확보한 물리 스키마·원천 적재·전수 대사/PR 검증은 반복하지 않는다.**

| D6 공백 | 공통 G | 이번에 추가 확인 / 잔여 |
| --- | --- | --- |
| L01 저장·판본 | G01/G07 | market 6 member와 manifest key, geographic의 Active/legacy 선택 확인; 운영 적용/행정경계 및 P32 별도 선택은 미검증 |
| L02 사업지/공식 근거 | G02/G03 | inspect_project canonical/identity-conflict/assessment 및 세션 결속 확인; 관계별 source_key/JSON/대표점 전체 경로 미검증 |
| L03 시장 원천·단위 | G04 | generated의 JSON 구조와 raw→normalizer 진입점 확인; normalized 세부 단위/필수값·회차/납부 일정 추가 확인 |
| L04 비교 결합 | G05 | 거래→PNU→REB 일대일 검사 및 공고→주택형/경쟁률 SQL 확인; match_complex 세부 조건 및 실제 정비사업↔공고 공식 결합/표본 미검증 |
| L05 PF·도급 | G06/G09 | pf_ingest 관측 키, retained SQL의 null 최신 유효 허용, PF 금리-only 확인; 최신 자동/수동 eligibility 및 JSON 값·단위·시점·관계 검증 |
| L06 공간·규제 | G08 | planning query의 5186/4326, status/partial 경계·한도 일부 확인; 실제 partition/공간 쿼리·규제 binding의 세부 검증 |
| L07 권한·기타 | G10 | Management/Vector는 AX 범위에서 실제 필요한 연결만 검증. 불필요하면 제외 기록 |

통합 완료 조건: 03/04 문서에서 동일 G/L 항목을 근거 경로 및 최신 commit으로 연결하여 확인/정정/미확인(이유)/범위 제외를 구분. D7에서 바로 재사용 가능한 정확한 함수/키/필드·단위·예외를 남긴다. 운영 DB 조회는 기존 자료/코드로 해결되지 않는 실제 활성/메타데이터 또는 대표 표본 확인에만 승인된 read-only로 제한한다. 제품 코드, migration, 수집/적재, 활성화, 전수 검증 및 불필요한 원문 복사는 제외. 미확인인 실제 정비사업-공급 연결을 새 기능으로 구현하거나 없는 데이터를 채우지 않는다.

D6-A 직접 확인 주요 코드: ingest, market_ingest, market_supply, edition_validation, geographic, batch_identification, pf_ingest, pf_adoption, redevelopment_ingest, disclosure_comparison, project_review, planning_postgres, server. 일부는 함수 위치/SQL 목록만 확인했고 위에 직접 검토 범위를 표시했다. 나머지는 D1~D5의 검증 범위 및 PR 보고에 기반한 탐색 경로다. 실제 운영 DB 및 테스트 재실행은 미수행. 다음은 통합 Codex 검증이며 D7은 검증 이후 Chat에서 진행한다.
