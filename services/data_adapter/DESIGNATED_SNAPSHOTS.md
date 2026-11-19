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
