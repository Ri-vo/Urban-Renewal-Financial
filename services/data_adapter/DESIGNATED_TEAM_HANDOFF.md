# 지정 법률·PF JSON·CSV 최종 인계

2026-11-20 KST · 팀 검토용. 인계 준비 완료. 공식 8단계는 팀 확인 대기. 기한 2026-11-21.

## PR 의존 관계와 확인 결과

조회 기준 아래 7건은 열려 있는 미병합 Draft다. GitHub가 각 PR을 현재 대상 브랜치에 대해 병합 가능으로 보고했고, 제출된 GitHub 리뷰는 각 0건이었다. 검토 승인과 운영 승인은 대기다. 변경 파일 합집합 23개가 #158의 head에서 조회됨을 확인했다.

| PR | 소스 → 대상 | 최신 커밋 | 변경 파일 |
| --- | --- | --- | --- |
| [#151](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/151) | `feature/designated-source-postgres` → `main` | [`8402ccb`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/8402ccb5c80d671b1e66e8aa9b9f3a0faeb2a0d4) | [9개](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/151/files) |
| [#153](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/153) | `feature/designated-json-snapshot` → `main` | [`82fe955`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/82fe9558c03be24f1757d199c52429efd567cb67) | [12개](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/153/files) |
| [#154](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/154) | `feature/designated-csv-export` → `feature/designated-json-snapshot` | [`bc341a7`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/bc341a7701581714cd99457d67215e326114036a) | [4개](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/154/files) |
| [#155](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/155) | `feature/designated-b1-service` → `feature/designated-csv-export` | [`0841b22`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/0841b22f53870bcdf06e95c17e15d1f38123f596) | [4개](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/155/files) |
| [#156](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/156) | `feature/designated-verification-handoff` → `feature/designated-b1-service` | [`a360936`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/a360936b276c2b2ad9b484e5d2338874baa09948) | [3개](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/156/files) |
| [#157](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/157) | `docs/designated-pf-source-evidence` → `feature/designated-verification-handoff` | [`72761c3`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/72761c350928392b59c8ca705d0875b12cd2b952) | [1개](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/157/files) |
| [#158](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/158) | `docs/designated-final-regression-evidence` → `docs/designated-pf-source-evidence` | [`5c657e3`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/5c657e32f5ca953a9781a3f9de65c44c103bb123) | [1개](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/158/files) |

#151과 #153은 각각 `main`을 대상으로 한다. 두 PR의 변경 목록은 9개 경로가 겹친다. GitHub 직접 비교에서 #151의 `8402ccb`가 #153의 조상이며 #153은 1커밋 앞서고 뒤처진 커밋은 0개였다. 순차 차이는 5개 경로로, `designated.py`와 `service.py`를 추가 수정하고 JSON 구현·스냅샷 운영 문서·테스트를 추가한다. 현재의 병합 가능 표시는 각각의 base 기준이다. #151 병합 방식과 새 `main`에 따라 #153의 diff 또는 충돌 여부를 다시 확인한다. 특히 squash나 rebase 방식이면 커밋 조상 관계가 달라질 수 있으므로 공통 변경과 기능 회귀를 재확인한다. [직접 비교](https://github.com/Ri-vo/Urban-Renewal-Financial/compare/8402ccb5c80d671b1e66e8aa9b9f3a0faeb2a0d4...82fe9558c03be24f1757d199c52429efd567cb67)

#154~#158의 base SHA는 각각 직전 PR의 head SHA와 일치한다. #153~#155가 순차 수정하는 `DESIGNATED_SNAPSHOTS.md`는 최종 문서에서 JSON, CSV, HTTP 명령이 이어진다. 권장 검토 순서는 #151 → #153 → #154 → #155 → #156 → #157 → #158 → 본 인계 문서다. 팀이 병합·대상 브랜치 변경 순서를 승인한 뒤 각 PR의 base, diff, 충돌, 체크를 다시 본다.

## 구현과 재현

| 구성 | 구현과 확인 범위 |
| --- | --- |
| 원천 및 PostgreSQL | `designated_targets.json`, `designated.py`, `sql/001_designated_sources.sql`에 지정 키, 수집·정규화, 적재·조회 구현. `db_probe.py`에 읽기 전용 연결 검사. Eyefeet 실환경은 미검증 |
| JSON·manifest | `designated_snapshot.py`가 세대별 JSON, SHA-256, 건수, 출처 상태, CURRENT 전환과 직전 세대 복구를 처리 |
| CSV | `designated_csv.py`가 동일 세대에서 검수용 CSV를 생성 및 재대조. 복합키, 선행 0, NULL과 빈 문자열 유지 |
| B1 HTTP | `service.py`의 파일 조회와 `designated_server.py`의 선택형 GET 경로. 신규 서버는 루프백에서 별도 실행하며 JSON 또는 PostgreSQL을 명시. 법률 200, 정상 소스 무일치 404, 원천 미확보 및 파일 손상은 서로 다른 503 오류 식별자로 반환 |

저장소 루트, Python 3.12 및 POSIX 로컬 임시 디렉터리를 기준으로 한다. 검증 명령은 새 작업 디렉터리의 스냅샷 경로에 사용한다.

```sh
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m services.data_adapter.designated_snapshot publish ./snapshots --archive experiments/r8-legal-api/fixtures/seoul_a_body.xml
python -m services.data_adapter.designated_snapshot verify ./snapshots
python -m services.data_adapter.designated_csv export ./snapshots ./exports
python -m services.data_adapter.designated_csv verify ./snapshots ./exports
python -m services.data_adapter designated-server --backend json --snapshot-root ./snapshots --port 8767
```

다른 터미널에서 실행한다. 복구 훈련은 이전 정상 세대가 있는 임시 디렉터리에서 수행한다.

```sh
curl -fsS 'http://127.0.0.1:8767/api/b1/designated?kind=law&key=2000719&key=2149501&key=004400'
python -m services.data_adapter.designated_snapshot recover ./snapshots
python -m services.data_adapter.designated_snapshot verify ./snapshots
python -m tools.measure_designated
python -m tools.verify core
python -m tests.rt1_http_runner
(cd frontend && npm ci && npm run typecheck && npm test && npm run build)
```

- [운영·복구 명령과 벤치마크](DESIGNATED_HANDOFF.md) · [JSON·CSV와 HTTP 계약](DESIGNATED_SNAPSHOTS.md)
- [PF 원천 상태와 인증된 재조회](DESIGNATED_PF_EVIDENCE.md) · [PostgreSQL 검증 절차](DESIGNATED_SOURCES.md)
- [최종 회귀 근거, 모듈별 명령, 실행 로그](DESIGNATED_REGRESSION_EVIDENCE.md)

## 검증 결과와 승인 전 체크리스트

#156 `a360936`의 선행 증거는 core 495 통과·2 건너뜀, 프런트엔드 54 통과, B1 HTTP 100회와 1,000회 전건 일치, POSIX 배포 조건·복구 검사 4 통과다. #157 `72761c3`에서는 Git blob 일치 파일 16개로 원천 6 통과·1 건너뜀, 임시 세대 3개 무결성과 B1 파일 조회를 재검증했다. #158 `5c657e3`은 이 결과를 정리한 문서 커밋이다. 테스트 개수는 중복 합산하지 않는다.

- [ ] 데이터 담당자가 지정 PF API의 실제 응답 또는 실제 실패·정상 0건 증거를 확보한다. 현재 PF JSON은 0건, manifest는 `unavailable`이다. 법률은 보관 원문 1건이며 PF 정상 0건·1건은 모의다.
- [ ] CI 담당자가 검증 SHA의 GitHub Actions 실행 URL과 job 결과를 확보한다. `72761c3` 실행 기록 0건이며 기존 Actions 접근 제한의 정확한 원인은 미확정이다.
- [ ] 프런트엔드 담당자가 Playwright 1.64.1, Chrome, 로컬 서버 접속이 가능한 환경에서 CI의 화면 검사 7종을 실행한다. 현재 실제 화면 검사 0/7이며 기존 시도는 패키지 확보와 루프백 연결에서 막혔다.
- [ ] 백엔드·QA 담당자가 전체 체크아웃과 의존성을 갖춘 승인 환경에서 최종 기준 커밋의 core, 프런트엔드, HTTP, POSIX 복구를 재실행한다.
- [ ] Eyefeet 담당자가 승인된 앱 환경에서 기존 PostgreSQL에 읽기 전용 접속과 스키마를 확인한다. 쓰기 승인 후 별도 검증 환경에서 마이그레이션, 지정 자료 적재·복합키 재조회·재적재 중복 방지를 확인한다. 키와 접속 문자열은 비밀 환경변수로 관리한다.
- [ ] 운영 담당자가 인증·TLS 프록시와 지정 GET 경로 제한, 영속 POSIX 볼륨, 읽기·쓰기 권한, 포트·재시작·복구를 검증한다. 팀이 운영 적용 및 병합 범위를 승인하고 B1 응답 계약과 Rule OFF를 확인한다.

## 팀 검토 요청 초안

지정 법률·PF 데이터의 JSON·CSV 전환 인계 자료를 검토해 주세요. 위 PR 순서에 따라 계약과 재현 명령을 확인하고, 아래 항목별로 담당자 이름, 판정(승인·보완 요청·대기), 의견 및 증거 링크를 남겨 주세요. 운영 적용과 병합은 각 검토 결과와 팀 승인에 따라 결정합니다.

| 담당 역할 | 검토할 항목 | 담당자 | 승인 상태 | 검토 의견·증거 |
| --- | --- | --- | --- | --- |
| 데이터·원천 | 지정 키, 출처, PF 미확보 및 실조회 증거 | 팀 지정 대기 | 대기 | |
| 백엔드·B1 | 파일 계약, 조회 응답, #151·#153 공통 변경 | 팀 지정 대기 | 대기 | |
| 프런트엔드·QA | Playwright 7종, 기능 회귀와 실행 증거 | 팀 지정 대기 | 대기 | |
| 저장소·CI | 대상 SHA 및 Actions 실행·체크, 병합 순서 | 팀 지정 대기 | 대기 | |
| Eyefeet·운영 | 기존 PostgreSQL 검증, 배포 조건과 적용 승인 | 팀 지정 대기 | 대기 | |
| 팀 승인권자 | 인계 확인 및 선행 PR·운영 승인 | 팀 지정 대기 | 대기 | |

[Notion 공식 1~8단계](https://app.notion.com/p/b7604eba47aa831c837e81741888e662)
