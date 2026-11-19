# 지정 원천 적재 및 B1 조회

B1의 기존 Site 응답과 Recorded/Mock 경로는 유지한다. DataService.designated_record는 별도 근거 조회이며 사업에 대한 적용 여부, 금융모델 입력 또는 금리·한도·상환 조건을 반환하지 않는다. R8-B의 request_spec, parse_response, normalize를 재사용한다. 기본 목록은 서울특별시 도시계획 조례 제44조와 올림픽파크 포레온(2022-11-25) 각 한 건이다. 공고의 두 식별자는 모두 2022000846이며 공개된 과거 API 응답 사례에서 확인했다. 현재 API 조회와 eyefeet 적재는 미검증이다.

|원천 키|DB 열 / 형식|규칙|
|---|---|---|
|법령ID 또는 자치법규ID, 요청 MST, 조문번호|document_id, version_id, article / text|필수 복합 PK. 조례의 앞자리 0 유지|
|시행일자, 지정 조문 XML|effective_date / date, body_xml / text|필수. 효력일은 문서 기준, XML은 하위 항·호 포함|
|HOUSE_MANAGE_NO, PBLANC_NO|house_manage_no, pblanc_no / text|필수 복합 PK. 공고·사업 조합을 요청 및 응답에서 대조|
|HOUSE_NM, HSSPLY_ADRES, RCRIT_PBLANC_DE|house_name, supply_address / text, announcement_date / date|선택. 응답 결측은 NULL. 실응답 검증 전 후보 매핑|
|두 원천 공통|source_url / text, retrieved_at / timestamptz, data_status / text|모두 필수. 키 없는 API 주소, 조회 시각, 관측값 observed|
|공급가격, 확정 PF 조건|열 없음|조회 응답에서 생략. 실제 공급가격 제공 여부 미확인|

## 배포 환경에서 재현

승인된 eyefeet PostgreSQL DB와 서비스 환경에 DATABASE_URL, LAW_OC, DATA_GO_SERVICE_KEY를 설정한다. DB 사용자는 지정 스키마의 CREATE와 두 테이블 SELECT/INSERT/UPDATE 권한이 필요하다. 저장소 루트에서 실행한다. PostgreSQL 드라이버는 requirements.txt에 포함된다.

### 첫 배포에서 접속만 확인

Python 서비스 소스 경로는 저장소 루트다. 빌드 명령은 `python -m venv .venv && .venv/bin/python -m pip install -r requirements.txt`, 시작 명령은 `.venv/bin/python -m services.data_adapter.db_probe --serve`, 내부 포트는 3000으로 지정한다. 기존 웹 서비스를 대체하는 명령이므로 이 과업의 아직 배포되지 않은 검증 테넌트에서만 사용한다. 일회성 실행 환경에서는 `--serve`를 생략한다.

검사는 연결마다 읽기 전용 트랜잭션에서 DB 이름·스키마를 한 번 조회한 후 연결을 닫는다. 성공 로그에서 대상 DB와 스키마를 확인하고 운영 쓰기 승인을 받는다. HTTP 루트는 상태 확인용으로 고정 응답만 반환한다. 접속 실패 시 시작 명령은 종료 코드 1로 끝난다. 이 검사는 마이그레이션·API 수집·적재를 실행하지 않는다.

### 승인 후 적재와 재조회

1. 기본 지정 목록 services/data_adapter/designated_targets.json을 사용한다. JSON 최상위 키 law, pf는 배열이다. law 항목은 target(law, eflaw 또는 ordin), document_id, version_id(MST), effective_date(YYYY-MM-DD), jurisdiction, articles(원문 조문번호 문자열 배열)를 받는다. pf 항목은 house_manage_no, pblanc_no 문자열 쌍이다. 테스트의 표본은 운영 지정 목록에 자동 추가되지 않는다.
2. DESIGNATED_TARGETS를 그 파일의 경로로 설정한다. 승인된 환경에서 다음 명령을 실행한다.

```sh
python -m pip install -r requirements-dev.txt
python -m unittest tests.test_designated_sources tests.test_data_adapter -v
python -m services.data_adapter.designated migrate
python -m services.data_adapter.designated ingest --targets "$DESIGNATED_TARGETS"
EYEFEET_VERIFY=1 python -m unittest tests.test_designated_cloud -v
python -m services.data_adapter.designated read law "$DOCUMENT_ID" "$MST" "$ARTICLE"
python -m services.data_adapter.designated read pf "$HOUSE_MANAGE_NO" "$PBLANC_NO"
```

3. 통합 테스트는 양쪽 원천이 모두 지정되어야 실행에 성공한다. 영구 적재 후 별도 연결에서 스키마와 원천 값을 대조하고 재적재 두 번 후 건수와 조회값을 검증한다. 검증 트랜잭션은 롤백한다. 결과가 바뀐 공고는 새 조회 시각과 변경 필드를 점검하고 승인된 적재 명령으로 갱신한다.

운영 검증 대기 항목은 청약홈 상세 API의 지정 ID 조건 지원, 실제 응답 필드, eyefeet의 마이그레이션 및 데이터 읽기다.
