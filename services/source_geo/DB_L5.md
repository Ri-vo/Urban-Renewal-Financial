# DB-L5 Source & Geo 백엔드 연결

기준: 미병합 DB-L4 PR #217 위의 스택 PR. Source & Geo DB만 사용하며 Business 및 Vector DB에는 연결하지 않는다.

## DB-L5-D 최종 통합 범위와 운영 인계

지원 범위는 기록된 서울·경기 필지·건물·주소와 후보, R6 카탈로그, R8 고정 멤버십 근거, B1 기록된 사업지·고시·계획 및 건축물대장 첫 페이지, 명시적으로 선택한 P32 검토 스냅샷이다. DB 모드는 이 소비자의 이전 런타임 증거 파일로 장애 대체하지 않는다. 애플리케이션 템플릿과 개발 fixture, 파일 모드 및 VWorld·BuildingHUB live·OpenDART 등 의도된 외부 공급자는 유지한다. 파일 기반 테스트나 적재 도구의 원본 입력은 별도 의존성이다. 공식 전체 경계·필지 소속, 자료 최신성·권리, 실제 가격 승인 및 재무 적합성을 보증하지 않는다.

법률 기본 고시와 확장 이력은 별도 연결 묶음으로 읽어 확장 실패가 기본 고시를 제거하지 않는다. 문서의 snapshot/record 상태와 원천 식별자, 바이트 해시가 맞아야 하며 실패 진단은 누락·DB 불가·무결성 범주만 남긴다. 뷰포트의 줌·행 제한 또는 빈 결과로 응답이 결정되면 R8 증거를 불러오지 않는다. 기존 P32 캐시와 승인·재생 계약은 변경하지 않았다.

2026-11-29 로컬 IAP를 통한 앱 읽기 계정 검증에서 DB 신원과 쓰기 거부, 0004 기록·유효 인덱스를 확인했다. 실제 HTTP 13개 비교는 필지·건물·주소·후보·R6·R8·B1·P32에서 일치했고, 독립 B1 recorded 건축물대장 소비자도 실제 DB와 파일 기준이 일치했다. 연결 실패의 503은 확인했으며, 조작된 무결성 및 누락은 오프라인 회귀로 검사했다. 원격 백엔드 경로와 릴리스 검증은 미수행이다. 다음 절의 날짜가 있는 구현 기록과 수치는 역사적 증거이며 현재 운영 승인이나 전체 배포 완료를 뜻하지 않는다.

배포 전 0001–0003 및 해당 데이터와 고정 패킷·검토 P32 판본 적재, 읽기 전용 권한과 비밀 주입, 원격 네트워크 경로 및 기동 검증이 필요하다. 0004는 아래와 같이 autocommit에서 실행하고 실패 시 invalid 인덱스를 확인한다. DB-L6 수집·발행 및 DB-L7 백업·복구는 별도 범위다.

## DB-L5-C P32 스냅샷 연결 — 당시 검증

원천 관측 DB-L4, 검토 스냅샷 생성 및 DB 등록, 런타임 선택은 별개다. 별도 쓰기 계정의 `SOURCE_GEO_POSTGRES_DSN`을 환경에만 주입한 뒤 `python -m services.source_geo.ingest_l5c_market <snapshot.json> --sha256 <검토한-원본-SHA256>`을 실행한다. 기존 evidence 패킷에 정확한 UTF-8을 저장하고 같은 ID의 충돌을 거부한다. 해시는 검토나 가격 승인 자체를 증명하지 않는다. 운영에는 검토된 자료만 등록한다.

런타임은 `URF_SOURCE_GEO_MODE=postgres`, 읽기 계정 `URF_SOURCE_GEO_POSTGRES_DSN`, 명시적 `URF_P32_SNAPSHOT_SHA256`을 사용한다. 새 스냅샷은 새 해시로 등록 후 설정을 명시적으로 바꾼다. PostgreSQL에서는 파일로 대체하지 않는다. 검증한 불변 판본은 프로세스별 최대 2개 캐시에 남아 같은 DSN·해시에 한해 DB 장애 중 사용 가능하며, 다른 DSN이나 해시는 새 DB 조회가 필요하다. 캐시는 DB의 사후 변조를 재검사하지 않으므로 DB 쓰기 권한과 판본 불변성을 운영에서 보장해야 한다. 파일 모드는 기존 `P32_MARKET_SNAPSHOT`을 유지한다.

HTTP `evidence_version`은 전체 스냅샷이 아닌 선택 사이트의 근거에 결속된다. 따라서 다른 사이트만 변경된 새 스냅샷은 기존 선택을 무효화하지 않는다. `_approved_adoption`은 증거 버전에서 제외되지만 Preview와 Apply가 승인 상태·가격·표본·대상 행을 각각 검증하고 확인 토큰에 전체 승인 레코드를 결속한다. 승인 변경이나 철회 후 이전 확인을 사용할 수 없다. 선택 사이트의 근거·표본 변경은 기존 버전 검사로 거부한다. 성공한 operation의 재생은 DB 가용성과 무관하다.

DB 패킷은 Finance Apply의 세션 락 밖에서 미리 읽는다. 락 안에서 DB 선택 설정과 현재 세션·근거·표본·승인을 다시 검증한 뒤 원자적으로 변경한다. 읽는 동안 선택이 바뀌면 적용을 거부한다. 성공한 명령 재생도 기존 중복 명령 검사로 반환하지만, 재생 요청의 사전 DB 읽기는 캐시가 비어 있고 DB가 장애일 때 지연될 수 있다.

보존 스냅샷은 12,792,058바이트, SHA-256 `7e647b5ce9cac0e7044ab9a771a1980c96618739b78059306de3433eef9cc478`이다. 실제 Source & Geo DB에서 두 차례 적재, 읽기 계정으로 파일 경로 없이 8개 사이트 조회, 72개 파일·DB HTTP 응답 일치를 확인했다. 별도 `p32:test-only:<무작위 ID>`에 저장한 합성 승인으로 적용·재생·재계산·Undo를 검증했고, 운영 선택은 `p32:reviewed-snapshot`으로 제한된다. 실제 가격 승인이나 거래별 원천 연결을 검증한 것은 아니다. IAP 경유 단일 측정에서 첫 로드 3,630ms, 캐시 로드 0.031ms였다.

`python -B -m pytest -q tests/test_p32_postgres_repository.py tests/test_l5c_market_registration.py tests/test_p32_market_intelligence.py tests/test_p32_market_analysis.py tests/test_p32_adoption.py tests/test_source_geo_backend.py`에서 37개와 5개 서브테스트가 통과했다. PostgreSQL 모드 Chrome 1440px에서 고척 시장 기간·단지 제외, Finance 왕복, Atlas·Screening 복귀와 페이지 오류 0건을 확인했다. 종료 중 취소된 HTTP 요청의 연결 종료 로그가 있었다.

실제 PostgreSQL에서 `python -B -m tests.p32_l5c_live`는 별도 `p32:test-only:integrity:<무작위 ID>`의 합성 승인·대표 크기 패킷을 롤백 트랜잭션에만 저장하여 충돌 등록, 손상 패킷, 누락 판본 및 DB 연결 실패의 cold/warm 캐시 경계를 검증한다. 실행에는 승인된 쓰기 DSN `SOURCE_GEO_POSTGRES_DSN`과 보존본 경로 `P32_REPRESENTATIVE_SNAPSHOT`이 필요하다. 실제 근거와 승인 레코드는 변경하지 않는다. IAP 경유 12,793,586바이트의 단일 진단 측정에서 최적화 전 cold 명령/락은 1,161/1,160ms, 최적화 후 1,197/3.58ms, warm 명령/락은 3.97/3.44ms였다. 이는 성능 보장이 아니다. DB-L5-D 소비자 인계와 DB-L6 수집·스냅샷 생성·발행 자동화는 별도 범위다.

## 설정과 배포

1. `requirements-atlas.txt`를 설치하고 `migrations/0004_parcel_address_index.sql`을 Source & Geo DB에 `psql -X -v ON_ERROR_STOP=1 -f ...`로 적용한다. 이 파일은 `CREATE INDEX CONCURRENTLY`를 사용하므로 별도의 트랜잭션으로 감싸지 않는다. 실패 또는 중단으로 동일 이름의 invalid 인덱스가 남으면 운영자가 확인 후 정리해야 한다. 이 마이그레이션은 레코드를 변경하지 않는다.
2. 전용 로그인에 Source & Geo DB의 CONNECT, `geo`, `catalog`, `evidence`, `market` 스키마의 USAGE 및 필요한 테이블 SELECT만 부여한다. 기존 DB의 `peak_source_geo_reader`는 기본 read-only 트랜잭션이며 슈퍼유저와 쓰기 권한이 없다. 비밀번호는 DB VM의 root 전용 `/etc/peak-source-geo-reader-password`에 있다. 배포 환경에서는 승인된 비밀 경로로 주입한다. 비밀번호를 명령 인자, 로그, Git에 기록하지 않는다.
3. `URF_SOURCE_GEO_MODE=postgres`와 환경변수 `URF_SOURCE_GEO_POSTGRES_DSN`을 설정한다. 이 DSN은 전용 읽기 계정, Source & Geo DB와 해당 서버에서 실제로 도달할 수 있는 호스트를 가리켜야 한다. 원격 백엔드 VM의 네트워크 경로는 아직 검증되지 않았다. IAP 터널의 `127.0.0.1`은 터널이 실행 중인 컴퓨터에서만 유효하다. 값을 생략하거나 연결이 실패하면 DB 적용 경로는 503을 반환하며 파일로 대체하지 않는다.
4. DB-L5-A 증거를 별도 쓰기 권한 계정으로 `SOURCE_GEO_POSTGRES_DSN` 환경변수에 주입한 다음 `python -m services.source_geo.ingest_l5a`로 적재한다. 기존 R6 카탈로그 전체가 원본과 다르거나 기존 건축물대장 행이 캡처와 다르면 트랜잭션이 실패한다. 원본 해시와 기존 행을 확인하며 반복 실행 가능하다. 앱 계정에는 쓰기 권한을 주지 않는다. 기존 `evidence.source_snapshots`, `evidence.source_records`, `evidence.building_registry`를 사용하며 새 스키마는 없다.
5. 명시적으로 파일 경로를 사용하려면 `URF_SOURCE_GEO_MODE=file`을 명시하고(변수 미설정의 서버 기본값은 `postgres`다, #247) 기존 `ATLAS_PARCEL_EXTRACT`, `ATLAS_PARCEL_INDEX`, `ATLAS_BUILDING_INDEX`와 선택적 `ATLAS_POSTGIS_DSN` 설정을 사용한다. 잘못된 모드 값은 오류다.

## 연결 범위와 보류된 범위

PostGIS에 연결된 경로는 `/api/atlas/parcels`, `/api/atlas/candidate-outlines`, `/api/atlas/address-search`, `/api/atlas/parcel-details`, 그리고 이 필지 인벤토리를 쓰는 reference intersection이다. `/api/atlas/buildings`와 `/api/atlas/catalog`도 DB를 사용한다. 공간 레코드는 고정된 AL_D002/AL_D010 원본 에디션과 해시를 검증한다. PNU·주소 조건과 GiST 공간 인덱스로 후보를 제한하고, 기존 좌표 변환 및 멤버십 로직을 재사용한다. R6의 검토 레지스트리와 원천 manifest는 해시 고정된 증거 문서로 DB에서 읽고, 검토 원천의 스냅샷 및 카탈로그 행과 기존 검증 함수를 대조한다. DB 모드에서 R6 원천 데이터 파일을 읽지 않는다.

BuildingHUB의 기존·현재 페이지 패킷과 B1 건축물대장 첫 페이지 기록을 고정 해시로 읽는다. 현재 BuildingHUB 캡처의 56개 관측 행은 `building_registry`와 정확히 일치해야 하며, 페이지별 범위·건수·시각·누락값은 원본 패킷을 그대로 사용한다. B1 기록은 기존 분류·정규화 함수를 재사용하고 `legal_dong_first_page` 범위를 유지한다. 건축물대장 live 공급자는 변경하지 않았다. 어느 캡처도 전국 또는 사업지 전체의 완전성을 뜻하지 않는다. 패킷 또는 관측 행이 없거나 다르면 파일로 대체하지 않고 해당 증거를 미확인/실패로 반환한다.

다음은 DB 오류에 따른 대체가 아니라 현재 두 모드에서 명시적으로 유지되는 기존 제공 경로다. DB 모드만으로 전체 기능을 제공하지 않으며 전체 백엔드의 DB 전환은 보류한다.

* R8 공식 식별·일정·법적 경계·멤버십 기록은 아래 DB-L5-B 경로에서 DB의 해시 고정 보고서로 재현한다. 기존 344개 `reference_unverified` 관계는 공식 경계가 아니다.
* B1 고척4 법률·고시 및 관련 이력은 아래 DB-L5-B 법률 증거 경로를 사용한다. 나머지 live 공급자는 기존 동작을 유지한다.
* D11: 기존 OpenDART 공급자. DB-L4의 16건은 `derived_report_only` 요약으로 원문 공시가 아니므로 기존 원문 응답으로 반환하지 않는다.
* P32 거래·단지·공급·청약·입주·미분양 및 가격 적용: 위 DB-L5-C 스냅샷 연결을 참조한다. DB의 원시 관측만으로 기존 8개 사이트의 검토된 바인딩·거리·비교군을 재구성하지 않는다. 불확실한 연결을 자동 확정하거나 원시 거래를 중복 제거하지 않는다.
* 계획 및 공식 경계 공급 경로는 기존 구현을 유지한다. DB의 무도형 계획 목록을 경계로 표시하지 않는다.

지원 범위 밖의 경로를 DB로 전환하려면 버전별 검토된 근거·원문 및 Site/거래/단지 연결과 소비자 검증이 필요하다. 검증된 자료가 없는 링크는 NULL/미확인으로 유지해야 한다. DB-L6의 자동 수집·갱신과 DB-L7의 백업·복구는 이 수동 적재 도구의 범위 밖이다.

## 검증

DB-L5-A 로컬 회귀: `python -m pytest -q tests/test_source_geo_l5a.py tests/test_source_geo_backend.py tests/test_atlas_catalog.py tests/test_atlas_buildings.py tests/test_atlas_index_build.py tests/test_atlas_membership_api.py tests/test_legal_history.py tests/test_identity_graph.py tests/test_administrative_identity.py tests/test_data_adapter.py tests/test_data_adapter_lookup_reuse.py experiments/r6-nationwide-catalog/test_r6.py` → 92 passed, 13 subtests. `test_source_geo_l5a.py`는 보존된 원본으로 구성한 SQL 모의 행과 파일 응답의 필터·페이지·빈 결과, BuildingHUB 이력 및 건축물대장 응답을 비교하고 누락·변조, 반복 적재와 충돌 거부를 검사한다. 실제 PostgreSQL 트랜잭션이나 배포 DB 마이그레이션 검증은 아니다. 이 문단은 최초 L5-A 로컬 테스트 기록이다. 이후 실제 DB 검증은 아래 DB-L5-B 결과와 로컬 IAP 절차를 참조한다.

건물 viewport는 SQLite와 PostgreSQL 양쪽에서 bounding box 후보를 순차 검사하고 정확히 교차하는 건물이 제한을 초과할 때만 `feature_limit`을 표시한다. 따라서 교차하지 않는 후보가 앞에 많아도 실제 교차 건물을 누락하지 않는다. 이 변경은 기존 좌표 변환과 에디션 검사를 유지하며, 후보가 많은 viewport에서는 더 많은 행을 읽을 수 있다. 로컬 합성 픽스처의 후보 초과 회귀를 포함해 아래 집중 테스트 23건과 6개 subtest가 통과했다. 이 문단은 최초 변경 당시 기록이며 이후 실제 DB와 브라우저 검증 결과는 아래에 기록한다.

로컬 IAP 터널 등을 별도로 설정한 뒤 비밀 DSN을 환경에만 주입하고 `ATLAS_PARCEL_INDEX`, `ATLAS_BUILDING_INDEX`에 기존 SQLite 경로를 설정한다. P32 비교에는 `P32_MARKET_SNAPSHOT`과 같은 내용의 DB 판본 해시 `URF_P32_SNAPSHOT_SHA256`을 함께 지정하고 `python -m services.source_geo.verify_l5_backend`를 실행한다. 파일 모드와 PostgreSQL 모드를 실제로 전환하며, 비밀번호나 DSN은 출력하지 않는다.

`python -m pytest -q tests/test_source_geo_backend.py tests/test_atlas_index_build.py tests/test_atlas_membership_api.py tests/test_atlas_buildings.py tests/test_atlas_catalog.py`로 모드, 실패, 기존 계약을 검증한다. SQLite와 DB의 viewport 순서는 다를 수 있으므로 검증 스크립트는 동일 PNU/건물 ID, 속성, 기하를 비교한다. DB의 `inventory_mode` 값은 기존 계약의 `postgis`이며 파일 모드의 `file`과 다르다.

## DB-L5-B 부분 구현: R8 및 B1 계획 기록

R8의 해시 고정 보고서 6개와 provenance projection 1개를 기존 `evidence.source_snapshots`·`evidence.source_records`에 보존한다. DB 모드는 매 요청에서 문서 해시를 확인하고 기존 lineage·도메인 검증을 재사용한다. 40개 기록의 사업 ID, PNU, 판본, 상태 및 출처가 유지된다. 기존 344개 `reference_unverified` 관계를 공식 편입으로 승격하지 않는다. DB 또는 자료가 없거나 해시가 다르면 파일로 대체하지 않는다.

B1 `zones`·`land_use` recorded lookup은 기존 manifest와 두 원문 응답을 DB에서 검증해 재생한다. 제한된 기존 기록이며 공식 경계나 법적 판단이 아니다. DB-L3 계획 576,709행은 형상 없는 `attribute_only_unverified`로 유지한다. `/api/atlas/planning`의 VWorld 공간 경계는 의도된 live 공급자이며 아래 법률·고시 기록은 DB로 전환했다.

### 재현 및 실행 결과

승인된 쓰기 계정 DSN을 `SOURCE_GEO_POSTGRES_DSN`에 프로세스 환경으로만 주입한다. `--source-root`는 고정 해시와 바이트가 일치하는 체크아웃 또는 Git archive를 지정한다. CRLF 변환본은 해시 검사를 통과하지 못한다. 각 적재기는 문서 전체를 한 트랜잭션에 기록하고 기존 행의 충돌을 거부한다.

```text
python -m services.source_geo.ingest_l5b_r8 --source-root <pinned-source-root>
python -m services.source_geo.ingest_l5b_planning --source-root <pinned-source-root>
python -m pytest -q tests/test_source_geo_l5b.py tests/test_source_geo_l5a.py tests/test_source_geo_backend.py tests/test_atlas_catalog.py tests/test_atlas_buildings.py tests/test_atlas_index_build.py tests/test_atlas_membership.py tests/test_atlas_membership_api.py tests/test_atlas_planning.py tests/test_legal_history.py tests/test_identity_graph.py tests/test_administrative_identity.py tests/test_data_adapter.py tests/test_data_adapter_lookup_reuse.py
```

2026-11-28 Windows→IAP→실제 Source & Geo DB: 두 적재기를 각각 두 번 실행해 R8 7개와 계획 조회 3개 패킷을 검증했다. 기존 행 충돌 검사와 반복 결과가 일치했고 별도 트랜잭션 삽입 롤백을 확인했다. 읽기 전용 계정에서 R8 전체·PNU·판본·사업·빈 결과 5개 및 계획 2개 응답이 파일 기준과 일치했다. DB 모드에서 원본 경로를 존재하지 않는 위치로 바꿔도 일치했다. R8 관계 40개는 원본 문서에서 재계산한 결과이며 DB에 40개 개별 행을 삽입했다는 뜻이 아니다. 통합 테스트 101 passed, 13 subtests passed; 프런트엔드 typecheck 통과. 당시 Chrome 주소 검색·카탈로그 검증 이후 아래 R8 후보 상세 흐름을 별도로 재검증했다. 원격 백엔드 연결, 릴리스, 법률 승인 및 공식 전체 범위는 검증하지 않았다.


## DB-L5-B 법률·고시 및 공간 경계 검증

B1 고척4 법률·고시 및 BuildingHUB 이력의 입력 문서 11개를 기존 evidence snapshot에 해시 고정해 적재한다. 이 중 고정 사업지 표본은 B1 recorded sites 응답과 법률 고시 결합에 사용된다. DB 모드는 고시 원문에서 전사한 값, 고시 연혁, 비공개 변경문서 상태, 행정 crosswalk와 lineage를 기존 함수로 재생한다. DB 또는 필수 패킷 실패 시 파일로 대체하지 않고 해당 법률 증거를 첨부하지 않는다. 확장 이력 패킷만 실패하면 기존 두 고시를 유지하고 이력을 생략한다. 기존 고시 원문·자료 범위와 법률 미확인 제약은 그대로다.

```text
python -m services.source_geo.ingest_l5b_legal --source-root <pinned-source-root>
python -m pytest -q tests/test_source_geo_l5b_legal.py tests/test_source_geo_l5b.py tests/test_legal_history.py tests/test_atlas_membership_api.py tests/test_atlas_planning.py tests/test_data_adapter.py
```

2026-11-28 실제 Source & Geo DB에서 법률 문서 11개 적재와 반복 적재를 완료했다. 읽기 계정으로 B1 recorded 사업지와 고시·전체 이력·BuildingHUB 대사를 포함한 전체 recorded 응답이 파일 모드와 일치했고 DB 모드에서 사업지와 법률 문서의 이전 경로를 존재하지 않는 경로로 바꿔 확인했다. Chrome 1440px에서 전국 카탈로그 고척 검색, 후보 선택, R8 DB membership HTTP 200 및 공식 사업지·필지 소속 미확인 표시를 검증했다.

Planning의 보존된 `LT_C_UQ111` 캡처에는 EPSG:4326 다각형 13개가 있으며 기존 B1 recorded zones 응답이 DB의 원본 패킷에서 이 형상과 ID·출처를 재생한다. 이는 2026-11-05 고척 일대 제한 bbox의 기록이며 공식 사업지 경계나 전국 자료가 아니다. 별도 land-use 캡처는 빈 결과다. `/api/atlas/planning`은 현재 요청 bbox와 4개 레이어를 조회하는 의도된 live VWorld 경로이며, 이 제한 캡처로 대체하지 않는다. 무도형 576,709행은 별도 속성 자료다. live 경계의 자동 취득·지속 저장은 DB-L6 범위다.

최종 회귀: 위 관련 Python 통합 테스트 105 passed, 13 subtests; Review UI API 계약 명령 `python -m pytest tests/test_bf1_rebinding.py tests/test_review_ui.py services/x1_consumer/test_api.py services/x1_consumer/test_comparison.py -q` 30 passed, 6 subtests. 데이터의 공식 범위·원문 권리·최신성, 실제 백엔드 VM 및 제품 릴리스는 별도 검증 대상이다.
