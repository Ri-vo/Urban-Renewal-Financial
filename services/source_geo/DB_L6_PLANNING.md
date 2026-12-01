# DB-L6 계획 공간자료: 보존 고척 캡처 부분 적재

이 기록은 서울·경기 전체 수집 완료나 제품 활성화 승인이 아니다. 광역 수집, 분할·페이지네이션·쿼터·재개·커버리지 관리와 4개 레이어의 지역별 검증은 미완이다. 제품 API 전환과 운영 갱신은 후속 실행 범위다.

2026-12-01 기존 Source & Geo DB에서 `r3:planning-zone:4dab3ac00e0189190765c61f34bdc6816fbfa1f087089c0078995b8fdb460a91` 원문 패킷을 해시 검증하고 `geo.planning_zones`로 투영했다. 2026-11-05 고척의 제한된 bbox(126.85681637,37.50692145,126.86400108,37.50988882)에서 수집된 LT_C_UQ111 13건이며 사업지 경계나 서울 전체가 아니다. 수집 시각과 원본 요청은 동일 DB의 `r3:localhost-manifest` 증거 패킷을 참조한다. 원본 ID와 전체 속성을 보존하고, 제공되지 않은 분류코드는 NULL로 둔다. 기존 KLIP/UPIS 속성 자료와 연결하지 않는다.

승인된 별도 관리 DSN을 `SOURCE_GEO_POSTGRES_DSN`으로 프로세스에만 주입하고 `python -m services.source_geo.ingest_recorded_planning_geometry`를 실행한다. 원본 패킷 해시, 레코드 수, ID 및 geometry를 검증하고 기존 키가 다르면 전체 트랜잭션을 롤백한다. 최초 13건 삽입, 재실행 신규 0건이었다. 기존 `attribute_only_unverified` 무도형 576,709건은 보존됐다. PostGIS에서 13건 모두 유효, SRID 5186, 기존 `planning_zones_geom_gist` 확인. 고척 표본점 (126.8604,37.5084) 교차 2건. 실제 `peak_source_geo_reader` 로그인으로 13건을 읽었고 해당 테이블 SELECT 허용/INSERT 불허를 확인했다. 경기 및 나머지 레이어는 아직 공간 적재 0건이며 수집되지 않았다.

검증: `python -m pytest -q tests/test_source_geo_l5b.py tests/test_atlas_planning.py` 13 passed, 5 subtests; 별도 실제 DB 반복 적재 및 위 SQL 조회. 이 테스트는 광역 수집이나 전체 커버리지 검증이 아니다. 원본 구역의 정확성, 갱신일 및 법적 효력은 미검증이다.

## 광역 수집과 재개

SGIS `sgis-2025q2-11-31` 시군구 형상의 bbox를 최대 0.03도 격자로 나누고 해당 형상과 교차하는 격자만 4개 레이어 각각에 할당한다. 69개 시군구에서 최초 8,340개 파티션을 만들었다. 공급자 총계 500건 이상 또는 기존 페이지 제한을 넘으면 사분할하며 각 자식 단위를 독립적으로 기록한다. 100건 페이지의 총계·현재 페이지·건수를 기존 Atlas 파서로 검사한다. 한 번에 한 요청, 최소 1초 간격으로 실행하고 공급자 또는 전송 오류가 발생하면 중단한다. 이 속도는 공급자 계정의 실제 할당량을 뜻하지 않는다.

수집 판본의 `evidence.source_snapshots` ID는 `vworld:planning:20261201:<설정 해시>` 형식의 설정 해시이며 원천 데이터의 해시가 아니다. 정확한 ID는 `SELECT snapshot_id FROM evidence.source_snapshots WHERE source_id='vworld:planning:20261201'`로 확인한다. 같은 snapshot의 `evidence.source_records`에서 `status='planning_partition'`인 각 행의 `payload.state`는 `pending`, `split`, `success`, `empty`, `partial`, `failed`다. `success`와 `empty`만 완료된 리프이며 `split`은 자식 상태를 확인해야 한다. 부분·실패와 미수집을 완료로 취급하지 않는다. 원본 피처 ID별로 `geo.planning_zones`에 속성, 최초 관측 시각과 파티션, 5186 기하를 저장한다. 같은 ID와 동일 속성·형상은 중복으로 세고 다른 형상 또는 속성은 충돌로 격리한다. 유효하지 않은 형상과 충돌의 세부 원문은 추후 재개하는 워커에서 evidence 행에 보존한다.

기존 Windows/GCP 인증과 VM sudo 권한을 쓰는 실행 명령은 `python -m services.source_geo.run_vworld_iap`; 실패된 파티션을 원인 해결 후 재시도할 때는 `python -m services.source_geo.run_vworld_iap --retry-failed`이다. 비밀은 프로세스 메모리와 VM 내 파이프에만 전달되며 관리 DB 접속은 로컬 IAP 터널, 수집 워커는 VM 루프백에 바인딩한다. 단일 실행자만 사용한다. 이미 성공·빈 결과로 기록된 파티션은 요청하지 않는다. 이 절차는 제품 런타임이나 공개 API를 변경하지 않는다.

2026-12-01 백그라운드 전환 시점의 일관된 읽기 전용 DB 스냅샷: `LT_C_UPISUQ161` 3,864건, `LT_C_UQ111` 22,628건, `LT_C_UQ121` 392건, `LT_C_UQ123` 0건. 전부 유효한 5186 형상이다. 서울/경기 SGIS 시도 형상과 교차한 건수는 각각 UPISUQ161 982/2,787, UQ111 6,865/15,638, UQ121 127/266이며 경계 간 중복은 지역별 집계에 각각 포함된다. 완료된 파티션의 요청 4,634회, 반환 58,086건, 삽입 26,884건, 중복 30,531건, 무효 형상 관측 671회, 충돌 0건이었다. 무효 건수는 여러 파티션에서 같은 피처가 반복된 횟수를 포함한다.

초기 파티션 중 미수집은 UQ121 경기 1,736, UQ123 서울 178·경기 1,907이었다. 부분은 UPISUQ161 서울 2·경기 103, UQ111 서울 119·경기 302였다. UQ121의 처리된 구역에는 부분이 없었다. 상세 상태는 `verify_vworld_planning.sql`로 재조회한다. 고척·서울시청·수원시청 표본점에서 UPISUQ161 각각 1건, UQ111 각각 2·1·1건, 수원 UQ121 1건이 교차했다. 이후 백그라운드에서 계속 진행하므로 수치는 기준 시점 관측이다. 최초 두 고척 인근 partial의 무효 ID는 기록했지만 당시 원문 격리는 아직 없고 이후 워커부터 무효 원문을 보존한다.

`run_vworld_background.ps1`은 지정한 폴더에 `collector.log`와 `status.json`을 기록하고 프로세스 실패 또는 처리 종료 시 Windows 알림을 시도한다. 알림 표시 여부는 Windows 알림 설정과 로그인 세션에 좌우된다. 컴퓨터가 깨어 있고 기존 GCP 인증과 네트워크가 유지되어야 한다. 오류 시 자동 재시도하지 않으며 `status.json`과 DB의 실패 파티션을 확인한 후 원인을 해결하고 재개한다. 실제 DB 삽입·중복 테스트에서 처음 합성 행 1건이 롤백되지 않아 그 행만 제거했고, 외부 트랜잭션을 명시하여 재검증한 뒤 합성 행이 남지 않음을 확인했다.

## 2026-12-01 후속 실제 결과와 미완료 범위

기존 SGIS 경계·VWorld 워커·PostGIS 수집기를 재사용했다. 최초 8,340 파티션 중 pending/failed는 0이고, success/empty/partial은 각각 2,725/5,089/526이다. split은 없었다. 지역·레이어별 순서는 success / empty / partial이다.

| 레이어 | 서울 | 경기 |
| --- | --- | --- |
| LT_C_UPISUQ161 | 171 / 5 / 2 | 1,157 / 647 / 103 |
| LT_C_UQ111 | 59 / 0 / 119 | 871 / 734 / 302 |
| LT_C_UQ121 | 74 / 104 / 0 | 288 / 1,619 / 0 |
| LT_C_UQ123 | 40 / 138 / 0 | 65 / 1,842 / 0 |

부분 526곳 모두 무효 형상 관측이 있다. 격리된 원본 중 125개 고유 ID가 관측됐으며 다수는 `Ring Self-intersection`이다. 원본이 유효하지 않으므로 임의 보정이나 완료 판정을 하지 않았다. 최초 누락된 두 원문은 `python -m services.source_geo.run_vworld_iap --recover-invalid-evidence`로 각 한 요청에 복구해 `planning_invalid_recovery`에 별도 보존했다. 재실행 시 추가 요청 없이 종료했다. 원래 관측과 재요청 사이의 원천 변화 가능성은 배제할 수 없다. 기존 격리 669건과 복구 2건, 충돌 0건이다. 후속 작업은 공급자 원본 정정 또는 승인된 형상 복구 기준을 확보해 해당 526곳을 재검증해야 한다. 따라서 지역 전체 수집 승인 기준은 아직 충족하지 못했다.

기록된 파티션 요청 8,455회, 반환 59,269건, 삽입 27,358건, 중복 관측 31,240건, 무효 관측 671회이며 별도 원문 복구 요청 2회가 추가됐다. 실제 저장 건수는 UPISUQ161 3,864, UQ111 22,628, UQ121 739, UQ123 127이다. 서울/경기 경계 교차 건수는 각각 982/2,787, 6,865/15,638, 127/609, 100/31이다. 경계에 걸친 피처는 양 지역에 중복 집계된다. 저장된 형상은 모두 유효하고 SRID 5186이며 `planning_zones_geom_gist`가 존재한다. 기존 무형상 576,709건과 고척 13건이 남아 있고 reader의 SELECT 허용 및 INSERT 불허를 확인했다. 고척·서울시청·수원시청 실제 공간 질의는 위 검증 SQL로 재현한다. 테스트 `python -m pytest -q tests/test_vworld_planning_acquisition.py tests/test_source_geo_l5b.py tests/test_atlas_planning.py`: 20 passed; 합성 응답 테스트는 공급자 원본의 법적 정확성을 검증하지 않는다.
