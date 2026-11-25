# Peak v0.0.2

Peak는 재개발·재건축 후보의 공개 기록과 지적을 확인하고, 입력한 가정으로 개발 물량과 월별 사업수지를 비교하며, 검토 판단을 기록하는 로컬 도구입니다. 이 버전은 고척4 기록 검토와 제한된 지적 추출본을 제공합니다. 공간 교차만으로 공식 편입 필지를 판단할 수 없으며, 시나리오 결과는 인허가·투자 판단이나 PF 승인 근거로 사용할 수 없습니다.

## 설치와 기본 실행

Python 3.12, Node.js 22와 npm, Git이 필요합니다. 저장소 접근 권한이 있는 팀원은 다음 명령을 실행합니다.

```sh
git clone https://github.com/Ri-vo/Urban-Renewal-Financial.git
cd Urban-Renewal-Financial
git switch feature/peak-v041-reconnect
python -m venv .venv
```

PowerShell에서 `.\.venv\Scripts\Activate.ps1`, macOS·Linux에서 `source .venv/bin/activate`를 실행한 뒤 설치합니다. 위 브랜치는 v0.0.2 검토용입니다.

```sh
python -m pip install -r requirements-dev.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m services.review_ui.server --port 8767
```

[로컬 Peak](http://127.0.0.1:8767/)를 열고 **업무 시작**을 누르면 업무 홈으로 이동합니다. 이 모드는 API 키, 외부 공간 인덱스, 운영 DB 없이 Recorded 사업지와 저장소의 GeoJSON을 조회합니다.

## 고척4 검토 예제

1. 업무 홈에서 **후보 탐색 열기**를 누르고 Atlas의 **등록 후보**에서 고척4를 선택합니다. 지적도에서 **서울특별시 구로구 고척동 148-1** 또는 PNU `1153010600101480001`로 같은 필지를 찾을 수 있습니다. 지번 일치와 공식 사업지 편입 여부를 각각 화면에서 확인합니다.
2. Screening에서 공개기록의 출처, 기준일과 확인 상태를 읽습니다. 법적 판단이나 공식 연결이 보류된 항목은 화면의 표시 상태를 따릅니다.
3. Spatial에서 개발안 A/B의 물량 가정을 입력하고 비교합니다. 공식 연결이 제한된 경우 해당 버튼의 안내를 확인합니다. 업무 홈에서 명시적으로 독립 가정 검토를 시작할 수도 있습니다.
4. Finance에서 적용 가능한 분양가·공사비·금리·수납 일정을 입력하고 계산합니다. 월별 원장과 자금 부족 시점을 확인합니다. 입력을 바꾼 뒤에는 새로 계산합니다.
5. Decision에 판단과 메모를 저장합니다. 사업관리로 등록하거나 수정하려면 서버를 `--management-memory` 옵션으로 실행해야 합니다. 이 모드에서는 프로젝트의 일정·위험 조치·자금 요약·변경 이력을 지원 범위 내에서 검토할 수 있습니다.

## 저장 위치

검토 초안과 제안 메모는 브라우저의 탭 세션 저장소에 보관됩니다. 같은 탭에서 새로고침해도 복원할 수 있지만 탭을 닫거나 탭의 사이트 저장소를 지우면 잃을 수 있습니다. 다른 탭이나 기기에 자동 동기화되지 않습니다. 서버 계산 세션도 임시 상태입니다.

기본 서버는 사업관리 저장소를 사용하지 않습니다. 로컬 시연에서 사업관리 저장·변경 이력을 사용하려면 다음과 같이 실행합니다. 관리 사업과 변경 이력은 서버를 재시작하면 없어집니다.

```sh
python -m services.review_ui.server --port 8767 --management-memory
```

## 지적 데이터

기본 파일 [atlas-review.geojson](geometric_diagram/atlas-review.geojson)은 서울 구로·종로와 경기 광명의 연속지적도 6필지입니다. 원천은 `AL_D002_11_20261108`과 `AL_D002_41_20261108`이며, 원천 ZIP 해시는 GeoJSON의 `sources`에 있습니다. 원천은 EPSG:5186, 제공 GeoJSON은 EPSG:4326입니다. 원천 기준일이 제공되지 않은 필지의 기준일은 비워 둡니다. 화면 면적은 지적 형상의 지도 산출 면적입니다. 이 추출본의 주소 검색과 지도 표시는 포함된 필지에 한정됩니다. [연속지적도 원천 안내](https://www.data.go.kr/data/257550/linkedData.do)

이미 준비한 서울·경기 전체 로컬 인덱스를 사용하려면 PowerShell에서 다음을 실행합니다.

```powershell
.\tools\start_atlas_local.ps1 -IndexDirectory 'E:\path\to\atlas-index' -Port 8767
```

지정 폴더에는 `parcels-11.sqlite`와 `parcels-41.sqlite`가 필요합니다. 다른 쉘에서는 같은 폴더를 `ATLAS_PARCEL_INDEX`로 설정하고 기본 서버 명령을 실행합니다. 선택 우선순위는 `ATLAS_PARCEL_EXTRACT`, `ATLAS_PARCEL_INDEX`, `ATLAS_POSTGIS_DSN`, 기본 GeoJSON 순서입니다. 명시 경로를 사용할 수 없으면 해당 오류가 표시됩니다. 데이터 빌드·추출 도구는 `tools/import_atlas_parcels.py`, `tools/extract_atlas_parcels.py`입니다.

## Live API

팀에서 공유한 복호화 암호를 확보한 뒤 저장소 루트에서 실행합니다. `--settings-file`을 지정하면 개인 `.env`보다 지정한 암호문을 우선합니다. 암호는 프롬프트에 입력하며 Windows Credential Manager, macOS Keychain 또는 Linux Secret Service의 지원되는 키링에 보관됩니다.

```sh
python -m tools.team_review --settings-file .env.enc --port 8767
```

Live 시연에서 임시 관리 저장소도 사용하려면 실행 전에 `URF_MANAGEMENT_MEMORY=1`을 설정합니다. VWorld WFS 인증만 확인하려면 `python -m tools.team_review --settings-file .env.enc --check-wfs`를 실행합니다.

| 증상 | 확인 항목 |
| --- | --- |
| 루트 또는 정적 파일 오류 | 저장소 루트에서 production build를 실행했는지 확인합니다. |
| 암호문을 열 수 없음 | 지정한 파일, 팀 암호와 OS 키링 사용 가능 여부를 확인합니다. |
| VWorld 인증 실패 | 팀 키 활성화 여부와 발급 시 등록한 도메인을 확인합니다. |
| Juso 조회 실패 | 도로명 검색 키와 제공처 응답 상태를 확인합니다. Recorded를 선택해 로컬 검토를 이어갈 수 있습니다. |
| 주소를 찾지 못함 | 기본 추출본에 포함된 지번 또는 19자리 PNU인지 확인합니다. 외부 도로명 검색과 지적 일치는 별도입니다. |
| 지도가 범위 초과 또는 조회 불가를 표시 | 확대하고 활성 인벤토리 경로를 확인합니다. |
| 관리 API 503 | 임시 관리 저장소 옵션을 확인합니다. |

현재 범위는 복수의 정확 도로명 후보 선택, Screening 자료 요청·업로드, 관리 위험 직접 등록, 고정 스트레스 자동 계산, 운영 DB 영속 저장, 공식 전체 편입 PNU 판정, 신규 건물·도시계획 레이어를 포함하지 않습니다.

## 검증 명령

```sh
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend test
python -m pytest -q tests services/management
python -m tests.rt1_http_runner
python -m tests.dev10_reader_runner --http
```

[서버 실행 가이드](services/review_ui/README.md) · [프런트엔드 개발](frontend/README.md) · [변경 이력](CHANGELOG.md)
