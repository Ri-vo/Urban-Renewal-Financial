# 공식 7단계 통합·회귀 검증 결과 · 2026-11-20 KST

## 기준과 판정

검토 대상은 [Draft PR #157의 `72761c350928392b59c8ca705d0875b12cd2b952`](https://github.com/Ri-vo/Urban-Renewal-Financial/commit/72761c350928392b59c8ca705d0875b12cd2b952)이다. GitHub PR 메타데이터와 변경 파일 목록에서 base `a360936b276c2b2ad9b484e5d2338874baa09948`(#156) 및 변경 파일 1개(`DESIGNATED_PF_EVIDENCE.md`)를 확인했다. 실행 코드와 테스트의 변경이 없으므로 #156의 실행 증거를 참고할 수 있다. #157에 대한 새 실행 결과는 아래 재실행 범위에 한정한다. 회귀 결과 정리는 완료이며 공식 7단계는 부분 충족이다.

## 테스트 증거와 실행 범위

| 검증 | 분류 및 결과 | 실행 근거 |
| --- | --- | --- |
| Python core | 통과 495, 건너뜀 2. #157 미재실행 | #156 보고, 11월 19일. Linux 6.18.57 x86_64, Python 3.12.14. 루프백 프록시 변수를 제외한 `python -m tools.verify core` |
| 프런트엔드 | 통과 54, 타입 검사·빌드 통과. #157 미재실행 | #156, 11월 19일. Node 24.22.3. frontend의 `npm run typecheck`, `npm test`, `npm run build`. 500 kB 초과 청크 경고 |
| B1 HTTP와 성능 | 통과. 법률 응답 100회와 1,000회 각 전건 동일. #157 미재실행 | #155 HTTP 계약과 #156 Linux/Python 3.12.14, 11월 19일. `python -m tools.measure_designated`, 지정 서버 pytest와 `python -m tests.rt1_http_runner` |
| JSON·CSV | 통과. #157에서도 임시 세대 3개 재검증 | #154·#156 Linux 게시·검증·export·verify 기록, 11월 19일. #157 Windows에서 기존 로더 및 CSV 검증 함수 실행, 11월 20일 |
| 배포·복구 | 통과 4. #157 미재실행. 운영 배포 미실행 | #156 Linux 비특권 사용자·POSIX 로컬 임시 볼륨, 11월 19일. `python -m pytest -q tests/test_designated_deployment.py` |
| 지정 원천 | 통과 6, 실패 0, 건너뜀 1(클라우드 PostgreSQL). #157 재실행 | 11월 20일 18:54:57 KST 시작, Windows Python 3.12.10. `python -X utf8 -m unittest discover -s tests -p 'test_designated*.py' -v` |
| GitHub Actions | 미실행. #157 workflow run 0, 결합 커밋 상태 0, 성공 URL 없음 | 11월 20일 GitHub 커넥터 조회. `CI`의 pull_request 대상에 #157 base가 없다. `workflow_dispatch`는 정의돼 있지만 이전 Actions 화면에서 접근 문제가 보고됐다. 조직 정책·저장소 활성화·권한 중 정확한 차단 원인은 미확정 |
| Playwright 7종 | 환경 차단. 화면 검증 미실행 7, 통과 0, 화면 실패 0 | #157 스크립트 기준 11월 20일 18:46:48–53 KST. FM1, BM4, SP2, RT6, Site Identity, FS2, RV3의 CI 명령 모두 종료 1(Playwright import). 스크린샷 없음 |
| PF 원천 | 실데이터 미확보. 지정 API 요청 미실행 | #157 증거 문서. 승인된 API 키 변수 미설정 및 API 호스트 DNS 오류 11001. PF JSON 0건은 manifest `unavailable`과 연결됨 |

날짜는 보고서 및 PR 기록의 수행일 기준이다. 이전 실행의 개별 시작 시각과 원시 콘솔 로그는 연결된 PR·문서에서 별도로 확인되지 않았다. #153은 스냅샷·B1·원천 42 통과/1 skip, #154는 core 487/2, #155는 core 491/2, #156은 core 495/2를 기록한다. #156 관련 49/1과 배포 4, #157 원천 6/1은 중복 범위가 있으므로 core나 선행 PR 결과에 가산하지 않는다. 선행 core의 초기 WMS 프록시 실패는 환경 조정 후 재실행에서 해소됐다.

## 최종 커밋 재실행 기록

전체 Git 체크아웃은 GitHub DNS 조회 실패로 막혔다. 부분 체크아웃의 Python 코드·테스트·보관 자료 16개는 대상 커밋에서 반환된 Git blob SHA와 바이트 단위로 대조했다. 실행 로그 발췌는 다음과 같다.

```text
Git blob exact match: 16 files
unavailable JSON/CSV/manifest and tamper checks OK
empty JSON/CSV/manifest and tamper checks OK
records JSON/CSV/manifest and tamper checks OK
Ran 7 tests in 0.109s
OK (skipped=1)
```

별도 Python 스모크는 `archived_law`의 보관 원문 해시를 확인하고 임시 세대를 직접 구성했다. `read_generation`, `designated_csv.derived`, `verify_files`로 각 세대의 건수·바이트·SHA-256 일치와 PF 파일 변조 거부를 검증했다. 공고 미확보는 0건, 모의 정상 0건은 0건, 모의 성공은 1건이었다. 모의 성공에서 두 식별자와 NULL, CSV의 NULL 표기를 확인했다. `DataService.designated_record_from_snapshot`으로 법률 복합키 `2000719/2149501/004400`과 XML 원문, PF 미확보 예외를 확인했다. POSIX 게시·복구와 실제 B1 HTTP 요청은 #156 증거에 해당한다.

## 인계 및 재검증 조건

- #155·#156의 HTTP 테스트는 법률 200, 정상 소스 무일치 404, 미확보 `503 source_unavailable`, 손상·누락 `503 invalid_snapshot`, 재시작과 직전 정상 세대 복구 뒤 200을 확인했다. #156 벤치마크의 첫 검증 로드 0.477 ms, 첫 HTTP 2.481 ms, 100/1,000회 p95 1.820/2.233 ms는 단일 독자·보관 조례 1건·루프백 기준이다. 운영 볼륨, 다중 사용자, 외부 네트워크 및 운영 SLA는 미검증이다.
- 원격 CI는 권한 있는 실행 환경에서 대상 SHA의 `CI` 성공 run URL과 각 job 결과를 확보해야 한다. Playwright는 비공개 저장소와 패키지 호스트 접근, 프런트엔드 빌드, Python Playwright 1.64.1, Chrome 및 루프백 연결이 가능한 환경에서 CI의 7개 명령을 실행해야 한다. #157 점검 환경에는 Chrome 157.0.8103.79가 있었으나 패키지·GitHub DNS 오류 11001과 직접 루프백 오류 10013으로 차단됐다.
- 법률 자료는 실제 응답의 보관 발췌본이다. PF 정상 0건과 1건은 모의이며 PF 실자료 조회 및 클라우드 DB 검증에는 각 승인 환경이 필요하다. 실제 자료 확보 뒤 건수·두 식별자·해시·B1 조회를 다시 확인한다. 운영 전환은 승인과 인증 프록시·영속 POSIX 볼륨·포트 검증이 필요하다.

근거 [#153](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/153) · [#154](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/154) · [#155](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/155) · [#156](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/156) · [#157](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/157) · [#156 인계 문서](https://github.com/Ri-vo/Urban-Renewal-Financial/blob/a360936b276c2b2ad9b484e5d2338874baa09948/services/data_adapter/DESIGNATED_HANDOFF.md) · [Notion 공식 7단계](https://app.notion.com/p/b7604eba47aa831c837e81741888e662)
