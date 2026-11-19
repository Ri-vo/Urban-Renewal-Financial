# 지정 원천 HTTP 조회 인계 · 2026-11-19

## 재현과 복구

저장소 루트에서 Python 3.10 이상과 프로젝트 개발 의존성을 사용한다. 이번 측정은 Linux 6.18.57 x86_64, Python 3.12.14, 비특권 사용자, POSIX 로컬 임시 디렉터리에서 수행했다. 프런트엔드 검증에는 Node 24.22.3을 사용했다.

```sh
python -m services.data_adapter.designated_snapshot publish ./snapshots --archive experiments/r8-legal-api/fixtures/seoul_a_body.xml
python -m services.data_adapter.designated_snapshot verify ./snapshots
python -m services.data_adapter.designated_csv export ./snapshots ./exports
python -m services.data_adapter.designated_csv verify ./snapshots ./exports
python -m services.data_adapter designated-server --backend json --snapshot-root ./snapshots --port 8767
```

다른 터미널에서 아래 조회로 준비 상태를 점검한다. 서버 중지는 Ctrl+C 또는 SIGTERM, 재시작은 동일한 루트로 위 실행 명령을 반복한다. 서버가 포트를 연 뒤 첫 요청에서 스냅샷을 읽으므로 프로세스 기동만으로 데이터 준비 여부를 판정할 수 없다.

```sh
curl -fsS 'http://127.0.0.1:8767/api/b1/designated?kind=law&key=2000719&key=2149501&key=004400'
python -m services.data_adapter.designated_snapshot recover ./snapshots
python -m services.data_adapter.designated_snapshot verify ./snapshots
```

복구 뒤 같은 URL에서 200과 원문을 다시 확인한다. 손상·파일 누락·버전 오류는 503 invalid_snapshot, 미확보 공고는 503 source_unavailable, 확보된 원천에서 키가 없으면 404 record_not_found다. 직전 정상 세대가 없으면 신뢰된 보관본으로 재구축한다. 자료 계약과 최초 세대 복구는 [스냅샷 운영 명세](DESIGNATED_SNAPSHOTS.md)를 따른다.

## 측정과 무결성

`python -m tools.measure_designated`는 빈 서버 환경변수로 보관 조례 한 건과 미확보 PF를 사용한다. 새 인터프리터에서 import 후 첫 검증 로드 0.477 ms, 새 서버의 첫 HTTP 응답 2.481 ms였다. 게시 직후로 OS 파일 캐시는 비우지 않았다. 매 요청은 새 loopback TCP 연결이며 응답 JSON 디코딩까지 측정한다. 전체 반환값 및 최초 XML을 대조했다.

|순차 요청|평균 ms|중앙값 ms|p95 ms (nearest rank)|
|---:|---:|---:|---:|
|100|1.114|1.035|1.820|
|1,000|1.331|1.105|2.233|

측정은 단일 독자·단일 법률 레코드 기준이다. 네트워크 지연, 대규모 스냅샷, 다중 사용자 처리량과 운영 SLA는 미측정이다. CSV는 검수 출력에만 사용한다. 각 manifest는 파일 두 개를 기술한다. 해시는 우발적 손상 검사용이며 신뢰된 쓰기 권한이 필요하다. 다음 표는 이 실행 세대의 결과다. 게시 시각과 세대 ID에 따라 manifest 해시는 달라진다.

|파일|건수 또는 항목 수|바이트|SHA-256|
|---|---:|---:|---|
|legal.json|1|1229|3cef2375e6eb8238c048722056b7348741df85ab793829267aa22247bbf03bd4|
|pf_auxiliary.json|0|2|4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945|
|manifest.json|2|1065|f48743c9d3e23cf2502c53cf3dcc4a6f03795b34d7ddb3cc8850e512669e434b|
|legal.csv|1|1181|c985cd1b9771ab9504a909aba1d61dc20e66d11534add97b49419f1efa8fff78|
|pf_auxiliary.csv|0|107|17e8b4016846e5ff283b3068682a2c68fa9001c480c6e82b774eb191b40109b8|
|csv_manifest.json|2|827|4ed3aac7156fd077d4a5d2c93443ecf9b2bf2e0ccb292b82881c32816aae1b46|

## 배포 조건

- 서버는 127.0.0.1에만 바인딩하며 기본 포트는 8767이다. 배포 포트는 --port로 전달한다. 상대경로는 기동 디렉터리 기준이므로 서비스 설정에는 절대경로를 권장한다. JSON 모드는 DB·API 인증 환경변수가 필요 없다.
- 인증을 구현하지 않은 서버가 Review 핸들러를 상속한다. 외부 제공 전 같은 네트워크 네임스페이스에서 loopback에 연결 가능한 인증·TLS 프록시, 지정 GET 경로만 허용하는 라우팅과 접근제어를 확인한다. Review·X1 경로까지 노출하는 프록시는 승인 대상에서 제외한다.
- 조회 프로세스에는 읽기 및 디렉터리 탐색 권한을, 게시·복구 계정에는 같은 볼륨의 쓰기 권한을 준다. 영속 볼륨에서 flock, 원자적 rename, 디렉터리 fsync와 재시작 후 보존을 확인한다. 읽기 전용 조회와 쓰기 거부는 일반 사용자로 확인했다. Windows·네트워크 파일시스템·Eyefeet 실제 볼륨과 포트 연결은 미검증이다.
- 병합 순서는 #151 → #153 → #154 → #155 → 이 PR이다. 각 선행 병합 후 base와 diff 및 CI를 재확인한다. 운영 담당자는 프록시, 볼륨, 포트, 복구·권한과 팀 전환 승인을 확인한다. 실공고와 PostgreSQL 클라우드 검증은 별도 과업이다. Rule OFF를 유지한다.

## 회귀 검증

```sh
python -m pytest -q tests/test_designated_server.py tests/test_designated_snapshot.py tests/test_designated_csv.py tests/test_data_adapter.py tests/test_designated_sources.py tests/test_designated_cloud.py
python -m pytest -q tests/test_designated_deployment.py
env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1 python -m tools.verify core
python -m tests.rt1_http_runner
(cd frontend && npm run typecheck && npm test && npm run build)
```

관련 49 통과·클라우드 DB 1 skip, 추가 4 통과. 신규 검증은 상대·절대경로 읽기 전용 조회, 옵션·포트 충돌, 파일 누락 복구, 모의 공고를 교체하는 동안 HTTP 응답의 필드 일관성을 포함한다. 재시작, 현재 세대 손상, 부분 쓰기 실패는 기존 테스트를 재사용했다. 전체 core 495 통과·2 skip(하위 테스트 별도), HTTP 계약 성공, 프런트엔드 54 통과 및 타입검사·빌드 성공. 빌드에 500 kB 초과 청크 경고가 있었다. 최초 core의 WMS loopback 실패는 대소문자 프록시 환경변수를 모두 제외한 뒤 해소됐다.

CI의 Playwright 7종(fm1, bm4, sp2, rt6, site_identity, fs2, rv3)은 지정 chrome 채널 실행 파일 부재로 브라우저 검증 전 차단됐다. 원격 성공은 별도 증거가 필요하다. 이 PR base는 ci.yml의 pull_request 브랜치 필터에 포함되지 않는다. 관리자는 Actions 활성화·실행 권한을 확인하고 workflow_dispatch로 정확한 head를 선택해 성공 URL을 남긴다. #154의 CI 조건도 해당 커밋에서 따로 확인한다.
