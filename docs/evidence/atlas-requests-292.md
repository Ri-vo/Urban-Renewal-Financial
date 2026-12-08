# #292 지도 진행 요청 공유와 로컬 실측 (2026-12-08)

## 판단

전체 #292 완료 아님. 같은 버퍼·축척의 진행 중 레이어 요청을 재사용하는 실제 결손만 수정한다. 운영 검증 및 서버/DB 작업 취소는 남아 있으므로 이슈를 Open으로 유지한다. 요청·연결 수 감소를 P95 개선으로 해석하지 않는다.

착수 원격 main: `78f9bd90e99ed957612555a1bed772a1af91be7e` (Git fetch와 GitHub branches/main 교차 확인). 기존 작업 폴더의 `domain/screening/r2_engine.py` 변경은 건드리지 않고 `perf/292-viewport-cancellation-20261208` worktree에서 작업했다. Notion, MVT, 운영 배포·VM/DB 설정·HTTP/DB 상한 변경 없음.

## 원문과 경계

2026-12-08 최신 #292 본문/댓글, #316, #323/#329, #242/#244/#283/#284/#291 및 #243/#275를 GitHub에서 재조회했다. #316은 완료가 아니라 #292로 수락 기준을 이관하여 종료됐다.

- #323: 실행8/대기16/워크스페이스 대기8, 최대0.5초, 적게 실행 중인 workspace 우선. 보존했다.
- #329/#243: 같은 operation HTTP 대기자의 실행 슬롯 반환과 별도 유한 한도. 지도 요청 공유와 혼동하지 않는다.
- #242/#244: 소비 필드 선별, 연결 풀, 독립 부분 결과, 상태 재사용은 기존 구현이다.
- #283/#284/#291: 공간 버퍼·판본 캐시·기존 도형·40ms 예약, 축척 단순화·도형 예산, 활성 판본 복구를 보존했다. planning SQL의 복수 레이어/하나의 읽기 snapshot도 이미 존재한다.
- #275는 현재 closed이며 세션 JSON 직렬화 경량화 범위다. 세션 응답이나 주소/지역 조회 의미를 바꾸지 않았다.

## 생성 → HTTP → DB → 취소/응답 → 표시

`AtlasMapCanvas.onMoveEnd/reportViewport` → `ParcelMap.onViewportChange` → 필지 `ViewportRequests`, 레이어 `useAtlasLayers/useSpatial` → `loadLayer/loadAdministrative`의 활성/축척별 GET → `Handler.parse_request`의 Alpha workspace 인증과 RequestCapacity 진입 → `/planning`, `/buildings`, `/administrative-boundaries`, `/display-parcels` → `planning_postgres.query`/SourceGeoPool → 응답 검증·판본/extent 확인 → cache 및 최신 구독자만 publish → geometry/status 표시.

- 필지 ViewportRequests에는 기존 중복 key·abort·역순 응답 차단이 있다. 상세 `ParcelDetailRequests`는 선택/PNU 검색으로 실제 필지를 선택할 때 요청하며 PNU+판본별 진행 공유·캐시 및 마지막 소비자 취소가 이미 있다. 검색으로 필지를 선택하는 기존 제품 의미를 유지했다.
- 레이어는 각 hook/cache가 독립이다. 같은 snapped buffer/축척에 대한 진행 요청까지 viewport 효과 정리에서 abort하던 것이 결손이었다. 작은 이동 회귀를 먼저 실패(2회)로 재현한 뒤 1회 공유로 수정했다.
- pending 소유권은 hook 인스턴스 내부다. 전역·서버·workspace 간 응답 캐시를 추가하지 않는다. 다른 buffer/축척·판본·토글·retry·unmount는 취소한다. 오래된 구독자는 publish하지 않는다. 잘린 buffer는 최신 exact extent로 재시도하며 폐기된 exact 요청도 취소한다.
- 정상 빈 결과/부분/실패와 판본 검증·기존 도형 유지 규칙은 바꾸지 않았다. 느린 레이어를 Promise.all로 묶지 않았다.

## 실제 Chrome + 로컬 HTTP + 격리 PostGIS 측정

최신 main의 프런트 별도 빌드와 수정본을 같은 백엔드/fixture에서 비교했다. 실제 Chrome(headless, software WebGL), 실제 HTTP 소켓, 서로 다른 cookie jar 2개, 실제 SourceGeoPool과 실제 `planning_postgres.query` SQL을 사용했다. 브라우저 응답 가로채기는 없다. PostgreSQL17.5/PostGIS3.5의 일회용 `peak292` DB에 합성 도형·판본을 넣었다. 계획 SQL 전에 읽기 트랜잭션 안에서 `pg_sleep(0.4)` 및 느린 고도 레이어 `pg_sleep(1)`을 주입했다. 운영 밀도/실제 공급자 지연 표본은 아니다. 필지/건물/사업지·카탈로그는 로컬 합성/파일 fixture이며 전체 운영 DB 재현이라고 주장하지 않는다.

동선: PNU 검색으로 위치/최초 상세 확인 → 선택 해제 → 확대 → 작은 pan3회(그 사이 다른 workspace가 카탈로그 조회) → 경관/고도 토글 → 실행 중 고도 전송 취소 → 필지 재선택. 선택 상세 비용은 warmup으로 따로 보존하고 아래 합계에서 제외한다.

최종 전후 원자료: [before.json](atlas-292/before.json), [after.json](atlas-292/after.json). 첫 비교도 숨기지 않고 [before-initial.json](atlas-292/before-initial.json), [after-initial.json](atlas-292/after-initial.json)에 보존했다. [Chrome 선택 화면](atlas-292/chrome-selected.png).

| 지표 (최종 비교 1쌍) | main | 수정본 |
|---|---:|---:|
| 서버에 도달한 API 요청 (두 workspace) |18|15|
| 계획 레이어 요청 |6|4|
| 시도한 응답 body bytes (취소 응답 포함) |12,068|10,423|
| Chrome 완료 응답 body bytes |2,618|2,505|
| Chrome 완료 응답 header+body bytes |4,376|4,078|
| 완료된 Chrome HTTP 요청 P95 ms |689.6|1,494.9|
| 503 |0|0|
| 서버 Python CPU ms |859.4|593.8|
| 서버 Python peak RSS bytes |90,677,248|90,521,600|
| 관측한 pool 연결 / 실행 연결 peak |3 / 2|2 / 1|
| 다른 workspace 조회 ms (3회, 모두200) |248 / 221 / 162|881 / 156 / 253|
| DB 컨테이너 표본 CPU peak |23.55%|1.80%|
| DB 컨테이너 표본 memory peak |173.3MiB|164.8MiB|

요청 수는 HTTP handler 완료 기록 기준이며 시작/종료의 예약·취소 경합에 따라 실행마다 변한다. 첫 DB 비교는19→16회, 계획8→5회, P95 798→1,889ms였다. 관측1쌍의 CPU/RSS/연결 감소를 통계적인 개선으로 주장하지 않는다. 컨테이너 메모리는 Docker cgroup 사용량이며 PostgreSQL 개별 프로세스 RSS와 동일하지 않다. 서버 RSS는 psutil 25ms 표본, DB 연결 수는 pg_stat_activity 25ms 표본, 컨테이너 CPU/메모리는 docker stats 표본이다. 실제 peak를 놓칠 수 있다.

HTTP P95는 Chrome에서 완료된 HTTP만의 nearest-rank P95(최종9/8개)다. 취소/거절 포함 사용성 P95나 지도 표시 완료 P95가 아니다. 진행 요청을 유지하면 HTTP 요청의 시작 시점이 앞서고 완료 표본 구성도 달라지므로 비교 모집단이 동일하지 않다. 로컬 Windows/Chrome/Docker 자원 경합도 크다. 약1초 목표는 미충족/미검증이며 속도 개선을 주장하지 않는다. 안정성과 요청 생성 감소를 우선한 절충이며 상한을 올리지 않았다.

최초 선택 상세는 양쪽1회/2,094B/HTTP200, 서버804→1,817ms였다. 검색 전후 UI와 상세 캐시 재선택을 검증했으나 전체 원천 속성·건축물대장 비용의 운영 수락 근거는 아니다.

## 취소 비용과 남은 구현

양쪽 Chrome에서 고도 요청 `net::ERR_ABORTED`를 확인했다. 토글로 전송을 취소한 직후 pg_stat_activity에서 느린 SQL이 여전히 active1개였다. handler는 취소 뒤947→872ms 더 실행됐고, 전체1,204→1,072ms 뒤 끝났다. 최종 HTTP 실행 lease는 모두 반환됐다. AbortController가 실행 중인 DB 작업을 끝낸다는 주장은 반증됐다.

이번 수정은 같은 buffer의 불필요한 취소/재시작을 줄인다. 원격 연결 해제와 SQL 취소를 잇는 구현은 추가하지 않았다. 배포 프록시가 취소를 어떻게 전달하는지와 배포 libpq 기능을 확인하지 못했고, pool 반환 뒤 다른 borrower를 취소하는 경쟁을 배제해야 한다. TCP read EOF만으로 취소하면 응답을 기다리는 정상 half-close와 혼동할 수 있다. 검증 없는 socket 감시/전역 db.cancel은 도입하지 않았다. 향후 요청 수명과 연결 소유권을 결합한 취소, 반환 전 취소 완료/rollback, 늦은 cancel의 다음 borrower 비영향, 다른 workspace 가용성을 실제 DB 회귀로 검증해야 한다.

Psycopg [cancel_safe 문서](https://www.psycopg.org/psycopg3/docs/api/connections.html#psycopg.Connection.cancel_safe)는 취소 요청 성공이 서버 종료 보장은 아니며 libpq17 이전에는 timeout이 무시될 수 있음을 명시한다. 운영 capability 확인 전 취소 정책을 변경하지 않는다.

## 회귀 및 실제 DB 확인

- 표적 프런트 지도/주소/필지/판본/취소37 passed (`node --import tsx --test --test-concurrency=1` + 해당 atlas8개 파일). 신규2건은 공유·판본/범위 변경·unmount·역순 결과와 clipped exact fallback/빈 결과 캐시를 검증한다.
- TypeScript 및 production build 통과. 전체 npm test는316개 중311 passed/5 failed(신규 두번째 회귀 추가 전 실행). 실패5개를 미수정 main 별도 소스에서 동일 재현: `decision-brief-294`, `restore-317`, `restore-317-followup`의 Decimal JSON, `peak-257-258-state`의 document 미정의, `risk`의 source_version 누락. 이 PR에서 unrelated 수정하지 않았다.
- HTTP 공정 대기/중복 슬롯·planning·building·Alpha 표적28 passed. 추가 `test_atlas_display_m3.py`는 미수정 main에서도 같은 DB fixture에 execute가 없어 실패함을 대조했다. 초기 제한 환경의 HTTP 실행은 중단 후 정상 로컬 접근 환경에서 재실행했다.
- 실제 PostGIS 직접 SQL: 세 계획 레이어 `(ok,1)/(no_result,0)/(ok,1)`, 모두 full/synthetic-292. SourceGeo 연결 `transaction_read_only=on`, 기본 statement_timeout15s 확인. 지도5s timeout·다중 레이어 snapshot은 기존 구현을 유지한다.
- `git diff --check` 통과. 생성한 Chrome context/browser는 실행 종료에서 close한다. 사용자 기존 탭은 조작하지 않았다. 일회용 컨테이너는 검증 종료 후 정리한다.

## 재현

새 일회용 PostGIS 컨테이너를 loopback에만 공개하고 DB 이름을 `peak292`로 설정한다. tools/atlas_292_fixture.sql은 이 새 DB에서만 실행한다. 도구의 --local-postgis는 host=127.0.0.1/dbname=peak292만 허용한다. 실제 비밀/DSN을 로그·커밋하지 않는다.

```powershell
# psycopg[binary], psutil, Playwright/Chrome, requirements-dev.txt 필요
$env:URF_292_TEST_DSN = '<격리 loopback peak292 DSN, application_name=peak292-reader>'
python -m tools.measure_atlas_292 --local-postgis --container <격리컨테이너> --build <main frontend/dist> --output <before>
python -m tools.measure_atlas_292 --local-postgis --container <격리컨테이너> --output <after>
```

## 운영 읽기 관측과 미검증

공개 HTTPS `https://34.47.95.143`의 인증서 검증을 유지한 홈페이지 GET200 및 새 cookie jar의 최소 `/api/atlas/catalog?page_size=1` GET200/2,902B를 확인했다. revision 응답 헤더는 없고 server=nginx/1.24.0만 확인했다. gcloud/psql CLI, VM/controller·이미지 revision, 운영 pg_stat_activity·CPU/RSS 권한은 확보하지 못했다. 공개200을 배포 revision이나 지도 성능 검증으로 대체하지 않는다. 운영 부하·배포·VM/DB/타이머 변경 없음.

필요 접근은 운영 담당자의 승인된 VM/controller 읽기와 DB 모니터링 역할이며 비밀을 채팅으로 전달할 필요는 없다. 담당자가 다음 읽기 결과를 revision과 시각에 묶어 제공하거나 승인된 관측 세션에서 실행해야 한다.

```sh
# 운영 담당자가 먼저 실제 서비스/컨테이너 이름을 확인한 뒤 실행
systemctl show <controller-service> -p ActiveState -p SubState -p ExecMainStatus
# 이미지 revision 라벨(환경변수/시크릿 dump 금지)
docker inspect --format '{{.Config.Image}} {{ index .Config.Labels "org.opencontainers.image.revision" }}' <peak-container>
docker stats --no-stream --format '{{.CPUPerc}} {{.MemUsage}} {{.PIDs}}' <peak-container>
ps -o pid,pcpu,rss,etime,comm -p <승인된-app-pid>
# 비밀 출력 없이 승인된 읽기 DSN 사용, 쿼리 본문/개인 데이터 제외
psql "$READ_ONLY_DSN" -X -c "SELECT state,count(*) FROM pg_stat_activity WHERE datname=current_database() GROUP BY state"
```

운영 지도 이동/확대/토글/선택 + 두 workspace 동시 동선의 Network/HAR 바이트·P95·503과 같은 시간대 DB 연결/CPU/RSS 및 취소 후 작업 잔여를 계측할 명시적 승인도 별도로 필요하다. 승인 전에는 실행하지 않는다. 운영 revision과 이 결과, DB 안전 취소, 정상 사용 오류/표시 지연을 확인한 뒤에만 #292 전체 DoD를 재판정한다.
