# AX 기술 지식 기반 — 03 DB 스키마 및 결합 구조

> PR #444 코드 기준 `8096e928451fef63d4fa1eaaa7910b45c80ef9fb` (2026-12-12 KST), 정적 확인. 기존 조사 SHA 및 운영/연구 수치는 역사 기록이며 Standard 실 실행 검증이 아니다. [현재 구현 지도](09_AX_IMPLEMENTATION_MAP.md).

- D5-B 통합 검증 완료. 검토 기준 main은 §10, 운영 메타데이터 확인 범위는 §7.2. D5-A 초안 기준 main `e959cb21ef21392fab0289f7941709c7ed573f41` (2026-12-09 KST).
- 목적: AX 작업자가 기존 저장 구조 및 결합 키를 찾아 재사용하도록 한다. DDL/문서에서 확인한 정보와 Codex의 보완 범위를 분리한다.
- 범위: Source & Geo 중심 마이그레이션 0001~0008 원문, 대표 읽기 코드 및 DB-L2(README)/L3/L4/L5/L6·연구 기록. Business DB는 AX 권한 경계를 위한 일부 DDL만 포함. §7.2에 실제 적용 기록과 판본 포인터를 기록한다. 전체 물리 스키마, 권한, 통계 및 실행 성능은 미검증이다.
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
- [site_identity.resolve_sites](../../services/source_geo/site_identity.py)는 `SiteRef(namespace, value, authority)`와 명시 `CatalogScope(editions)`를 받아 순서가 보존된 `SiteResolution`을 반환한다. `catalog_id = <snapshot_id>:<source_row>`이며 관계의 `source_key`와 동일하다. `site_key`는 내부 site ID, 공식 ID는 `attributes.official_project_id`와 authority의 쌍이다. `reviewed_project_identity`에서는 원천 행 `attributes`의 digest를 `catalog_raw_digest`와 대조한다. 확인된 site 충돌은 `conflicting`, 복수 후보는 `ambiguous`, 미검토/불완전은 `candidate`, 관계 없음은 `missing`이다. 이름·관할은 후보 검색 신호다.
- [redevelopment_ingest.store_project](../../services/source_geo/redevelopment_ingest.py)의 결속 필드 `evidence_snapshot`은 별도 `redevelopment:review:<sha>`를 가리킨다. 확인된 공식 ID를 `source_records.source_identifier`로 두고 `record_key=review`에 검토 fields, `observation:<6자리 순번>`에 관측 payload를 보존한다. `official_notices.attributes`는 `official_project_id, review_notice`, `contract_disclosures.attributes`는 `official_project_id, review_observations`를 포함한다. [source_geo_postgres._read_project/_project_records](../../services/review_ui/source_geo_postgres.py)는 관측 상태, 공식 ID, source_id, 패킷 digest를 재검증한다. `reviewed_packet_v2`는 catalog_id 및 계약 메타데이터도 digest에 넣는다. 패킷 누락은 빈 상세와 `packet_unavailable`, digest 불일치는 자료 불가, 복수 검토 링크/동일 authority 공식 ID의 사업 충돌은 `identity_conflict`다.
- 지역 `read_regional_evidence(catalog_id)`는 exact 검증 판본에서 `(snapshot_id,'regional:' || source_row)`의 observed payload를 읽고 `source_identifier == payload.record_id` 및 `catalog_fields(payload) == attributes`를 확인한다. 정규화 `fields`는 출처가 붙은 관측, `address.location`은 nullable 대표 위치 근거다. 별칭은 snapshot `metadata.aliases[문자열 source_row]`의 `status=confirmed_identity_only, catalog_id`다. 소비 과정과 이전 판본 처리는 [계보 §2](04_DATA_LINEAGE.md#2-전국지역-카탈로그와-사업지-검토)를 참조한다.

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

대상 격자에서 수집한 NED 도형은 `geo.spatial_references`에 `source_srid=4326`, `status=reference_unverified`, EPSG:5186 도형으로 저장한다. 기존 GiST와 기본 키를 재사용한다. `attributes`에 레이어, `src_objectid`, `manage_no`, 응답 피처 ID, 원천 날짜 필드 및 형상 버전 해시를 저장한다. `vworld-ned:targeted` 스냅샷은 원천 경계 ID와 버전 해시로 식별하며 최초 보존 응답의 SHA-256, 조회 범위, 관측 시각과 엔드포인트를 기록한다. 원천 판본 기준일과 사업 연결은 미확인 상태로 남는다.

논리 결합:
- spatial edition→parcel/building rows는 edition. source_snapshots와 edition table은 snapshot_id 결속. 위 0001에는 이에 대한 실제 FK 없음.
- site_parcel_memberships→parcels는 (parcel_edition,pnu). membership NULL/reference_unverified는 참고이며 공식 편입 아님. PNU만으로 판본 없는 결합 금지.
- planning_zones의 geom=NULL/attribute_only_unverified(과거 DB-L3 속성)는 경계 제공 불가. [DB-L6](../../services/source_geo/DB_L6_PLANNING.md) 공간자료와 분리. 현재 계획 geometry의 layer/partition/상태는 §7 및 D6-A에서 보완.
- [source_geo_postgres.spatial_inventory, parcel_refs, PostGIS 조회](../../services/review_ui/source_geo_postgres.py#L155), [geographic.spatial_scope](../../services/market_intelligence/geographic.py#L165): EPSG:5186 선택 도형으로 공간 조건 계산. 화면/API 좌표 변환과 거리 산식은 [계보 §3](04_DATA_LINEAGE.md#3-필지건물행정경계)를 참조한다.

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
- 거래 `lot_pnu`와 REB `match_complex`는 [계보 §5.3](04_DATA_LINEAGE.md#53-거래지적단지가격-통계-source_verified)의 판본·필지·도로명·연도 조건을 모두 적용한다. 거래의 공개 행 식별키와 사업 ID는 별개다.
- 공고 및 입주 `attributes`의 주소는 각각 `공급위치`, `주소`다. 주택형 `attributes.raw/normalized`, 경쟁률의 `raw/normalized/capture/response_sha256/retrieved_at` 및 가격·물량·시점 단위는 [계보 §5.1](04_DATA_LINEAGE.md#51-원천과-적재-source_verified)를 참조한다. `sale_announcements`/모델 키에 정비사업 ID 또는 공식 사업 crosswalk는 선언돼 있지 않다. 고척4의 검토 패킷과 고정 공고 가격행 경로는 [계보 §5.4](04_DATA_LINEAGE.md#54-공급-공고주택형경쟁률입주-source_verified)에 별도 기록한다.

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

인덱스 observations(receipt_no), observations(facility_id,as_of_date,field), site_links(site_id,status,observation_id). site_id에는 0007의 catalog FK 없음.

[pf_ingest.research_row/facility_identity/bind_site/ingest](../../services/source_geo/pf_ingest.py)와 [pf_validation.assess](../../services/review_ui/pf_validation.py)의 소비 필드다.

| 저장 위치 | 재사용할 필드와 결측 처리 |
| --- | --- |
| `pf.observations.payload` | `field, value, unit, original_value, original_unit, original_value_already_normalized`; 통화 관측은 KRW, 금리는 percent, 만기일은 date. 파서 차단·불일치/누락은 값 null 또는 unavailable. `as_of_date` 관측일과 `event_date` 사건일은 nullable이며 공시일로 대체하지 않는다. |
| 출처 / 검증 | `source_location, source_file, source_version, source_row_id, parser_version, verification_status, evidence_status, duplicate_locations, reasons`. 공시 URL·`metadata.publication_date`·정정 상태는 snapshot metadata 및 disclosure에서 읽는다. 원 단위 검증은 원수치·원단위 환산 비교를 포함한다. |
| `pf.facilities.identity` | 검토 시설은 `reviewed:<id>`와 `reviewed_research_id`; 나머지는 차주(법인 코드 우선), 대주, 대출 유형, tranche, project_id, 실행일. 필수 세 값과 실행일 또는 (사업 ID, tranche)가 없으면 facility_id null. |
| `pf.site_links.evidence` | (receipt, source_location)의 검토 매핑을 우선한다. 공식 ID·후보 site·검토 출처(`official_project_id,candidates,reviewed_source`) 또는 미연결 이유와 `reported_site`. 단일 공식 연결에 검토 출처까지 필요하며, 중복 site는 ambiguous/null. |
| 사건 / 관계 | 사건 `event_date,classification` 및 시설 관계 `kind`, `evidence.observation_id,reported_facilities,source,resolved`. 시설/보증/본채무 관측을 합산하지 않는다. |

현재 제품의 채택 차단과 과거 저장 근거 검사는 [계보 §6](04_DATA_LINEAGE.md#6-pf-공시--관측시설후보--금리-근거)을 참조한다.

## 7. 판본 및 활성화 (0006, 0008)

원문: [0006](../../services/source_geo/migrations/0006_planning_activation.sql), [0008](../../services/source_geo/migrations/0008_dataset_activation.sql). 아래는 두 migration 적용을 전제로 합성한 선언이다.

| 테이블 | 현재 선언 키 | 내용 |
| --- | --- | --- |
| geo.planning_validated_editions | snapshot_id PK FK→source_snapshots; UNIQUE(scope,snapshot_id) | scope text NOT NULL default planning, validated_at timestamptz,validation jsonb NOT NULL |
| geo.planning_active_edition | scope text PK (0008에서 기존 singleton PK 변경) | snapshot_id/previous_snapshot_id FK→validated_editions, 추가 복합 FK(scope,snapshot_id) 및 (scope,previous_snapshot_id); activated_at timestamptz NOT NULL; singleton true는 planning만, 기타 scope는 NULL, UNIQUE(singleton) |
| evidence.identification_revision | singleton bool PK=true | revision bigint NOT NULL default 0,writer_xid bigint nullable |

0008의 revision trigger는 pf.observations/site_links, evidence.contract_disclosures, catalog.site_identity_links, geo.spatial_references/site_parcel_memberships의 INSERT/UPDATE/DELETE 및 지정 source_id prefix의 snapshot status 변경에 대해 한 트랜잭션당 1회 증가하도록 설계. 이는 변경 감지이지 매칭 검증 완료 상태가 아니다.

[edition_refs.py](../../services/source_geo/edition_refs.py): Active/Exact, scoped_editions, active_spatial_editions, resolve_planning_edition, verified_document_row. 활성 선택은 (scope,snapshot_id)로 validated 및 active를 결합하고 source_snapshots의 observed 상태/해시를 확인한다. Exact는 해당 validated 판본을 선택한다. spatial edition 실제 ID는 검증 report.edition으로 분리된다. [edition_validation.py](../../services/source_geo/edition_validation.py) 지원 scope catalog, catalog:regional, parcel:<2자리 지역>, building:<2자리 지역>, market; planning 검증은 [planning_editions.py](../../services/source_geo/planning_editions.py) 별도. market bundle은 구성 데이터셋의 member snapshot을 검증하는 판본이며 개별 raw snapshot과 동일하지 않다. activate/rollback은 승인된 유지보수 경로의 작업이다.

### 7.1 선택 계약과 DDL 확인

- SOURCE_VERIFIED. `services/source_geo/migrations/`의 번호는 0001~0008이며 선행 커밋 이후 이 디렉터리 변경이 없다. 해당 migration에 사용자 View/Materialized View 정의는 없다. [atlas_parcels.sql](../../services/review_ui/atlas_parcels.sql)의 별도 legacy 스키마는 `atlas.edition`, `atlas.parcel`, `atlas.active_edition`이다. `atlas.parcel`은 PK (edition,pnu), geometry 4326이며 `atlas.active_edition`은 region PK와 (region,edition) FK를 갖는다. 이 DDL은 [import_atlas_parcels.prepare_schema](../../tools/import_atlas_parcels.py)에서 적용하는 독립 경로다. 현재 Source & Geo 제품 조회는 `geo.parcels` 경로를 사용한다. [ingest](../../services/source_geo/ingest.py)와 [market_ingest.write_batch](../../services/source_geo/market_ingest.py), [planning](../../services/source_geo/planning.py), [복구 SQL](../../services/source_geo/recover_vworld_planning.sql)의 임시 staging DDL은 트랜잭션 종료 시 제거된다.
- [edition_refs.scoped_editions](../../services/source_geo/edition_refs.py)는 scope 컬럼 존재를 검사한다. Active는 active와 validated의 (scope,snapshot_id), Exact는 validated의 요청 scope와 snapshot_id, 양쪽의 일반 scoped reader는 observed snapshot을 요구한다. 리더가 반환하는 SHA와 소비처의 선택별 추가 검증을 함께 사용한다. 계획의 별도 `resolve_planning_edition`은 Active에서 observed 및 singleton 계획 scope, Exact에서 해당 scope의 validation 행을 확인한다. Exact 분기 자체에 snapshot status 필터는 없다. `previous_snapshot_id`는 rollback용이며 일반 읽기의 자동 대체 판본으로 사용하지 않는다.
- 전국 catalog는 active 미선택 시 검증된 고정 R6 DB 패킷 경로를 사용한다. exact 비 legacy 미등록은 자료 불가, 지역 catalog는 요청 active/exact 부재 시 자료 불가다. `spatial_inventory`는 지역·레이어별 active를 우선한다. 지정된 scope가 없을 때만 지원되는 고정 legacy 지적/건물 판본과 해시를 확인한다. 발견한 포인터의 snapshot이 observed가 아니면 그 지역을 빼며 legacy로 바꾸지 않는다.
- 행정경계는 [atlas_administrative.query](../../services/review_ui/atlas_administrative.py)의 `ATLAS_ADMIN_BOUNDARY_EDITION`으로 명시 선택한다. 값/DB 판본 부재는 unavailable이다. 계획 footprint는 이 지도 설정을 따라가지 않고 active 계획 snapshot의 `metadata.boundary_edition`을 쓴다. 규제 관할 조회는 지도 설정을 우선하고 미설정이면 계획 footprint 판본을 선택하며 비합성 조건을 확인한다.
- market의 구성/검증과 별도 P32 고정 판본은 [계보 §5.2](04_DATA_LINEAGE.md#52-판본-선택-source_verified)를 참조한다. 현재 포인터는 아래 운영 확인 범위에서만 해석한다.

### 7.2 운영 메타데이터 확인 (2026-12-10 KST)

기존 IAP 경로로 `source_geo`의 reader 역할과 읽기 전용을 확인했다. 5초 제한의 repeatable read에서 `evidence.schema_migrations`, scoped active/validated와 source_snapshots의 메타데이터 결합, `pg_catalog.pg_class/pg_namespace`의 View 유형만 조회했다. 0001~0008 적용 기록이 있었으며 `evidence/catalog/geo/market/pf/atlas`의 일반/물리화 View 결과는 0행이었다. 실제 테이블 정의·권한 전체 비교, raw member 행·커버리지 대사, 새 API 호출은 하지 않았다.

| 등록 scope | 당시 active |
| --- | --- |
| `catalog` | active 행 없음. 제품의 §7.1 fallback은 `molit:15160169:0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6` (SOURCE_VERIFIED, R6 manifest)이다. |
| `catalog:regional` | `urf:regional-catalog:bceb4fc982e1b0a0505192457f668e0b59b86061e74e4792d7f1e11932377fbd` |
| `parcel:<region>`, `building:<region>` | 양쪽 모두 26·27·28·30·31·36·43·50·51. 지적 `AL_D002_<region>_20261108`, 건물 `AL_D010_<region>_20261109`. 서울/경기 등 scope 행 부재와 legacy 조회 가능성은 별개다. |
| `planning` | `vworld:planning:20261201:28e1912dc78288e3e7a67408150c435f5726b10f64605bf4880507abf1eeeb8b`, footprint `sgis-2025q2-11-31` |
| `market` | `urf:market-bundle:9dcd25dcd957782b6cff9489d827a18871c2ce3e5397358898f3764764e36fb4` |

등록된 21개 포인터의 snapshot status는 observed, previous_snapshot_id는 모두 NULL이었다. 이 결과로 미활성/이전 validated 행의 존재 여부를 판정할 수 없다. Market active validation에 저장된 구성원은 다음과 같다. 개별 member의 최신 운영 행 수와 제품 프로세스의 행정경계/P32 환경 설정은 UNVERIFIED다.

| Member | validation.members snapshot_id |
| --- | --- |
| `supply` | `urf:applyhome-supply-bundle:9e91856125f4bde03585256dee14f43aac0c0b4fd281fe80131159453c518449` |
| `complexes` | `reb:15106861:87272863d9c2edcd69d1a5319eb5755c288f13e8d0525dafb92c10a54c3cb00d` |
| `occupancy` | `reb:15111714:occupancy:b3067ffb5c27b2e9dcc9fc32d17e6ca5610ce0eb92f42ee9592c6c05e1a7b060` |
| `competition` | `applyhome:15098905:competition-capture:5b0a88aa552fdabdc6c586334f94bb9214c4dbdc8c7a98637f84e4f59e080036` |
| `transactions` | `molit:15126468:detail-capture:80db650f0ff42e61a4cfbc3379c8be8ece61d61a68624906d197663b5cb92f69` |
| `housing_models` | `applyhome:15101047:f6a71618eee61414d9cc401f047192ea218f711927396fc5c1786060406d8642` |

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

위 수치를 최신 운영 건수로 쓰지 않는다. 이전 #408 인계의 거래 확장 활성화 미확인 기록에 #345의 실제 판본 적용 보고를 추가한다. #345 보고만으로는 활성 포인터를 확정할 수 없다. 이후 포인터 메타데이터 확인은 §7.2에 기록했다. #345 당시 전국 VWorld는 미수집 격자로 후보 판본이었다. [#397](https://github.com/Ri-vo/Urban-Renewal-Financial/issues/397) 본문 역시 12/08의 전국 진행 및 활성화 상태를 미확인으로 기록한다. 계획·지적·건물·시장 각 판본의 상태를 따로 유지한다.

### 8.2 PR별 재사용 가능한 결합·검증 근거

| PR / 병합 SHA | 보존된 검증 결과 | 다시 확인할 경계 |
| --- | --- | --- |
| [#216](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/216) a64244d | 원천·SQLite·DB 키/체크섬 대사, 공간 9,104,418행 SRID/invalid 0, 400m 조회 지적 478·건물 369, 대표 GiST/PNU 실행 | 당시 서울·경기 판본; 신규 지역·최신 도형 및 지적 원본 독립 전수 재연산은 별도 |
| [#217](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/217) 00185b4 | 432 구·월/451페이지, 거래 75,703행 보존, 취소 4,895행, 정정 연결 미상 전체, 구로 2026-10 집계 대사, 재실행 신규 0 | 독립 신고 ID·정정 계보·공식 사업-단지 연결 미확정; JSON 실제 필드만 보완 |
| [#267](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/267) dbd8a23 | 0006 운영 적용, 20261201 판본 활성, 운영 reader 쓰기 거부, 배포 healthy/health·ready 200 및 HTTPS 실제 응답 대조. 실패/부분/완전 빈 결과 구별 및 복구 도형 | HTTPS 확인은 인증서 검증 생략. 현재 nationwide 판본과 법적 전체 범위 미확인 |
| [#288](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/288) 5d49ee8 | B/C: identity 및 EditionRef 계약. D/E: 실제 카탈로그/PF/공시 배치와 제한 HTTP. F/G: 위치·시장 실제 조회. I: PF 운영 집계/해시 대조. J: 0008 및 격리 활성 전환/롤백·이전 판본 유지, 격리 Management 등록. | J의 신규 대체 판본은 합성/격리이며 운영 activation 시험이 아님. H/I의 과거 부채·상환·채택 필드는 현행 DEV1과 다름. 현재 TTL/캐시/revision 분기는 계보 §2의 소비 경로 참조 |
| [#338](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/338) fdd5ffd, [#339](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/339) 209f35a, [#340](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/340) 401c907 | 지역 정규화 원천-행-대표점/검토 alias, 격리 1,689/1,269, 가정 채택·복원, 전환/롤백. 배포 이미지 import 및 일괄 적재 개선 | 1,269는 공식 경계 수 아님. 운영 데이터는 #363의 별도 읽기 검증 참조; 모든 상세 JSON/공급량의 최신 결합 미확인 |
| [#345](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/345) | 전국 SGIS/세종 건물/376,875 거래 판본 적용, 전남·경남 해안 경계 표시 운영 읽기 확인. 지역 제한 제거, ApplyHome 공급 파일/API 추가 관측의 출처 결합 및 공고/주택형/경쟁률 검증 | 공급 bundle의 정확한 member/key·현재 포인터, 전국 계획 후보 완료 여부, 지적/건물 원천 부족 |
| [#353](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/353) 55b2062, [#355](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/355) 6409991, [#356](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/356) 9990c39 | 파서·적재·최신 유효 공시/종료 제외·이전 snapshot superseded. #355 운영 API 압구정2·3·5 반환, #356 운영 405행과 후보 117/모호 2 확인. VAT 373/380, JV 127/136, 기간 393/404 추출 보고 | 파싱 성공과 직접 채택 적격성 별개. #356 당시 채택 가능 전국 40/지역 33, #385 이후 자동 채택은 최신 계약 확인 |
| [#363](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/363) e26b5e7 | 3,250건 운영 결속, 실제 읽기 역할 및 판본/식별 revision 전후 일치, 5개 운영 자료 E2E(로컬 HTTP+프런트 계약/상태) 및 결속 변조 차단 | 실브라우저 클릭 및 마지막 head 기준 DB 재조회 미수행; 법적 규칙 활성 0, 상한 null |
| [#365](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/365) 미병합 연구, [#366](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/366) d1d8e63, [#385](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/385) 2652e75 | 연구 룰북/Finance 추천·채택 및 초기화 우선순위(사용자 값→해소된 직접 근거→supported P50), reference-only 자동 채택 제외, 신규 월 unknown, Undo/출처/판본 및 표준 지급 패턴 | 연구 PR의 원본 모든 파일이 main에 존재한다고 가정하지 않음; 최신 DEV1·#398 계약과 실제 선택자 대조 |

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

## 10. D5-B 검증 결과

검토 기준 main `207ad9ccf70a5b13681f79123785eeb4c3078219` (2026-12-10 KST), 선행 문서 커밋 `73bc8247b7f16b247721798c2ebeb63cb4ed7d2a`. [계보 §10](04_DATA_LINEAGE.md#10-d5-bd6-b-통합-검증-결과)의 L 항목은 같은 검증의 소비 경로다. §8의 수치와 PR 판정은 당시 판본으로 유지한다.

| ID | 대응 | 확인·정정 및 남은 경계 |
| --- | --- | --- |
| G01 | L01 | SOURCE_VERIFIED · §7.1 정규 migration 목록, 별도 Atlas DDL, 임시 staging, View 점검. 운영은 §7.2의 범위. |
| G02 | L02 | SOURCE_VERIFIED · §3.1 카탈로그↔검토 packet 및 정규화 payload의 키·digest·누락 처리. |
| G03 | L02 | SOURCE_VERIFIED · §3.1 및 계보 §2의 alias, 대표점, 역참조, 판본 승계 조건. 전국 공식 동일성·경계의 신규 대사는 UNVERIFIED. |
| G04 | L03 | SOURCE_VERIFIED · §5 및 계보 §5.1 원천 필드·단위·결측. 미확보 공고 일정/전체 사업 물량은 MISSING. |
| G05 | L04 | SOURCE_VERIFIED · 계보 §5.3~5.4 거래/PNU/REB 및 공고/모델 키. 범용 공식 사업→공고 결합은 현재 경로에서 MISSING. 고척4 한정 REPORTED_OPERATIONAL, 신당10 가격행 미제공. 전국 결합률 UNVERIFIED. |
| G06 | L05 | SOURCE_VERIFIED · §6 및 계보 §7 PF/공시 필드와 조회·적격 조건. §8의 실제 운영 수치는 REPORTED_OPERATIONAL. |
| G07 | L01 | SOURCE_VERIFIED · §7.1 및 계보 §5.2 활성·exact·고정/rollback 분기. 운영은 §7.2의 범위. |
| G08 | L06 | SOURCE_VERIFIED · §4 및 계보 §3~4 공간·파티션·규제 결속. 전국 커버리지와 공식 편입·법적 판정은 UNVERIFIED. |
| G09 | L05 | CONFLICT/HISTORICAL · 과거 PF/P33 부채·만기·금리 채택과 현행 DEV1 계산 계약을 계보 §6~8에서 정정. |
| G10 | L07 | 범위 제외 · §9 기존 workspace RLS 경계 재사용. D5-B/D6-B의 현재 AX 데이터 경로에는 Business JSON/Vector 조회 추가 필요가 없으며 실제 권한 설정 및 Vector 상태는 UNVERIFIED. |

D5-A의 DB-L1 원문 위치는 MISSING으로 유지한다. Source & Geo DB-L2 원문은 [README](../../services/source_geo/README.md)다. 제품 코드, 데이터 및 마이그레이션 변경 없이 D7은 후속 Chat으로 인계한다.

## 11. PR #434 Market 공고·주택형 운영 집계

2026-12-11 01:24 KST, 기준 main `dd7c33a65cb99555442a09237725097eedacc7f7`. Source & Geo 운영 `source_geo`에서 reader 역할과 `REPEATABLE READ READ ONLY`로 같은 트랜잭션의 활성 Market 구성원 및 관측 자료를 조회했다.

| 판본 | snapshot_id |
| --- | --- |
| Market bundle | `urf:market-bundle:9dcd25dcd957782b6cff9489d827a18871c2ce3e5397358898f3764764e36fb4` |
| supply | `urf:applyhome-supply-bundle:9e91856125f4bde03585256dee14f43aac0c0b4fd281fe80131159453c518449` |
| housing_models | `applyhome:15101047:f6a71618eee61414d9cc401f047192ea218f711927396fc5c1786060406d8642` |

```sql
FROM market.sale_announcements AS a
JOIN market.housing_models AS m
  ON a.house_manage_no = m.house_manage_no
 AND a.pblanc_no = m.pblanc_no
WHERE a.snapshot_id = :supply_snapshot_id
  AND m.snapshot_id = :housing_models_snapshot_id
  AND a.status = 'observed'
  AND m.status = 'observed'
```

전체 공고와 미결합 공고는 같은 공고 판본의 관측행을 분모로 유지했다. 공고일 범위는 2020-02-03~2026-11-13이다. 시도는 원천 공급지역명을 사용했고 API 보강분 1건은 공급위치에서 부산을 읽었다. 시군구는 공급위치의 행정구역 표기를 사용했다. 일반구는 시에 포함했고 일부 붙여 쓴 시·구 표기와 시도 별칭을 정규화했다. 주소에서 시군구를 분류하기 어려운 32건은 소속 시도의 미분류로 남겼다. 세종은 시 단위로 집계했다.

**운영 실측.** 활성 판본의 관측 공고 2,595건 중 회차 단서가 불명확한 공고가 2,437건, 주택명에 잔여·추가·취소·재공급·예비입주 등 최초 공급에서 제외할 단서가 있는 공고가 158건이었다. 출처 구분, 날짜 및 공고 식별자에서 최초 회차를 확정할 수 있는 공고는 0건이었다. 일반 모집 CSV와 보강 API의 출처명은 회차 증거로 사용하지 않았다. 숫자+‘차’는 단지명에도 사용되므로 그 자체로 회차 판정에 사용하지 않았다.

**회차 요건을 적용하기 전의 필드 진단.** 주택형 연결 없음 1건, 물량 불일치 44건, 물량 일치 2,550건이다. 일치 공고 중 2,549건에서 모든 주택형 필드가 유효했고, 나머지 1건에는 일반·특별 공급 합계가 0인 주택형이 1개 있었다. 물량 일치 공고에서 개별 필드가 유효한 주택형은 13,133개다. 아래 최초 공급 적격 집계에는 이 진단 건수를 포함하지 않았다. [검증 조건과 활용 범위](04_DATA_LINEAGE.md#11-pr-434-market-비교자료-생산-범위)

<details>
<summary>시도·시군구별 운영 집계</summary>

| 지역 | 전체 공고 | 최초 공급 확인 | 물량 일치 공고 | 주택형 완비 공고 | 적격 주택형 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **전체** | 2,595 | 0 | 0 | 0 | 0 |
| **강원 소계** | 95 | 0 | 0 | 0 | 0 |
| 강원 강릉시 | 16 | 0 | 0 | 0 | 0 |
| 강원 고성군 | 2 | 0 | 0 | 0 | 0 |
| 강원 동해시 | 4 | 0 | 0 | 0 | 0 |
| 강원 미분류 | 3 | 0 | 0 | 0 | 0 |
| 강원 삼척시 | 2 | 0 | 0 | 0 | 0 |
| 강원 속초시 | 9 | 0 | 0 | 0 | 0 |
| 강원 양양군 | 2 | 0 | 0 | 0 | 0 |
| 강원 원주시 | 25 | 0 | 0 | 0 | 0 |
| 강원 인제군 | 1 | 0 | 0 | 0 | 0 |
| 강원 정선군 | 2 | 0 | 0 | 0 | 0 |
| 강원 철원군 | 4 | 0 | 0 | 0 | 0 |
| 강원 춘천시 | 13 | 0 | 0 | 0 | 0 |
| 강원 평창군 | 5 | 0 | 0 | 0 | 0 |
| 강원 홍천군 | 5 | 0 | 0 | 0 | 0 |
| 강원 화천군 | 1 | 0 | 0 | 0 | 0 |
| 강원 횡성군 | 1 | 0 | 0 | 0 | 0 |
| **경기 소계** | 812 | 0 | 0 | 0 | 0 |
| 경기 가평군 | 8 | 0 | 0 | 0 | 0 |
| 경기 고양시 | 36 | 0 | 0 | 0 | 0 |
| 경기 과천시 | 13 | 0 | 0 | 0 | 0 |
| 경기 광명시 | 15 | 0 | 0 | 0 | 0 |
| 경기 광주시 | 27 | 0 | 0 | 0 | 0 |
| 경기 구리시 | 7 | 0 | 0 | 0 | 0 |
| 경기 군포시 | 6 | 0 | 0 | 0 | 0 |
| 경기 김포시 | 17 | 0 | 0 | 0 | 0 |
| 경기 미분류 | 15 | 0 | 0 | 0 | 0 |
| 경기 부천시 | 43 | 0 | 0 | 0 | 0 |
| 경기 성남시 | 38 | 0 | 0 | 0 | 0 |
| 경기 수원시 | 57 | 0 | 0 | 0 | 0 |
| 경기 시흥시 | 33 | 0 | 0 | 0 | 0 |
| 경기 안산시 | 7 | 0 | 0 | 0 | 0 |
| 경기 안성시 | 20 | 0 | 0 | 0 | 0 |
| 경기 안양시 | 22 | 0 | 0 | 0 | 0 |
| 경기 양주시 | 39 | 0 | 0 | 0 | 0 |
| 경기 양평군 | 12 | 0 | 0 | 0 | 0 |
| 경기 여주시 | 7 | 0 | 0 | 0 | 0 |
| 경기 연천군 | 2 | 0 | 0 | 0 | 0 |
| 경기 오산시 | 29 | 0 | 0 | 0 | 0 |
| 경기 용인시 | 33 | 0 | 0 | 0 | 0 |
| 경기 의왕시 | 19 | 0 | 0 | 0 | 0 |
| 경기 이천시 | 21 | 0 | 0 | 0 | 0 |
| 경기 파주시 | 56 | 0 | 0 | 0 | 0 |
| 경기 평택시 | 72 | 0 | 0 | 0 | 0 |
| 경기 포천시 | 6 | 0 | 0 | 0 | 0 |
| 경기 하남시 | 16 | 0 | 0 | 0 | 0 |
| 경기 화성시 | 68 | 0 | 0 | 0 | 0 |
| 경기 남양주시 | 29 | 0 | 0 | 0 | 0 |
| 경기 동두천시 | 5 | 0 | 0 | 0 | 0 |
| 경기 의정부시 | 34 | 0 | 0 | 0 | 0 |
| **경남 소계** | 141 | 0 | 0 | 0 | 0 |
| 경남 거제시 | 8 | 0 | 0 | 0 | 0 |
| 경남 거창군 | 6 | 0 | 0 | 0 | 0 |
| 경남 고성군 | 2 | 0 | 0 | 0 | 0 |
| 경남 김해시 | 31 | 0 | 0 | 0 | 0 |
| 경남 남해군 | 3 | 0 | 0 | 0 | 0 |
| 경남 밀양시 | 6 | 0 | 0 | 0 | 0 |
| 경남 사천시 | 4 | 0 | 0 | 0 | 0 |
| 경남 산청군 | 1 | 0 | 0 | 0 | 0 |
| 경남 양산시 | 25 | 0 | 0 | 0 | 0 |
| 경남 의령군 | 1 | 0 | 0 | 0 | 0 |
| 경남 진주시 | 13 | 0 | 0 | 0 | 0 |
| 경남 창원시 | 33 | 0 | 0 | 0 | 0 |
| 경남 통영시 | 5 | 0 | 0 | 0 | 0 |
| 경남 함양군 | 2 | 0 | 0 | 0 | 0 |
| 경남 합천군 | 1 | 0 | 0 | 0 | 0 |
| **경북 소계** | 102 | 0 | 0 | 0 | 0 |
| 경북 경산시 | 14 | 0 | 0 | 0 | 0 |
| 경북 경주시 | 11 | 0 | 0 | 0 | 0 |
| 경북 고령군 | 2 | 0 | 0 | 0 | 0 |
| 경북 구미시 | 17 | 0 | 0 | 0 | 0 |
| 경북 김천시 | 3 | 0 | 0 | 0 | 0 |
| 경북 문경시 | 3 | 0 | 0 | 0 | 0 |
| 경북 미분류 | 2 | 0 | 0 | 0 | 0 |
| 경북 봉화군 | 1 | 0 | 0 | 0 | 0 |
| 경북 상주시 | 1 | 0 | 0 | 0 | 0 |
| 경북 성주군 | 2 | 0 | 0 | 0 | 0 |
| 경북 안동시 | 5 | 0 | 0 | 0 | 0 |
| 경북 영덕군 | 1 | 0 | 0 | 0 | 0 |
| 경북 영주시 | 4 | 0 | 0 | 0 | 0 |
| 경북 영천시 | 1 | 0 | 0 | 0 | 0 |
| 경북 울진군 | 5 | 0 | 0 | 0 | 0 |
| 경북 의성군 | 1 | 0 | 0 | 0 | 0 |
| 경북 칠곡군 | 3 | 0 | 0 | 0 | 0 |
| 경북 포항시 | 26 | 0 | 0 | 0 | 0 |
| **광주 소계** | 94 | 0 | 0 | 0 | 0 |
| 광주 남구 | 14 | 0 | 0 | 0 | 0 |
| 광주 동구 | 9 | 0 | 0 | 0 | 0 |
| 광주 북구 | 27 | 0 | 0 | 0 | 0 |
| 광주 서구 | 17 | 0 | 0 | 0 | 0 |
| 광주 광산구 | 27 | 0 | 0 | 0 | 0 |
| **대구 소계** | 153 | 0 | 0 | 0 | 0 |
| 대구 남구 | 12 | 0 | 0 | 0 | 0 |
| 대구 동구 | 25 | 0 | 0 | 0 | 0 |
| 대구 북구 | 18 | 0 | 0 | 0 | 0 |
| 대구 서구 | 9 | 0 | 0 | 0 | 0 |
| 대구 중구 | 21 | 0 | 0 | 0 | 0 |
| 대구 달서구 | 28 | 0 | 0 | 0 | 0 |
| 대구 달성군 | 9 | 0 | 0 | 0 | 0 |
| 대구 미분류 | 1 | 0 | 0 | 0 | 0 |
| 대구 수성구 | 30 | 0 | 0 | 0 | 0 |
| **대전 소계** | 78 | 0 | 0 | 0 | 0 |
| 대전 동구 | 16 | 0 | 0 | 0 | 0 |
| 대전 서구 | 17 | 0 | 0 | 0 | 0 |
| 대전 중구 | 19 | 0 | 0 | 0 | 0 |
| 대전 대덕구 | 4 | 0 | 0 | 0 | 0 |
| 대전 유성구 | 22 | 0 | 0 | 0 | 0 |
| **부산 소계** | 173 | 0 | 0 | 0 | 0 |
| 부산 남구 | 11 | 0 | 0 | 0 | 0 |
| 부산 동구 | 6 | 0 | 0 | 0 | 0 |
| 부산 북구 | 6 | 0 | 0 | 0 | 0 |
| 부산 서구 | 4 | 0 | 0 | 0 | 0 |
| 부산 강서구 | 19 | 0 | 0 | 0 | 0 |
| 부산 금정구 | 11 | 0 | 0 | 0 | 0 |
| 부산 기장군 | 11 | 0 | 0 | 0 | 0 |
| 부산 동래구 | 20 | 0 | 0 | 0 | 0 |
| 부산 미분류 | 2 | 0 | 0 | 0 | 0 |
| 부산 사상구 | 10 | 0 | 0 | 0 | 0 |
| 부산 사하구 | 10 | 0 | 0 | 0 | 0 |
| 부산 수영구 | 11 | 0 | 0 | 0 | 0 |
| 부산 연제구 | 11 | 0 | 0 | 0 | 0 |
| 부산 영도구 | 3 | 0 | 0 | 0 | 0 |
| 부산 부산진구 | 27 | 0 | 0 | 0 | 0 |
| 부산 해운대구 | 11 | 0 | 0 | 0 | 0 |
| **서울 소계** | 170 | 0 | 0 | 0 | 0 |
| 서울 중구 | 4 | 0 | 0 | 0 | 0 |
| 서울 강남구 | 11 | 0 | 0 | 0 | 0 |
| 서울 강동구 | 26 | 0 | 0 | 0 | 0 |
| 서울 강북구 | 7 | 0 | 0 | 0 | 0 |
| 서울 강서구 | 11 | 0 | 0 | 0 | 0 |
| 서울 관악구 | 5 | 0 | 0 | 0 | 0 |
| 서울 광진구 | 5 | 0 | 0 | 0 | 0 |
| 서울 구로구 | 7 | 0 | 0 | 0 | 0 |
| 서울 금천구 | 2 | 0 | 0 | 0 | 0 |
| 서울 노원구 | 6 | 0 | 0 | 0 | 0 |
| 서울 도봉구 | 3 | 0 | 0 | 0 | 0 |
| 서울 동작구 | 6 | 0 | 0 | 0 | 0 |
| 서울 마포구 | 5 | 0 | 0 | 0 | 0 |
| 서울 미분류 | 1 | 0 | 0 | 0 | 0 |
| 서울 서초구 | 13 | 0 | 0 | 0 | 0 |
| 서울 성동구 | 4 | 0 | 0 | 0 | 0 |
| 서울 성북구 | 6 | 0 | 0 | 0 | 0 |
| 서울 송파구 | 5 | 0 | 0 | 0 | 0 |
| 서울 양천구 | 4 | 0 | 0 | 0 | 0 |
| 서울 용산구 | 1 | 0 | 0 | 0 | 0 |
| 서울 은평구 | 8 | 0 | 0 | 0 | 0 |
| 서울 종로구 | 2 | 0 | 0 | 0 | 0 |
| 서울 중랑구 | 9 | 0 | 0 | 0 | 0 |
| 서울 동대문구 | 9 | 0 | 0 | 0 | 0 |
| 서울 서대문구 | 3 | 0 | 0 | 0 | 0 |
| 서울 영등포구 | 7 | 0 | 0 | 0 | 0 |
| **세종 소계** | 23 | 0 | 0 | 0 | 0 |
| 세종 세종특별자치시 | 23 | 0 | 0 | 0 | 0 |
| **울산 소계** | 77 | 0 | 0 | 0 | 0 |
| 울산 남구 | 30 | 0 | 0 | 0 | 0 |
| 울산 동구 | 3 | 0 | 0 | 0 | 0 |
| 울산 북구 | 7 | 0 | 0 | 0 | 0 |
| 울산 중구 | 17 | 0 | 0 | 0 | 0 |
| 울산 울주군 | 20 | 0 | 0 | 0 | 0 |
| **인천 소계** | 195 | 0 | 0 | 0 | 0 |
| 인천 동구 | 5 | 0 | 0 | 0 | 0 |
| 인천 서구 | 55 | 0 | 0 | 0 | 0 |
| 인천 중구 | 23 | 0 | 0 | 0 | 0 |
| 인천 강화군 | 5 | 0 | 0 | 0 | 0 |
| 인천 계양구 | 13 | 0 | 0 | 0 | 0 |
| 인천 남동구 | 6 | 0 | 0 | 0 | 0 |
| 인천 미분류 | 2 | 0 | 0 | 0 | 0 |
| 인천 부평구 | 19 | 0 | 0 | 0 | 0 |
| 인천 연수구 | 36 | 0 | 0 | 0 | 0 |
| 인천 옹진군 | 1 | 0 | 0 | 0 | 0 |
| 인천 미추홀구 | 30 | 0 | 0 | 0 | 0 |
| **전남 소계** | 93 | 0 | 0 | 0 | 0 |
| 전남 고흥군 | 4 | 0 | 0 | 0 | 0 |
| 전남 광양시 | 13 | 0 | 0 | 0 | 0 |
| 전남 구례군 | 3 | 0 | 0 | 0 | 0 |
| 전남 나주시 | 4 | 0 | 0 | 0 | 0 |
| 전남 담양군 | 1 | 0 | 0 | 0 | 0 |
| 전남 목포시 | 8 | 0 | 0 | 0 | 0 |
| 전남 무안군 | 11 | 0 | 0 | 0 | 0 |
| 전남 미분류 | 3 | 0 | 0 | 0 | 0 |
| 전남 순천시 | 17 | 0 | 0 | 0 | 0 |
| 전남 여수시 | 13 | 0 | 0 | 0 | 0 |
| 전남 영광군 | 1 | 0 | 0 | 0 | 0 |
| 전남 완도군 | 1 | 0 | 0 | 0 | 0 |
| 전남 장성군 | 4 | 0 | 0 | 0 | 0 |
| 전남 장흥군 | 2 | 0 | 0 | 0 | 0 |
| 전남 함평군 | 3 | 0 | 0 | 0 | 0 |
| 전남 해남군 | 2 | 0 | 0 | 0 | 0 |
| 전남 화순군 | 3 | 0 | 0 | 0 | 0 |
| **전북 소계** | 97 | 0 | 0 | 0 | 0 |
| 전북 고창군 | 1 | 0 | 0 | 0 | 0 |
| 전북 군산시 | 22 | 0 | 0 | 0 | 0 |
| 전북 김제시 | 4 | 0 | 0 | 0 | 0 |
| 전북 남원시 | 4 | 0 | 0 | 0 | 0 |
| 전북 무주군 | 2 | 0 | 0 | 0 | 0 |
| 전북 부안군 | 1 | 0 | 0 | 0 | 0 |
| 전북 순창군 | 2 | 0 | 0 | 0 | 0 |
| 전북 완주군 | 14 | 0 | 0 | 0 | 0 |
| 전북 익산시 | 25 | 0 | 0 | 0 | 0 |
| 전북 임실군 | 1 | 0 | 0 | 0 | 0 |
| 전북 전주시 | 17 | 0 | 0 | 0 | 0 |
| 전북 정읍시 | 4 | 0 | 0 | 0 | 0 |
| **제주 소계** | 55 | 0 | 0 | 0 | 0 |
| 제주 미분류 | 1 | 0 | 0 | 0 | 0 |
| 제주 제주시 | 41 | 0 | 0 | 0 | 0 |
| 제주 서귀포시 | 13 | 0 | 0 | 0 | 0 |
| **충남 소계** | 148 | 0 | 0 | 0 | 0 |
| 충남 계룡시 | 6 | 0 | 0 | 0 | 0 |
| 충남 공주시 | 7 | 0 | 0 | 0 | 0 |
| 충남 금산군 | 2 | 0 | 0 | 0 | 0 |
| 충남 논산시 | 3 | 0 | 0 | 0 | 0 |
| 충남 당진시 | 8 | 0 | 0 | 0 | 0 |
| 충남 미분류 | 1 | 0 | 0 | 0 | 0 |
| 충남 보령시 | 4 | 0 | 0 | 0 | 0 |
| 충남 부여군 | 2 | 0 | 0 | 0 | 0 |
| 충남 서산시 | 11 | 0 | 0 | 0 | 0 |
| 충남 아산시 | 46 | 0 | 0 | 0 | 0 |
| 충남 예산군 | 6 | 0 | 0 | 0 | 0 |
| 충남 천안시 | 43 | 0 | 0 | 0 | 0 |
| 충남 청양군 | 1 | 0 | 0 | 0 | 0 |
| 충남 홍성군 | 8 | 0 | 0 | 0 | 0 |
| **충북 소계** | 89 | 0 | 0 | 0 | 0 |
| 충북 괴산군 | 1 | 0 | 0 | 0 | 0 |
| 충북 단양군 | 1 | 0 | 0 | 0 | 0 |
| 충북 미분류 | 1 | 0 | 0 | 0 | 0 |
| 충북 보은군 | 1 | 0 | 0 | 0 | 0 |
| 충북 영동군 | 5 | 0 | 0 | 0 | 0 |
| 충북 옥천군 | 2 | 0 | 0 | 0 | 0 |
| 충북 음성군 | 9 | 0 | 0 | 0 | 0 |
| 충북 제천시 | 5 | 0 | 0 | 0 | 0 |
| 충북 증평군 | 2 | 0 | 0 | 0 | 0 |
| 충북 진천군 | 8 | 0 | 0 | 0 | 0 |
| 충북 청주시 | 41 | 0 | 0 | 0 | 0 |
| 충북 충주시 | 13 | 0 | 0 | 0 | 0 |

</details>

## 12. 일반분양 물량 생산 후속 가용성 확인 (2026-12-11 KST)

**REPORTED_OPERATIONAL.** 사용자 제공 V1/V2 및 NEW 01 읽기 전용 검증 보고를 기록한다. V1/V2 기준 main `41cd46714f2cc6f663a940d3254dad99f9eb2140`, 운영 `source_geo`, `peak_source_geo_reader`, `REPEATABLE READ READ ONLY`. NEW 01은 같은 원천 선택 계약을 기준으로 활성 지역 카탈로그 1,689행의 `raw_source`를 확인하고 Excel 원본의 해시·헤더·해당 셀 보존값을 대조했다고 보고했다. 문서 갱신 작업에서는 운영 DB/원본 파일을 독립 재조회하지 않았다. §11의 활성 Market 내부 최초 회차 집계와 외부 보존 검토 키를 결합한 아래 결과는 별개다.

### 12.1 V1/V2 — 기존 공급 및 사업 단위 자료

| 보존 API | 고유 복합키 | 활성 supply observed 일치 | 불일치 |
| --- | ---: | ---: | ---: |
| 일반 APT 모집 | 359 | 1 | 358 |
| 무순위·재공급 등 | 390 | 0 | 390 |
| 합계 (양 API 간 중첩 0) | 749 | 1 | 748 |

키는 `(house_manage_no,pblanc_no)` 문자열 그대로 비교. 보존 원본은 기존 P32 로컬 캡처 `tmp/p32-v-b-live-20261126.json`. 일치 건은 초량3 최초 공고 2026000566. 별도 독립 원문 검토 키 3개 중 활성 공고 일치 2개(고척4 최초 2025000164, 초량3 최초), 고척4 후속 2025910101 미일치. 고척4 두 키는 해당 캡처 기간 밖이다. 일반 endpoint 나머지 358개는 최초 회차 추정 후보이지 정답이 아니다. 교집합이 작은 원인은 미확인.

| 사업 | 유형 | 일반분양/전체 | 비율 | 근거 |
| --- | --- | --- | ---: | --- |
| 고척4 (서울 구로) | 주택재개발 | 576/983 | 58.60% | 활성 DB 검토 패킷; 주택형 7개, 일반 262+특별 314; 후속 39 제외 |
| 초량3 (부산 동구) | 주택재개발 | 236/432 | 54.63% | 보존 P32 검토 원문; 주택형 4개, 일반 99+특별 137; 활성 공고 일치, 활성 주택형 0개 |

고척4 중복 제거 후 활성 DB 패킷 1개 + 보존 원문 재사용 1개 = 2개 사업. 범위 54.63~58.60%는 개별 표본이며 대표 비율이 아니다. 신당10(전체 1,426, 임대 261)은 일반분양 미확인, 철산10·11/과천주공4(활성 주택형 합계 393/287)는 동일 범위 전체 물량 미확인으로 제외. 대연3 입주 범위 분리, 여의도시범 대상 공고 미확인.

제품 reader의 고정 전국 R6 1,566행 중 양수 planned_households 1,134행. 활성 지역 1,689행은 모두 동일 판본 `regional:{source_row}` 근거에 연결. 관측 양수 934행의 의미: 계획공급 총량 415, 사업시행 세대수 309, 정의 미확인 197, 계획공급 13. 나머지 명시 0 137, 미제공 356, 결측 258, 모호 4. 확인 별칭 5건 제외한 카탈로그 3,250 ID는 독립 사업 수가 아니며 지역 미확인 별칭 1,684행의 독립성 미확인. 공식 ID/digest 검증 통과 패킷은 2개.

### 12.2 NEW 01 — 지역 보존 원천의 추가 필드

전국 MOLIT R6 CSV에는 사업시행자 유형과 전체 예정 세대수만 있으며 이번 배정/인원 필드가 없다. 지역은 [normalizer](../../services/data_adapter/regional/normalizer.py)의 `raw_source`를 [regional_catalog](../../services/source_geo/regional_catalog.py)가 전체 정규화 레코드와 함께 `evidence.source_records.payload`에 보존한다. 현재 정규화 수치 필드는 area_m2/bcr_percent/far_percent/households 네 개뿐이다.

| 원천 | 행 | 조합원 수(명) | 조합원 계획 배정(세대) | 토지등소유자 수(명) | 임대(세대) | 면적별 계획 |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 서울 seoul-20260630.xlsx | 496 | 0 | 0 | 0 | 496 | 0 |
| 경기 gg-main.xlsx | 542 | 242 | 260 | 386 | 사업시행 174 / 신축 183 | 270 |
| 경기 gg-special.xlsx | 40 | 36 | 37 | 40 | 사업시행 35 / 신축 38 | 38 |
| 강원 gangwon.xlsx | 13 | 0 | 0 | 0 | 0 | 0 |
| 대구 daegu.xlsx | 188 | 0 | 0 | 0 | 0 | 0 |
| 부산 busan-detail-*.json | 242 | 0 | 0 | 0 | 0 | 0 |
| 인천 incheon.csv | 168 | 0 | 0 | 0 | 0 | 0 |

숫자로 기록된 0은 관측 건수에 포함(적격값 확정과 별개); 공란·대시·미정·현지개량 등 제외. 면적별 계획은 신축 분양/임대 8개 구간 중 하나 이상 숫자 관측이며 완비는 경기 일반 5행, 촉진 0행. 분양 구간은 일반분양 전용 구간이라는 뜻이 아니다. 실제 확정 조합원 배정 및 보류지·기타 배정은 이 지역 1,689행의 원천에서 미확인(기존 개별 검토 패킷과 별개).

| 필드 | 경기 일반 / 촉진 Excel 열 |
| --- | --- |
| 조합원 수 | AI / AJ |
| 토지등소유자 수 | AH / AI |
| 사업시행 조합원 계획 배정 | Q / R |
| 사업시행 임대 | S / T |
| 신축 임대 합계 | AA / AB |
| 신축 분양 면적별 | V:Z / W:AA |
| 신축 임대 면적별 | AB:AD / AC:AE |

서울 계획 임대는 Z. [기존 원천 선택 및 전체 물량 매핑](../../services/data_adapter/regional/sources.json). 동일 원천 행이라도 사업시행과 신축 항목을 임의 혼합하지 않는다.

| 원천 | 양수 전체+임대 | 조합원 수까지 | 계획 배정까지 | 둘 중 하나 이상 | 둘 다 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 서울 | 415 | 0 | 0 | 0 | 0 |
| 경기 일반 | 169 | 133 | 152 | 156 | 129 |
| 경기 촉진 | 35 | 34 | 35 | 35 | 34 |
| 합계 | 619 | 167 | 187 | 191 | 163 |

기타 지역 동시 확보 0행. 경기는 사업시행 전체와 사업시행 임대를 사용. 191행은 계획 배정 187행 + 인원만 추가 4행으로 구성된 **추정 입력 후보**다. 경기 582행 대비 32.8%; 확정 일반분양 물량, 적격 산정률, 독립 사업 수 또는 검증 정답 수가 아니다. 기타 배정 및 0의 의미, 사업 범위·기준시점·물량 보존 등은 적용 전에 확인해야 한다. 서울 415행은 조합원 관련 자료 추가 확보의 우선 후보이지 성공 보장 수치가 아니다.

V1/V2와 NEW 01 완료 범위는 재검증하지 않는다. 신규 원천 호출, 제품 변경, DB 쓰기, P32 재실행은 하지 않았다고 보고했다. 후속 방법 및 범위는 [04 §12](04_DATA_LINEAGE.md#12-일반분양-잔여-물량-추정-확장-연구) 참조.

## 13. Standard 저장 경계

이번 확장은 신규 DDL/테이블 없이 기존 Source & Geo, Market, regional evidence, legal_articles 및 R8 보존 자료를 소비한다. #426은 기존 L5B opt-in과 승인 해시 고정 packet 사용; 신규 원문 적재 및 운영 DB 확인 미완료. [법률 계약](LEGAL_RETRIEVAL_STANDARD.md).

project_review.regional_planned_allocations는 동일 record/source/fields 및 canonical ID를 확인하고 §12.2의 raw_source를 읽는다. 서울 계획 임대(26), 경기 일반 사업시행 임대(19)/계획 배정(17), 경기 촉진 임대(20)/배정(18); 코드상의 열 번호 기준. 서울 공동주택재건축(원천 9열) 한정 종전 가구수(11열) 대리 경로 추가(R2 보존 연구의 열 정의); 경기 유형 미분리로 기존 배정 경로 유지. 실제 운영 원행 재조회 및 회귀 실행 미검증. 신규 물리 열/데이터 적재 완료 아님. #413은 기존 적격 비교 결과와 명시 사용자 확인 인원을 소비하며 새 인원 DB 없음. Snapshot은 live 결과이며 전체 archive 검증 아님. 기존 운영 수치는 재측정하지 않았다.


## Macro 금리 관측 (0009_ecos_interest_rates)

`macro.interest_rate_observations`는 전국 ECOS 일별 금리를 연 % 단위의 `numeric`으로 저장한다. 기본 키는 `(indicator_id, observation_date, revision)`이며, 지표·관측일별 가장 큰 `revision`이 최신 취득값이다. 값이 바뀌면 새 개정 행을 삽입하고 이전 행을 유지한다. `statistics_code`, `item_code`, `retrieved_at`을 저장하고 `snapshot_id`는 `evidence.source_snapshots`를 참조한다. `peak_source_geo_reader`에 스키마 사용 및 테이블 조회 권한을 부여한다.
