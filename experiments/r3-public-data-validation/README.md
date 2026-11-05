# R3 · 공공 데이터 실호출·품질 검증

**현재 판정: ACCEPT / R3 완료(개편된 Alpha 범위).** [현행 DoD 5/5 PASS 보고서](reports/closure-20261105/validation_report.md), [Source Matrix](reports/source_matrix.csv), [B1/X1/DEV2 인계](reports/closure-20261105/integration_handoff.md)를 우선한다. 개별 geometry·15126469 실거래302건 등 기존 실측을 재사용하고63개 응답/정규화/교차/계약을 오프라인 검산했다. 공식 전체구역 GIS·독립 법적 정합성은 G1 소유이며 R3 종료 조건이 아니다. 운영 권한/재배포 미확인은 담당자·출시 전 확인 Gate로 명시했다. 조건부 내부 참고 사용만 허용하며 운영 승인이나 법적 정확성을 뜻하지 않는다.

키 없는 오프라인 재현: 저장소 root에서 `python experiments/r3-public-data-validation/validation/close_alpha.py`, `python -m pytest experiments/r3-public-data-validation/tests -q -p no:cacheprovider`. OA 원본 선택 재생과 상세 절차는 현행 보고서 참조. 과거 live runner는 명시적 신규 관찰에만 사용한다.

## Historical — 아래는 개편 전 관찰/판정/절차

아래의 전체 GIS 미완료·Done=false·인증 차단 서술은 당시 관찰로 보존한다. 현재 판정·책임은 위 현행 보고서가 우선한다. 최초 unkeyed 출력과 legacy null fixture를 최신 공급 계약으로 취급하지 않는다.

**현재 판정(근거 재검토):** VWorld 인증과 개별 geometry 조회는 정상이며, 정확한 **15126469 실거래 API도 새 키로4페이지302건 수집 완료**(유효296/취소6). 공식2018 고척4 구역결정도도 확보했다. 미완료는 API 전체 차단이 아니라 **6개 PNU의 이력 대조·보고된202필지 현행 목록·사업구역 좌표화/독립 검증**이다. [현재 검증 보고서](reports/review-20261105/validation_report.md), `remaining_actions.csv`와 DoD 판정을 우선한다. 아래는 날짜별 과거 관찰이다.

**최신 localhost 검증:** 등록 서비스 URL에 맞춰 `domain=http://localhost`를 넣으면 VWorld 인증이 정상 처리된다(같은 요청에서 domain 없으면 INCORRECT_KEY). 필지3건·도시지역13건 확보 및 실제 EPSG5179 공간 교차 완료. 9개 후보 PNU 중3개 일치이며 고척4 전체 구역 검증은 아니다. `reports/localhost-20261105/validation_report.md` 참조. `run.py`도 VWorld에 이 domain을 기본 전달한다.

**이전 따옴표 재시도:** .env로 건축HUB 고척동 표제부 **10건 정상 수신(totalCount 2,978)**. 당시 표본과 품질 지표는 `reports/quoted-20261105/validation_report.md` 참조. 따옴표 유무의 파싱 결과가 동일해 성공 원인을 따옴표로 단정하지 않는다. 당시 VWorld 오류는 위 최신 localhost 실측으로 추가 진단했다.

2026-11-05 KST 실험. **부분 검증 / 핵심 API 접근 확인, 고척4 전체 구역의 독립 검증 미완료.**

**이전 인증키 재시도(12:54 KST):** `.env` 키를 적용하고 URL 중복 인코딩도 수정했으나 VWorld INCORRECT_KEY, 실거래 HTTP403/30, 건축HUB 연결실패/불완전·빈 응답으로 당시 실제 API 데이터는 미확보였다. 증거는 `reports/keyed-20261105/validation_report.md`에 보존했다. 관찰별 분모를 합치지 않는다.
독립 실험이며 기존 앱·공통 의존성·루트 설정을 변경하지 않는다. 시작 시 저장소는 README와 Python .gitignore만 보유했다.

- [R3 원문](https://app.notion.com/p/cb2fdcc06fc7839e9b12812d9a5e8787)
- [R02 소스 연구](https://app.notion.com/p/942fdcc06fc7821eb1bd01589e18ca1d)
- [R1](https://app.notion.com/p/d97fdcc06fc78391a24d012b49a946d3) / [P1 사례](https://app.notion.com/p/96cfdcc06fc78272af2d81c2b6e19308)

## 최초 무인증 결과

서울시 OA-22856 XLSX 두 개 다운로드·파싱: 3월 472행, 6월 496행. 고척4 통계 행 확인.
키 없는 공공 API 진단 6건은 오류 응답을 확보했다. PNU 모집단·구역 경계·정상 feature/건축물/시장 응답은 없다.
실제 공간 Join, 면적 정확도, 거래 표본 커버리지는 **산정 불가**다. 합성 테스트 성공을 외부 데이터 정확성으로 해석하지 않는다.
자세한 지표·분모·제약은 `reports/validation_report.md`, `quality_metrics.csv`, `source_matrix.csv` 참조.

## 재현 (PowerShell / Python 3.12)

```powershell
cd E:\algorithm\hw\Urban-Renewal-Financial\experiments\r3-public-data-validation
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# 최초 다운로드: 키 없이도 원본 XLSX와 인증 오류를 수집한다.
.\.venv\Scripts\python.exe run.py --acquire --output runs\reproduction
# 이전 수집 증거를 덮어쓰지 않는 추가 관찰
.\.venv\Scripts\python.exe run.py --acquire --output runs\new-observation
# 원본 해시 확인 후 동일 데이터로 정규화/지표 재계산
.\.venv\Scripts\python.exe run.py --output runs\reproduction
.\.venv\Scripts\python.exe -m pytest tests -q
```

새 clone에는 raw와 전체 정규화 데이터가 없다. 먼저 `--acquire --output runs\reproduction`를 실행한다. 고정된 최초 보고서를 보호하기 위해 기존 manifest가 있는 출력 위치는 덮어쓰지 않는다. raw 없는 코드 테스트에서는 최초 실제 응답 replay 1건이 skip되고, 커밋된 오류 응답 해시와 본문 테스트는 계속 실행된다. 커밋된 실제 오류 본문은 `data/samples/`, 실제 통계 샘플은 `data/processed/atlas_contract_sample.json`에 있다. 나머지는 재다운로드한다. 원천 파일이 갱신되면 최초 해시와 다를 수 있으므로 별도 관찰로 기록한다. 최초 로컬 raw가 있는 환경에서는 인자 없이 `run.py`로 최초 지표를 재계산한다. 최초 Source Matrix/Dictionary는 `python validation/catalog.py`로 생성했다(최초 카탈로그 raw 필요).

## 인증·공간·시장 범위

선택적 환경변수는 `VWORLD_API_KEY`, `DATA_GO_KR_SERVICE_KEY`다. 후자는 디코딩된 원 키를 전달한다. 키를 CLI 인자·파일·Notion에 쓰지 않는다. 현재 관찰에는 키가 없었다. 인증·공식 PK/필지 목록을 확보한 뒤에도 이 진단 실행기를 완성된 공급 어댑터로 간주하지 않는다.

최신 실행기는 `--env-file`로 사용자가 제공한 로컬 비밀 파일을 명시적으로 읽는다. `v_world_api` → VWorld, `data_go_api` → 공공데이터포털 alias도 지원한다. 공공데이터포털 encoded/decoded 키 모두 URL 인코딩을 한 번만 적용한다. 위 문단의 키 부재는 최초 관찰에 한정한다.

```powershell
# 실험 폴더에서 실행 (.env는 저장소 루트에 유지하고 커밋하지 않음)
.\.venv\Scripts\python.exe run.py --env-file ..\..\.env --acquire --output runs\keyed-new
.\.venv\Scripts\python.exe validation\probe_building.py --env-file ..\..\.env --output runs\building-new
# 등록 서비스 URL을 명시한 VWorld 실행 (키는 .env에서만 읽음)
.\.venv\Scripts\python.exe run.py --env-file ..\..\.env --vworld-domain http://localhost --acquire --output runs\localhost-new
.\.venv\Scripts\python.exe validation\probe_localhost.py --env-file ..\..\.env --output runs\domain-new
.\.venv\Scripts\python.exe validation\probe_localhost_features.py --env-file ..\..\.env --output runs\features-new
.\.venv\Scripts\python.exe validation\probe_localhost_features.py --features --env-file ..\..\.env --output runs\features-new
.\.venv\Scripts\python.exe validation\probe_localhost_zones.py --env-file ..\..\.env --parcel-output runs\features-new --output runs\zones-new
# 샌드박스 임시 폴더 접근이 제한되면 작업 폴더 내 새 테스트 디렉터리 지정
.\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --basetemp runs\pytest-new
```

- WFS/WMS는 GetCapabilities 진단이다. WMS 이미지나 capabilities는 필지 조회 성공이 아니다.
- Zone/Land-use는 VWorld 데이터 서비스 인증 진단만 수행한다. 지정한 후보 layer의 제공 여부·상세 스키마는 미검증이며 geomFilter가 없으므로 키 발급 후 정상 쿼리를 완성해야 한다.
- 건축물은 관할만 사용한 인증 진단이다. 검증된 bjdongCd/platGbCd/bun/ji가 없어 개별 필지 조회를 하지 않는다. 새 PK/부속지번 관계 실측도 남아 있다.
- 시장은 구로구 `11530`·202606 1페이지 요청이다. 키가 생겨도 전체 페이지 수집·정정 중복 감사 전 전체 거래 커버리지를 주장할 수 없다. `aggregate_market`는 지역·기간 검증 및 취소/결측 처리를 하는 순수 함수이며 이번 실제 거래에 실행되지 않았다.
- `spatial_join`는 동일한 투영 metre CRS만 허용한다. CRS가 다르면 명시적으로 변환한 뒤 호출해야 한다. 자동 변환·지오코딩·PNU 추측 생성은 없다.

## 파일과 분리

`config/contract.json`은 표본/분모·시점과 미확정 경계를, `acquisition/http.py`는 실제 요청과 오류를, `processing/normalize.py`는 변환과 다대다 조인 함수를 소유한다. `run.py`는 실측 로그·통계·샘플을 생성한다. `tests/`의 합성 fixture는 실제 자료와 분리한다.

raw는 Git 제외. 공개 오류 본문·소규모 실제 샘플·해시/요청 로그만 배포한다. 응답 SHA와 redacted 저장본 SHA를 구분한다. 인증 없는 요청도 실제 시도 분모에 포함하며 카탈로그 6건은 데이터 요청 성공률에서 제외한다.

초기 수집의 HTML 카탈로그 분류기가 `invalid_schema`로 기록한 결과는 `initial_manifest.json`에 보존했다. HTML은 데이터 응답이 아니라 `catalogue_only`로 수정했고, 동일 보존 응답으로 서비스 코드(XML attribute/HTTP 401 body)를 재파싱하여 `raw_manifest.json`에 반영했다. 추가 요청을 성공으로 바꾼 것이 아니다. Freshness는 KST 달력일로 계산한다.

## 다음 단계 / 병합 Gate

**R3 Done=false, main 병합 보류**다. VWorld와 실거래의 접근 증거는 확보했고 시장 전체4페이지도 수집했다. 공식 구역결정도는2018 시보에서 확보했으나 현행202개 PNU를 열거한 원문·이력 crosswalk·검증된 좌표 경계·같은 의미의 면적/용도 원문 대조가 남았다. 원인·증거·다음 작업·담당은 `reports/review-20261105/remaining_actions.csv` 참조. 자료가 없는 것과 R3가 아직 정규화/조사하지 않은 것을 구분한다. 후속 제품 어댑터는B1/X1, 화면·통합은DEV2/I1/D1 소관이며 이번에 해당 Task의 완료 상태는 감사하지 않았다.

## 이번 근거 재검토 재현

실거래는 legacy 진단 `run.py`의 첫 페이지·null 인계값 대신 아래 정확 서비스 수집기를 사용한다. 루트 Source Matrix/Dictionary는 현재 판정이며 최초 버전은 `*-initial.csv`로 보존했다.

```powershell
# 해당 R3 브랜치/worktree의 실험 폴더에서 실행
$r3_env_file = 'E:\algorithm\hw\Urban-Renewal-Financial\.env'
.\.venv\Scripts\python.exe -m pip install -r requirements-review.txt
.\.venv\Scripts\python.exe validation\review_market.py --env-file $r3_env_file --output runs\review-new
.\.venv\Scripts\python.exe validation\review_parcels.py --env-file $r3_env_file --output runs\review-new
.\.venv\Scripts\python.exe validation\review_parcels.py --prefix --env-file $r3_env_file --output runs\review-new
.\.venv\Scripts\python.exe validation\review_alternatives.py --env-file $r3_env_file --output runs\review-new
# 공개 고시의 첨부 오류와 서울시 공식 시보의 대체 도면 확보를 재현(시보 약34MB;Git 제외)
.\.venv\Scripts\python.exe validation\review_documents.py --output runs\documents-new --gazette
.\.venv\Scripts\python.exe validation\extract_hwp.py runs\documents-new\data\raw\guro2025.hwp
.\.venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --basetemp runs\pytest-review-new
```

최초 로컬 관찰은 `runs/review-20261105`, 문서 재현은 `runs/review-documents-20261105`에 보존되어 `validation/export_review.py`로 다시 내보낼 수 있다. 새로운 원격 관찰을 보존된 최초 보고서에 조용히 덮어쓰지 않는다. 이력 대용량 파일은 아직 수집하지 않았고 catalogue만 확인한 상태다. `.env`가 없는 새 clone도 커밋된 소규모 원문으로61개 테스트와1개 의도적 skip을 재현할 수 있다.
