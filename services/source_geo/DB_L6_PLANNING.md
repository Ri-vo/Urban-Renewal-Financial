# DB-L6 계획 공간자료: PostGIS 참조지도와 판본 운영

## 제품 연동 및 운영 계약

지도 `/api/atlas/planning`과 필지별 계획 교차는 `geo.planning_active_edition`의 검증된 단일 snapshot만 읽는다. 앱은 기존 Source & Geo 읽기 전용 연결을 사용하며 사용자 요청 중 VWorld를 호출하지 않는다. 지역 수집 자료의 원본 유효 형상과 기술 복구 참조 형상을 제공하고, 과거 고척 캡처·속성 전용·격리 형상은 중복 표시하지 않는다. 공급자 ID·속성·판본·형상 품질을 보존하며 없는 분류 코드는 만들지 않는다. 필지는 선택한 실제 PNU와 필지 판본의 PostGIS 형상을 사용한다. 기존 NED 필지별 지정·저촉 정보의 전체 범위는 이 4개 공간 레이어로 대체할 수 없어 명시적으로 미제공한다. 모든 결과는 법적 지정이나 금융 가정이 아닌 참고 교차다.

요청 영역이 SGIS 수집 경계 밖을 포함하거나 해당 레이어의 미해결 파티션과 교차하면 기존 유효 형상은 반환하면서 `partial`과 사유를 표시한다. 결과가 없더라도 이 경우 부재를 확정하지 않는다. 최대 500건 초과 시 `truncated=true`와 `feature_limit`을 반환한다. 파티션 격자는 미해결 형상의 실제 면적이 아닌 불완전할 수 있는 검색 범위다. 여러 레이어는 응답 판본이 다르면 지도에서 혼합해 표시하지 않는다.

2026-12-01 운영 활성 판본은 `vworld:planning:20261201:28e1912dc78288e3e7a67408150c435f5726b10f64605bf4880507abf1eeeb8b`이다. 원본 27,358건과 복구 83건(총 27,441건), 미해결 92 파티션 및 격리된 43 변형의 범위는 아래 기록과 같다. 활성화는 데이터의 법적 정확성이나 완전한 실세계 적용을 승인하지 않는다.

### 갱신·검증·활성화·복귀

`0006_planning_activation.sql`은 별도 유지보수 계정으로 한 번 적용한다. 런타임 reader는 두 판본 테이블을 SELECT만 한다. 수집자는 관리자 DB 연결과 기존 IAP/worker 비밀을 사용하며, 공개 앱에는 유지보수 자격 증명을 넣지 않는다. 다음 명령은 PowerShell에서 기존 Windows/IAP 운영 절차를 사용하는 예시다. 새 식별자는 실행마다 고유해야 하며 중단된 동일 수집을 재개할 때는 동일 식별자를 사용한다. 실행은 단일 수집자만 사용한다.

```powershell
$env:PLANNING_DATASET = 'vworld:planning:YYYYMMDD-refresh1'
python -m services.source_geo.run_vworld_iap
# 실패 원인을 해결한 뒤 동일 판본을 재개하는 경우:
python -m services.source_geo.run_vworld_iap --retry-failed
```

수집기는 기존 파티션·체크포인트·원본 증거와 복구 SQL을 사용한다. 완전히 수집되지 않은 판본, 격자·자식 파티션 불일치, 미판정 충돌, 잘못된 형상, 승인 범위 밖의 미해결 커버리지는 검증을 통과하지 못한다. 검증 후 판본은 수집기와 복구 SQL에서 수정할 수 없다. 정확한 snapshot ID는 `evidence.source_snapshots`의 `source_id`로 조회한다. 별도 관리 연결 `SOURCE_GEO_POSTGRES_DSN`을 준비한 후:

```powershell
python -m services.source_geo.planning_editions validate '<snapshot-id>'
python -m services.source_geo.planning_editions activate '<snapshot-id>'
python -m services.source_geo.planning_editions rollback
```

검증과 활성화는 별도 단계다. 실패한 수집·검증은 활성 판본을 바꾸지 않는다. 활성화는 단일 트랜잭션에서 이전 판본을 보관하고 교체하며 복귀는 현재와 직전 판본을 원자적으로 교환한다. 첫 활성화에는 이전 판본이 없어 복귀 대상이 없다. 기존 판본 데이터와 원본 증거는 삭제하지 않는다. 독립 복구 SQL 실행은 새 미검증 판본에 한해 동일 세션에서 `SELECT set_config('urf.planning_snapshot','<snapshot-id>',false)`를 먼저 설정해야 한다.

운영 DB 읽기 계정과 IAP 경유 검증에서 고척 지도 4건, 수원 지도 1건이 직접 SQL과 일치했고, 미해결 파티션은 결과를 보존하면서 부분 상태로 응답했다. 완전 빈 영역과 미해결 빈 영역은 각각 `no_result`와 `partial`이었다. 기술 복구 건과 500건 제한의 명시적 잘림을 확인했다. 고척 필지의 4개 레이어 교차와 실제 HTTP 응답도 확인했다. `ANALYZE geo.planning_zones` 이후 대표 지도·필지 공간 질의는 `planning_zones_geom_gist`를 사용했고 실행 시간은 각각 약 0.7ms·0.4ms였다. IAP 경유 앱 질의는 약 0.9–1.8초, 필지 4개 레이어는 약 1.7초였으며 네트워크와 부하에 따라 달라진다. 읽기 역할의 계획 테이블 쓰기는 거부됐다. 합성 판본의 검증 실패와 트랜잭션 내 활성화·복귀를 검사하고 합성 행은 롤백했다.

회귀: `python -m pytest -q tests/test_planning_postgres.py tests/test_vworld_planning_acquisition.py tests/test_atlas_planning.py tests/test_atlas_designations.py tests/test_atlas_membership_api.py tests/test_source_geo_l5b.py tests/test_review_ui.py` (43 passed), `npm --prefix frontend run typecheck`, `npm --prefix frontend test` (182 passed), `npm --prefix frontend run build`. 합성 테스트는 공급자의 법적 정확성을 검증하지 않는다.

## 실행 1 이력

아래는 수집 당시 순서대로 남긴 역사 기록이다. 당시의 미완 표현과 수치는 위 현재 계약을 대체하지 않는다.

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

## 2026-12-01 원본 격리 자료의 기술 복구

위 526 부분 상태와 원래 요청·관측 통계는 불변으로 보존한다. `planning_invalid` 669건과 재요청 복구 증거 2건을 ID·속성·원본 GeoJSON의 SHA-256으로 구분한 결과 671 관측은 **126개 ID, 126개 변형**이었다. 이전 125개는 최초 669건만 센 수치다. ID별 서로 다른 변형, 식별자/속성 오류, 비폴리곤·빈 원본, 요청 격자 불일치, 기존 저장 형상과 충돌은 이 실제 집합에서 0건이다. 원본 EPSG:4326에서 이미 결함이 있었으므로 파싱 후 변환에 의해 최초 발생한 오류가 아니다. 원본의 판정 이유별 관측 / 변형 수는 링 자기 교차 557 / 82, 셸 밖 홀 56 / 30, 중첩 셸 44 / 11, 일반 자기 교차 14 / 3이다. 5186 변환 후에도 663 관측은 무효이고 8 관측은 수치 차이로 유효해졌으나 변환 결과의 우연한 유효성만으로 복구하지 않았다.

PostGIS 3.7 / GEOS 3.15에서 `ST_MakeValid` linework와 structure(keepcollapsed=true)를 모두 계산했다. 같은 ID의 원본 변형이 유일하고 충돌이 없으며 모든 관측 격자와 교차하고, 두 결과가 비어 있지 않은 유효 폴리곤으로 위상적으로 같고, 원본 구성 요소 수가 줄지 않고, 원본 경계와 복구 경계의 5186 Hausdorff 거리가 1cm 이하이며, 변환 후에도 유효한 경우만 참조지도용으로 수용했다. 두 결과가 같으므로 주변 저장 형상과의 교차 관계도 방법 간 동일하다. 실제 허용 최대 경계 차이는 약 0.0000000011m, 방법 간 최대 상대 면적 차이는 약 1.2e-15였다. 인접 형상 교차 건수를 각 평가에 기록했으나 공식 인접 관계의 정확성을 검증한 것은 아니다. 비폴리곤으로 붕괴한 결과는 구성 요소를 버리지 않고 격리했다. 무효 원본의 면적을 정답으로 사용하지 않았다.

83개를 `vworld_spatial_repaired_reference`로 추가했다: UQ111 78개, UPISUQ161 5개. 원본 유효 `vworld_spatial_unverified` 27,358개, 과거 고척 13개, 속성 전용 576,709개는 유지된다. 복구 행에는 원본 해시·속성·증거 키·오류·방법·진단이 있으며 원본 증거는 덮어쓰지 않는다. 남은 43개는 structure 빈 결과 29개, 두 방법 불일치 13개, 저차원 붕괴 1개다. 예컨대 셸 밖 홀은 방법 간 최대 경계 차이 약 2,628m, 중첩 셸은 약 987m로 원본 의도 판단이 필요하다.

별도 `planning_partition_resolution`은 원래 성공 2,725, 원래 빈 결과 5,089, 복구 형상 포함 완료 434, 무효 형상 미해결 92를 기록한다. 미해결은 모두 경기 UPISUQ161이며 27개 시군구에 걸친다. 나머지 레이어와 서울 UPISUQ161에는 미해결 파티션이 없다. 경기 행정경계와 미해결 격자 합집합의 교차는 약 524.84km²(경기 경계 10,347.12km²의 약 5.1%)로, 불완전할 수 있는 검색 범위의 상한이지 실제 결함 면적이 아니다. 전체 격자 기준 해결 8,248/8,340(98.9%)도 공간 면적 완전성을 뜻하지 않는다. 경기 UPISUQ161에서 미해결 구역의 검색 누락 가능성과 복구 형상임을 소비자가 표시할 수 있다면 Execution 2의 **제한된 참조지도 연동 후보**로 적합하다. 완전한 경계·법적 판단 또는 결함 없는 전역 검색으로 표시해서는 안 된다. 제품 연동은 별도 작업이며 여기서 실행하지 않았다.

`recover_vworld_planning.sql`은 원래 수집 이력과 별도 평가·파티션 판정을 단일 트랜잭션에 쓰며 수집기와 동일 advisory lock을 사용한다. 일반 수집 종료 후 자동 실행한다. 관리자 DSN과 사설 터널이 준비된 경우 독립 재실행은 `psql "$SOURCE_GEO_POSTGRES_DSN" -v ON_ERROR_STOP=1 -f services/source_geo/recover_vworld_planning.sql`; 실제 원본 회귀 확인은 `psql "$SOURCE_GEO_POSTGRES_DSN" -v ON_ERROR_STOP=1 -f tests/test_vworld_recovery_live.sql`이다. 이 실자료 테스트의 건수는 해당 수집판에 고정되어 후속 원본 변경 시 재기준화가 필요하다. 실제 실행 후 같은 SQL 재실행에서 83/43 및 434/92 판정이 동일했다. 저장된 원본·복구 형상은 모두 유효한 SRID 5186이며 GiST 인덱스와 reader SELECT 허용/INSERT 불허는 유지됐다. 알 수 없는 형식으로 향후 GeoJSON 파싱·변환이 실패하면 복구 트랜잭션 전체가 중단되며 원본 증거는 보존된다.


## #397 미해결 형상의 제한된 보조 복구

`recover_vworld_planning.sql`은 기존 `dual-method-v1` 경로를 유지한다. 새 경로는 기존에 거부되던 두 유형에만 적용하며, 원천 관측·수집 payload와 이미 검증된 판본을 변경하지 않는다.

- `dual-method-collection-v1`: 복구 결과가 GeometryCollection인 경우 양쪽 방법의 폴리곤 부분을 비교한다. 원본/미터 좌표계에서 유효·비어 있지 않고 동일해야 하며, 양쪽에서 제외되는 모든 선·점이 해당 폴리곤 경계 1cm 범위 안에 있어야 한다. 구성요소 감소와 원본 경계 1cm 초과 변위를 허용하지 않는다. CollectionExtract만으로 유효성이 보장되지 않으므로 추출 후에도 검사한다.
- `dual-method-projected-v1`: 원본 4326 복구 결과가 비어 있지 않은 폴리곤이며 두 방법이 일치하지만 5186 변환 후 무효가 된 경우에만, 원본을 5186으로 변환한 뒤 두 방법으로 다시 복구한다. 유효·비어 있지 않음·방법 간 일치·구성요소 보존·1cm 경계 조건을 모두 충족해야 한다.

두 경로 모두 기존 식별자·속성·변형 충돌·기존 저장 형상 충돌 차단을 적용한다. 선택한 폴리곤이 각 관측의 요청 격자와 교차하는지도 다시 확인한다. 한 방법의 EMPTY, 방법 간 영역 불일치, 구성요소 감소, 경계 초과는 정상 빈 수집이나 완료로 바꾸지 않는다. 새 충돌이 발견되면 이전 보조 복구 행도 기존 격리 상태로 전환한다.

새 복구의 `repair.policy`와 평가 `policy`는 위 별도 식별자로 기록한다. `repair_crs`, 원래 두 방법의 출력 타입, 방법 및 원문 해시를 함께 보존한다. 관련 구간의 판정에는 `repair_policies`가 추가된다. 기존 경로의 행·메타데이터 및 영향을 받지 않는 구간 payload는 그대로 유지한다. 재실행 시 이미 저장한 같은 정책·원문 변형·동일 기하를 인정해 중복 생성이나 자기 충돌을 막는다. 소비자 상태는 계속 `vworld_spatial_repaired_reference`이며, 법적 경계 승인 또는 계산 자동 채택을 뜻하지 않는다.

합성 PostGIS 회귀는 `tests/test_vworld_geometry_recovery.py`에 있다. 기존 `0001/0002/0006` 스키마가 있는 **일회용** `source_geo` DB를 준비하고 서버 설정 `urf.test_instance=planning-recovery-isolated`, `PLANNING_TEST_ISOLATED=yes`, localhost의 `PLANNING_TEST_POSTGRES_DSN`을 지정해야 한다. 테스트는 이 마커가 없으면 쓰기를 거부한다. DSN이 없으면 DB 회귀는 skip된다. 운영 DSN이나 운영 IAP 터널을 지정하지 않는다. 기존 수집·조회 계약 테스트와 함께 다음을 실행한다.

```text
python -m pytest -q tests/test_vworld_geometry_recovery.py tests/test_vworld_planning_acquisition.py tests/test_planning_postgres.py
```

실제 보존 원문은 별도 비운영 복사본에서 기존 SQL→수정 SQL→반복 실행 순서로 비교한다. 합성 회귀 통과를 실제 원문·전국 수집 완료로 대신하지 않는다. 운영 판본 활성화와 수집 중인 후보에 수정 SQL 적용은 별도 작업이다.

보조 정책을 적용한 후보에 구버전 유지보수 SQL을 다시 실행하지 않는다. 구버전은 새 정책/기하를 기존 형상 충돌로 볼 수 있다. 수집 단일 실행자가 끝난 체크포인트에서 실행 버전을 함께 교체하고, 새 정책 적용 후에는 이를 인식하는 버전으로만 재조정한다. 구버전으로 되돌릴 검증은 새 미검증 복사본에서 원문으로 재생한다. 운영 활성 판본이나 실행 중인 수집기의 파일을 직접 덮어쓰지 않는다.
