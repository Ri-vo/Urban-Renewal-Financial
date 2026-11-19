# 지정 원천 파일 조회 (v1.0)

Python 3.10 이상. 쓰기·복구는 flock, 디렉터리 fsync, 동일 파일시스템 rename을 지원하는 POSIX 로컬 디렉터리에서 실행한다. 작업 디렉터리는 신뢰된 작성자만 쓸 수 있어야 한다. SHA-256은 파일 바이트와 manifest의 일치 여부를 검사한다.

저장소 루트에서 보관 조례 1건과 PF 미확보 상태로 최초 게시하고 검증한다. API 키나 DB가 필요하지 않다.

```sh
python -m services.data_adapter.designated_snapshot publish ./snapshots --archive experiments/r8-legal-api/fixtures/seoul_a_body.xml
python -m services.data_adapter.designated_snapshot verify ./snapshots
```

archive 인자 생략 시 법률 API를 사용한다. --live-pf를 명시하면 지정 공고를 수집한다. 기존 수집기와 동일한 환경변수를 사용한다. 미확보 PF로 이미 관측한 PF를 덮어쓸 수 없다. API 실패는 게시 전에 예외로 종료한다. 시도 오류를 보고할 때는 원천 종류와 오류 분류만 남긴다.

```python
from services.data_adapter.service import DataService

row = DataService().designated_record_from_snapshot(
    "./snapshots", "law", ("2000719", "2149501", "004400"))
```

공고 키는 ("2022000846", "2022000846")이다. 정상 소스에서 키가 없으면 None, 최초 미확보는 DesignatedSourceUnavailable, 손상은 SnapshotValidationError다. 날짜·UTC 조회 시각은 각각 date와 aware datetime이다. 조회는 근거 제공 용도다. 조례 적용 판정이나 PF 금융조건 산출은 수행하지 않는다.

세대마다 legal.json, pf_auxiliary.json, manifest.json을 보존한다. 각 manifest에는 세대 ID와 생성 시각, 파일별 바이트 수·해시·건수·출처·조회 시각·결측 사유가 있다. 테스트 전용 mock 세대는 기본 로더에서 거부한다. 보관본의 원본 해시는 provenance에 기록된 값이고, 재생 시 직접 대조하는 해시는 발췌 파일의 해시다.

작업 중단 시 독자는 CURRENT가 가리키는 완성된 세대를 읽는다. 손상 감지 후 아래 명령은 직전 게시 세대를 재검증한 후 복구한다. 최초 세대만 있을 때는 검증된 보관 원천에서 별도 디렉터리에 재구축한다. 현재 또는 직전 세대를 사용하는 독자가 있을 수 있으므로 이 모듈은 이전 세대를 자동 삭제하지 않는다.

```sh
python -m services.data_adapter.designated_snapshot recover ./snapshots
```

회귀 검증은 unittest discover로 test_designated_snapshot.py, test_data_adapter.py, test_designated_sources.py, test_designated_cloud.py를 개별 실행한다. 단계 3에서 신규 10개 및 기존 32개 통과, 승인된 DB가 필요한 1개 skip. 법률은 보관본을 재생했고 PF 성공·0건·실패는 모의 입력이다. 온라인 API, 운영 배포 및 전체 저장소 회귀는 미실행이다.

## 검수용 CSV

JSON 게시·검증 후 저장소 루트에서 실행한다. 출력은 별도 디렉터리의 세대 ID 아래에 생성한다.

```sh
python -m services.data_adapter.designated_csv export ./snapshots ./exports
python -m services.data_adapter.designated_csv verify ./snapshots ./exports
```

특정 세대에는 두 명령 모두 --generation ID를 사용한다. verify는 같은 세대의 검증된 JSON에서 재생성한 바이트와 두 CSV 및 csv_manifest.json을 비교한다. 원천 API 호출은 없다. JSON manifest v1.0을 보존하며 CSV manifest에서 원천 JSON과 CSV의 해시·건수 및 출처 상태를 연결한다. 헤더만 있는 공고 파일의 empty(관측 0건)와 unavailable(미확보)은 CSV manifest의 outcome으로 구분한다.

UTF-8, CRLF, 표준 CSV 인용 규칙을 사용한다. 식별자와 날짜 열을 스프레드시트에 텍스트로 가져온다. 빈 셀은 빈 문자열이고 NULL은 역슬래시 하나와 N이다. 역슬래시로 시작하는 실제 문자열에는 역슬래시 하나를 덧붙인다. 읽을 때 NULL 토큰을 먼저 판별하고 이중 역슬래시 접두의 첫 문자만 제거한다. 모의 세대는 운영 CLI에서 거부한다.

PR Checks의 CI에서 Python validation과 Node validation의 종료 결과를 확인한다. 로컬 기준 명령은 python -m tools.verify core이며, frontend에서 npm ci 후 npm run typecheck, npm test, npm run build를 실행한다. JSON 게시·복구와 CSV 세대 게시는 POSIX 로컬 파일시스템 기준이다. Windows 게시·복구, 실공고 데이터, 운영 DB는 별도 검증 대상이다. 운영 전환은 팀 승인 후 진행한다.

## B1 지정 근거 조회 서버

저장소 루트에서 검증된 JSON 세대를 게시한 후 B1 CLI의 선택형 서버를 시작한다.

```sh
python -m services.data_adapter designated-server --backend json --snapshot-root ./snapshots --port 8767
curl 'http://127.0.0.1:8767/api/b1/designated?kind=law&key=2000719&key=2149501&key=004400'
curl 'http://127.0.0.1:8767/api/b1/designated?kind=pf&key=2022000846&key=2022000846'
```

B1 소유 핸들러가 지정 GET 요청을 처리하고 기존 Review 핸들러에 나머지 요청을 위임한다. 기존 Review 서버 시작 명령과 사이트 조회 CLI는 계속 사용할 수 있다. 서버는 루프백에만 바인딩한다. JSON은 매 요청 CURRENT를 확인하며 스냅샷 루트는 시작 시 절대 경로로 고정한다. 서버를 다시 시작할 때 같은 루트를 지정한다. CSV는 검수용이다. PostgreSQL을 선택하려면 --backend postgres와 승인된 DATABASE_URL을 사용한다. 백엔드 오류 시 자동 전환은 없다.

정상 200은 기존 B1 열을 반환한다. Python date와 aware datetime을 HTTP에서 ISO 문자열로 직렬화하고 None은 JSON null로 전달한다. 404 record_not_found는 정상 소스의 키 불일치·정상 0건, 503 source_unavailable은 지정 자료 미확보, 503 invalid_snapshot은 파일 누락·손상·버전 오류다. 잘못된 kind 및 키 개수는 400이다. 조회 결과는 원문 근거이며 개별 사업 적용은 미판정, Rule OFF다. PF 실응답에 대한 검증은 별도다.
