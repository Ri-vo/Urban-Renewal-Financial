# Offline Review UI

From the repository root with an LF checkout:

```sh
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m services.review_ui.server --port 8767
```

Open `http://127.0.0.1:8767/`. The loopback server serves the built React application
and the existing Python Review/X1 API at the same origin. If the frontend has not
been built, the root reports `frontend_not_built` and the API remains available
for Vite development.

Choose a fixture or inspect mock/recorded candidates. An explicit recorded fallback
retains the original failure, dates, scope and snapshot. Candidate selection binds
the Site and provenance to assumed Plan and Finance inputs. All seven Claim dimensions
remain separate, including unknown official geometry and approval edition, Rule OFF
and `needs_expert`.

Edit or undo assumptions, calculate the monthly ledger, then compare the current
alternative against the same-Site baseline. The Python API supplies all results and
deltas. A current calculation under declared assumptions is `scenario_only`. Missing
or unsupported finance inputs suppress numerical output as `not_calculable`.

Same-tab storage keeps inputs, exact source context, decision and notes. Use explicit
session reconstruction after reload and calculate again. Prior run data and comparison
deltas stay hidden. All examples are offline fixtures. I1 and I2 own integrated
acceptance and release decisions.

## Validation

```sh
npm --prefix frontend run typecheck
npm --prefix frontend test
python -m tools.verify root
python -m tests.rt1_http_runner
```

With Chrome and Python Playwright installed, run the browser replay after building.
It starts the Python server, tests the built React app and writes screenshots.

```sh
python -m tests.rt6_browser tmp/rt6-evidence
```


## 팀 공용 VWorld 키로 실행하기

저장소를 받은 뒤 저장소 루트에서 `python -m pip install -r requirements.txt`로
의존성을 설치하고 프런트엔드를 빌드합니다. 루트 `.env`에 팀 개발 설정이
준비되어 있으면 `python -m tools.team_review`로 실행합니다. 브라우저에서
`http://127.0.0.1:8767/`을 열고 **참고 지도 열기**를 누릅니다.
LLM에 맡길 때는 “저장소 루트에서 팀 Review 도구를 실행하고 접속 주소를 알려줘”라고
요청하면 됩니다. 설정 파일 내용은 출력할 필요가 없습니다.

`python -m tools.team_review --check-wfs`는 서버를 띄우지 않고 구로구 경계를
한 건 조회해 확인 결과만 출력합니다.

작업 트리에서 별도로 갱신한 암호화 파일을 쓰려면 `--settings-file <경로>`를 전달합니다.
명시한 경로는 작업 트리의 `.env` 및 `.env.enc`보다 우선합니다. 복호화된 설정값은
서버 프로세스로 전달하고, 다른 환경변수는 상속합니다. Windows 로컬 예시는 다음과 같습니다.

```powershell
$env:ATLAS_PARCEL_INDEX = 'E:\algorithm\hw\Urban-Renewal-Financial\tmp\atlas-local-coverage-v1'
python -m tools.team_review --settings-file 'E:\algorithm\hw\Urban-Renewal-Financial\.env.enc' --port 18675
```

루트 `.env`가 없으면 실행 도구는 암호화 설정 `.env.enc`를 사용합니다.
현재 파일은 AES-256-GCM과 scrypt로 암호화되어 있습니다. 최초 실행 시 관리자에게
제공받은 Notion 페이지에서 암호를 직접 복사해 숨김 입력하세요. 성공하면 OS 자격
증명 저장소에 저장되어 같은 사용자 계정에서 다시 입력하지 않아도 됩니다. 암호는
Git이나 LLM 대화에 넣지 마세요. 보안 자격 증명 저장소가 없거나 잠긴 환경에서는
실행할 수 없습니다. 암호를 복사해 전달하는 방식은 사용자별 권한 철회를 지원하지
않습니다. 접근을 철회하려면 API 키와 암호화 암호를 교체해야 합니다.

관리자 복구 정보는 생성한 Windows 계정의
`E:\\workspace\\urf-env-admin\\recovery.dpapi`에 보호되어 있습니다.
이 파일은 해당 계정에서만 복구할 수 있으므로 관리자 본인이 백업 및 안전한 전달을
관리해야 합니다. 비밀을 채팅이나 GitHub에 게시하지 마세요.

아래 안내는 새 age 형식 파일을 생성할 때 적용합니다. 이 경우에만 [age](https://github.com/FiloSottile/age)를 설치합니다
(Windows PowerShell에서 `winget install --id FiloSottile.age`).
개인키는 PC에서 생성하고 **공개키 한 줄만** 관리자에게 전달합니다.

```powershell
$ageDir = Join-Path $env:USERPROFILE '.config\finformfarm'
New-Item -ItemType Directory -Force $ageDir | Out-Null
$identity = Join-Path $ageDir 'age-identity.txt'
age-keygen -o $identity
age-keygen -y $identity
```

관리자는 팀원과 관리자 자신의 공개키를 로컬 `recipients.txt`에 한 줄씩 넣습니다.
팀에 공유할 VWorld 개발 설정만 별도 폴더의 `.env`에 준비합니다
(`.env.example`의 두 변수와 동일한 형식). 저장소 루트에서
`age --armor --recipients-file <수신자파일> --output .env.enc <공유설정파일>`을
실행하고 생성된 `.env.enc`를 커밋합니다. 실제 키와 개인키 파일은 팀원 PC 또는
기존 비밀 저장소에 보관합니다. 팀원이 빠지면 이미 받은 값도 폐기할 수 있도록
VWorld 키를 교체하고 현재 팀원 공개키로 다시 암호화합니다.

## Optional Guro-gu boundary preview (internal loopback only)

The candidate screen offers an internal administrative reference independently of
B1 geometry and candidate selection. The preview starts closed. External requests
require the server flag and the explicit open action.

With the React build and Python dependencies installed, use an existing VWorld
key registered for `http://localhost` and launch from the repository root:

```sh
export ATLAS_ENABLE_REFERENCE_WMS=1
export v_world_api="<existing-key>"
python -m services.review_ui.server --port 8767
```

On Windows, set equivalent environment variables in the launching shell.
Visit `http://127.0.0.1:8767/` and click **참고 지도 열기 (내부 실험)**.
MapLibre first requests `GET /api/atlas/reference-wfs` and draws fill and line
layers. On vector retrieval, validation, or rendering failure, it switches to the
BM3 raster at `GET /api/atlas/reference-wms?bbox={bbox-epsg-3857}`. If raster
fails, the candidate list remains usable. Closing aborts the browser's vector
fetch and discards map state. Unset `ATLAS_ENABLE_REFERENCE_WMS` to disable both
endpoints.

The read-only vector endpoint takes no parameters. A successful response is a
no-store GeoJSON FeatureCollection with one WGS84 longitude/latitude MultiPolygon
for district `11530` from VWorld WFS `lt_c_adsigg_info`. The `source` member
identifies the provider, layer, CRS and retrieval time, with
`source_edition: null` and `reference_only: true`. Failure responses contain
only a stable error code (400 invalid query, 404 disabled, 503 missing credential,
504 timeout, 502 invalid or unavailable upstream data). Credentials stay on the
loopback server and responses are transient. Both modes identify the provider and
unverified edition and label the boundary as administrative reference.

With Chrome and Playwright installed, run the offline tests and optional live
replay. The latter uses the existing R3 credential loader and requires
`python-dotenv` from the R3 requirements. CI uses only local fixtures.

```sh
python -m pytest tests/test_reference_wfs.py tests/test_reference_wms.py -q -p no:cacheprovider
python -m tests.bm4_browser tmp/bm4-offline
python -m tests.bm4_browser tmp/bm4-live --live-env /path/to/existing/.env
```

### Atlas 지적 필지 지도

`pip install -r requirements-atlas.txt`로 적재 의존성을 설치합니다. `tools/import_atlas_parcels.py`는 확인된 원본 ZIP과 SHA-256을 받아 서울·경기 판본을 PostGIS에 적재합니다. 실행 전 `--help`와 데이터 이용 권한을 확인하세요. 서버는 `ATLAS_POSTGIS_DSN`의 읽기 권한이 필요하며, 미설정 또는 조회 오류는 미확인으로 표시합니다. 도로명 검색에는 서버 환경의 `ATLAS_JUSO_SEARCH_KEY`가 필요합니다. VWorld는 `v_world_api`와 등록된 `VWORLD_DOMAIN`을 사용하며 기본 도메인은 `http://localhost`입니다. 키를 브라우저에 전달하지 않습니다.

필지 윤곽과 면적은 지적도 판본에서 산출한 참고값이며 법적 사업부지나 공부상 면적이 아닙니다. 지정현황은 원천 응답 실패와 빈 결과를 구분하며 법규 적용 판정이 아닙니다. `python -m tests.atlas_parcel_fixture check 18767 --in-process`는 합성 지오메트리와 모의 주소 응답으로 실행합니다. 실제 PostGIS·주소·VWorld 연동 검증을 대체하지 않습니다.

실제 지적 GeoJSON은 v0.0.2 배포본에 포함하지 않고 로컬에서만 검증합니다. PostGIS 없이 소규모 필지를 검토하려면 승인된 AL_D002 ZIP에서 `python -m tools.extract_atlas_parcels --help`를 참고해 GeoJSON을 만들고 `ATLAS_PARCEL_EXTRACT`에 파일 경로를 지정합니다. 파일을 교체한 뒤 서버를 재시작합니다. 파일 인벤토리는 최대 1,000개 필지와 8 MiB를 지원하며, 자료 범위는 미확인으로 표시합니다. 도로명 검색은 `road_add_search_api` 설정도 지원합니다.

서울·경기 전체 판본의 로컬 검토에는 `tools.index_atlas_parcels`로 준비한 `parcels-11.sqlite`, `parcels-41.sqlite`를 사용합니다. 승인된 AL_D002 원본 ZIP만 사용하며 기존 출력 파일은 덮어쓰지 않습니다. 예시 (원본 및 출력 경로는 환경에 맞게 지정):

```powershell
python -m tools.index_atlas_parcels geometric_diagram/AL_D002_11_20261108.zip --region seoul --output tmp/atlas-local-coverage-v1/parcels-11.sqlite
python -m tools.index_atlas_parcels geometric_diagram/AL_D002_41_20261108.zip --region gyeonggi --output tmp/atlas-local-coverage-v1/parcels-41.sqlite
```

생성 도구는 원본 속성·PNU·SHP 행 위치·ZIP SHA-256·EPSG:5186 형상·제외 사유를 보존합니다. 실제 원본 및 SQLite 파일은 커밋하지 않습니다. 저장소 루트에서 다음 명령으로 준비된 인덱스를 연결합니다.

```powershell
npm --prefix frontend ci
npm --prefix frontend run build
.\tools\start_atlas_local.ps1 -IndexDirectory 'E:\algorithm\hw\Urban-Renewal-Financial\tmp\atlas-local-coverage-v1' -Port 18675
```

브라우저에서 `http://127.0.0.1:18675/#/atlas`를 열고 기록 후보를 확인하거나 지번 또는 19자리 PNU를 검색합니다. `-BuildingIndex`에 별도로 준비된 AL_D010 SQLite 경로를 전달하면 건물 API도 조회할 수 있습니다. 인벤토리 우선순위는 명시한 GeoJSON 추출본, SQLite 인덱스, PostGIS 순입니다. 모두 미설정이면 지적 인벤토리는 미설정 상태이며 합성 도형이나 실제 GeoJSON을 자동 공급하지 않습니다. 런처는 실행 중 GeoJSON 추출본 설정을 비워 지정한 SQLite 파일을 사용합니다. 원본 ZIP 및 생성된 인덱스는 로컬에 보관합니다.

Atlas 도시계획 레이어는 VWorld 2D Data에서 조회합니다. 정상 도형만 표시할 수 있는 응답에는 일부 자료 미확인 경고가 함께 표시됩니다. 필지별 교차 결과와 연결된 고시는 검토용 근거입니다.
## AL_D010 local building layer

Install `requirements-atlas.txt`, obtain the permitted AL_D010 ZIP archives separately, and build an index outside the repository's tracked files:

```sh
python -m tools.index_atlas_buildings --output /path/to/new-buildings.sqlite /path/to/AL_D010_11.zip /path/to/AL_D010_41.zip
```

Set `ATLAS_BUILDING_INDEX` to that SQLite file before starting the Review UI server. The destination must not already exist. The indexer reads each SHP geometry and A1/A2/A8/A9 from the corresponding DBF record and checks the SHX/DBF record counts. Invalid individual geometries are skipped and reported. A `--sample` GeoJSON containing audit `properties.sample_id` values can restrict records for local review; such an index always reports incomplete coverage. Never commit source ZIPs, generated indexes, credentials, or restricted data. Full-region indexing time, disk requirements, geographic coverage, distribution rights and freshness have not been independently verified.

`python -m unittest tests.test_atlas_buildings tests.test_atlas_planning tests.test_atlas_designations` runs the deterministic loader/query and existing planning checks. The API and source/CRS limitations are documented in [API_CONTRACT.md](API_CONTRACT.md). Review UI / I1 owns visual and interaction acceptance; data owners must resolve source alignment and edition questions.
