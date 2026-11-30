# DB-L2 Source & Geo 계약과 표본 적재

DB-L3 전체 공간 적재와 후속 검증은 [DB-L3 실행 결과](DB_L3.md)를 참조한다. 아래 수치와 건물 해시 결속 한계는 DB-L2 실행 당시 기록이다.

기준: main `6065cfd`, PostgreSQL 17 / PostGIS 3.7, Source & Geo DB `source_geo`. Business DB와 Vector DB는 대상이 아니다. 서비스 읽기 경로와 기존 파일 기반 인덱스는 변경하지 않는다. 실행자는 접근 권한과 원천 파일을 별도로 준비한다. 비밀번호와 DSN을 코드, 명령 기록, PR에 넣지 않는다.

## 계약

`migrations/0001_source_geo.sql`, `0002_market_planning_contract.sql` 순서. **빈 Source & Geo DB에서만**, 실제 DB 이름을 독립 확인한 다음 각 SQL을 `psql -X -v ON_ERROR_STOP=1 -f <file>`로 적용한다. 각 파일은 트랜잭션이고 `evidence.schema_migrations`에 버전을 기록한다. 두 번 실행하도록 설계된 DDL이 아니다. 이미 적용된 버전은 재실행하지 않는다. 로더는 `current_database() = source_geo`를 요구한다. 외래 키는 필수가 아니다.

- `evidence.source_snapshots`, `source_records`, `legal_articles`, `official_notices`, `contract_disclosures`, `building_registry`: 출처·해시·판본·원문 관측 상태를 보존한다. `NULL`인 기준일/수집일을 파일명이나 다른 날짜로 채우지 않는다. 법률 발췌 8건의 검증 상태는 `blocked`다.
- `catalog.redevelopment_projects`의 키는 `(snapshot_id, source_row)`. 한 스냅샷의 중복 관측도 원본 순번으로 보존한다. `site_identity_links`는 근거별 후보이며 같은 이름만으로 정체성을 확정하지 않는다.
- `geo.parcel_editions`, `parcels`: `(edition, pnu)` 및 `(edition, source_shard, source_row)` 유일성. PNU는 19자리 문자열. `building_editions`, `buildings`: `(edition, source_shard, source_row)`; 원천 건물 ID와 PNU는 별도 값이다. 도형은 EPSG:5186, 유효한 Polygon/MultiPolygon, GiST. 면적은 지적 인덱스의 원본 좌표계 면적이다.
- `geo.spatial_references`, `planning_zones`, `site_parcel_memberships`: 원천 판본과 관측을 분리한다. R8 참고 교차 344건의 `official_membership`은 NULL, `status=reference_unverified`; `blocked` 해제나 공식 편입 판정을 하지 않는다.
- `market.apartment_complexes`, `apartment_transactions`, `sale_announcements`, `housing_models`, `subscription_competition`, `occupancy_records`: 소스 관측·공고·모델·경쟁률·입주를 각각 구분한다. 거래는 `(snapshot_id, page_key, row_ordinal)`이고 공개 필드가 같은 거래를 중복으로 간주하지 않는다. 경쟁률 `record_key`는 원천 유형에 따라 기존 P32 정규화에서 구성해야 한다. 입주월 미상은 NULL. 이번 적재는 지정 공고 1건만 수행했다. DB-L4는 해당 원천별 정규화·복합키 충돌/수정 이력을 적용하기 전 계약 테스트와 호환성 검증을 추가해야 한다.

## 실행

Python 3.12, psycopg 3 및 표본 검증에 Shapely 2 필요. `SOURCE_GEO_POSTGRES_DSN`은 승인된 비밀 경로로 전달한다. IAP 터널을 사용할 때 터널과 자격 증명의 생성·종료는 실행자가 별도로 관리한다. 외부 API 호출 없음.

```text
python -m unittest services.source_geo.test_ingest -v
python -m services.source_geo.ingest small --membership-csv <r8-d-parcels.csv> --notices-csv <p32-v-b-final/notices.csv> --boundary-project <r8-d-projects.json> --boundary-file <gocheok-city.json> --boundary-file <daeheung2-city.json> --boundary-file <guwol-city.json>
python -m services.source_geo.ingest parcels --index <parcels-11.sqlite> --archive <AL_D002_11_20261108.zip> --limit 50000
python -m services.source_geo.ingest buildings --index <buildings-ready.sqlite> --archive <AL_D010_11_20261109.zip> --archive <AL_D010_41_20261109.zip> --limit-per-region 50000
python -m services.source_geo.verify --seoul-index <parcels-11.sqlite> --gyeonggi-index <parcels-41.sqlite>
```

경기 지적도 별도의 `parcels` 명령으로 처리한다. 지적 ZIP 해시는 SQLite 판본 장부와 비교하고 다른 해시면 중단한다. 빌딩 인덱스 메타데이터에는 ZIP 해시가 없어 판본명과 입력 ZIP 해시를 기록하지만 **전체 인덱스와 ZIP의 해시 결속은 미검증**이다. 양 지역 최초 형상 각 1개는 원본 SHP와 별도로 일치했다. 전체 작업 전 원본·인덱스 결속 및 나머지 shard 확인이 필요하다. 빌딩은 기존 인덱스 EPSG:4326 형상을 5186으로 변환한다.

DB-L3은 결과 JSON의 `last_index_id` / 지역별 `last_index_ids`를 저장하고 다음 호출의 `--after-id`, `--after-seoul-id`, `--after-gyeonggi-id`에 제공한다. 커서는 **같은 불변 SQLite 파일에서만** 유효하다. 적재 충돌 시 기존 행과 SQLite 속성·형상을 대조하고 다르면 트랜잭션을 중단한다. 이어쓰기 전 기존 표본의 인덱스 ID 경계를 검증한다. 전체 적재 실행은 별도 승인 대상이다.

## 2026-11-28 적용 및 측정

- 스키마 2개 마이그레이션: 실제 DB에서 각각 롤백 사전검사 후 적용. R6 1,566; 조문 8; 신원 근거 5; 고시 근거 5; BuildingHUB 관측 56; KIND 계약 공시 3; 지정 청약 공고 1; 참고 경계 3; 참고 사업–필지 344. **KIND 3건은 OpenDART 16건이 아니다.** OpenDART 16건 원본은 확인된 로컬 경로가 없어 미적재다.
- 지적 서울·경기 각 50,000건, 건물 서울·경기 각 50,000건. 원본 SQLite는 유효 인덱스에서 선택하므로 이번 표본 입력의 추가 제외 0; 전체 건물 인덱스의 기존 제외 65건은 별도다. 최초 적재는 지적 6.222초·6.908초, 건물 17.130초. 네 지역 앞부분 순차 표본으로 전국 공간 크기를 대표한다고 보장하지 않는다.
- 동일 입력 재실행 시 소규모 및 공간 신규 삽입 0. 10개 PNU에 대해 SQLite 형상과 PostGIS 공간 술어 일치, 구멍 1·MultiPolygon 1 포함. 전체 적재 표본 200,000개에서 invalid / SRID 불일치 0; 지적 Polygon 내부 링 785개와 MultiPolygon 2개, 건물 Polygon 내부 링 23개 확인. 인덱스 속성과 도형의 충돌 검사는 이후 추가했고 5개씩 커서 재실행으로 확인했다.
- 100,000 지적의 테이블 60,817,408B + 전체 인덱스 18,415,616B = 79,233,024B; GiST 4,718,592B. 100,000 건물의 테이블 53,723,136B + 전체 인덱스 14,745,600B = 68,468,736B; GiST 4,571,136B. 최초 적재 시간 기준 각각 약 7,615 / 5,838행/초. 첫 지적 두 작업과 건물 작업의 WAL LSN 증가 합 195,175,256B. WAL 생성량은 영구 보유량이 아니다.
- `df` 가용 공간 시작 24,279,588,864B, 종료 23,962,738,688B, 1초 간격 75회 표본 중 최저 23,880,724,480B. 최저와 종료의 차이 82,014,208B는 임시·WAL 등 혼합 고수위의 근사치이며 개별 원인별 실제 peak가 아니다. DB 통계의 temp_bytes 증가는 0이지만 임시 테이블 파일 전체를 뜻하지 않는다.
- 단순 선형 추정: 지적 6,110,547행 × 792.33B + 건물 2,993,871행 × 684.69B = 총 약 **6.89GB** (표본 포함, 테이블+모든 인덱스). 표본 외 남은 부분 약 6.74GB. 현재 가용량상 단계적 적재는 가능성이 높지만 나머지 형상 분포, 인덱스 성장, WAL·동시 작업과 임시 공간의 실제 peak를 반영하지 않아 30GB 충분을 보장하지 않는다. 재평가 후 DB-L3 실행 여부를 결정한다.

원천 ZIP·대형 SQLite·API 응답은 커밋하지 않았다. 계획구역, 시장 거래·단지·모델·경쟁률·입주 전체와 추가 원본/신원 대사는 후속이다. 실제 사업의 공식 범위, 법률 적용 및 금융 활용을 이 적재로 승인하지 않는다.

## Administrative boundary source assessment and synthetic fixture

The current implementation is a disabled-by-default synthetic-only contract. No real administrative dataset has been acquired or loaded. The migration `0005_administrative_boundaries.sql` is unexecuted against production. The import command accepts a normalized GeoJSON FeatureCollection explicitly marked `synthetic: true`, `crs: EPSG:4326` or `EPSG:5186`, and properties `level`, `code`, `name`. It validates geometry, code lengths and duplicates and writes a single transaction. The edition and reference date are supplied explicitly. It rejects non-synthetic input.

`python -m services.source_geo.administrative_ingest <fixture.json> --edition <id> --classification legal --reference-date YYYY-MM-DD`

The command requires `SOURCE_GEO_POSTGRES_DSN` and database name `source_geo`. Only run against an isolated fixture database. `ATLAS_ADMIN_BOUNDARY_EDITION` enables read-only lookup of an imported synthetic edition in Postgres mode. Synthetic geometry is clearly labelled as such. The current reader also rejects non-synthetic editions. Real ingestion, data validation, permission review and deployment are separate future work.

Official candidate sources reviewed on 2026-11-30:

- [MOLIT nationwide legal eup/myeon/dong standard data](https://www.data.go.kr/data/15029173/standard.do) describes nationwide legal districts and mentions zipped shapefiles. The catalog lists WMS/LINK, real-time updates, and Korea Open Government License type 1 attribution. Actual file edition, identifiers, CRS, geometry validity, exact acquisition path, third-party rights, standalone redistribution, public-service deployment and overseas provision were not verified. No file was acquired. The [KOGL type 1 terms](https://www.kogl.or.kr/info/licenseType1.do) generally allow commercial use and online sharing with attribution. The catalog license label alone does not resolve the separate spatial-data and third-party conditions.
- [MOLIT administrative district map](https://www.data.go.kr/data/15059008/openapi.do) lists nationwide sido, sigungu, eup/myeon/dong and ri API layers, real-time updates, a January 2025 temporal reference, type 1 attribution and third-party rights. The page does not establish a suitable downloadable edition, CRS or self-hosted redistribution and overseas permissions. Administrative-dong and legal-dong are distinct classifications and cannot be substituted.
- [MOIS sigungu legal boundaries](https://www.data.go.kr/data/15153310/openapi.do) describes a JSON API sourced from the Korea Local Information Research & Development Institute and lists unrestricted usage. Coverage, CRS, edition, exact geometry/identifiers, public redistribution and overseas provision remain unverified.
- [MOLIT legal district WMS/WFS](https://www.data.go.kr/data/15123903/openapi.do) describes nationwide legal sigungu, eup/myeon/dong and ri boundaries with type 1 attribution, LINK and real-time update metadata. This is an API description, not a verified permission to archive and redistribute a downloaded edition.

The product frontend has no references to `/api/atlas/reference-wfs` or `/api/atlas/reference-wms`. The server retains those opt-in preview routes and their regression tests. The optional Guro-gu preview instructions in `services/review_ui/README.md` describe a legacy frontend flow absent from the current product. Planning, address resolution and reference intersections have separate external dependencies. Administrative context does not supply roads, imagery, a general basemap or a redevelopment boundary.
