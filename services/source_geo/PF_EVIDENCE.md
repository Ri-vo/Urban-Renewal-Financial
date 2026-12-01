# PF 공시 근거 적재

Source & Geo의 `source_geo` DB에 `0007_pf_evidence.sql`을 한 번 적용한다. 승인된 유지보수 연결의 `SOURCE_GEO_POSTGRES_DSN`으로 `python -m services.source_geo.pf_ingest`를 실행하면, R10의 보존 관측과 검토된 재무 이벤트를 적재한다. 같은 입력을 다시 실행하면 신규 행이 생기지 않는다. 동일 키의 내용이 달라지면 전체 배치를 롤백한다.

`--cache PATH`는 보존 manifest에 있는 원문 캐시를 R10-A v3로 처리한다. 신규 OpenDART 수집에는 `DART_API_KEY`, `--corp CORP_CODE --start YYYYMMDD --end YYYYMMDD`를 사용한다. 이 경로는 요청 간격과 페이지·원문 크기 상한을 적용한다. 공시 목록에서 찾은 정정 접수는 원 접수번호가 확인될 때까지 독립 판본으로 유지한다.

`--site-map PATH`는 검토된 `receipt_no`, `source_location`, `official_project_id`, `evidence`를 담은 JSON 배열을 받는다. 공식 ID가 검토된 카탈로그 연결에 대응할 때만 검증된 연결을 추가한다. 공식 사업지 근거가 부족한 행도 적재한다.

Review UI는 `URF_SOURCE_GEO_POSTGRES_DSN`의 읽기 역할로 `/api/pf/sites/{id}`, `/api/pf/sites/{id}/facilities`, `/api/pf/sites/{id}/events`, `/api/pf/facilities/{id}`, `/api/pf/disclosures/{receipt}`를 조회한다. `limit`은 최대 200, `offset`은 응답의 `next_offset`에서 가져온다. 필드별 원문 위치·값·단위와 검증 상태를 반환한다. 상충 수치는 활성 값으로 반환하지 않는다. 자료 부재는 채무 부재를 뜻하지 않는다.

시설 매핑은 검토된 연구 근거 또는 충분한 구조화 식별자를 사용한다. 상환·차환·시설 종료는 공시 행 소멸을 근거로 만들지 않는다. 보존 연구의 추출·검증 상태와 원문 v3의 자동 추출 상태를 유지한다. 키·원문 캐시·DSN은 저장소에 넣지 않는다.
