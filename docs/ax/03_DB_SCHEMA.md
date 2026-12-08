# AX 기술 지식 기반 — 03 DB 스키마 및 결합 구조

- D5-A 초안 및 PR 보고 보강 완료. 검토 기준 main `e959cb21ef21392fab0289f7941709c7ed573f41` (2026-12-09 KST).
- 목적: AX 작업자가 기존 저장 구조 및 결합 키를 찾아 재사용하도록 한다. DDL/문서에서 확인한 정보와 Codex의 보완 범위를 분리한다.
- 범위: Source & Geo 중심 마이그레이션 0001~0008 원문, 대표 읽기 코드 및 DB-L2(README)/L3/L4/L5/L6·연구 기록. Business DB는 AX 권한 경계를 위한 일부 DDL만 포함. 운영 DB에 접속하지 않았으며 실제 적용된 migration, 활성 판본, 권한, 통계 및 실행 성능을 보증하지 않는다.
- 기존 [기능](01_FUNCTION_MAP.md), [API](02_API_CONTRACTS.md), [연구](07_RESEARCH_INVENTORY.md), [한계](08_CAPABILITY_LIMITS.md)와 함께 읽는다. 실제 최신 migration/코드/운영 검증이 우선한다.

## 1. 검증 상태 및 표기

| 상태 | 의미 |
| --- | --- |
| SOURCE_VERIFIED | 고정 commit의 DDL 또는 코드에서 직접 확인. 운영 DB 실측 아님 |
| HISTORICAL | 날짜와 범위가 있는 과거 연구/적재/운영 보고 |
| REPORTED_OPERATIONAL | 기존 PR의 실제 운영 DB/역할/API 검증 보고(당시 결과, 독립 재실행 아님) |
| REPORTED_TEST | 기존 PR의 격리 DB·보존본·합성·로컬 검증 보고(당시 결과) |
| UNVERIFIED | 문서, 후보 또는 기존 계약은 있으나 해당 구현/운영과의 대조 미완료 |
| CONFLICT | 서로 다른 계약/관측이 확인됨. 날짜·의미를 구분하여 실제 영향 검증 필요 |
| MISSING | 필요한 정보가 아직 확보되지 않음 |

아래 §3~7의 DDL 표는 SOURCE_VERIFIED(물리적 선언 기준), §8의 수치는 HISTORICAL이며 REPORTED_OPERATIONAL/REPORTED_TEST로 근거 수준을 구분한다. text는 문자열, int/bigint는 PostgreSQL integer/bigint, numeric은 정밀수, jsonb는 PostgreSQL JSONB. PK는 복합키 순서대로 표기한다. PK 필드는 별도 표시 없이 NOT NULL이다. 나머지 nullable/default/check/index의 완전한 목록은 원본 DDL이 권위이며 아래 표는 핵심 컬럼 요약이다. 논리적 결합을 실제 FK라고 표기하지 않는다.

## 2. DB와 서비스 경계

| 대상 | 확인된 범위 | 상태 |
| --- | --- | --- |
| Source & Geo DB (source_geo) | evidence, catalog, geo, market, pf; 사업지·공간·공시·시장 원천 | SOURCE_VERIFIED |
| Business DB | management의 프로젝트·기준안·forecast·실적 등. workspace RLS | SOURCE_VERIFIED(§9의 부분 DDL) |
| Vector DB | 기존 DB-L2~L5 작업 대상 제외. 실제 스키마/활성 여부 확인하지 않음 | UNVERIFIED |
| X1 Review session | 서버 프로세스 내 SessionStore/Pipeline; Source & Geo 테이블에 세션을 저장한다고 가정하지 않음 | SOURCE_VERIFIED(D2) |
| 개발 fixture / 원본 파일 | 명시적 파일 모드 및 검토된 원천 자료; DB 장애 시 임의 파일 fallback 금지 | HISTORICAL(DB-L5) / 최신 분기별 재검증 필요 |

운영 앱의 Source & Geo 읽기 역할은 기존 문서상 peak_source_geo_reader. 유지보수 적재/활성화는 별도 역할. 실제 권한은 미검증. AX는 인증된 기존 service를 사용하고 DSN/키/임의 SQL 실행 권한을 모델에 부여하지 않는다.

## 3. Evidence 및 Catalog (0001)

원문: [0001_source_geo.sql](../../services/source_geo/migrations/0001_source_geo.sql).

| 테이블 | PK | 핵심 컬럼 / 제약 |
| --- | --- | --- |
| evidence.schema_migrations | version text | applied_at timestamptz NOT NULL default now |
| evidence.source_snapshots | snapshot_id text | source_id text, sha256 text(64 hex), status text, metadata jsonb NOT NULL; reference_date date/acquired_at timestamptz nullable; UNIQUE(source_id,sha256) |
| evidence.source_records | snapshot_id, record_key (text) | source_identifier text nullable, status text, payload jsonb NOT NULL |
| evidence.legal_articles | snapshot_id,document_id,version_id,article_id (text) | effective_date date nullable, body_xml text, status text, attributes jsonb NOT NULL |
| evidence.official_notices | snapshot_id,notice_key (text) | authority,notice_id text, publication_date date nullable; status text, attributes jsonb NOT NULL |
| evidence.contract_disclosures | snapshot_id,record_key (text) | receipt_no,issuer,project_name text, publication_date date nullable; status text,attributes jsonb NOT NULL |
| evidence.building_registry | snapshot_id,operation,record_id (text) | pnu text nullable(19자리), status text, attributes jsonb NOT NULL |
| catalog.redevelopment_projects | snapshot_id text, source_row int (>0) | province,district,project_name,stage,project_type text nullable; planned_households int nullable(≥0); status text,attributes jsonb NOT NULL; index(province,district,project_name) |
| catalog.site_identity_links | snapshot_id,site_key,source_key (text) | relation_status text, attributes jsonb NOT NULL |

0001은 위 테이블 간 snapshot_id 등에 FK를 선언하지 않는다. 같은 스냅샷·관계 유형의 논리 결합과 애플리케이션 무결성 검증을 사용한다. source_snapshots는 출처/해시/취득·기준 시점, source_records는 원천 레코드/검토 패킷 보관이다. record_key의 형식은 source별로 다르다.

### 3.1 실제 카탈로그 결합 경로 (SOURCE_VERIFIED, 코드 일부)

- [source_geo_postgres.catalog_snapshot](../../services/review_ui/source_geo_postgres.py#L339): scope=catalog 또는 catalog:regional, 선택 Active/Exact; 보존 R6 legacy 판본의 명시적 호환 경로 존재. 전국 legacy snapshot은 molit:15160169:<sha256>.
- [regional_catalog.ingest_regional_catalog](../../services/source_geo/regional_catalog.py#L84): SOURCE_ID=urf:regional-catalog, SCOPE=catalog:regional; snapshot_id=source_id:sha256. 카탈로그 source_row는 2부터, source_records.record_key=regional:<ordinal>, source_identifier=record_id, payload=정규화 레코드. 카탈로그 attributes에 원천 필드 저장, regional planned_households 컬럼은 이 INSERT에서 생략됨. 공급/세대수는 payload의 정확한 의미를 검증하여 소비해야 한다. aliases는 snapshot metadata에 존재한다.
- [site_identity.resolve_sites](../../services/source_geo/site_identity.py#L102), reviewed_catalog_links, reviewed_site_backlinks, pf_official_links: catalog.site_identity_links의 snapshot_id/source_key 및 relation_status와 attributes를 사용. source_key의 종류/형식은 관계별로 구분 필요.
- [redevelopment_ingest.store_project](../../services/source_geo/redevelopment_ingest.py#L173): 검토된 카탈로그 행과 site_id/official_project_id를 결속, 별도 evidence snapshot의 source_records/official_notices/contract_disclosures를 저장, reviewed_project_identity 관계를 기록. [source_geo_postgres._read_project/_project_records](../../services/review_ui/source_geo_postgres.py#L824)에서 소비.
- UNVERIFIED: 사업별 다양한 record_key/attributes/payload의 전체 필드, reviewed_project_identity 및 alias 등 관계별 정확한 키/판본 검사. 이름/관할만으로 조인 확정하지 않는다.

## 4. Geo / 계획 / 행정경계

원문: [0001](../../services/source_geo/migrations/0001_source_geo.sql), [0002](../../services/source_geo/migrations/0002_market_planning_contract.sql), [0004](../../services/source_geo/migrations/0004_parcel_address_index.sql), [0005](../../services/source_geo/migrations/0005_administrative_boundaries.sql).

| 테이블 | PK | 핵심 컬럼 / 제약 |
| --- | --- | --- |
| geo.parcel_editions | edition text | snapshot_id,source_sha256(64 hex),source_srid=5186 int,attributes jsonb NOT NULL |
| geo.parcels | edition,pnu (text) | pnu 19자리, source_shard text/source_row bigint ≥0, UNIQUE(edition,source_shard,source_row); address text/area_m2 double precision (>0) nullable; attributes jsonb, geom NOT NULL |
| geo.building_editions | edition text | parcel_editions와 같은 필드 계약 |
| geo.buildings | edition text,source_shard text,source_row bigint | source_id text, pnu 19자리 text nullable; attributes jsonb,geom NOT NULL; index(pnu) |
| geo.spatial_references | snapshot_id,reference_key (text) | source_srid int nullable, status text,attributes jsonb NOT NULL, geom nullable |
| geo.site_parcel_memberships | snapshot_id,site_key,parcel_edition,pnu (text) | pnu 19자리, reference_relation/official_membership text nullable, status text,attributes jsonb NOT NULL |
| geo.planning_zones | snapshot_id,source_key (text) | zone_code/zone_name text nullable, status text,attributes jsonb NOT NULL, geom nullable |
| geo.administrative_editions | edition text | classification legal/administrative, source_url/source_name text, reference_date date, source_sha256 64 hex, provenance jsonb, synthetic bool NOT NULL; UNIQUE(classification,edition) |
| geo.administrative_boundaries | edition,level,code (text) | FK edition→administrative_editions.edition; level=sido/sigungu/emd, code 2~10자리, name 1~100자, geom NOT NULL |

모든 geom은 public.geometry(Geometry,5186). parcels/buildings는 유효 Polygon/MultiPolygon, administrative_boundaries는 추가 NOT ST_IsEmpty; planning_zones/spatial_references는 nullable이며 존재할 때 유효성 검사. 각 geom 테이블은 GiST 인덱스. 0004는 geo.parcels(edition,reverse(address) text_pattern_ops) CONCURRENTLY 인덱스 및 유효성 검사(트랜잭션 내 실행 금지). 건물 source_id와 PNU는 별개이며 PNU 하나에 여러 건물 가능. 지적 area_m2는 [DB-L2 문서](../../services/source_geo/README.md)의 원본 좌표계 면적, 법적 대지면적 아님.

논리 결합:
- spatial edition→parcel/building rows는 edition. source_snapshots와 edition table은 snapshot_id 결속. 위 0001에는 이에 대한 실제 FK 없음.
- site_parcel_memberships→parcels는 (parcel_edition,pnu). membership NULL/reference_unverified는 참고이며 공식 편입 아님. PNU만으로 판본 없는 결합 금지.
- planning_zones의 geom=NULL/attribute_only_unverified(과거 DB-L3 속성)는 경계 제공 불가. [DB-L6](../../services/source_geo/DB_L6_PLANNING.md) 공간자료와 분리. 현재 계획 geometry의 layer/partition/상태는 §7 및 D6-A에서 보완.
- [source_geo_postgres.spatial_inventory, parcel_refs, PostGIS 조회](../../services/review_ui/source_geo_postgres.py#L155), [geographic.spatial_scope](../../services/market_intelligence/geographic.py#L165): EPSG:5186 선택 도형으로 공간 조건 계산. 화면/API 좌표 변환과 거리 산식의 구체적 비교는 D6-B.

## 5. Market (0001~0003)

원문: [0001](../../services/source_geo/migrations/0001_source_geo.sql), [0002](../../services/source_geo/migrations/0002_market_planning_contract.sql), [0003](../../services/source_geo/migrations/0003_market_ingestion.sql), [DB-L4](../../services/source_geo/DB_L4.md).

| 테이블 | PK | 핵심 컬럼 / 단위 |
| --- | --- | --- |
| market.apartment_complexes | snapshot_id,provider,complex_id (text) | complex_name text,pnu text(19자리) nullable; status text,attributes jsonb NOT NULL; index(pnu) |
| market.apartment_transactions | snapshot_id text,page_key text,row_ordinal int (>0) | apt_seq text, contract_date date, exclusive_area_m2 numeric (>0), price_krw numeric (≥0), cancelled bool nullable; status text,attributes jsonb NOT NULL; district_code text,build_year int nullable, correction_state unknown/observed_corrected NOT NULL default unknown |
| market.sale_announcements | snapshot_id,house_manage_no,pblanc_no (text) | announcement_date date nullable; status text,attributes jsonb NOT NULL |
| market.housing_models | snapshot_id,house_manage_no,pblanc_no,model_no (text) | exclusive_area_m2 numeric (>0) nullable; status text,attributes jsonb NOT NULL |
| market.subscription_competition | snapshot_id,house_manage_no,pblanc_no,record_key (text) | model_no,rank_code,residence_code text nullable; supply_kind/status text,attributes jsonb NOT NULL |
| market.occupancy_records | snapshot_id text,source_row int (>0) | complex_name text,planned_month date nullable; status text,attributes jsonb NOT NULL |
| market.regional_unsold | snapshot_id,source_key (text) | province/district text, reference_month date,unsold_units int (≥0) nullable; status text,attributes jsonb NOT NULL |

거래 인덱스 (apt_seq,contract_date), (district_code,contract_date). 위 migration에는 FK 없음. 거래 공개 필드가 같은 행도 독립 신고 ID 없이 중복 삭제 금지. 원천 dealAmount는 만원, 적재 price_krw는 원(문서). 전용㎡와 공급㎡ 구분. 입주월/기준월의 date는 월 첫날(정확한 일자 아님). 공고/모델 문자열 앞자리 0 보존.

논리 결합:
- 공고↔주택형↔경쟁률은 활성 market bundle이 선택한 각 member snapshot과 (house_manage_no,pblanc_no), 가능한 model_no. 서로 다른 dataset snapshot_id가 같다고 가정하지 않는다. [edition_validation._market](../../services/source_geo/edition_validation.py#L64)에 공고 관계 검증 존재. 특별공급 모델은 직접 근거 없는 자동 연결 금지.
- 거래 apt_seq(MOLIT)와 complex_id(REB)는 동일 ID 아님. [geographic.complex_metadata/transaction_analysis](../../services/market_intelligence/geographic.py#L210) 경로의 정확한 이름/주소/PNU·연식 조건 및 거리 검증을 사용. complex_metadata는 선택 판본/PNU로 읽는다.
- [geographic.regional_observations](../../services/market_intelligence/geographic.py#L348)에서 공급/입주/관련 공고 데이터를 선택 판본 및 지역 조건으로 조회하고 resolve_regional_addresses/annotate_regional에서 공간 후보 연결.
- UNVERIFIED: 시장 attributes JSON의 실제 키·정규화 단위·표본 필터, transaction↔complex의 정확한 join 구현, 공급 공고/주택형→정비사업의 직접 연결/커버리지. D5-B/D6-B에서 표적 확인. 공급 주택형을 실제 사업지에 조인할 수 있다고 추정하지 않는다.

## 6. PF (0007)

원문: [0007_pf_evidence.sql](../../services/source_geo/migrations/0007_pf_evidence.sql). D4 [PF 연구](07_RESEARCH_INVENTORY.md)와 D2의 현행 금리 채택 경계 사용.

| 테이블 | PK | 핵심 컬럼 / 실제 FK |
| --- | --- | --- |
| pf.disclosures | receipt_no text | 14자리 또는 KIND: 접두+14자리, source_url text NOT NULL |
| pf.facilities | facility_id text | identity jsonb NOT NULL |
| pf.observations | observation_id text | receipt_no NOT NULL FK→disclosures, facility_id nullable FK→facilities, snapshot_id NOT NULL FK→evidence.source_snapshots, field text NOT NULL, as_of_date date nullable, payload jsonb NOT NULL |
| pf.site_links | link_id text | observation_id NOT NULL FK→observations, site_id nullable text, status verified/candidate/ambiguous/unmatched/rejected, evidence jsonb NOT NULL; verified면 site_id 필수 |
| pf.events | event_id text | observation_id NOT NULL UNIQUE FK→observations, event_date nullable date, classification observed/derived/planned/explicitly_confirmed |
| pf.relationships | relationship_id text | from_facility NOT NULL FK→facilities, to_facility nullable FK→facilities, kind text,evidence jsonb NOT NULL |

인덱스 observations(receipt_no), observations(facility_id,as_of_date,field), site_links(site_id,status,observation_id). site_id에는 0007의 catalog FK 없음. 동일 사업 연결의 공식성은 기존 [site_identity.pf_official_links](../../services/source_geo/site_identity.py#L252), [pf_validation](../../services/review_ui/pf_validation.py), [pf_adoption](../../services/review_ui/pf_adoption.py) 검증이 필요하다. receipt 동일/시설 동일이 모든 관측에 동일 사업 연결을 보증하지 않는다. observation payload의 value/unit/source_location/parser_version/verification_status 등의 상세 실제 구조는 D5-B 대상. 현행 adoption.target은 interest_rate만 지원(D2); PF_EVIDENCE의 과거 부채/한도/만기는 CONFLICT(역사 문서와 현행 코드 차이).

## 7. 판본 및 활성화 (0006, 0008)

원문: [0006](../../services/source_geo/migrations/0006_planning_activation.sql), [0008](../../services/source_geo/migrations/0008_dataset_activation.sql). 아래는 두 migration 적용을 전제로 합성한 선언이다.

| 테이블 | 현재 선언 키 | 내용 |
| --- | --- | --- |
| geo.planning_validated_editions | snapshot_id PK FK→source_snapshots; UNIQUE(scope,snapshot_id) | scope text NOT NULL default planning, validated_at timestamptz,validation jsonb NOT NULL |
| geo.planning_active_edition | scope text PK (0008에서 기존 singleton PK 변경) | snapshot_id/previous_snapshot_id FK→validated_editions, 추가 복합 FK(scope,snapshot_id) 및 (scope,previous_snapshot_id); activated_at timestamptz NOT NULL; singleton true는 planning만, 기타 scope는 NULL, UNIQUE(singleton) |
| evidence.identification_revision | singleton bool PK=true | revision bigint NOT NULL default 0,writer_xid bigint nullable |

0008의 revision trigger는 pf.observations/site_links, evidence.contract_disclosures, catalog.site_identity_links, geo.spatial_references/site_parcel_memberships의 INSERT/UPDATE/DELETE 및 지정 source_id prefix의 snapshot status 변경에 대해 한 트랜잭션당 1회 증가하도록 설계. 이는 변경 감지이지 매칭 검증 완료 상태가 아니다.

[edition_refs.py](../../services/source_geo/edition_refs.py): Active/Exact, scoped_editions, active_spatial_editions, resolve_planning_edition, verified_document_row. 활성 선택은 (scope,snapshot_id)로 validated 및 active를 결합하고 source_snapshots의 observed 상태/해시를 확인한다. Exact는 해당 validated 판본을 선택한다. spatial edition 실제 ID는 검증 report.edition으로 분리된다. [edition_validation.py](../../services/source_geo/edition_validation.py) 지원 scope catalog, catalog:regional, parcel:<2자리 지역>, building:<2자리 지역>, market; planning 검증은 [planning_editions.py](../../services/source_geo/planning_editions.py) 별도. market bundle은 구성 데이터셋의 member snapshot을 검증하는 판본이며 개별 raw snapshot과 동일하지 않다. activate/rollback은 승인된 유지보수 경로의 작업이다.

UNVERIFIED: 실제 활성 scope 전체·이전 판본·운영 migration 적용 여부, 행정경계 판본의 현재 선택 경로, legacy fallback과 활성 scope 우선순위 전수, market bundle metadata/validation 필드 및 P32 검토 스냅샷 별도 선택의 현재 소비 범위. DB-L5의 명시 P32 해시와 market active bundle은 동일 계약으로 가정하지 않는다.

## 8. 기존 검증 결과 및 PR 근거 (HISTORICAL)

PR 보고 보강 기준: 2026-12-09 KST, main `88dfa3c6698c63a902076b5a56c8fc4a9f671ce2`. 아래 PR의 본문과 GitHub 병합 상태를 직접 조회했다. REPORTED_OPERATIONAL은 작성자가 보고한 실제 운영 DB/읽기 역할/운영 API 검증, REPORTED_TEST는 격리 DB·보존본 재생·로컬 HTTP·합성 검증 보고다. 둘 다 당시 검증 범위를 기록하는 HISTORICAL 하위 분류이며 이번 Chat에서 독립 재실행한 결과가 아니다. 병합과 운영 활성화는 별개다. PR 본문의 오래된 진행 중 문구/완료 조건과 후속 보고가 다르면 후속 보고 및 실제 병합 메타데이터를 우선한다.

### 8.1 데이터 규모 및 상태

| 데이터 | 당시 검증 결과 | 근거 / 수준 |
| --- | --- | --- |
| 서울·경기 지적 | 6,110,547 | [#216](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/216), [DB-L3](../../services/source_geo/DB_L3.md), 11/28; REPORTED_OPERATIONAL |
| 서울·경기 건물 | 2,993,871 유효, 65 제외 | #216 / DB-L3; REPORTED_OPERATIONAL |
| 계획 속성 | 576,709, geom=NULL | #216; 활성 도형과 분리 |
| 계획 도형 | 원본 27,358 + 기술 복구 83 = 27,441, 별도 과거 고척 13, 미해결 경기 지구단위계획 92 파티션 | [#267](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/267), 20261201 판본, REPORTED_OPERATIONAL; 실제 전국 최신 판본은 아님 |
| 거래 / 단지 | 75,703 / 307,834 | [#217](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/217), [DB-L4](../../services/source_geo/DB_L4.md), 11/28; REPORTED_OPERATIONAL |
| 공고 / 주택형 / 경쟁률 / 입주 | 2,594 / 13,210 / 69 / 703 | #217; 경쟁률 69는 일반 44+특별 11+일반 필터 재조회 14, 합산 공급량 아님 |
| 전국 카탈로그 | 1,566행 검토 초기화 가능, 공급 예정 세대수 1,498행, 시행자 유형 1,560행 | [#288](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/288) Package D, REPORTED_OPERATIONAL(실제 행을 읽은 뒤 inspect_project 루프에서 DB 조회를 대체); 전수 HTTP 등록 아님 |
| 지역 카탈로그 / 대표점 | 1,689 / 1,269 | [#338](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/338), REPORTED_TEST(격리 PostGIS); #363은 운영 지역 1,689행을 별도 조회 |
| 규제 검증 대상 | 전국 1,566 + 지역 1,689 - 검토 별칭 5 = 3,250 | [#363](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/363) R1, REPORTED_OPERATIONAL |
| PF 공시 / 시설 / 관측 / 사건 / 시설 관계 | 70 / 99 / 3,420 / 31 / 7 | #288 Package I, 12/03 전후 보존 판본 운영 읽기/해시 대조; 상충 182, 파서 차단 226 |
| 전체 배치 관측 | 3,837; 개선 후 후보·지원 1,067, 미연결 2,770, 공식 검증 0 | #288 Package E, [배치 식별](../../services/source_geo/BATCH_IDENTIFICATION.md); 운영 캡처 및 동일 판본 재생 |
| 도급공시 | 405(최신 유효 321, 이력 84) | [#355](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/355), [#356](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/356), REPORTED_OPERATIONAL |
| 전국 SGIS / 세종 건물 / 거래 확장 | 3,828 / 77,352 / 376,875 | [#345](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/345) 운영 DB 판본 적용 확인 보고; REPORTED_OPERATIONAL. 현재 포인터와 전국 거래 완전성 미확인 |

위 수치를 최신 운영 건수로 쓰지 않는다. 이전 #408 인계의 거래 확장 활성화 미확인 기록에 #345의 실제 판본 적용 보고를 추가한다. #345 보고는 구체적인 현행 market scope의 snapshot_id/활성 포인터를 제시하지 않으므로 현재 활성 판본까지 확정하지 않는다. #345 당시 전국 VWorld는 미수집 격자로 후보 판본이었다. [#397](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/397) 본문 역시 12/08의 전국 진행 및 활성화 상태를 미확인으로 기록한다. 계획·지적·건물·시장 각 판본의 상태를 따로 유지한다.

### 8.2 PR별 재사용 가능한 결합·검증 근거

| PR / 병합 SHA | 보존된 검증 결과 | 다시 확인할 경계 |
| --- | --- | --- |
| [#216](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/216) a64244d | 원천·SQLite·DB 키/체크섬 대사, 공간 9,104,418행 SRID/invalid 0, 400m 조회 지적 478·건물 369, 대표 GiST/PNU 실행 | 당시 서울·경기 판본; 신규 지역·최신 도형 및 지적 원본 독립 전수 재연산은 별도 |
| [#217](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/217) 00185b4 | 432 구·월/451페이지, 거래 75,703행 보존, 취소 4,895행, 정정 연결 미상 전체, 구로 2026-10 집계 대사, 재실행 신규 0 | 독립 신고 ID·정정 계보·공식 사업-단지 연결 미확정; JSON 실제 필드만 보완 |
| [#267](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/267) dbd8a23 | 0006 운영 적용, 20261201 판본 활성, 운영 reader 쓰기 거부, 배포 healthy/health·ready 200 및 HTTPS 실제 응답 대조. 실패/부분/완전 빈 결과 구별 및 복구 도형 | HTTPS 확인은 인증서 검증 생략. 현재 nationwide 판본과 법적 전체 범위 미확인 |
| [#288](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/288) 5d49ee8 | B/C: identity 및 EditionRef 계약. D/E: 실제 카탈로그/PF/공시 배치와 제한 HTTP. F/G: 위치·시장 실제 조회. I: PF 운영 집계/해시 대조. J: 0008 및 격리 활성 전환/롤백·이전 판본 유지, 격리 Management 등록. | J의 신규 대체 판본은 합성/격리이며 운영 activation 시험이 아님. H/I의 과거 부채·상환·채택 필드는 현행 DEV1과 다름. 현재 TTL/캐시/revision 분기는 실제 코드 확인 |
| [#338](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/338) fdd5ffd, [#339](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/339) 209f35a, [#340](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/340) 401c907 | 지역 정규화 원천-행-대표점/검토 alias, 격리 1,689/1,269, 가정 채택·복원, 전환/롤백. 배포 이미지 import 및 일괄 적재 개선 | 1,269는 공식 경계 수 아님. 운영 데이터는 #363의 별도 읽기 검증 참조; 모든 상세 JSON/공급량의 최신 결합 미확인 |
| [#345](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/345) | 전국 SGIS/세종 건물/376,875 거래 판본 적용, 전남·경남 해안 경계 표시 운영 읽기 확인. 지역 제한 제거, ApplyHome 공급 파일/API 추가 관측의 출처 결합 및 공고/주택형/경쟁률 검증 | 공급 bundle의 정확한 member/key·현재 포인터, 전국 계획 후보 완료 여부, 지적/건물 원천 부족 |
| [#353](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/353) 55b2062, [#355](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/355) 6409991, [#356](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/356) 9990c39 | 파서·적재·최신 유효 공시/종료 제외·이전 snapshot superseded. #355 운영 API 압구정2·3·5 반환, #356 운영 405행과 후보 117/모호 2 확인. VAT 373/380, JV 127/136, 기간 393/404 추출 보고 | 파싱 성공과 직접 채택 적격성 별개. #356 당시 채택 가능 전국 40/지역 33, #385 이후 자동 채택은 최신 계약 확인 |
| [#363](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/363) e26b5e7 | 3,250건 운영 결속, 실제 읽기 역할 및 판본/식별 revision 전후 일치, 5개 운영 자료 E2E(로컬 HTTP+프런트 계약/상태) 및 결속 변조 차단 | 실브라우저 클릭 및 마지막 head 기준 DB 재조회 미수행; 법적 규칙 활성 0, 상한 null |
| [#365](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/365) 미병합 연구, [#366](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/366) d1d8e63, [#385](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/385) 2652e75 | 연구 룰북/Finance 추천·채택 및 초기화 우선순위(사용자 값→적격 직접 총액→적격 직접 단가→supported P50), reference-only 자동 채택 제외, 신규 월 unknown, Undo/출처/판본 및 표준 지급 패턴 | 연구 PR의 원본 모든 파일이 main에 존재한다고 가정하지 않음; 최신 DEV1·#398 계약과 실제 선택자 대조 |

### 8.3 #288에서 확인한 시장/PF/판본 정보

- 시장 Package G의 당시 운영 raw capture: 2024-11-01~2026-10-31, 18 시군구, 거래 75,703 중 취소 제외 70,808(중개 66,657/직거래 4,151), 원천 단지 키 3,195개. 원천 지번 3,176개 중 2,295개가 당시 활성 지적과 연결되어 54,703 거래에 해당. 이는 #345 확장 이전 표본. 위치가 있는 전국 카탈로그 157개 중 1km 취소 제외 거래 102, 12개월·59~85㎡·중개 100, 거래 수집 시군구 일치 80. 사업지 기준 직접 공급 주택형 연결률은 아직 확인되지 않음.
- PF Package I의 과거 운영 3,420 관측 중 구조화 사업장 없음 2,812(그중 차주 있음 2,763), 시설 ID 없음 2,393, 관측일 없음 108. 중복 집계 가능한 누락 사유. 공식 사업별 채택 가능 관측 0. 격리 과거 참조 채택 751개 평가 중 100개 적격(금리 11/154 포함)은 당시 과거 모델 조건이며 현재 적격률 아님. PF 실제 운영 원문 전량 복사 대신 보존본/운영 행·판본 해시/집계 대조. 신규 전국 전수 파싱 금지.
- J의 판본 구조: catalog/지역 parcel·building/market bundle별 명시 활성, 과거 정확 판본 및 기존 세션 보존. 검증·적재만으로 포인터 변경 없음. 격리 0001~0008 및 Management 0001~0003 적용·HTTP 전환/복귀를 보고. 0008 실제 운영 적용 여부를 이 보고만으로 단정하지 않음.

### 8.4 #363 운영 규제 근거의 가용성

운영 R1 보고(12/05 기존 인계 기준)의 고정 모집단은 3,250건. 행정경계 설정 `sgis-2025q2-nationwide`, 계획 판본 `vworld:planning:20261201:28e1912dc78288e3e7a67408150c435f5726b10f64605bf4880507abf1eeeb8b`(기준 범위 sgis-2025q2-11-31). 모든 사업의 결속 확인은 규제 근거 확보/법적 판정 성공과 다르다.

| 근거 | 사업 수 |
| --- | ---: |
| 결속 검증 | 3,250 |
| B2 출처 근거 ≥1 | 1,428 |
| 행정구역 / B2 법정 시군구 코드 | 2,656 / 159 |
| 참고 PNU / 공식 부분 조서 | 1,424 / 1 |
| 용도지역 / 경관지구 / 고도지구 / 지구단위계획 교차 | 997 / 23 / 12 / 607 |
| 인가·고시 이력 / 원문 | 7 / 2 |
| B2 역사적 면적 ≥1 / BuildingHUB 보존 행 | 2 / 1 |
| 사업 전역 용도지역 / 전체 사업 필지 입력 | 0 / 0 |

로컬 초기 보존본 검증(출처 근거 1,427 등)과 위 운영 검증(1,428)을 구분한다. 중첩 교차 건수는 개별 레이어 관측이며 합계가 고유 사업 수가 아님. 고시 이력 미확보 3,243은 해당 조회 경로 기준. 해당 사업 선택 및 판본 검증 이후의 최신 변화가 필요할 때 대표 성공·실패·충돌 표본만 대조한다.

## 9. Business DB 경계 (부분 SOURCE_VERIFIED)

원문 [0001_business](../../services/management/migrations/0001_business.sql), [0003_workspace_ownership](../../services/management/migrations/0003_workspace_ownership.sql), [0004_schedule_risk_actual](../../services/management/migrations/0004_schedule_risk_actual.sql). AX #407~412의 기본 실행은 X1/Source & Geo이므로 management의 전체 schema 조사 및 데이터 연계는 범위 밖.

| 테이블 | PK / 주요 필드 |
| --- | --- |
| management.projects | project_id text(32 hex); workspace_id,proposal_id UNIQUE pair; registration_order identity UNIQUE, baseline_version/forecast_version int, payload json |
| management.baselines / forecasts | (project_id,version); payload / snapshot json |
| management.change_events | (project_id,position); event_id UNIQUE, payload json |
| management.milestones | (project_id,milestone_id); 이름/범주/상태, forecast_date/actual_date,owner,evidence |
| management.milestone_baselines | (project_id,milestone_id,baseline_version); baseline_date |
| management.milestone_dependencies | (project_id,milestone_id,predecessor_id); position |
| management.risks | (project_id,risk_id); cause/impact/status/action_status, 연결 참조, 담당·기한, 해소 근거, 시각 |
| management.actual_entries | (project_id,month,revision,account_key); amount_krw numeric, status confirmed/missing/unsupported, baseline_version,comparison_basis jsonb,evidence |

0003 RLS는 trusted repository의 transaction scope와 workspace_id를 검증. 나머지 자식 테이블은 project 존재 조회로 RLS를 적용, workspace 소유 변경은 trigger 금지. 0004 activation은 opt-in이라고 원문 명시. 실제 활성 여부, 0002/후속 migration 및 Management store JSON 상세는 미검증. X1 session_id와 management.project_id를 동일로 조인하지 않는다.

## 10. D5-B 보완 목록 (Codex의 좁은 작업 범위)

D6-A 후속 직접 검토(2026-12-09, main `ede86669482df465635547242f914d2cee3561ae`): [04_DATA_LINEAGE.md §10](04_DATA_LINEAGE.md#10-d5-bd6-b-통합-검증-인계) L01~L07은 아래 G 항목과 같은 backlog이다. G04의 시장 raw/normalized 저장 구조 및 page evidence, G05의 거래→PNU→REB 일대일 검사 및 공고→주택형/경쟁률 SQL, G06의 PF observation key 및 도급공시 조회 게이트, G07의 market bundle 6 member/manifest/활성 선택, G08의 planning 조회 좌표·status 일부가 추가 확인됐다. G02/G03의 inspect_project canonical/충돌/세션 결속도 확인했다. 세부 근거·잔여는 04의 해당 절을 먼저 읽고 기존 확인을 반복하지 않는다. 특히 직접 공고→주택형 결합은 확인됐으나 정비사업 ID→공급 공고의 공식 관계·표본은 미검증이다. D5-B/D6-B는 통합 Queue로 인계한다.

PR 보고에서 이미 확인된 역사적 검증을 재사용하며 D5-A의 DDL 표를 전면 재작성하지 않는다. 아래 잔여 항목만 코드/기존 자료에서 확인한다. REPORTED_OPERATIONAL/REPORTED_TEST는 재검증 범위를 좁힐 근거이지 전체 G 항목의 완료 판정이 아니다.

| ID | 이미 확보한 근거 | 남은 상태 / 표적 작업 |
| --- | --- | --- |
| G01 | #216/217의 운영 초기 적재 및 #267의 0006 적용; #288 격리 0001~0008 적용·권한/호환 시험 | UNVERIFIED: 후속 migration/view/동적 DDL 및 필요한 운영 적용 메타데이터(특히 0008). 실제 적용 이력 필요할 때만 승인된 읽기 전용 schema_migrations/pg_catalog 조회. 전수 데이터 검사 제외 |
| G02 | #288 Package D의 카탈로그 초기화/기본 필드; #338 지역 원천-정규화 근거 결속 | MISSING: 관계별 record_key/source_key, JSON 필수 필드·의미·status를 regional_catalog/redevelopment_ingest/site_identity/consumer에서 보완. 전국 초기화 전수 재실행 제외 |
| G03 | #288 F, #338~340의 alias/대표점 및 #363 운영 3,250 사업 결속/부분 조서 | UNVERIFIED: 현재 alias/대표점/PNU의 정확한 키·충돌 처리와 소비 코드. 기존 위치·규제 전수 대사 반복 제외 |
| G04 | #217 시장 원천 단위/페이지/행 순번/해제·정정 의미 및 #288 G, #345 시장 bundle 확장 | MISSING: 실제 JSON key·원/만원/전용㎡ 단위·공고/주택형/납부 일정 필드. ingest/consumer 대조만, 시장 재수집/전수 파싱 제외 |
| G05 | #288 G의 과거 지번-필지-거래 연결 및 #345 공급 원천/공고·모델·경쟁률 관계 검증 | UNVERIFIED: 현재 transaction↔complex↔PNU 정확한 결합, 실제 정비사업→공급 공고→주택형 결합 경로 및 대표 표본. 별도 신규 조인 엔진 금지. 실제 결합률은 미확인 유지 가능 |
| G06 | #288 E/I의 PF 운영 집계/원천 해시·누락 원인; #353~356 파서/판본/적재/운영 API; #385 현행 초기화 우선순위 | MISSING: PF payload/identity/evidence, 공시 attributes의 필드·단위·상태와 최신 적격성 함수·조회 키. 기존 405 공시/PF 배치 재수집·전수 검증 제외 |
| G07 | #267 당시 운영 활성/rollback, #288 J scoped registry 및 격리 전환, #345 운영 적용 보고 | UNVERIFIED: market members/metadata·validation JSON, 행정경계 선택·legacy fallback/P32 해시 경계, 필요한 현재 active/previous 포인터. 새 판본 수집/활성화 제외 |
| G08 | #216 SRID/공간 키·인덱스/대표 질의, #267 4개 layer/부분 상태와 #363 운영 교차 | UNVERIFIED: 해당 consumer의 정확한 거리·좌표 변환·query 및 partition payload/status. 기존 전체 형상 검사/성능 재측정 제외 |
| G09 | D2/D3의 현행 interest_rate-only/부분 재무 계약과 #288 H/I·PF_EVIDENCE/P33 과거 계약 차이, #366/385 근거 채택 | CONFLICT(역사 차이 이미 식별): 최신 validator 및 관련 변경분에서 실제 영향만 확인. 제거된 기능 복원 금지 |
| G10 | Management DDL과 #288 J 격리 제한 역할 등록/조회/원래 판본 재열기; Source & Geo의 Business/Vector 분리 | UNVERIFIED 또는 범위 제외: AX에서 실제 필요한 연결이 있는 경우만 현재 store/권한/관련 스키마를 확인. 전체 Business/Vector 조사 금지 |

D5-A에서 기존 DB_L1.md 및 DB_L2.md 이름 경로는 404였고 DB-L2 원문은 services/source_geo/README.md에서 확인했다. DB-L1 원본 위치는 미확인. 모든 repository migration의 완전한 목록과 실제 DB introspection 결과를 확보한 것은 아니다. PR 본문은 직접 검토했으나 각 PR 전체 diff/검증 산출물 및 실제 실행 결과를 독립 재현하지 않았다.

완료 조건: 각 G 항목을 확인/정정/미확인(이유)/범위 제외로 구분하고 근거 경로·commit·확인 범위를 추가. DB 쓰기, migration 적용, 수집/재적재, 신규 제품 코드, 전국 전수 검증, 원문 비밀 전송 금지. D6-A는 확인된 키와 PR별 생산·결합·소비 기록으로 data lineage 초안을 작성한다. D5-B/D6-B는 위 잔여 공백과 관련 변경분을 함께 대조하며 중복 조사하지 않는다.
