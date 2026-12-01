# DB-L6 계획 공간자료: 보존 고척 캡처 부분 적재

이 기록은 서울·경기 전체 수집 완료나 제품 활성화 승인이 아니다. 광역 수집, 분할·페이지네이션·쿼터·재개·커버리지 관리와 4개 레이어의 지역별 검증은 미완이다. 제품 API 전환과 운영 갱신은 후속 실행 범위다.

2026-12-01 기존 Source & Geo DB에서 `r3:planning-zone:4dab3ac00e0189190765c61f34bdc6816fbfa1f087089c0078995b8fdb460a91` 원문 패킷을 해시 검증하고 `geo.planning_zones`로 투영했다. 2026-11-05 고척의 제한된 bbox(126.85681637,37.50692145,126.86400108,37.50988882)에서 수집된 LT_C_UQ111 13건이며 사업지 경계나 서울 전체가 아니다. 수집 시각과 원본 요청은 동일 DB의 `r3:localhost-manifest` 증거 패킷을 참조한다. 원본 ID와 전체 속성을 보존하고, 제공되지 않은 분류코드는 NULL로 둔다. 기존 KLIP/UPIS 속성 자료와 연결하지 않는다.

승인된 별도 관리 DSN을 `SOURCE_GEO_POSTGRES_DSN`으로 프로세스에만 주입하고 `python -m services.source_geo.ingest_recorded_planning_geometry`를 실행한다. 원본 패킷 해시, 레코드 수, ID 및 geometry를 검증하고 기존 키가 다르면 전체 트랜잭션을 롤백한다. 최초 13건 삽입, 재실행 신규 0건이었다. 기존 `attribute_only_unverified` 무도형 576,709건은 보존됐다. PostGIS에서 13건 모두 유효, SRID 5186, 기존 `planning_zones_geom_gist` 확인. 고척 표본점 (126.8604,37.5084) 교차 2건. 실제 `peak_source_geo_reader` 로그인으로 13건을 읽었고 해당 테이블 SELECT 허용/INSERT 불허를 확인했다. 경기 및 나머지 레이어는 아직 공간 적재 0건이며 수집되지 않았다.

검증: `python -m pytest -q tests/test_source_geo_l5b.py tests/test_atlas_planning.py` 13 passed, 5 subtests; 별도 실제 DB 반복 적재 및 위 SQL 조회. 이 테스트는 광역 수집이나 전체 커버리지 검증이 아니다. 원본 구역의 정확성, 갱신일 및 법적 효력은 미검증이다.
