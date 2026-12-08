# #292 운영 DB 관측 및 읽기 작업 취소 후속 · 2026-12-08

## 상태

기준 main/운영 image revision은 모두 `fcb76478615fd082434182f62a572a38ea468293`이다. 기존 #415의 요청 공유를 보존했다. 새 브랜치 `perf/292-live-db-followup-20261208`에서 실제 운영 관측과 로컬 취소 구현을 진행했다. 이후 main `6c3159d439575c45014051157cfa49c6655d88ef`의 #416/#418 레거시·연구 HTTP 차단 및 #419 문서를 통합했고 서버 import 충돌에서 새 차단을 보존했다. 운영 baseline의 revision은 통합 전 fcb7647로 고정한다. 운영 배포·설정·DB 스키마·판본·상한·timer는 바꾸지 않았다. 전체 #292 수락은 아직이며 Open 유지한다.

사용자는 두 새 workspace에서 정상 이동·확대·토글·선택 동선을 각1회, 총2분 이내 재현하고 동시에 DB/CPU/메모리를 읽는 것을 명시 승인했다. 인위적 운영 burst, 지연 SQL, 배포·설정 변경은 승인하지 않았다. 실제 브라우저 조작은45.25초, 읽기 관측은 약70초이며 주입/반복 부하 없이1회 수행했다.

## 새로 확보한 접근

기존 PuTTY의 IAP proxy/SSH 설정을 재사용했다. 직접 공인IP SSH는 timeout이지만 IAP 원격 명령은 두 서버 모두 정상이다. 로컬 SDK는 PATH에 없었으나 실제 설치돼 있었다. backend의 기존 DSN으로 Source & Geo(`peak_source_geo_reader`)와 Business(`peak_management_backend`)에 `SELECT 1`/read_only=on 접속을 확인했다. 비밀/쿠키/DSN/개인키 내용을 기록하지 않았다.

- 운영 libpq180006, `has_cancel_safe=true`.
- 두 DB 역할 모두 pg_read_all_stats 없음, pg_stat_statements 미설치. 권한/extension을 추가하지 않았다. 기존 앱 역할과 동일한 DB 사용자에 대한 pg_stat_activity 집계만 읽었다. 모든 사용자·모든 워크스페이스 통계를 볼 수 있다는 주장은 하지 않는다.
- 설치된 Nginx는 `proxy_http_version 1.0`, `Connection close`, proxy_read_timeout120s. proxy_ignore_client_abort 명시 override는 발견하지 못했다.
- 앱 Docker network `peak_default`, gateway `172.19.0.1`. 현재 자동 배포 `peak-update.timer`는 active. runtime 설정 경로는 `/srv/peak/runtime.env`, Compose는 이 env_file을 사용한다. 이 때문에 PR 병합도 자동 배포를 유발할 수 있어 이번 후속은 승인 전에 병합하지 않는다.

## 운영 baseline (변경 전)

[브라우저 원자료](atlas-292-live/browser.json), [앱/DB 연결·cgroup 표본](atlas-292-live/backend-db.jsonl), [DB 컨테이너 표본](atlas-292-live/db-containers.jsonl).

2026-12-08 19:34:23 KST 시작, 새 Chrome cookie context2개. A는 고척 PNU 검색으로 필지 선택→해제→확대→작은 이동→경관/고도 on→고도 off→지도 클릭을 수행했다. 마지막 지도 클릭은 필지 재선택이 아니라 사업지 마커 상세로 전환됐음이 화면에서 확인됐다. B의 경기 PNU는 HTTP200/state=unmatched/features0이어서 계획한 후속 선택 동선을 완료하지 못했다. 테스트가 선택 버튼을 기다리다 timeout된 것은 이 정상 unmatched에 대한 측정 스크립트의 잘못된 기대이며 제품 예외로 계산하지 않는다. 대체 필지/공식 소속을 만들어 넣지 않았다. 따라서 두 workspace 전체 동선 완료라고 주장하지 않는다.

| 관측 | 결과 |
|---|---:|
| API 요청 (A / B) |41 (30 / 11)|
| 완료 API 응답 |36|
| HTTP503 |0|
| 완료 API HTTP P95 |3,444.5ms|
| 완료 공간/상세 HTTP P95 |2,447.0ms|
| Chrome 완료 응답 body+제공된 header 크기 |5,564,309B|
| 관측된 같은 DB 역할 SourceGeo 연결 peak / active peak |10 / 4|
| 표본에서 잡힌 가장 긴 active query age |0.299s|
| 앱 cgroup CPU peak (한 core 기준) |약99.3%|
| 앱 cgroup memory.current peak |516,972,544B|
| SourceGeo 컨테이너 CPU peak / memory 표본 최대 |58.66% / 380.6MiB|
| Business 컨테이너 CPU peak / memory 표본 최대 |1.27% / 30.08MiB|

HTTP P95는 nearest-rank, 완료 응답만의 표본이며 지도 표시 완료 P95가 아니다. 취소 요청 전송량은 포함하지 않는다. 일부 HTTP2 응답의 Playwright header 크기는0이므로 전체 wire byte라고 해석하지 않는다. 카탈로그/원천 초기조회도 포함한다. DB 관측1Hz는 짧은 SQL을 놓치며 0.299s가 실제 SQL 최대라는 뜻은 아니다. 연결10개는 같은 역할 전체 연결 집계(health/기타 프로세스 포함 가능)이며 단일 SourceGeoPool 상한4가 깨졌다는 증거가 아니다. read-only observer 연결은 application_name으로 제외했다. cgroup memory는 RSS가 아니다.

초기 관측의 /proc/1은 tini여서 VmRSS728kB를 앱 RSS로 사용하지 않는다. 관측 후 별도 최소 읽기에서 실제 앱 Python pid7의 VmRSS/VmHWM77,436kB를 확인했다. 당시 관측 명령의 별도 Python pid116은 제외한다. 동선 중 앱 RSS peak는 미검증이다.

주요 완료 요청은 초기 project-source3.44/3.62초, 넓은 계획 도형2.45초, 필지 상세1.52초, 3,113필지 표시1.45초, 2,511건물 부분 응답1.32초였다. 약1초 목표 미충족. 앱 CPU도 높은 표본이 있어 DB 용량만 늘리면 해결된다는 근거는 없다. #244/#275 원천/세션 소비 경계를 임의로 변경하지 않았다.

[운영 A 화면](atlas-292-live/workspace-a.png), [운영 B unmatched 화면](atlas-292-live/workspace-b-error.png). 스크린샷에서 스타일이 일부 정상 적용되지 않은 상태도 관찰했다. 공개 CSS3개는 별도 최소 GET에서 모두200/text/css였으나 렌더링 이상 원인은 미확정이다. 따라서 이 화면을 시각적 수락 통과 근거로 사용하지 않는다. 페이지 예외 이벤트와 별도로 확인할 항목이다.

## 실제 수정: 요청 소유권이 있는 읽기 DB 취소

`Handler.do_GET`의 지도 planning/buildings(view=map), display-parcels, administrative-boundaries에만 요청 수명 context를 연결한다. 기존 Alpha 인증과 workspace 확인, secure origin, 명시 허용 peer, HTTP1.0/Connection close, GET 무본문 조건을 모두 충족해야 한다. 직접 HTTP 클라이언트는 정상 half-close 후 응답을 기다릴 수 있으므로 일반 GET의 EOF를 취소로 간주하지 않는다. 기존 인증/HTTP/DB 용량 정책은 유지한다.

- SourceGeoPool 대기 중 폐기되면 최대50ms 간격으로 감지하여 연결을 만들지 않는다.
- 요청이 소유한 DB 연결에만 watcher를 붙이고 `cancel_safe(timeout=.25)`를 호출한다. libpq의 안전 취소 capability가 없으면 기존 SQL timeout으로 fallback하며 legacy blocking cancel을 호출하지 않는다.
- 연결 반납 전에 watcher를 join한다. 취소한 물리 연결은 항상 폐기하여 다음 borrower를 뒤늦게 취소하는 경쟁을 차단한다. query/cursor 실행 전 및 cursor iteration 중에도 폐기를 확인한다. 워크스페이스 간 DB 객체·응답을 공유하지 않는다.
- 정상 빈 결과/부분/실패·판본/snapshot·느린 레이어 독립 결과·기존 캐시와 단순화는 변경하지 않았다. Management 쓰기/계산·필지 선택 상세의 취소 의미는 확대하지 않았다.

프록시 peer는 기본 loopback2개만 허용한다. 새 `URF_ATLAS_READ_CANCEL_PEERS`는 정확한 private IP literal만 추가할 수 있고 wildcard/CIDR/공인IP는 거절한다. 자동으로 Docker CIDR 전체를 신뢰하지 않는다. 운영 gateway주소를 아직 등록하지 않았으므로 현재 운영 활성화 완료라고 주장하지 않는다.

접속 주소 제한을 제거하는 초안 수정은 자동 승인 검토에서 보안 범위 확대로 거절됐다. 그 변경은 실행되지 않았다. 대신 주소 제한을 유지하고 명시한 주소 하나만 허용하는 설정을 구현했으며 실제 운영 설정은 별도 승인 대상으로 남겼다.

[Nginx 문서](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_ignore_client_abort)의 client abort 전달 계약과 [Psycopg 문서](https://www.psycopg.org/psycopg3/docs/api/connections.html#psycopg.Connection.cancel_safe)를 대조했다. 실제 프록시 연결 종료부터 DB 작업 종료까지의 운영 수락은 배포 후 검증이 남는다.

## 로컬 실제 DB 회귀

격리 loopback PostgreSQL17.5/PostGIS3.5에서 실제 실행 중인 pg_sleep2초를 확인한 뒤 소켓을 닫았다. 운영 DB에 pg_sleep을 넣지 않았다. [최종 비교](atlas-292-live/local-cancel.jsonl):

| 모드 | 다른 workspace 완료 지연 | 물리 연결 재사용 |
|---|---:|---|
| 기존 동작 (취소 scope 없음) |1,960.2ms|예|
| 허용 프록시 요청 취소 |50.9ms|아니오 (이전 backend PID 종료 확인)|
| 미등록 peer 음성 대조 |1,994.6ms|예|

이는 로컬 의도적 지연 SQL의 가용성 검증이며 운영 P95 개선이 아니다. 이전 실행도2,017→92ms 및1,852→72ms로 확인했다.

`tests/test_atlas_read_cancel.py` + SourceGeo backend/planning/request capacity/duplicate capacity/Alpha access/cookie 표적 초기 **37 passed**. 최신 main 통합 후 같은 실제 DB 회귀와 `test_atlas_retired_preview.py`/`test_research_http_access.py`를 함께 실행해 **최종52 passed**. 취소가 끝나기 전 연결 반환 금지, pool 대기 취소 시 연결 미생성, 구버전 libpq fallback, 실제 PostgreSQL 취소·다른 workspace, 미등록 peer, 정상 프록시 응답, 직접 HTTP1.1 half-close, 명시 peer 설정을 검증했다. 프런트 코드 변경이 없어 #415 타입/빌드 검증을 반복하지 않았으며 실제 운영 화면은 위 제한을 별도 기록했다. diff check 통과.

재현: disposable loopback DB 이름 `peak292`의 DSN을 `URF_292_TEST_DSN`에 지정하고 위 pytest7개 파일 실행. 실제 DB 테스트는 DSN이 없으면 skip하며 운영 DSN을 사용하지 않는다. 요청/연결 상한이나 SQL timeout을 늘리지 않았다.

## 승인 후 적용할 구체 범위 (현재 미실행)

1. 후속 PR 검사/리뷰 완료 후 병합. 기존 timer가 새 main을 배포하므로 이것 자체를 운영 배포 승인과 묶는다. timer/controller/DB 설정은 변경하지 않는다.
2. 운영 `/srv/peak/runtime.env`에 `URF_ATLAS_READ_CANCEL_PEERS=172.19.0.1` 한 항목을 추가하고 기존 release 절차에서 컨테이너에 반영한다. 기존 원천 DSN·시크릿·DB 스키마·연결 상한은 유지한다. 설정 변경 전 실제 gateway를 재조회하며 달라지면 자동 대체하지 않는다.
3. revision·health/readiness 확인 후 두 workspace 정상 동선을2분 이내1회 재측정. B에는 지원되는 실제 필지를 사용하고, CSS/마커 선택 문제를 기록해 동선 수락을 보완한다. query/CPU/RSS/bytes/503와 실제 취소 비용을 비교한다. 운영 지연 SQL이나 burst는 넣지 않는다.
4. 실패하면 새 설정 항목을 제거하고 기존 검증된 release로 복구한다. 이 복구도 승인된 배포 범위 안에서만 수행한다.

운영 변경을 승인받기 전 PR은 병합하지 않는다. #292는 운영 전후 비교·실제 프록시→DB 취소·두 workspace 전체 동선·시각적 검증·P95 절충의 수락이 완료될 때까지 Open 유지한다.
