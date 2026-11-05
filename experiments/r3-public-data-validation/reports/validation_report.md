# R3 현재 검증 요약 · 2026-11-05

**현행 Current Scope & Acceptance(2026-11-05) 종료 판정: ACCEPT / 5개 DoD PASS.** [Alpha closure 보고서](closure-20261105/validation_report.md)가 현재 판정이다. 전체구역/202 PNU/법적 정답은 G1 후속이며 R3 완료 선행조건이 아니다. 개발과 운영 권한을 구분하고 미확인 운영 제약의 담당자/확인시점, B1/X1/DEV2 field별 인계와 회귀 근거를 보완했다. 아래 수치/과거 HOLD는 삭제하지 않고 당시 판정으로 보존한다.

## Historical — 개편 전 판정

현재 기준은 [근거 재검토 보고서](review-20261105/validation_report.md)다. **VWorld 인증·개별 필지 조회 정상, 정확한15126469 실거래4페이지302건 정상, 공식2018 고척4 경계도 확보**. 현재 미완료는6개 PNU 이력/현행202필지 목록·좌표 경계·독립 검증 연구이며 전면적 API/geometry 접근 불가가 아니다. Source Matrix와 Dictionary도 현재 응답 근거로 갱신했다.

실거래 유효296/취소6, 기존9개 대조 PNU 중3개 정확 조회. 후자는 고척4 전체202필지 Coverage가 아니다. 보고된202개를 열거한 현재 목록과 좌표화된 전체 경계는 아직 검증하지 않았다. `remaining_actions.csv`가 원인·근거·책임을 구분하며 DoD의 부분 항목 때문에 **진행 중 / Done=false, main 미병합**을 유지한다.

---

## Historical v1 — 최초 무인증 실측(현재 상태 아님)

후속: `.env` 인증키 재시도 및 인코딩 보완은 `keyed-20261105/validation_report.md`, 이후 건축HUB 10건 정상 수신과 표본 품질은 `quoted-20261105/validation_report.md` 참조. 본 보고서는 최초 무인증 관찰을 보존한다.

## 판정과 실행 계약

**실행: PARTIAL / 인증·공식 경계 미확보. 판정: INSUFFICIENT_EVIDENCE (필지 기반 서비스). R3 완료 및 main 병합 보류.**

R3/R02/R1/P1 원문을 직접 읽었다. 목적은 Opportunity Atlas/Screening용 데이터 활용 범위 검증이며 대출·허가·법적 토지 경계를 확정하지 않는다. 첫 지역은 고척제4구역이다. 별도 승인된 수치 Gate가 없어 99% PNU·1% 면적 임시안을 합격선으로 사용하지 않았다.

고정 조건: 서울시 2026-03/06 snapshot, 고척제4구역, 실제 다운로드/오류 증거, 미상 값을 null로 유지. 열린 구현 선택: Python 독립 실험, 오류 분류·순수 변환. Unknown: 독립 PNU 집합/경계/면적·승인된 API 키/운영 범위. 비교 지역 확대는 하지 않았다. OA 행 CODE=1081은 초기 파일 탐색 후 식별한 것이며 사전 등록된 정답키로 주장하지 않는다. 정답 모집단이 없어 전국 정확도·Precision/Recall을 산출하지 않는다.

요청 시각은 UTC 원문으로 `raw_manifest.json`에 보존한다(2026-11-04 15:18 UTC = 2026-11-05 00:18 KST). 지표의 Freshness는 KST 달력일을 사용한다. 표본은 서울 전체 통계 행과 선정 사례 1건이며 실제 필지 표본수는 미확정이다.

## 실제 수집과 접근

총 HTTP 요청 14건: 카탈로그 6, XLSX 다운로드 2, API 진단 6. 카탈로그 200은 데이터 응답으로 세지 않는다.

| 소스 / 요청 | 성공/시도 | 오류/시도 | HTTP / 서비스 코드 | 판단 |
| --- | --- | --- | --- | --- |
| OA XLSX 다운로드 | 2/2 | 0/2 | 200, 유효 XLSX | 파싱 가능한 공개 통계 |
| 연속지적도 WFS capabilities | 0/1 | 1/1 | 200 / PARAM_REQUIRED | key 누락, feature 미조회 |
| 연속지적도 WMS capabilities | 0/1 | 1/1 | 200 / PARAM_REQUIRED | key 누락, 이미지 미조회 |
| 용도지역 VWorld 인증 진단 | 0/1 | 1/1 | 200 / PARAM_REQUIRED | key 누락, layer/공간범위 미검증 |
| 토지이용 VWorld 인증 진단 | 0/1 | 1/1 | 200 / PARAM_REQUIRED | key 누락, layer/공간범위 미검증 |
| 건축HUB 표제부 인증 진단 | 0/1 | 1/1 | 401 / 20, SERVICE_KEY_IS_NULL | 독립 필지 키도 미확보 |
| 아파트 매매 / 구로구·202606 | 0/1 | 1/1 | 401 / 20, SERVICE_KEY_IS_NULL | 거래 건수 미확인 |

API 데이터 요청 성공률은 0/6=0%, 오류율은 6/6=100%다. 파일 포함 데이터 취득 시도는 2/8=25%이나 소스 종류가 달라 통합 성공률로 일반화하지 않는다. 재시도 0회. 이 인증 오류는 해당 API에 데이터가 없다는 증거가 아니다. 정상·0건 외부 응답은 미확보이며 해당 분기 테스트는 합성이다. 인증 우회나 유료 서비스 신청은 하지 않았다.

## OA-22856 파싱과 버전 차이

| 항목 | 2026-03-31 기준 | 2026-06-30 기준 |
| --- | --- | --- |
| 다운로드 크기 | 87,262 bytes | 104,354 bytes |
| 시트 수 / worksheet 크기 | 1 / 477×26 | 1 / 517×42 |
| 실제 사업 행 | 472 | 496 |
| 헤더/설명 행 | 1~5 | 1~4 |
| CODE 중복 초과 행 | 0/472 | 0/496 |
| 구역명·자치구·단계·지번주소 값 존재 | 각 472/472 | 각 496/496 |
| 도로명주소 존재 | 419/472=88.77% | 445/496=89.72% |
| 도로명주소 누락 | 53/472 | 51/496 |
| PNU / geometry 존재 | 각각 0/472 | 각각 0/496 |
| 조회일−기준일 | 219일 | 128일 |
| 게시일−기준일 | 106일 | 72일 |

날짜는 파일명 기준 월의 말일을 reference_date로 해석했다. 게시일은 카탈로그 파일 수정일이며 최초 공개일이나 개별 사업 변경일로 해석하지 않는다. '-'·공백·미정은 null로 처리하고 원값을 따로 보존한다. milestone 미기입은 단계상 해당 없음일 수 있어 모두 오류로 단정하지 않는다. 6월의 27~42열은 빈 서식이며 필지/좌표 열이 아니다.

CODE 공통 467, 추가 29, 목록에서 빠진 5. 명시적 필드 변경 1,152건(순번 제외): 사업유형 띄어쓰기 등 표기 정리도 포함하므로 실제 사업변경 1,152건이 아니다. 추가/제외를 신규 지정/사업 취소로 확정하지 않는다. `snapshot_diff.json`에 전 항목과 두 원값을 보존했다.

고척4는 두 시점 모두 자치구 구로구·CODE 1081·대표 지번주소 고척동148, 단계 착공, 총 건립 983/분양 835/임대 148세대로 관측했다. 6월 원문 296행, 3월 348행. 이는 P1 금융/일반분양 원문과 독립 키로 연결한 결과가 아니다. 통계의 분양 835세대를 P1 일반분양 576세대로 바꾸거나 양자를 동일 개념으로 취급하지 않는다.

## 결합 감사 및 공간·시장 품질

선정 사례의 통계 행 관찰 Coverage는 1/1(각 snapshot)이다. 필지 Spatial Coverage와는 별개다. 전체 서울 통계에 PNU/geometry가 없음을 전 행에서 측정했다. 대표 주소에서 법정동 10자리·산 여부·전체 지번을 추측해 PNU를 만들지 않았다. 확인되지 않은 위치를 지도 좌표로 표시하지 않는다.

| 지표 | 분자 / 분모 | 상태와 계산식 |
| --- | --- | --- |
| 필지 Spatial Coverage | null / null | 전체 대상 PNU/공식 경계 미확보; 관찰 필지 수로 분모 대체 금지 |
| PNU Match | null / null | 독립적으로 확인된 비교 가능 PNU 없음 |
| Geometry Validity | null / null | 실제 geometry 응답 없음; valid/geometry-containing features |
| Area Relative Error | null / null | 동일 법적 의미·시점·단위의 독립 면적 없음; abs(API−공식)/공식 |
| Zone 교차/중복/미피복 | null / null | 경계와 zone feature 없음; 미실행 |
| Building 매칭 | null / null | 독립 소재지/PNU·신규 PK·부속지번 관계 없음 |
| Market Sample Coverage | null / null | 거래 응답 없음; 0건 정상 응답과 구별, 거래 모집단도 미확보 |
| API Freshness | null / null | 인증 오류는 데이터 기준일이 아님 |

`join_audit.json`은 두 시점 left-side 사례를 유지하고 각 미결합 원인을 기록한다. `spatial_join`는 복수 zone 교차/중복/미피복 및 projected CRS 검사를, `left_join_buildings`는 한 필지 여러 건물·한 건물 여러 필지와 provider PK 중복을 처리한다. 실제 입력이 없어 합성으로만 검증했다. geometry를 임의 repair하지 않고 invalid를 거부한다. 실제 CRS 변환 정확도·면적 비교는 미검증이다.

시장 함수는 만원→원, 계약일·행정구·기간, 취소 제외, 결측/비정상, 표본 수와 median을 계산하지만 실제 레코드는 없다. 원천 취소·정정 거래의 전수 감사와 페이지 완전성은 후속이다. 지역 집계를 필지가격·신축 분양가·PF 수입으로 전달하지 않는다.

## 적용 범위와 인계

| 데이터 | 현재 범위 | Atlas / Screening / X1 계약 |
| --- | --- | --- |
| 서울 정비사업 통계 | B: snapshot 후보 목록 | source_code는 PNU 아님; 기준일과 조회일, 원문 행, 원문 CODE·주소·단계, null geometry 제공. 단독 지도 경계 불가 |
| 필지 | C: 적법한 수동 CSV/GeoJSON 확보 필요 | 실제 fallback 파일 미확보. 검증 전 자동 Inspector D; boundary/PNU unknown |
| 용도지역/토지이용 | D: 자동 레이어/법적 선별 중지 | 공식 원문·수동 입력 확보 시 C 검토; 적합/불적합 확정 금지 |
| 건축물 | D: 자동 속성 미표시 | 사용자 공적 대장과 PK/부속지번 검증 후 C 검토 |
| 시장 | D: 자동 가격 미표시 | 정상 전수 응답 후 행정구·기간 B 후보; 필지 가격으로 승격 금지 |

`atlas_contract_sample.json`은 실제 통계 한 행만 제공하고 pnu/geometry/zones/buildings/market는 null이다. DataEvidence observed는 원문 관측이며 법적 정확성 보증이 아니다. derived/assumed 입력이 들어오면 원문 상태와 분리해야 한다. Screening의 자동 법규·경제성 판정은 활성화하지 않는다. X1은 source_id/source_record_id/reference_period/retrieved_at/status/unit/spatial_unit/transform/source_sha256를 유지하고 unknown을 0·안전·적합으로 바꾸지 않는다.

접근 성공, 법적 정확성, 상업 재배포는 독립 판정이다. 카탈로그의 이용허락 제한 없음은 확인했으나 API 운영 심의·쿼터·캐싱·재배포 조건과 개별 원문 권한을 충족했다고 판정하지 않았다. 연속지적도는 측량용이 아니다.

## 검증과 미완료

코드 테스트 28개 통과(실제 저장 응답 replay 및 커밋 오류 샘플 해시·본문 검증 포함). 합성 테스트: 정상/0건/API 오류/401/429/타임아웃/HTML 오응답·비밀값 제거, 헤더 변화·PNU·CRS·invalid polygon·복수 zone·다대다 건물·시장 단위/취소/범위. 외부 정상 API 또는 측량 정확성 검증은 아니다. `reports/test_results.txt`에 실행 결과 저장. 기존 앱/테스트/공통 유틸은 저장소에 없어 영향 테스트 대상이 없다.

Windows autocrlf=true의 별도 clean clone에서 27개 통과·1개 skip(최초 raw 제외), README의 별도 출력 경로로 14건 재수집 성공을 확인했다. 두 XLSX 해시는 최초와 동일했고 API 6건의 인증 오류도 재현했다. 최초 관찰 분모와 재현 관찰 분모는 합치지 않는다. `clean_checkout_validation.json` 참조. 응답 샘플은 `.gitattributes`로 byte 보존한다.

초기 HTML 분류 오류와 서비스코드 추출 누락을 수정했고 최초 로그는 `initial_manifest.json`에 보존했다. 원 HTTP 응답·해시·시각은 변경하지 않았다. 기록된 `raw_manifest.json`은 저장 본문 재파싱 결과다. 의존성 설치 중 공용 pytest를 일시 변경했으나 기존 9.0.2로 복원했다. pyproj 3.7.2는 새로 설치되었다. 이후 재현은 README의 격리 venv 사용을 권고한다.

남은 필수 입력은 승인된 API 키/운영 범위와 독립 공식 구역 경계·전체 PNU·면적 원문이다. 이를 받은 후 실제 feature/건축물/거래 정상·빈 응답, 완전 페이지와 중복/시점 감사, 같은 키·시점의 독립 검산을 수행해야 한다. 현재는 접근/표본 제약 때문에 main 병합과 Notion Done 승격을 하지 않는다.
