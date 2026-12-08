# AX 기술 지식 기반 — 03 DB 스키마 및 결합 구조

- D5-A 초안. 검토 기준 main `e959cb21ef21392fab0289f7941709c7ed573f41` (2026-12-09 KST).
- 목적: AX 작업자가 기존 저장 구조 및 결합 키를 찾아 재사용하도록 한다. DDL/문서에서 확인한 정보와 Codex의 보완 범위를 분리한다.
- 범위: Source & Geo 중심 마이그레이션 0001~0008 원문, 대표 읽기 코드 및 DB-L2(README)/L3/L4/L5/L6·연구 기록. Business DB는 AX 권한 경계를 위한 일부 DDL만 포함. 운영 DB에 접속하지 않았으며 실제 적용된 migration, 활성 판본, 권한, 통계 및 실행 성능을 보증하지 않는다.
- 기존 [기능](01_FUNCTION_MAP.md), [API](02_API_CONTRACTS.md), [연구](07_RESEARCH_INVENTORY.md), [한계](08_CAPABILITY_LIMITS.md)와 함께 읽는다. 실제 최신 migration/코드/운영 검증이 우선한다.

## 1. 검증 상태 및 표기

| 상태 | 의미 |
| --- | --- |
| SOURCE_VERIFIED | 고정 commit의 DDL 또는 코드에서 직접 확인. 운영 DB 실측 아님 |
| HISTORICAL | 날짜와 범위가 있는 과거 연구/적재/운영 보고 |
| UNVERIFIED | 문서, 후보 또는 기존 계약은 있으나 해당 구현/운영과의 대조 미완료 |
| CONFLICT | 서로 다른 계약/관측이 확인됨. 날짜·의미를 구분하여 실제 영향 검증 필요 |
| MISSING | 필요한 정보가 아직 확보되지 않음 |

아래 §3~7의 DDL 표는 SOURCE_VERIFIED(물리적 선언 기준), §8의 수치는 HISTORICAL이다. text는 문자열, int/bigint는 PostgreSQL integer/bigint, numeric은 정밀수, jsonb는 PostgreSQL JSONB. PK는 복합키 순서대로 표기한다. PK 필드는 별도 표시 없이 NOT NULL이다. 나머지 nullable/default/check/index의 완전한 목록은 원본 DDL이 권위이며 아래 표는 핵심 컬럼 요약이다. 논리적 결합을 실제 FK라고 표기하지 않는다.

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
| evidence.official_notices | snapshot_id,notice_key (text) | authority,notice_id text, publication_date date nullable; status,attributes jsonb NOT NULL(여기서 status는 text) |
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

## 8. 기존 검증 수치 (HISTORICAL)

| 데이터 | 과거 관측 | 직접 문서/인계 |
| --- | --- | --- |
| 서울·경기 지적 | 6,110,547 | [DB-L3](../../services/source_geo/DB_L3.md), 11/28 |
| 서울·경기 건물 | 2,993,871 유효, 65 제외 | DB-L3, 11/28 |
| 계획 속성 | 576,709, geom=NULL | DB-L3, 11/28; 최신 활성 도형과 분리 |
| 거래 / 단지 | 75,703 / 307,834 | DB-L4, 11/28 |
| 공고 / 주택형 / 경쟁률 / 입주 | 2,594 / 13,210 / 69 / 703 | DB-L4, 11/28 |
| 전국·지역 catalog | 1,566 / 1,689; 별칭 5 제외 3,250 ID | [#408 인계](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/408#issuecomment-7514723299), 12/05 검증 요약 |
| PF 관측 / 전체 배치 관측 | 3,420 / 3,837 | [배치 식별](../../services/source_geo/BATCH_IDENTIFICATION.md), 12/03 보존 판본 |
| 도급공시 | 405(최신 유효 321, 이력 84) | [연구](../../experiments/dart-cost-duration-integration/README.md), 12/05 범위 |
| 거래 확장 | 376,875행 보고 | #408 인계의 과거 대화 수치, 현재 활성 여부 미확인 |

현재 운영 수치가 아니다. 기존 보고서의 표본·원천·판본·유효 행·중복 범위는 D4 참조. 자료 규모 확인만을 위해 전수 count/전국 재수집을 실행하지 않는다.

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

D5-A에서 원문 확인을 마친 DDL 표를 전면 재작성하지 않는다. 아래 항목 및 기준 SHA 이후 관련 변경만 대조하여 틀린 부분과 누락을 수정한다.

| ID | 상태 | 보완 내용 / 확인 경로 |
| --- | --- | --- |
| G01 | UNVERIFIED | 0001~0008 이후 migration 및 동적 DDL/view, 실제 운영 적용판/권한 여부. 필요시 승인된 읽기 전용 pg_catalog/information_schema/evidence.schema_migrations의 메타데이터만 대조 |
| G02 | MISSING | catalog/source_records/site_identity_links의 관계별 key, attributes/payload 필수 필드·의미·source status. regional_catalog, redevelopment_ingest, site_identity, source_geo_postgres |
| G03 | UNVERIFIED | 전국·지역 대표점, alias, PNU 및 공식 membership 경로의 판본/정확한 join keys; 실제 identity 충돌 처리 |
| G04 | MISSING | market attributes(JSON): 거래 가격/취소·중개, 단지 ID, 공급/주택형 가격·물량/공고 회차·입주. 실제 ingest/consumer 대조, 원/만원/㎡ 명시 |
| G05 | UNVERIFIED | 공고/주택형↔사업지 관계의 실제 지원 여부·표본 가능성; 거래↔단지↔PNU의 정확한 키, 전국/지역 coverage. 별도 신규 조인 구현 금지 |
| G06 | MISSING | PF payload/identity/evidence 및 도급공시 attributes의 실제 필드/단위/판본 분류, 직접 비용/기간 적격 조건 및 조회 key |
| G07 | UNVERIFIED | scoped edition 전체 및 market bundle members 구조, 계획/행정경계 선택, legacy fallback 조건, P32 해시 경로. 최신 활성 metadata는 필요할 때만 읽기 확인 |
| G08 | UNVERIFIED | 공간 query 단위/변환, index 사용, 계획 layer/status와 source_records partition 구조; 실제 전체 형상 검사는 제외 |
| G09 | CONFLICT | 과거 PF_EVIDENCE 및 P33의 제거된 계약. D2/D3 최신 코드 우선, 관련 현재 문서가 오인 유발하는 경우 이 지도에 차이 정정 |
| G10 | UNVERIFIED | Business/Vector의 추가 관련 schema 및 사용 여부. AX 범위에서 필요할 때만 메타데이터 확인; 무관하면 범위 제외 기록 |

D5-A에서 기존 DB_L1.md 및 DB_L2.md 이름 경로는 404였고 DB-L2 원문은 services/source_geo/README.md에서 확인했다. DB-L1 원본 위치는 미확인. 모든 repository migration의 완전한 목록과 실제 DB introspection 결과를 확보한 것은 아니다.

완료 조건: 각 G 항목을 확인/정정/미확인(이유)/범위 제외로 구분하고 근거 경로·commit·확인 범위를 추가. DB 쓰기, migration 적용, 수집/재적재, 신규 제품 코드, 전국 전수 검증, 원문 비밀 전송 금지. D6-A는 이 문서의 확인된 키와 기존 기록으로 data lineage 초안을 먼저 작성할 수 있다. D5-B와 D6-B는 초안의 실제 오류와 빈칸을 보완하는 단계다.
