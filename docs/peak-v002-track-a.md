# Peak v0.0.2 · Track A 정적 구현 감사 및 Track B 인계

기준: PR #180 HEAD `0727aa18ed3580e935d9344d92b705df1dc224fd`. Track A 기본 공급 구현 `0b9897f1957f53072456fe3e983a7c5fc6e1ef99`. 브라우저 검증 176개 미확인 요소의 CSV는 개발자 로컬에 있어 이 환경에서 열 수 없다. 따라서 아래는 제품 경로와 API 구현을 대조한 정적 감사이며 176개 개별 요소 검증 완료 선언이 아니다.

## 구현 상태

| 기능 | UI / 서비스 | 확인 근거 | 처리 |
| --- | --- | --- | --- |
| Landing 업무 시작 | X / O | Landing.tsx:6; WorkspaceShell.tsx의 #/home 라우트 | B: 기존 스타일 CTA 연결 및 브라우저 이동 |
| Home 제안·메모·보관 | O / O | PipelineWorkspace.tsx:44~164, 241~285; sessionStorage 기반 | B: 제안별 독립 round-trip 및 실패 재확인. 운영 영속 저장 아님 |
| 후보 기록 원천 | O / O | CandidateSelection.tsx:127, 198~201, 309~315; review_ui/sources.py inspect | A: 무인자 source 기본 Recorded; B: 실제 기본 진입 검증 |
| 합성 독립 가정 | O / O | main.tsx:341~347, 383, 394; 명시적 entryRequest / onExample | 테스트·명시 선택 유지. 자동 주입 여부 B 검증. 무인자 X1 fixture API 기존 계약 유지 |
| 주소·PNU·선택·상세 | O / O | ParcelMap.tsx:96~147; parcel-data.ts; review_ui/server.py:80~120 | A 기본 공급; B 실제 기본 파일 브라우저 검증 |
| 복수 정확 도로명 후보 | 일부 / O | atlas_address.py search_response; parcel-data.ts:77~83, ParcelMap.tsx:98 | 현재 후보 모호 메시지만, 선택 UI 후속 |
| 전국 사업지 카탈로그 | X / O | review_ui/server.py:254, atlas_catalog.py; #180에 NationwideCatalog 없음 | 후속 UI. 현재 Recorded 고척4만을 전국 후보로 표기 금지 |
| 도시계획 레이어 | O(고정 비활성) / 조건부 | ParcelMap.tsx:119; atlas_planning.py response_for | 범례에 대응하는 검증 레이어 후속. 실제 제공 범위/권한 별도 |
| 건물 레이어 | X / O | review_ui/server.py:307, atlas_buildings.py | 후속 UI. AL_D010 API와 실제 지도 표시 구분 |
| 내부 링 필지 | 일부 / O | parcel-data.ts:175; SVG polygon 표현 한계 | API/화면 누락 수 공개, 신규 지도 형상 개선 후속 |
| Screening 근거 열람 | O / O | ClaimBoundary.tsx:68,91; EvidenceReader.tsx; review source/evidence | B: 기록·법적 미판정 및 fallback 계약 확인 |
| 자료 요청·파일 업로드 | O / 미확인 | ClaimBoundary.tsx:100~101 강제 disabled; Review/X1/Management 제품 HTTP 경로에는 전용 요청·업로드 없음 | 후속 개발, 전 저장소 서비스 부재로 단정하지 않음 |
| Spatial 수정·취소·A/B | O / O | SpatialStudio.tsx:52~75, main.tsx command/compare | B: 독립 상태 분기·stale 검증 |
| Finance 단변량 민감도 | O / O | RiskWorkspace.tsx:157,192~193; RISK_ROUTE | B: 실제 입력/결과 결속 |
| Finance/Decision 고정 복합 스트레스 | O / 부분 | FinanceResults.tsx:136~142; DecisionBrief.tsx:165; 기존 X1 계산·RS1 단변량 | 고정 시나리오 결과 미산정. 후속, PF 한도 수치 임의 생성 금지 |
| Decision 저장·관리 등록 | O / O | DecisionBrief.tsx:188~207; live.ts:84~99; management/http.py | 동일 탭 보관과 서버 등록 분리. B: 중복/응답 유실 |
| 관리 위험 신규 등록 | O(고정 비활성) / O | ProjectManagement.tsx:226; management/http.py POST /risks; service.py:251~282 | API에서 신규 ID·필수 입력·참조·버전·이력 구현됨. 신규 입력 UI 필요, 기존 MF2 후속으로 분리 |
| 관리 위험 기존 행 수정 | O / O | ProjectManagement.tsx:241; live.ts:65 | B: 담당·기한 저장, 409 재조회 |
| 관리 일정/실적·판본 편집 | 조회 UI / O | ProjectManagement.tsx:192~221,273~282; management/http.py /milestones, /actuals, /forecast, /baselines; service.py:176,215,283 | 기존 화면 조회 전용 계약 보존. 편집 UI는 기존 MF2/MB1 범위 대조 후 별도 |
| 관리 전망·이력 | O / O | ProjectManagement.tsx:254,302; management finance-api.ts 및 http.py | B: 실제 계산/판본/사업 분리 |
| 운영 DB | 해당 없음 / 미구현 | management/repository.py MemoryRepository; http.py: service 미주입 503 | 기존 영속성 세션. A: 명시적 임시 메모리 실행 옵션 추가, 운영 DB 아님 |
| 공식 전체 편입 PNU | UI 표시 / 미실증 | Atlas membership 및 #180 증거 보고 | R8-D 별도 검증. 교차/공식 소속 구분 |

화면과 서비스가 모두 없는 요구사항은 제품 사양·승인 범위 없이는 코드만으로 전수 식별할 수 없다. Notion 조회/수정하지 않음. 위 목록은 확인된 기능 차이이며 기존 후속 세션의 범위를 확장하지 않는다.

## A 구현 및 B 인계 계약

- `geometric_diagram/atlas-review.geojson` 경로 고정; 기존 6 PNU/12,416 bytes/서울·경기 AL_D002 20261108 판본. B가 실제 승인된 데이터셋과 매니페스트를 같은 경로에 갱신한다. 1000필지/8 MiB 한도 및 EPSG:4326 유지. 재배포 권한 별도 확인.
- 우선순위: 비어 있지 않은 ATLAS_PARCEL_EXTRACT > ATLAS_PARCEL_INDEX > ATLAS_POSTGIS_DSN > 저장소 GeoJSON. 명시된 경로가 실패하면 다른 원천 자동 대체 금지. 파일 경로는 서버 코드의 repository root에 결속되어 cwd에 의존하지 않는다.
- 서버 기본 `GET /api/review/source`는 Recorded. 명시 case=mock, empty, auth_error 등의 계약은 유지. 공백 case 및 중복 case는 400.
- 서버 기본 관리 저장소는 미설정(503). `python -m services.review_ui.server --port 8767 --management-memory` 또는 PowerShell `$env:URF_MANAGEMENT_MEMORY='1'` 설정 후 기존 team_review 실행으로 실제 CRUD를 메모리에 임시 보관 가능. 새 서버에서는 빈 목록, 재시작 시 소실; 자동 Mock 주입 아님. 루프백 실행에 한정, 운영 DB 구현 금지.
- VERSION=0.0.2 및 CHANGELOG는 릴리스 준비 상태. Git tag/Release 미발행.
- B의 README는 기본 모드, 임시 관리 모드, Live 모드, 확장 인덱스 모드를 구분하여 실제 clone에서 검증한다.
- Track A는 frontend, .env.enc, GeoJSON, README를 수정하지 않았다.

## 검증

- GitHub 연결에서 실제 소스·트리 조회, 변경 커밋 생성 및 독립 브랜치 푸시.
- 컨테이너 Git clone DNS 실패. 동일한 두 파일의 git blob SHA를 대조한 순수 selector 테스트 5건 통과: `python -m pytest -q tests/test_atlas_inventory_source.py` (격리 복제본).
- 신규 HTTP 기본 Recorded, 명시 오류, 기본 PNU/지도 API, cold-start 및 관리 임시 모드 테스트는 작성했으나 전체 repository 실행 미검증. B가 통합 SHA에서 실행.
- 권장 실행: `python -m pytest -q tests/test_atlas_inventory_source.py tests/test_atlas_membership_api.py tests/test_atlas_cold_start.py tests/test_review_ui.py tests/test_review_management_mode.py services/management/test_http.py services/management/test_service.py` 및 기존 Atlas 전체 회귀, 프런트 typecheck/build/test, 신규 clone/Chrome/Live.
- #180은 Draft 유지. Track B와 충돌 방지를 위해 독립 브랜치에서 커밋 보존; 최종 #180 결합 및 main 병합 승인 별도.
