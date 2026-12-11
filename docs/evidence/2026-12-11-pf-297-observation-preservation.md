# #297 관측값 보존 및 필드별 셀 근거

기준 main: `94d67e183cf66db90136e3a3f8f77a714a33ec09` (2026-12-11 확인).

## 변경 계약

- 기존 `value`, `verification_status`, `evidence_status`, `reasons`의 차단 정책은 유지한다. `no_amount`, 합계 불일치, 단위 불명, 구조 모호성 등 기존 차단을 해제하지 않는다.
- `parsed_value`와 `parsed_unit`은 파서가 해석한 후보를 보존한다. 검증된 값·채택 가능한 값이라는 뜻이 아니며, `value`가 null일 때 대신 계산에 넣으면 안 된다. 단위 불명·해석 불가·빈칸은 후보도 null이다. 원문 값·단위는 기존 필드로 보존한다.
- `field_source`는 해당 필드의 `table`, `row`, `column`, `line`, `source_location`을 담는다. table은 기존 0 기반 표 번호, row/column은 표의 확장 격자 기준 1 기반 번호다. 병합 칸은 반복된 위치가 아니라 원래 칸을 가리킨다. 관련자 표시와 차주명이 한 칸에 있으면 동일 셀 근거를 사용한다. 정확한 근거를 특정하지 못한 경우 null이다.
- 기존 `source_location`, `record_line`, `column`은 유지한다. 기존 검토 시설 alias나 사업지 연결 키를 새 셀 좌표로 재해석하지 않는다. 이번 수정은 시설 연결 정책 변경이나 실제 오연결 해결을 주장하지 않는다.
- 전기 잔액은 `period=prior`, 기초 잔액은 `period=opening`으로 분리하고, 실제 기준일을 확보하지 못했으므로 `as_of_date=null`로 둔다. 보고기간 말의 현재 잔액으로 오인하거나 과거 기준일을 임의로 만들지 않는다. 나머지 현재 값의 기존 날짜 계약은 유지한다.

## 판본·저장·조회·채택

운영 어댑터 판본은 `r10-a-parse-3+production.2`다. 동결 연구 파서의 수치 처리·검산·차단 로직은 변경하지 않는다. 필드 좌표는 같은 파서의 기존 머리글 해석과 원본 격자를 이용해 생산한다.

`pf_ingest.ingest`는 전체 row를 JSONB payload에 저장하고 관측 ID에 parser_version을 포함한다. 새 판본은 이전 관측과 다른 키를 사용하므로 기존 불변 관측을 덮어쓰지 않는다. 같은 새 입력의 재실행 키는 동일하다. 스키마 변경은 없다. `pf_evidence.OBSERVATIONS`는 전체 payload를 반환하며 `_present`는 후보를 활성 값으로 대체하지 않는다. 프런트엔드 PF 계약은 looseObject이므로 추가 필드를 제거하지 않는다. UI 표시 변경은 이번 범위가 아니다.

기존 production.1 지원은 유지하고 production.2를 동일한 검증 경로에 추가한다. 차단 상태·상충·정보 기준일·시설·사업지 검증을 계속 적용한다. 신규 PF 금리 채택에 대한 금융비 일정 필요 차단과 `ACTIVE_CALCULATION_TARGETS`는 변경하지 않는다.

기존 DB 관측의 소급 변환·재적재·정리·권한 변경은 수행하지 않는다. 실제 재적재 시에는 같은 문서의 두 어댑터 판본이 공존할 수 있다. 기존 중복·상충 표현을 유지하며 합산하지 않는다. 운영 재적재 여부와 구판 보존 정책은 별도 검토 대상이다.

## 검증

- 새 합성 회귀 12건: 전기 금액 보존, 합계 불일치의 만기 후보 보존, 명확한 필드별 열, rowspan 원본 위치, 전치 표의 두 시설 열 분리, 단일/범위/가산 금리, 알 수 없는 단위, 조회 표현의 후보 미채택, 저장 payload·판본별 불변 키.
- 수정 전 어댑터를 메모리에서 실행하면 새 회귀 12건 모두 실패한다. 제품 파일을 되돌리거나 다른 작업을 수정하지 않았다.
- 관련 표적 회귀: **64 passed, 2 skipped**. 격리 PostgreSQL 전용 2건은 DSN 미제공 및 로컬 Docker daemon 비실행으로 미실행이다. 저장 검증은 ingest의 실제 JSONB payload/키 생산과 조회 표현 계약에 대한 합성 검증이며 실제 PostgreSQL 저장·HTTP 운영 검증으로 주장하지 않는다.

```text
python -B -m pytest -q -p no:cacheprovider tests/test_pf_observation_preservation.py tests/test_pf_evidence.py tests/test_pf_validation.py tests/test_pf_adoption.py experiments/r10-a/tests/test_parser_v3_synthetic.py experiments/r10-a/tests/test_v3_rate_precision.py experiments/r10-a/tests/test_v3_combined_borrower.py
```

실제 공개 DART HTML의 연결·별도 재무제표 주석을 로컬 캐시로 재검증했다. [HL D&I 2024.03](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20240516001454), [HL D&I 2024.06](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20240814003883), [IPARK현대산업개발 2026.09](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261113001082), [태영건설 2026.09](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261116001348)의 8개 구간, 출력 3,394건 중 parse_issue를 제외한 3,283개 필드 모두 셀 근거가 생성됐다. 차단된 후보 1,278건은 별도 보존되며 기존 활성 값은 null로 유지됐다. 후보 수는 중복 공시 구간과 텍스트 필드를 포함하므로 고유 대출·금액 건수가 아니다.

HL D&I의 전기 잔액 `690,000천원`은 `parsed_value=690000000`, `value=null`, `period=prior`, `as_of_date=null`로 확인했고 실제 격자 셀의 원문과 대조했다. IPARK의 합계 불일치 행도 원문 만기 후보를 보존하면서 차단을 유지했다. 8개 구간 모두 기준 어댑터와 대조하여 추가 근거·판본·과거 기간 분리를 제외한 출력 계약이 동일함을 확인했다. HTML URL·SHA256·집계와 실행 로그는 로컬 감사 폴더에만 보관했다. 원문은 커밋하지 않았다.

이는 실제 공개 HTML 검증이다. 보존 연구의 원본 XML/ZIP과 형식·좌표·해시는 다르며, 전체 연구 원문 corpus·운영 적재·운영 DB·운영 HTTP·실제 다중 시설 오연결 개선의 검증을 뜻하지 않는다. #297 전체 종료는 남은 시설 연결 수락 범위와 실제 격리 DB 검증 결과를 별도로 판단해야 한다.

## 보존 범위

#404 체크아웃과 기존 작업을 수정하지 않는다. 운영 DB 쓰기·마이그레이션·권한 변경·배포·병합은 수행하지 않는다.


## 2026-12-12 격리 PostgreSQL 후속 검증 — 기존 skip 해소

최신 main `1a033cf744f7ee334182de6a0175fed35246a916`에 수정 커밋을 반영한 `1122dacfc1161e28b574d58b5fea7c81e6a04c00`에서 확인했다.

운영 연결을 사용하지 않고 로컬 `127.0.0.1:55497`에 별도 PostgreSQL 16.16 클러스터를 생성했다. [공식 EDB 바이너리](https://www.enterprisedb.com/download-postgresql-binaries)의 16.16-4 Windows x64 ZIP을 사용했으며 [공식 SHA256](https://get.enterprisedb.com/postgresql/postgresql-16.16-4-windows-x64-binaries.zip.sha256) `0e826c1a89861d42ebd2cbbb39a98a6ee500e5a4777851b28649351813a9dd96`과 일치했다. 서비스 설치·운영 DSN 사용 없이 임시 디렉터리에서 실행했고 검증 후 서버 종료·클러스터 제거를 확인했다.

- `test_database_pipeline`: **1 passed (49.00s)**. 기존 보존 연구 데이터 적재, 재실행, 불변 충돌 거절, 시설·공시·사업지 조회, HTTP 조회, 읽기 역할의 SELECT 허용 및 INSERT/UPDATE/DELETE 불허를 확인했다.
- `test_existing_database_search_and_candidate_queries`: **1 passed (5.34s)**. 앞 테스트가 만든 임시 DB와 명시적 미검증 후보 fixture를 읽기 역할로 조회하여 검색·페이지 이동·후보 유지 계약을 확인했다. 실제 운영 DB를 사용한 테스트가 아니다. 두 번째 테스트는 새 인터프리터에서 실행해 수집 시점의 skip 조건 캐시를 배제했고 실제 pass를 확인했다.
- 추가 실제 DB 검증: production.2의 차단된 과거 금액 후보와 필드 열 좌표를 PostgreSQL JSONB에 적재한 뒤 새 읽기 연결의 PF 조회 API에서 그대로 확인했다. `parsed_value=690000`, `value=null`, `as_of_date=null`, `field_source.column=3` 및 `value_unavailable` 유지. 같은 입력 재실행 시 새 관측이 생기지 않았다.
- 같은 head에서 일반 표적 회귀 **64 passed (7.97s)**. 위 별도 DB 2건을 합쳐 대상 **66건 통과**, 해당 대상 중 미실행 DB 테스트는 남지 않았다.

DB 준비에는 0001의 실제 evidence/catalog 정의와 0007 PF 마이그레이션을 임시 DB에만 적용했다. PostGIS와 전국 공간 스키마·운영 데이터 재적재는 검증 범위가 아니다. 제품 코드·DB 테스트의 기대값은 이 검증을 위해 변경하지 않았다. 임시 환경용 보조 스크립트와 실행 로그는 로컬 감사 폴더에만 보관한다.

검증 중 전체 Git 스냅샷의 VM 전송은 자동 승인 검토에서 차단되어 실행하지 않았다. 로컬 환경으로 대체하여 저장소 외부 전송 없이 검증을 완료했다. 이 기록은 앞 절의 PostgreSQL 미실행 제한만 해소한다. 실제 운영 원문 재적재·시설별 오연결 검토의 범위를 확대하여 완료로 주장하지 않는다.
