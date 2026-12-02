# PF 공시 근거 적재

Source & Geo의 `source_geo` DB에 `0007_pf_evidence.sql`을 한 번 적용한다. 승인된 유지보수 연결의 `SOURCE_GEO_POSTGRES_DSN`으로 `python -m services.source_geo.pf_ingest`를 실행하면, R10의 보존 관측과 검토된 재무 이벤트를 적재한다. 같은 입력을 다시 실행하면 신규 행이 생기지 않는다. 동일 키의 내용이 달라지면 전체 배치를 롤백한다.

`--cache PATH`는 보존 manifest에 있는 원문 캐시를 R10-A v3로 처리한다. 신규 OpenDART 수집에는 `DART_API_KEY`, `--corp CORP_CODE --start YYYYMMDD --end YYYYMMDD`를 사용한다. 이 경로는 요청 간격과 페이지·원문 크기 상한을 적용한다. 공시 목록에서 찾은 정정 접수는 원 접수번호가 확인될 때까지 독립 판본으로 유지한다.

`--site-map PATH`는 검토된 `receipt_no`, `source_location`, `official_project_id`, `evidence`를 담은 JSON 배열을 받는다. 공식 ID가 검토된 카탈로그 연결에 대응할 때만 검증된 연결을 추가한다. 공식 사업지 근거가 부족한 행도 적재한다.

Review UI는 `URF_SOURCE_GEO_POSTGRES_DSN`의 읽기 역할로 `/api/pf/sites/{id}`, `/api/pf/sites/{id}/facilities`, `/api/pf/sites/{id}/events`, `/api/pf/facilities/{id}`, `/api/pf/disclosures/{receipt}`를 조회한다. `limit`은 최대 200, `offset`은 응답의 `next_offset`에서 가져온다. 필드별 원문 위치·값·단위와 검증 상태를 반환한다. 상충 수치는 활성 값으로 반환하지 않는다. 자료 부재는 채무 부재를 뜻하지 않는다.

시설 매핑은 검토된 연구 근거 또는 충분한 구조화 식별자를 사용한다. 상환·차환·시설 종료는 공시 행 소멸을 근거로 만들지 않는다. 보존 연구의 추출·검증 상태와 원문 v3의 자동 추출 상태를 유지한다. 키·원문 캐시·DSN은 저장소에 넣지 않는다.

## 운영 일회성 적재

운영자가 유지보수 워커에 검토한 PR 커밋을 깨끗한 별도 체크아웃으로 준비한다. 예시 경로는
`/srv/peak-pf/checkout`이며, 기존 운영용 Python과 프로젝트 의존성을
`/srv/peak-pf/venv/bin/python`에서 사용할 수 있게 한다. 두 디렉터리는 systemd 작업 사용자에게 읽기와 경로 탐색이 가능해야 한다.

운영자가 승인된 연결을 사용해 root 소유, 0600 모드의 `/etc/peak/pf-ingest.env`를 제공한다.
`SOURCE_GEO_POSTGRES_DSN`에는 유지보수 연결, `SOURCE_GEO_EXPECTED_WRITER_ROLE`에는 검증할 역할,
`URF_SOURCE_GEO_POSTGRES_DSN`에는 `peak_source_geo_reader` 연결을 설정한다.
운영자가 승인한 키 관리 절차를 따르며, 셸 인자·로그·체크아웃에는 DSN을 넣지 않는다.

```sh
checkout=/srv/peak-pf/checkout
commit=$(git -C "$checkout" rev-parse HEAD)
sudo bash "$checkout/deploy/start-pf-ingest.sh" "$checkout" "$commit" \
  /srv/peak-pf/venv/bin/python /etc/peak/pf-ingest.env
```

명령의 실행 ID와 systemd 유닛은 시작 확인에 사용한다. 세션을 종료해도 systemd가 작업을 계속한다.
작업은 운영 DB 이름·유지보수 역할·마이그레이션 전제조건을 확인하고 0007 적용과 적재를 한 트랜잭션에서 실행한다.
적재 후 읽기 역할로 DB 권한, 공시·시설 및 확인된 사업지가 있는 경우 사업지 API 질의 계약을 검사한다.
HTTP 배포는 이 작업과 별개다. 이전 코드로 PF 관측을 적재한 DB는 기존 불변 관측의 매핑과 달라질 경우 충돌로 중단한다.

`sudo cat /var/lib/peak-pf/<실행-ID>/result.json`으로 결과를 조회한다. 같은 디렉터리의
`site-mappings.json`에 재현한 사업지 후보와 근거가 남는다.
`sudo journalctl -u peak-pf-<실행-ID>.service --no-pager`에서 완료 또는 실패 레코드 한 건을 확인할 수 있다.
외부 알림 채널이 구성되어 있지 않아 완료 레코드는 서버 저널과 결과 파일에 남긴다.

사업지 매핑은 R10 증거의 사업지명·차주명·케이스 주소를 공식 카탈로그와 대조한다.
정확한 사업지명과 관할·필지가 일치하고, 검토된 공식 ID가 해당 카탈로그 원본 해시와 일치해야 검증 연결로 저장한다.
번호가 있는 구역명 일치만으로는 후보를 기록한다. 관할이나 필지 근거가 부족하거나 복수 후보가 있으면 미확정 상태를 유지한다.

## E-1 부분 검색 계약

`GET /api/pf/search`는 `project`, `borrower`, `contractor`, `facility`, `field` 중 하나 이상을 받는다. 문자열 필터는 저장된 값의 대소문자 구분 없는 부분 문자열이며 AND로 결합한다. `contractor`는 공시 제출자(`filer`) 필드를 검색하므로 제출자가 실제 시공사인지는 별도 확인이 필요하다. `facility`는 저장된 대출 유형·대주·시설 식별자를 검색한다. `field`는 정확히 일치한다. `limit`과 `offset`은 기존 조회와 동일하며 관측일 내림차순과 관측 ID로 정렬한다. 해당 필드가 없는 공시는 검색되지 않는다.

`GET /api/pf/sites/{catalog-id}/candidates`는 저장된 카탈로그 후보 근거를 조회한다. 후보 또는 복수 후보 상태를 그대로 반환하며 공식 사업지 연결을 입증하지 않는다. 입력은 매핑 근거의 카탈로그 판본·행 ID 또는 저장된 site ID이다. 각 관측의 `site_links`에서 근거와 상태를 확인한다. 기존 사업지 조회와 시설·공시 상세 API는 유지한다.

이 계약은 E-1의 검색 기반 일부다. Finance 선택 UI, 금리·만기 채택 및 E-2 소비자 통합은 아직 구현되지 않았다. 운영 DB의 스키마·적재와 이 검색의 실제 운영 결과는 확인되지 않았다.
