# Peak v0.0.2 컨테이너

Linux amd64 단일 서비스다. Python 진입점 `python -m services.review_ui.server`가 Vite 빌드 결과와 기존 Review UI, X1, Atlas 및 사업관리 API를 같은 Origin에서 제공한다. `python -m services.management.postgres_server`도 같은 진입점을 호출한다. 이미지에는 비루트 UID/GID 10001과 포트 8767을 사용한다. Compose는 읽기 전용 파일 시스템과 로컬 루프백 포트 공개를 기본으로 한다.

## 파일 모드

파일 모드는 DB 없이 보존 자료로 화면·API 흐름을 점검하는 로컬 데모·시험 전용이다. 서버의 `URF_SOURCE_GEO_MODE` 기본값은 `postgres`이며 운영 조회(Atlas 카탈로그 등)는 PostgreSQL만 쓴다(#247). 파일 모드에서 카탈로그는 CSV로 대신 답하지 않고 `503 catalog_unavailable`을 반환한다. 아래 Compose 절차는 로컬 데모를 위해 `file`을 명시한다.

Git이 해시 고정 파일의 개행을 변환하지 않은 체크아웃에서 빌드한다. Windows에서는 새 체크아웃 전에 `git -c core.autocrlf=false clone <repo>`를 사용한다.

```sh
docker compose up --build --wait
python deploy/smoke.py http://127.0.0.1:8767
docker compose down
```

브라우저는 `http://localhost:8767`로 접속한다. 호스트 포트는 `PEAK_HOST_PORT`로 변경한다. 이미지의 `URF_PORT` 및 `URF_BIND_HOST`는 내부 리스너이며 호스트 포트와 독립적이다. 컨테이너 바깥에서 Python 서버를 직접 시작하면 `127.0.0.1:8767`이 기본이다. Compose가 아닌 `docker run`으로 실행할 때는 브라우저가 실제 사용하는 Origin을 `URF_ALLOWED_ORIGINS`에 지정한다.

| 설정 | 동작 |
| --- | --- |
| `URF_ALLOWED_ORIGINS` | 쉼표로 구분한 전체 HTTP(S) Origin. Compose 기본은 노출 포트의 localhost와 127.0.0.1이다. HTTPS 프록시를 사용하면 브라우저가 보는 URL을 지정한다. Origin이 없는 기존 HTTP 클라이언트도 그대로 동작한다. |
| `URF_SOURCE_GEO_MODE` | `postgres`(서버 기본값) 또는 `file`(로컬 데모·시험 전용, 명시해야 함). DB 미설정·장애는 파일이나 합성 자료로 대체하지 않고 각 API의 자료 불가 응답으로 처리한다. PostgreSQL 경로에서 실패한 기록은 기존 계약대로 처리한다. |
| `URF_ENABLE_SOURCE_FIXTURES` | 시험 전용. `1`일 때만 `/api/review/source?case=`의 합성(`mock`)·장애 시뮬레이션 사례(`empty`·`auth_error`·`timeout`·`source_failure`·`stale`·`version_changed`)가 열린다. 같은 스위치가 합성 사업지(`mock:demo-1`)를 쓰는 x1 예시 사례(`synthetic`·`missing_area`·`gocheok_hold`·`edited`·`undo`)의 `GET /api/x1/examples`·`POST /api/x1/sessions`도 연다. 설정하지 않은 제품 서버는 `recorded`만 공급하고 나머지는 404 `source_fixture_disabled`를 돌려준다(#247). 합성 사업지를 쓰지 않는 `manual`·`illustrative` 예시는 이 스위치와 무관하게 열려 있다. 운영·배포에는 설정하지 않는다. |
| `URF_SOURCE_GEO_POSTGRES_DSN[_FILE]` | Source & Geo 읽기 계정 연결. |
| `URF_MANAGEMENT_POSTGRES_DSN[_FILE]` | Business 앱 계정 연결. 미설정 시 사업관리 저장소는 기본적으로 503을 반환한다. |
| `URF_MANAGEMENT_MEMORY=1` | 개발용 사업관리 메모리 저장소. Business DSN과 동시에 사용할 수 없다. 컨테이너 재시작 시 X1 세션 및 메모리 사업관리 데이터가 소멸한다. PostgreSQL 사업관리 레코드는 DB에 남는다. |
| `ATLAS_PARCEL_EXTRACT`, `ATLAS_PARCEL_INDEX`, `ATLAS_BUILDING_INDEX`, `ATLAS_POSTGIS_DSN[_FILE]` | 기존 Atlas 선택 옵션. Compose 오버라이드에서 컨테이너 경로를 환경변수에 주입하고 승인된 로컬 데이터만 읽기 전용으로 마운트한다. |
| `P32_MARKET_SNAPSHOT`, `URF_P32_SNAPSHOT_SHA256` | 파일 모드의 컨테이너 내부 경로와 PostgreSQL 모드의 승인된 스냅샷 SHA-256. 파일 모드는 Compose 오버라이드에서 해당 자료를 읽기 전용으로 마운트한다. |
| 공급자 키 | `DATA_GO_KR_SERVICE_KEY`, `VWORLD_API_KEY`, `v_world_api`, `road_add_search_api`, `ATLAS_JUSO_SEARCH_KEY`, `DART_API_KEY`에 기존 값을 주입할 수 있다. 각 키는 `_FILE`도 지원한다. 기존 `VWORLD_DOMAIN` 및 선택 기능 플래그는 오버라이드의 환경변수로 전달한다. |

`/health`는 기존 liveness 응답을 유지한다. `/ready`는 프런트엔드 진입 파일과 구성된 PostgreSQL 연결·대표 테이블 읽기를 확인하며 실패 시 503과 구성요소 이름만 반환한다. Docker healthcheck가 `/ready`를 사용한다. 공개 Alpha의 Business 소유권·RLS·앱 권한 계약은 서버 시작 시 별도 검사한다. 선택적 기능·활성 데이터 판본과 쓰기 성공은 실제 API 검증에서 확인한다. [기능별 확인과 DB·판본 복구 절차](AUTOMATION.md#기능-가용성과-db데이터-판본을-포함한-복구-판단-318)를 따른다. Origin 검사는 기존 요청 검증에 적용된다. 외부 Origin은 익명 Alpha ingress 설정 없이는 서버 시작이 거부된다. [Alpha 운영 계약](ALPHA_ACCESS.md)에 따라 TLS, 프록시 비밀, 워크스페이스 쿠키 서명 비밀 및 사설 접근 경로를 설정한다. Business DB는 소유권 마이그레이션 0003을 요구한다.

## Atlas 참고지도

운영 배포에서 VWorld WMTS Base와 용도지역 WMS를 표시하려면 해당 서비스에 등록된 운영 키와 `VWORLD_DOMAIN`이 필요하다. 운영 도메인, WMTS·WMS·2D Data 권한, 호출 한도, 출처 표기 및 서비스 제공 조건을 확인한 후 Compose 오버라이드에 `ATLAS_ENABLE_VWORLD_REFERENCE_TILES=1`을 설정한다. 키는 기존 시크릿 파일 옵션 `v_world_api_FILE` 또는 `VWORLD_API_KEY_FILE`로 전달한다. 타일은 같은 Origin에서 제공하고 디스크나 배포 캐시에 저장하지 않는다. 공식 출처는 [VWorld](https://www.vworld.kr/)다.

플래그를 끈 환경에서 상세 도시계획 벡터는 기존 VWorld 설정을 이용한다. 광역에서는 구성된 행정경계 판본과 기존 후보 안내를 사용한다.

## 외부 PostgreSQL 사용

```sh
export PEAK_SOURCE_GEO_DSN_FILE=/secure/peak/source-geo.dsn
export PEAK_BUSINESS_DSN_FILE=/secure/peak/business.dsn
export URF_P32_SNAPSHOT_SHA256=<reviewed-snapshot-sha256>
export URF_ALLOWED_ORIGINS=https://<approved-peak-host>
docker compose -f compose.yaml -f deploy/compose.postgres.yaml up --wait
```

Compose는 경로가 가리키는 파일을 컨테이너에 읽기 전용으로 마운트한다. DSN은 각 파일에 한 줄로 넣고 UID 10001에 읽기 권한을 부여한다. 동일 설정에 값과 `_FILE` 경로를 함께 지정하면 시작을 중단한다. 배포자가 환경에 직접 주입하는 방식도 지원한다. 연결은 컨테이너 네임스페이스에서 실제로 해석되는 사설 DB 주소를 사용한다. 별도의 승인된 관리 세션에서 마이그레이션과 적재를 실행한다. 앱 시작에는 자동 적재나 마이그레이션이 없다.

## 빌드 입력과 배포 준비

- Node와 Python 베이스를 이미지 다이제스트로 고정했다. `npm ci`는 기존 npm 잠금 파일을 사용하고, pip는 Linux amd64 CPython 3.12 wheel과 전이 의존성을 버전 및 SHA-256으로 검증한다. Python 버전이나 플랫폼을 바꿀 경우 잠금 파일을 다시 검증한다.
- `services/`의 X1·Screening fixture, B1 `_r3` 기록, Review UI 계획·법률·공간 자료와 JSON 스키마를 함께 제공한다. `experiments/`에서 필요한 것은 R6 파서·manifest·검토 레지스트리와 출처 검증 바이트, R8 멤버십 보고서, R8/B1 법률 설명에 쓰이는 파일 및 상위 R2·G1 연결 근거다. 정확한 경로는 `.dockerignore`의 허용 목록에 있다. `urban-renewal-data/`의 재현 도구와 원시 GIS 아카이브, 선택적 P32 스냅샷은 별도 관리한다.
- 서버 자체 이미지 빌드, 자동 배포와 롤백은 [배포 자동화](AUTOMATION.md)를 참조한다.

## DB-L6 인수 조건

1. 배포 VM과 사설 연결 경로를 확정하고 컨테이너에서 DNS, 네트워크, TLS를 확인한다.
2. Business 전용 쓰기 계정과 Source & Geo 전용 읽기 계정, 비밀 배치·회전 및 읽기 전용 마운트를 검증한다. Business 마이그레이션 0001–0003 및 Source & Geo 0001–0005 적용 상태와 DB-L5 근거 판본을 확인한다. Source & Geo 0004는 autocommit으로 실행한다.
3. 실제 배포 환경에서 사업관리 등록·조회·재시작 이후 영속성, Atlas/B1/R8 조회, P32 승인 판본과 Finance 흐름 및 연결 실패 응답을 테스트한다.
4. 승인된 HTTPS·접근 제어, 이미지 보관·배포 권한, 관측과 장애 대응, 이전 digest 복귀 절차를 운영 환경에서 확인한다.

[DB-L6 작업](https://app.notion.com/p/42617e46209281dfb9cedb017ca109c8) · [DB-L5 Source & Geo 계약](../services/source_geo/DB_L5.md)


## 로컬 개발 (컨테이너 없이)

Python 3.12, Node.js 22 및 npm을 준비하고 저장소 루트에서 가상환경을 생성·활성화한다. Windows PowerShell에서는 `.venv\Scripts\python.exe`를 직접 사용해도 된다.

```sh
python -m venv .venv
# Activate the virtual environment for your shell.
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m services.review_ui.server --port 8767
```

http://127.0.0.1:8767/ 에서 빌드된 앱을 확인한다. 프런트엔드 개발 시 Python 서버와 별도로 `npm --prefix frontend run dev`를 실행한다. 기본 Vite 개발 포트는 5173이다. 프런트엔드 수정 후 기본 서버에서 확인하려면 다시 빌드한다. 루트의 `frontend_not_built` 오류는 빌드 여부를 먼저 확인한다.

팀 승인 로컬 공급자 설정은 `python -m tools.team_review --settings-file .env.enc --port 8767`로 전달할 수 있다. `--check-wfs`는 진단용이며 제품 화면의 고정 구로구 참고 지도는 제거되었다. 암호와 키를 Git·채팅·로그에 기록하지 않는다. 명시 설정 파일은 로컬 기본 설정보다 우선하며 팀 암호문 공유는 개별 권한 철회를 보장하지 않는다.

레거시 로컬 GIS 검증이 필요한 경우 승인된 원천에 한해 `tools.extract_atlas_parcels --help`, `tools.index_atlas_parcels --help`, `tools.index_atlas_buildings --help`를 참조한다. 실제 원천 ZIP·GeoJSON·SQLite는 커밋하지 않는다. 로컬 지적 인벤토리는 명시 GeoJSON, SQLite, PostGIS 순으로 선택되며 명시 원천 오류를 다른 원천으로 자동 대체하지 않는다. Source & Geo PostgreSQL 제품 모드와 구분한다.

### 개발 검증

```sh
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
python -m tools.verify root
python -m tests.rt1_http_runner
```

실제 화면 검증이 필요한 경우 [브라우저 QA](../services/review_ui/BROWSER_QA.md)를 참조한다. 합성 회귀는 실제 제공처·운영 DB·법적 적합성 검증을 대체하지 않는다.
