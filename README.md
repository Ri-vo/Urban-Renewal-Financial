# Peak v0.0.2

Peak는 재개발·재건축 후보의 공개 기록을 확인하고, 개발 물량과 월별 사업수지를 가정에 따라 비교하며, 검토 판단을 기록하는 로컬 의사결정 지원 도구입니다.

이 버전은 운영 DB 없이 실행하는 팀 내부 검토용 버전입니다. 고척4 Recorded 사업지와 기존 계산·판단 기능을 제공합니다. 실제 지적 GeoJSON, 원천 ZIP, 대용량 공간 인덱스는 배포하지 않으며 승인된 로컬 파일로만 검증합니다. 지적 공간 교차는 공식 사업지 편입 증거가 아니며, 재무 결과는 실제 인허가·투자 적격성·PF 승인 판정이 아닙니다.

## 1. 실행 모드 선택

| 모드 | API 키 | 로컬 지적 파일 | 관리 사업 저장 | 용도 |
| --- | --- | --- | --- | --- |
| 기본 | 불필요 | 불필요 | 미설정 | Recorded 후보·계획·금융·판단 검토 |
| 임시 사업관리 | 불필요 | 선택 | 메모리 | 관리 등록·위험 조치·전망 시연 |
| Live | 팀 암호문 | 선택 | 선택 | VWorld/Juso 실제 조회 |
| 로컬 지적 검증 | 선택 | GeoJSON 또는 SQLite 인덱스 | 선택 | 실제 필지 지도·검색·상세 검증 |

기본 모드에는 실제 지적 인벤토리가 없으므로 지도 필지 조회는 미설정/조회 불가로 표시될 수 있습니다. 이는 정상적인 제한 상태이며 Recorded 원천 조회 및 독립 가정 검토와 별개입니다. Live API를 켜더라도 지적 인벤토리가 자동으로 설치되거나 채워지지는 않습니다.

## 2. 최초 설치 (Windows PowerShell)

### 2.1 준비물

- Git 및 저장소 접근 권한
- Python 3.12 (이전 통합 검증: 3.12.12)
- Node.js 22 및 npm (이전 통합 검증: 22.23.5)
- Chrome 또는 다른 최신 브라우저

PowerShell을 열고 버전을 확인합니다.

```powershell
git --version
python --version
node --version
npm --version
```

### 2.2 저장소 받기

```powershell
git clone https://github.com/Ri-vo/Urban-Renewal-Financial.git
Set-Location Urban-Renewal-Financial
```

PR #180 검토 기간에는 다음 명령으로 검토 브랜치를 사용합니다. main 병합 후에는 main을 사용하며 이 브랜치 전환 명령은 필요 없습니다. v0.0.2 태그는 실제 발행된 뒤에만 사용할 수 있습니다.

```powershell
git switch feature/peak-v041-reconnect
```

이미 저장소가 있는 경우, **업데이트 전에 기존 로컬 지적 파일 및 미커밋 변경을 백업**하십시오. 이전 버전에서 추적하던 `geometric_diagram/atlas-review.geojson`은 이번 배포 트리에서 제거되므로 Git 업데이트 시 작업 트리 파일도 제거될 수 있습니다. 파일이 있다면 먼저 별도 로컬 폴더로 복사합니다.

```powershell
New-Item -ItemType Directory -Force local-data | Out-Null
if (Test-Path .\geometric_diagram\atlas-review.geojson) {
    Copy-Item .\geometric_diagram\atlas-review.geojson .\local-data\atlas-review.geojson
}
git status
git fetch origin
```

현재 브랜치와 로컬 변경을 확인한 뒤 해당 브랜치를 fast-forward 업데이트합니다. 로컬 변경을 강제 삭제하거나 덮어쓰지 않습니다.

```powershell
git pull --ff-only
```

### 2.3 Python 가상환경과 의존성 설치

모든 명령은 저장소 루트(README.md가 있는 폴더)에서 실행합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
```

가상환경 활성화는 선택입니다. 활성화하려면 `.\.venv\Scripts\Activate.ps1`을 사용합니다. PowerShell 실행 정책 때문에 활성화가 차단되어도 위처럼 가상환경 Python을 직접 실행하면 됩니다. 아래 Windows 예시는 직접 실행 방식을 사용합니다.

macOS/Linux에서는 `python3.12 -m venv .venv`, `source .venv/bin/activate` 후 `python -m pip install -r requirements-dev.txt`, `npm --prefix frontend ci`, `npm --prefix frontend run build`를 실행합니다.

## 3. 기본 실행

```powershell
.\.venv\Scripts\python.exe -m services.review_ui.server --port 8767
```

터미널에 `Review UI: http://127.0.0.1:8767/`가 표시되면 [http://127.0.0.1:8767/](http://127.0.0.1:8767/)을 브라우저에서 엽니다. **업무 시작**을 눌러 업무 홈으로 들어갑니다. 서버는 루프백 주소에만 바인딩되며 실행 터미널을 닫으면 중단됩니다. 종료는 Ctrl+C입니다.

별도의 Vite 개발 서버는 기본 사용에 필요하지 않습니다. 프런트엔드를 변경했다면 `npm --prefix frontend run build`를 다시 실행한 뒤 새로고침합니다. 포트가 이미 사용 중이면 `--port 8768` 등 다른 포트를 지정하고 해당 주소를 엽니다.

## 4. 업무 흐름

1. **Home**: 후보 탐색 또는 독립 가정 검토를 명시적으로 시작합니다. 기존 제안의 메모·이름 수정·보관/복원을 지원합니다.
2. **Atlas**: 등록 후보 고척4를 선택하고 Recorded 출처 및 판본을 확인합니다. 데이터 미설정 시 실제 지적 지도는 조회 불가로 표시됩니다. 사업지 자료와 금융 가정을 구분하는 확인 조건을 충족해야 Plan·Finance로 연결됩니다.
3. **Screening**: 확인 항목과 원천 근거를 열고 출처·판본·법적 미판정 상태를 확인합니다.
4. **Spatial**: 개발안 A/B의 물량 가정을 편집·적용·취소하고 비교합니다.
5. **Finance**: 분양가·공사비·금리·수납 일정 등 지원 입력을 변경하고 계산합니다. 월별 원장·자금 부족 및 민감도 결과를 확인합니다. 입력 변경 후에는 재계산해야 합니다.
6. **Decision**: 판단과 메모를 저장하고 조건 변경 시 판단을 다시 확인합니다. 관리 등록은 5절의 임시 관리 모드가 필요합니다.
7. **Management**: 등록 사업의 일정·위험·전망·변경 이력을 지원 범위에서 조회합니다.

Recorded 후보의 실제 연결이 제한되는 경우 화면 안내를 따릅니다. 필요하면 업무 홈에서 명시적으로 독립 가정 분석을 사용합니다. Mock/합성 예시는 테스트 또는 명시적 선택에서만 사용합니다.

## 5. 임시 사업관리 모드

기본 서버를 Ctrl+C로 중단하고 다음과 같이 실행합니다.

```powershell
.\.venv\Scripts\python.exe -m services.review_ui.server --port 8767 --management-memory
```

이제 Decision에서 적격한 제안을 관리 사업으로 등록하고 Home의 관리 사업 목록에서 다시 열 수 있습니다. 기존 API를 사용하되 저장은 메모리에만 이루어집니다. 재시작하면 등록 사업과 변경 이력이 소실됩니다. 운영 DB는 아직 연결하지 않습니다.

검토 초안과 제안 메모는 브라우저 sessionStorage에 보관됩니다. 같은 탭 새로고침 후 복원할 수 있으나 탭 종료·저장소 삭제·다른 브라우저/기기에서는 복원이 보장되지 않습니다. 서버 계산 세션 역시 임시 상태입니다.

## 6. Live API (팀 승인 암호문)

저장소의 최신 `.env.enc`와 팀에서 안전하게 전달받은 복호화 암호가 필요합니다. 평문 `.env`, 암호, 개인키 및 토큰을 Git이나 채팅·로그에 올리지 않습니다.

기본 서버를 종료한 뒤 다음 명령으로 VWorld WFS 인증을 먼저 확인할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe -m tools.team_review --settings-file .env.enc --check-wfs
```

인증 확인 후 실제 서버를 시작합니다.

```powershell
.\.venv\Scripts\python.exe -m tools.team_review --settings-file .env.enc --port 8767
```

암호 입력 프롬프트가 나타나면 팀 암호를 입력합니다(입력 문자가 표시되지 않는 것이 정상). 지원 OS 키링에 성공한 암호가 보관될 수 있습니다. 암호문을 갱신하면 다시 암호 입력이 필요할 수 있습니다. Windows Credential Manager, macOS Keychain, Linux Secret Service가 지원되는 키링입니다.

`--settings-file`을 지정하면 해당 암호문이 로컬 `.env`보다 우선합니다. 지정하지 않으면 저장소 루트의 `.env`, 그다음 `.env.enc`를 확인합니다. VWorld 키의 등록 도메인은 설정과 일치해야 합니다. Juso는 해당 검색 키가 설정돼야 하고, 실제 지적 PNU와 결속하려면 로컬 인벤토리가 추가로 필요합니다. DART는 설정 로딩까지 검증됐으며 실제 호출을 보장하지 않습니다.

Live와 임시 관리 모드를 함께 쓰려면 같은 PowerShell에서 실행합니다.

```powershell
$env:URF_MANAGEMENT_MEMORY = '1'
.\.venv\Scripts\python.exe -m tools.team_review --settings-file .env.enc --port 8767
```

종료 후 기본 모드로 돌아갈 때 `Remove-Item Env:URF_MANAGEMENT_MEMORY -ErrorAction SilentlyContinue`로 설정을 제거합니다.

## 7. 실제 지적 데이터: 개발자 로컬 검증 전용

실제 AL_D002 지적 GeoJSON, 원천 ZIP, 확장 추출본, SQLite 인덱스는 이번 릴리스에 포함하지 않습니다. 권한이 확인된 로컬 원천만 사용하고 Git에 추가하지 않습니다. `local-data/`는 Git 무시 경로입니다. 기존 6필지 파일을 보유한 개발자는 위 백업 절차로 이동하여 사용할 수 있습니다.

### 7.1 로컬 GeoJSON 연결

기존 서버 종료 후, 승인된 실제 추출 파일의 경로를 지정합니다.

```powershell
$env:ATLAS_PARCEL_EXTRACT = (Resolve-Path .\local-data\atlas-review.geojson).Path
.\.venv\Scripts\python.exe -m services.review_ui.server --port 8767 --management-memory
```

파일은 EPSG:4326 FeatureCollection으로, PNU(19자리), 지역 코드, 주소, 원천 판본, 기준일(미제공이면 null), 지도 산출 면적과 유효 Polygon/MultiPolygon이 필요합니다. 파일 모드는 최대 1,000필지·8 MiB입니다. 파일을 교체하면 서버를 재시작합니다.

승인된 AL_D002 원천 ZIP을 이미 확보했다면 기존 6필지 추출 도구를 사용할 수 있습니다. 원천 파일명은 `AL_D002_11_20261108.zip`, `AL_D002_41_20261108.zip`이며 `--sources`는 두 파일이 있는 로컬 폴더입니다. 기존 출력 파일은 덮어쓰지 않습니다.

```powershell
.\.venv\Scripts\python.exe -m tools.extract_atlas_parcels --help
.\.venv\Scripts\python.exe -m tools.extract_atlas_parcels --sources 'E:\path\to\approved-zips' --output .\local-data\atlas-review.geojson
```

`E:\path\to\approved-zips`는 실제 경로로 바꿉니다. 출력 폴더가 없다면 먼저 생성합니다. 기존 6필지 추출본에서 고척동 148-1 / PNU `1153010600101480001`을 검색할 수 있습니다. 다른 데이터셋은 실제 포함 범위 내에서만 조회됩니다. 원천 판본·출처·기준일과 누락 형상을 확인하며 공식 사업지 편입으로 해석하지 않습니다.

### 7.2 전체 서울·경기 로컬 SQLite 인덱스

이미 생성한 두 파일 `parcels-11.sqlite`, `parcels-41.sqlite`가 있는 폴더를 사용합니다.

```powershell
Remove-Item Env:ATLAS_PARCEL_EXTRACT -ErrorAction SilentlyContinue
$env:ATLAS_PARCEL_INDEX = (Resolve-Path 'E:\path\to\atlas-index').Path
.\.venv\Scripts\python.exe -m services.review_ui.server --port 8767
```

Live까지 사용할 경우 마지막 명령을 6절의 team_review 명령으로 바꿉니다. 기존 PowerShell 런처 `tools/start_atlas_local.ps1 -IndexDirectory <폴더> -Port 8767`도 사용할 수 있으며, 그 경우 가상환경 Python이 PATH에 있어야 합니다. 건물 API용 인덱스는 별도이며 화면 레이어는 미지원입니다.

우선순위는 명시적 `ATLAS_PARCEL_EXTRACT` → `ATLAS_PARCEL_INDEX` → `ATLAS_POSTGIS_DSN`입니다. 세 설정이 모두 없으면 인벤토리 미설정입니다. 명시 원천의 오류를 다른 원천으로 자동 대체하지 않습니다. PostGIS는 향후 DB 연결 범위입니다.

기본 실행으로 복귀하려면 서버를 종료하고 현재 PowerShell에서 로컬 인벤토리 설정을 제거합니다.

```powershell
Remove-Item Env:ATLAS_PARCEL_EXTRACT -ErrorAction SilentlyContinue
Remove-Item Env:ATLAS_PARCEL_INDEX -ErrorAction SilentlyContinue
Remove-Item Env:ATLAS_POSTGIS_DSN -ErrorAction SilentlyContinue
Remove-Item Env:ATLAS_BUILDING_INDEX -ErrorAction SilentlyContinue
Remove-Item Env:URF_MANAGEMENT_MEMORY -ErrorAction SilentlyContinue
```

## 8. 오류 해결

| 증상 | 조치 |
| --- | --- |
| python/npm/git 명령을 찾지 못함 | 설치 및 PATH를 확인하고 새 PowerShell을 엽니다. |
| Python 모듈 없음 | 실행 Python이 .venv인지 확인하고 requirements-dev.txt를 설치합니다. |
| 루트 503 / frontend_not_built | npm ci 및 production build를 완료합니다. |
| 브라우저 연결 거부 | 서버 터미널이 실행 중인지, URL 포트가 일치하는지 확인합니다. |
| 주소 사용 중 | 기존 서버를 종료하거나 다른 --port를 사용합니다. |
| 암호문 복호화 실패 | 최신 팀 암호문, 팀 암호, 지정 경로 및 지원 OS 키링을 확인합니다. |
| VWorld/Juso 인증·호출 실패 | 등록 도메인, 키 활성화, 제공처 상태를 확인합니다. Recorded로 검토를 이어갈 수 있습니다. |
| Atlas 지적 조회 503 | 기본 모드에서는 미설정이 정상입니다. 로컬 검증 시 실제 파일/인덱스 경로와 권한을 확인합니다. |
| 검색 0건 | 해당 PNU가 활성 데이터셋에 포함되는지 확인합니다. 외부 도로명 검색과 지적 일치는 별개입니다. |
| zoom_in_required | 조회 범위를 줄이거나 확대합니다. 전체 파일을 브라우저에 로딩하지 않습니다. |
| 관리 API 503 | 임시 관리 모드 실행 여부를 확인합니다. |
| 관리 기록 소실 | 메모리 저장소 재시작에 따른 정상적인 제한입니다. |

## 9. 미지원 범위 및 검증

복수 정확 도로명 후보 선택, 전국 카탈로그 제품 UI, 자료 요청/업로드, 신규 위험 직접 등록, 일정·실적·기준계획 편집 UI, 고정 복합 스트레스 결과, 건물·도시계획 지도 레이어, 공식 전체 편입 PNU 일반화, 운영 DB 영속성은 후속 범위입니다.

개발자 검증 명령:

```powershell
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend test
.\.venv\Scripts\python.exe -m pytest -q tests services/management
.\.venv\Scripts\python.exe -m tests.rt1_http_runner
.\.venv\Scripts\python.exe -m tests.dev10_reader_runner --http
```

회귀 테스트는 로컬 실제 지적 데이터 없이 실행 가능한 합성 시험 fixture를 사용합니다. 실제 공간 데이터·Live 인증 검증과 구분합니다.

[서버 실행 가이드](services/review_ui/README.md) · [프런트엔드 개발](frontend/README.md) · [변경 이력](CHANGELOG.md)
