# DB-L3 공간 적재·검증

DB-L2의 `geo.parcels` / `geo.buildings`와 각 판본 테이블을 재사용한다. 데이터베이스는 `source_geo`; Business와 Vector DB, 앱 읽기 경로는 변경하지 않는다. ZIP·SQLite·캡처는 로컬에 남기고 Git에 올리지 않는다. Python 3.12 환경에서 `python -m pip install -r services/source_geo/requirements.txt`로 필요한 드라이버와 기존 GIS 파서 의존성을 준비한다. `SOURCE_GEO_POSTGRES_DSN`은 비밀 경로로만 주입한다.

## 원천 결속과 재개 계약

- AL_D002 서울 895,279 / 경기 5,215,268행. 각 SQLite 판본 메타데이터의 ZIP 해시를 대조한다. 서울 인덱스 SHA-256 `2528e767ecfa05c0f3256fb2381f6828350507f33a711d6511f80b7637c15e95`, 경기 `52e66c5ad5cb2e80f97bdde4ae92e866c34f57110e05fb38a044cc3c34aeee50`. 원본 SHP/DBF의 서울 4건과 경기 6개 shard의 7건을 인덱스 PNU·형상과 대조했다. 기존 인덱스 보고 기준 지적 제외 0, 형상 보수 서울 230·경기 1,911건이다.
- AL_D010은 기존 해시 미결속을 해소했다. [전수 재생 결과](db_l3_building_provenance.json)는 두 ZIP의 SHP/DBF 2,993,936행을 기존 파서·변환으로 재생해 SQLite 2,993,871행의 원천 ID, PNU, 속성, 좌표를 행별 비교한다. 서울 원본 695,746 중 유효 695,701·제외 45, 경기 원본 2,298,190 중 유효 2,298,170·제외 20이다. 입력 인덱스와 ZIP의 SHA-256은 보고서에 있으며, 인덱스 해시는 검증 전후 동일했다. `evidence.source_snapshots`에도 증거 보고서 해시와 shard별 건수를 기록했다. 제외 65건은 유효하지 않은 원본/투영 형상 등 기존 파서의 예외로, 지워진 DB 행이 아니다.
- 인덱스 ID는 해당 **불변 SQLite 파일에서만** 유효하다. DB-L2 표본의 첫 커서는 지적 두 지역 `50000`, 건물 서울 `50000`, 경기 `745701`이다. 건물 SQLite의 서울 범위 `(0, 695701]`, 경기 `(695701, 2993871]`를 사용한다. 한 배치마다 커밋된 마지막 ID를 기록한다. 재개 전 `run_batches`는 DB에 이미 있는 전체 접두 구간의 키와 SQLite 체크섬을 비교하므로 다른 판본이나 누락된 중간 행을 건너뛰지 않는다. 실패 배치는 트랜잭션 롤백하며, 기록과 DB가 다르면 재개하지 않는다.

## 재현 방법

가동 중인 Source & Geo DB에 접속하기 전에 판본과 디스크 공간을 확인한다. 다음 명령의 경로와 커서는 실행 환경의 값으로 제공하며 비밀번호를 명령줄에 쓰지 않는다. 전체 적재는 이미 완료된 DB에 재실행할 필요가 없다.

```text
python -m unittest services.source_geo.test_ingest services.source_geo.test_building_binding -v
python -m services.source_geo.verify_building_index --index <buildings-ready.sqlite> --archive <AL_D010_11_20261109.zip> --archive <AL_D010_41_20261109.zip> --output <proof.json>
python -m services.source_geo.verify_parcel_source --index <parcels-11.sqlite> --archive <AL_D002_11_20261108.zip> --id 1 --id 10 --id 50000 --id 895279
python -m services.source_geo.verify_parcel_source --index <parcels-41.sqlite> --archive <AL_D002_41_20261108.zip> --id 1 --id 1000001 --id 2000001 --id 3000001 --id 4000001 --id 5000001 --id 5215268
python -m services.source_geo.run_batches --kind parcels --region 11 --index <parcels-11.sqlite> --archive <AL_D002_11_20261108.zip> --index-sha256 2528e767ecfa05c0f3256fb2381f6828350507f33a711d6511f80b7637c15e95 --after-id 50000 --end-id 895279 --checkpoint <checkpoint.json> --disk-probe-argv-json <probe-argv-json>
python -m services.source_geo.run_batches --kind buildings --region 41 --index <buildings-ready.sqlite> --archive <AL_D010_41_20261109.zip> --proof <proof.json> --start-id 695701 --after-id 745701 --end-id 2993871 --checkpoint <checkpoint.json> --disk-probe-argv-json <probe-argv-json>
python -m services.source_geo.planning --archive <용도지역정보_전국.zip>
```

위 예시는 각 종류의 한 지역만 보여준다. 경기 지적의 `--end-id`는 5215268이고 인덱스 해시는 위에 명시했다. 서울 건물은 `--start-id 0 --after-id 50000 --end-id 695701`이다. `run_batches`는 기본적으로 10만 행 배치를 끝까지 실행하고 각 커밋의 진행 상황과 커서를 체크포인트 파일에 기록한다. 재실행 시 동일 원천·인덱스의 체크포인트를 읽고 DB/SQLite 접두 체크섬을 재검증한다. `--max-batches`로 한 실행의 배치 수를 제한할 수 있다. `--disk-probe-argv-json`은 쉘을 사용하지 않는 명령 인자 JSON 배열이며, Source & Geo VM의 가용 바이트 정수만 출력하는 기존 IAP `df` 조회 명령을 지정한다. 스크립트는 매 배치 전과 마지막에 디스크를 확인하고 기본 4,000,000,000B 미만 또는 조회 실패 시 중지한다. 체크포인트에는 비밀을 넣지 않으며 커밋과 파일 기록 사이의 중단으로 DB와 커서가 어긋나면 자동으로 건너뛰지 않고 확인을 요구한다. 이번 실행은 별도 실행 관리 스크립트에서 약 2초 간격으로 디스크를 추가 관찰했다.

계획자료는 20260929 ZIP의 KLIP/UPIS 속성 CSV 6개다. 일치 가능한 576,709행을 `attribute_only_unverified`, `geom=NULL`로 저장했다. 이 CSV는 지구·시설 등 복수 유형을 포함하고 도형이 없어 행 자체를 확정 용도지역 경계나 법률 판단으로 해석하면 안 된다. 열 수가 맞지 않는 34개 CSV 조각의 디코딩된 필드 값은 `evidence.source_records`에 `malformed_source_row`로 보존했고 정규 계획행에서 제외했다. 조각 수는 원래 업무 레코드 수와 동일하다고 주장하지 않는다. 앞 100행 재실행 신규 0건. 해당 자료 외의 계획구역 공간형상·원문 정합과 관할 범위는 미검증이다.

최종 적재 후 `ANALYZE geo.parcels; ANALYZE geo.buildings; ANALYZE geo.planning_zones;`를 실행하고 `python -m services.source_geo.verify_l3 --part <counts|viewport|building-samples|parcel-prefix|building-prefix> --indexdir <index-directory>`로 검증한다. prefix 모드는 지역·최종 커서가 필요하고 건물 경기에는 `--start-id 695701`이 필요하다. 검증은 기존 SQLite와 PNU·공간 조회를 대조하며 원천 비밀이나 데이터 원문을 출력하지 않는다.

## 2026-11-28 전체 적재와 최종 검증

| 자료 | 원본 행 | 수용 | 기존 DB-L2 표본 | DB-L3 신규 | 제외 |
|---|---:|---:|---:|---:|---:|
| AL_D002 서울 | 895,279 | 895,279 | 50,000 | 845,279 | 0 |
| AL_D002 경기 | 5,215,268 | 5,215,268 | 50,000 | 5,165,268 | 0 |
| AL_D010 서울 | 695,746 | 695,701 | 50,000 | 645,701 | 45 |
| AL_D010 경기 | 2,298,190 | 2,298,170 | 50,000 | 2,248,170 | 20 |
| 합계 | 9,104,483 | **9,104,418** | 200,000 | **8,904,418** | **65** |

모든 기존·신규 공간 행의 원천 키를 SQLite와 전체 체크섬 대조했고 두 지적 PNU 집합과 네 건물 shard가 각각 일치했다. PostGIS 전수 조회에서 SRID 불일치 0, 유효하지 않은 형상 0. 원본 PNU·건물 ID·shard/행 번호와 저장 속성의 불일치 0, 건물 PNU NULL 0. 지적 MultiPolygon은 서울 13·경기 198, 건물은 서울 4·경기 14. SQLite–PostGIS 지적 10건은 내부 링 1건 및 MultiPolygon 1건을 포함해 일치했고, 건물 표본 10건의 원본 인덱스와 PostGIS 간 최대 Hausdorff 거리는 약 1.15e-9m였다. 데이터베이스 기본키 6개·GiST 인덱스 4개를 직접 확인했다.

재개할 때마다 커밋된 구간의 전체 키 체크섬을 확인했고, 지적·건물의 10만 행 단위 배치에서 예상 밖 중복 삽입은 없었다. 건물 5행의 범위 커서 재실행과 계획자료 100행 재실행은 신규 삽입 0건. 테스트 `python -m unittest services.source_geo.test_ingest services.source_geo.test_building_binding -q`: 7건 통과. 원본-인덱스 전체 재생은 586.47초. DB-L3 지적 61개 배치의 개별 경과시간 합 1,537.40초, 건물 30개 배치 합 786.24초; 두 작업이 겹쳐 진행됐으므로 이 둘의 합은 실제 벽시계 소요시간이 아니다. 계획자료는 181.94초다.

`ANALYZE` 후 `pg_table_size` / 전체 인덱스 / 합계는 지적 **3,849,019,392 / 1,259,814,912 / 5,108,834,304 B**, 건물 **1,593,081,856 / 561,201,152 / 2,154,283,008 B**, 계획 속성 **586,948,608 / 200,679,424 / 787,628,032 B**였다. 지적·건물 GiST만 각각 284,303,360 / 136,159,232 B. 두 공간 테이블 총량은 7,263,117,312 B이며 DB-L2의 6.89GB 선형 추정과 다르다. 작업 중 관찰된 최저 가용 공간은 12,194,164,736 B, 최종 VM 가용 공간은 **15,194,533,888 B**다. 시간 간격 표본의 최저치이므로 정확한 순간 최대 사용량은 아니다.

고척 기준 PNU 주변 EPSG:5186의 400m × 400m 뷰포트에서 PostGIS와 SQLite는 지적 478·건물 369건으로 일치했다. `EXPLAIN (ANALYZE, BUFFERS)`의 단일 실행은 지적 0.933ms, 건물 0.705ms였고 각각 GiST를 사용했다. `(edition,pnu)` 기본키 조회는 0.041ms였다. 캐시와 측정 환경에 의존하는 관측이며 서비스 지연 보장은 아니다.

제한: AL_D002 원본 전체 형상의 독립 재연산은 하지 않았고, 원천 해시·기존 인덱스 검증·전체 PNU/행 키 대조 및 11개 SHP/DBF 표본으로 결속했다. AL_D010은 전체 행을 재생했다. 공간 데이터는 지적/건물의 해당 파일 판본이며, 재개발 사업의 공식 전체 경계·편입 판정은 여전히 미확인이다. 계획 속성에는 형상이 없으며 malformed 조각의 원래 업무 레코드 수와 정확한 복원은 미확인이다.
