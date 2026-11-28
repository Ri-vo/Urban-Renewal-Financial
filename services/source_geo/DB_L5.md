# DB-L5 Source & Geo 백엔드 연결 (부분 구현, 전환 보류)

기준: 미병합 DB-L4 PR #217 위의 스택 PR. Source & Geo DB만 사용하며 Business 및 Vector DB에는 연결하지 않는다.

## 설정과 배포

1. `requirements-atlas.txt`를 설치하고 `migrations/0004_parcel_address_index.sql`을 Source & Geo DB에 `psql -X -v ON_ERROR_STOP=1 -f ...`로 적용한다. 이 파일은 `CREATE INDEX CONCURRENTLY`를 사용하므로 별도의 트랜잭션으로 감싸지 않는다. 실패 또는 중단으로 동일 이름의 invalid 인덱스가 남으면 운영자가 확인 후 정리해야 한다. 이 마이그레이션은 레코드를 변경하지 않는다.
2. 전용 로그인에 Source & Geo DB의 CONNECT, `geo`, `catalog`, `evidence`, `market` 스키마의 USAGE 및 필요한 테이블 SELECT만 부여한다. 기존 DB의 `peak_source_geo_reader`는 기본 read-only 트랜잭션이며 슈퍼유저와 쓰기 권한이 없다. 비밀번호는 DB VM의 root 전용 `/etc/peak-source-geo-reader-password`에 있다. 배포 환경에서는 승인된 비밀 경로로 주입한다. 비밀번호를 명령 인자, 로그, Git에 기록하지 않는다.
3. `URF_SOURCE_GEO_MODE=postgres`와 환경변수 `URF_SOURCE_GEO_POSTGRES_DSN`을 설정한다. 이 DSN은 전용 읽기 계정, Source & Geo DB와 해당 서버에서 실제로 도달할 수 있는 호스트를 가리켜야 한다. 원격 백엔드 VM의 네트워크 경로는 아직 검증되지 않았다. IAP 터널의 `127.0.0.1`은 터널이 실행 중인 컴퓨터에서만 유효하다. 값을 생략하거나 연결이 실패하면 DB 적용 경로는 503을 반환하며 파일로 대체하지 않는다.
4. 명시적으로 파일 경로를 사용하려면 `URF_SOURCE_GEO_MODE=file` 또는 해당 변수 미설정 상태에서 기존 `ATLAS_PARCEL_EXTRACT`, `ATLAS_PARCEL_INDEX`, `ATLAS_BUILDING_INDEX`와 선택적 `ATLAS_POSTGIS_DSN` 설정을 사용한다. 잘못된 모드 값은 오류다. 기존 R6 검토 레지스트리의 파일과 해시 검사는 두 모드 모두 필요하다.

## 연결 범위와 보류된 범위

PostGIS에 연결된 경로는 `/api/atlas/parcels`, `/api/atlas/candidate-outlines`, `/api/atlas/address-search`, `/api/atlas/parcel-details`, 그리고 이 필지 인벤토리를 쓰는 reference intersection이다. `/api/atlas/buildings`와 `/api/atlas/catalog`도 DB를 사용한다. 공간 레코드는 고정된 AL_D002/AL_D010 원본 에디션과 해시를 검증한다. PNU·주소 조건과 GiST 공간 인덱스로 후보를 제한하고, 기존 좌표 변환 및 멤버십 로직을 재사용한다. R6 검토 결과는 DB에 없는 독립 증거이므로 기존 해시 검증된 레지스트리를 계속 사용한다.

다음은 DB 오류에 따른 대체가 아니라 현재 두 모드에서 명시적으로 유지되는 기존 제공 경로다. DB 모드만으로 전체 기능을 제공하지 않으며 전체 백엔드의 DB 전환은 보류한다.

* R8 공식 식별, 일정, 법적 경계 및 멤버십: 기존 해시 고정 보고서. DB의 344개 행은 `reference_unverified`이고 현재 응답에 필요한 사실·출처·집합 전체와 동일하지 않다. 공식 경계로 승격하지 않는다.
* B1 원천 및 법률·고시 응답, 건축물대장: 기존 녹화 자료/기존 공급자. DB의 일부 원문 발췌와 상태는 현재 응답 전체를 재현할 근거가 아니다.
* D11: 기존 OpenDART 공급자. DB-L4의 16건은 `derived_report_only` 요약으로 원문 공시가 아니므로 기존 원문 응답으로 반환하지 않는다.
* P32 거래·단지·공급·청약·입주·미분양 및 가격 적용: 기존 `P32_MARKET_SNAPSHOT`. DB의 원시 관측에는 기존 8개 사이트의 검토된 스냅샷 바인딩, 좌표·거리, 비교군과 채택 버전이 완전하게 저장되지 않았다. 불확실한 연결을 자동 확정하거나 원시 거래를 중복 제거하지 않는다. 파일 스냅샷이 없으면 기존 계약대로 503이다.
* 계획 및 공식 경계 공급 경로는 기존 구현을 유지한다. DB의 무도형 계획 목록을 경계로 표시하지 않는다.

이들 경로의 DB 전환에는 버전별 검토된 근거·원문 및 Site/거래/단지 연결을 DB에 재현하고, 기존 응답과 적용 워크플로를 비교하는 후속 구현이 필요하다. 검증된 자료가 없는 링크는 NULL/미확인으로 유지해야 한다.

## 검증

로컬 IAP 터널 등을 별도로 설정한 뒤 비밀 DSN을 환경에만 주입하고 `ATLAS_PARCEL_INDEX`, `ATLAS_BUILDING_INDEX`에 기존 SQLite 경로를 설정한다. 선택적으로 `P32_MARKET_SNAPSHOT`을 지정하고 저장소 루트에서 `python -m services.source_geo.verify_l5_backend`를 실행한다. 결과는 두 지역 HTTP 응답, PNU와 공간 식별자·속성·좌표 허용오차, R6 및 기존 R8/P32 응답, GiST/PK 실행 계획과 쓰기 거부를 요약한다. P32 비교는 동일한 파일 기반 경로끼리의 회귀 검사이며 DB 연동 검증이 아니다. 비밀번호나 DSN은 출력하지 않는다.

`python -m pytest -q tests/test_source_geo_backend.py tests/test_atlas_index_build.py tests/test_atlas_membership_api.py tests/test_atlas_buildings.py tests/test_atlas_catalog.py`로 모드, 실패, 기존 계약을 검증한다. SQLite와 DB의 viewport 순서는 다를 수 있으므로 검증 스크립트는 동일 PNU/건물 ID, 속성, 기하를 비교한다. DB의 `inventory_mode` 값은 기존 계약의 `postgis`이며 파일 모드의 `file`과 다르다.
