# 변경 이력

## v0.0.2 — 준비 중 (PR #180, 아직 배포되지 않음)

- #179 기반 Peak UI와 기존 검토·계산·관리 기능 접합.
- 기본 원천 조회는 Recorded; Mock·합성 예시는 명시 선택/테스트에만 사용하도록 정리 중.
- DB 설정 없는 Atlas는 저장소의 `geometric_diagram/atlas-review.geojson`을 사용. 명시한 추출본, SQLite 인덱스, PostGIS 설정을 우선하며 실패를 자동 fallback으로 숨기지 않는다.
- 관리 저장소는 기본 미설정(503); 로컬 시연에서 `--management-memory` 또는 `URF_MANAGEMENT_MEMORY=1`을 명시하면 기존 임시 메모리 서비스를 사용한다. 재시작 시 기록 소실. 운영 DB 없음.
- 실제 배포 데이터, 암호화 환경 설정, README 및 신규 clone 통합 수락은 Track B 확인 후 확정.
- 공식 필지 소속·법적 적합성·실제 PF 적격성 및 운영 영속성은 미검증/별도 범위. 기본 GeoJSON은 제한된 추출본이며 전국 커버리지를 의미하지 않는다.

릴리스 태그는 최종 검증과 사용자 승인 이후 발행한다.
