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

`GET /api/pf/search`는 `project`, `borrower`, `contractor`, `facility`, `field` 중 하나 이상을 받는다. 문자열 필터는 저장된 값의 대소문자 구분 없는 부분 문자열이며 AND로 결합한다. 사업명은 원천 사업명과 저장된 후보 근거의 원천·카탈로그 이름을 검색한다. `contractor`는 공시 제출자(`filer`) 필드를 검색하므로 제출자가 실제 시공사인지는 별도 확인이 필요하다. `facility`는 저장된 대출 유형·대주·시설 식별자를 검색한다. `field`는 정확히 일치한다. `limit`과 `offset`은 기존 조회와 동일하며 관측일 내림차순과 관측 ID로 정렬한다. 해당 필드가 없는 공시는 검색되지 않는다.

`GET /api/pf/sites/{catalog-id}/candidates`는 저장된 카탈로그 후보 근거를 조회한다. 후보 또는 복수 후보 상태를 그대로 반환하며 공식 사업지 연결을 입증하지 않는다. 입력은 매핑 근거의 카탈로그 판본·행 ID 또는 저장된 site ID이다. 각 관측의 `site_links`에서 근거와 상태를 확인한다. 기존 사업지 조회와 시설·공시 상세 API는 유지한다.

## E-1 채택 및 E-2 인계

Finance는 검색과 사업지 후보, 시설·공시 상세 및 원문을 제공하고 개별 조건을 사용자 참조 가정으로 채택한다. 기존 F의 `/api/x1/sessions/{id}/pf-evidence/preview`와 `apply`를 사용한다. `selection.target`은 `opening_debt`, `loan_limit`, `interest_rate`, `maturity`다. 금리는 원문 퍼센트를 정확한 정수 bps로 변환하며 소수 bps는 거절한다. 만기 날짜는 DEV1의 월 단위 입력으로 변환한다. 출처, 관측일, 공표일, 정보 기준일, 선택 상태와 시설 ID를 보존한다. 만기의 DEV1 입력은 월 문자열이므로 X1 요청의 `pf_maturity_adoption`에 근거를 별도 보관하고 계산 요청에서는 제거한다. 수동 만기 수정은 기존 근거를 제거하며 Undo는 이전 입력과 근거를 함께 복원한다.

관계 미확인 참조는 `user_confirmed_reference`이며 `assumed` 상태다. 공식 관계를 확인한 경우에도 UI에서 참조로 선택하면 가정으로 표시한다. 시설 ID가 확인된 서로 다른 PF 근거는 하나의 대출에 섞지 않는다. 시설 식별이 없으면 동일 시설인지 판정하지 않으며 합산하지 않는다. 이 값은 실제 대출 승인이나 사업지 관계의 증명이 아니다.

E-2는 `frontend/src/features/finance/pf-contract.ts`의 관측·채택 표현과 `PfEvidenceSearch` 컴포넌트, 위 읽기 및 채택 API를 재사용할 수 있다. Management와 Risk에 검색 UI 및 각 화면의 세션 소유권을 연결하는 작업은 E-2 범위다. 이 실행은 운영 DB를 수정하거나 운영 조회를 검증하지 않는다.


## 원본 ZIP 및 시설 alias — production.3 (#297)

OpenDART의 압축 응답/입력은 기존 8,000,000 bytes 제한을 유지한다. PF의 압축 해제 문서에는 별도 제한을 적용한다: 멤버당 16,000,000 bytes, 전체 대상 문서 합계 32,000,000 bytes, ZIP 전체 엔트리 100개, 멤버별 압축 해제 비율 100배. 메타데이터와 실제 읽은 바이트 수를 모두 검사하고 한 멤버씩 처리한다. 중복 문서 이름·암호화·손상·미지원 압축 및 예산 초과는 거절한다. 디스크에 ZIP 경로를 추출하지 않는다. 다른 OpenDART API의 공통 MAX_BYTES는 변경하지 않는다.

일반 원본의 줄 단위 연구 alias는 같은 멤버/줄에 여러 레코드·열·차주·트랜치 문맥이 있으면 적용하지 않는다. 값과 field_source는 보존하되 reviewed_facility=null, facility_link_status=unresolved, facility_link_reasons=[ambiguous_legacy_row_alias]로 반환하며 구조화 식별자로도 임의 재결합하지 않는다. 기존 줄 근거에서 올바른 열을 추정하지 않는다. 단일 레코드라도 검토된 원본 ZIP 해시가 유일하게 일치해야 alias를 사용하며, 해시가 없거나 복수 판본이면 legacy_alias_source_version_unverified로 미확정 유지한다. 시설 alias가 없다는 이유로 독립 관측값을 null로 만들지는 않는다. 미검증·차단 상태 및 계산 채택 규칙은 그대로 유지한다.

명시적으로 검토된 보존 연구 ID와 수동 근거의 기존 경로는 변경하지 않는다. production.3는 새로운 관측 ID를 사용하며 production.1/.2 조회·검증 호환을 유지한다. 기존 DB 관측을 덮어쓰거나 소급 변환하지 않는다. 재적재 시 구판과 새 판본이 공존하며, API는 추가 facility_link 상태/사유를 전체 payload로 전달한다. 값 보존이나 ZIP 처리 성공이 시설 확인·공식 사업지 연결·실제 금융 승인이라는 뜻은 아니다.
