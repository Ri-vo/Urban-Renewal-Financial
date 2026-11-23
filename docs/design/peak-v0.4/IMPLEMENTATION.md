# peak v0.4 구현 변경 체크리스트

이 문서는 **디자인 인계 자료**다. 아래 체크 항목은 개발팀의 후속 구현 대상이며, 이 PR에서는 앱 코드·API·계산 모델을 변경하지 않는다.

## 비교 기준과 읽는 순서

- 디자인 기준: [HANDOFF.md](HANDOFF.md), `screens/` 11개 캡처, `source/` 11개 `.dc.html`
- 코드 기준: [PR #152](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/152)의 고정 head [`554a781bebe6d242fc57d7aa36a773cea91594cb`](https://github.com/Ri-vo/Urban-Renewal-Financial/tree/554a781bebe6d242fc57d7aa36a773cea91594cb)
- 인계 브랜치의 출발점: main `8f0289e5b1d2c1d1c35051bd3bfdf9f56ca05d4a`. 작성 시 #152는 **미병합** 상태이므로, 아래의 “현재 코드”를 main에 배포된 상태로 해석하지 않는다. #152의 앱 변경을 이 PR에 복사하지 않는다
- 아래 기존 코드 경로는 모두 위 #152 커밋 기준이다. 관련 UI·클라이언트·응답 계약·서버 파일 31개를 해당 커밋의 Git blob과 대조했다
- 개발팀이 볼 순서: **HANDOFF.md → IMPLEMENTATION.md → screens/ 캡처와 구현 결과 비교**
- `source/*.dc.html`의 캔버스 런타임·`DCLogic`·`setTimeout`·Finance `run()`은 제품 구현이 아니다. 원본은 그대로 보관하되 그대로 빌드하거나 제품 계산·저장으로 복사하지 않는다
- **기존 연결**은 코드에서 읽은 필드·기능, **API 필요**는 #152에서 제품용 응답/저장 경로를 확인하지 못한 자리, **확인 필요**는 의미·단위·권한·동작이 미정인 자리다. 새 엔드포인트명·JSON 필드명·산식을 임의로 정하지 않았다
- 시안의 사업명·주소·날짜·책임자·세대수·금액·판본·`CH-01`·`#A-03`은 전부 예시다. 캡처 비교용 fixture와 실제 데이터 연결을 분리하고 제품에 고정값을 넣지 않는다

## 공통 변경 — 색·버튼·입력창·사이드바·로고

기존 코드: `frontend/src/shared/design/theme.css`, `WorkspaceShell.tsx`의 `WorkspaceShell`·`StageIcon`·`PageHeading`, `frontend/src/previews/evidence-and-claims/primitives.tsx`의 `Button`·`Input`·`Tabs`, 같은 폴더의 `tokens.css`·`product.css`, `frontend/src/shared/ui/StatusBadge.tsx`의 `StatusBadge`·`badgeTone`

- [ ] [C01] **폰트**: 현재 Pretendard/D13 폰트 우선 스택을 Noto Sans KR 기준으로 교체. 본문 16/24px·자간 0, 표 15~16px·숫자 tabular-nums·keep-all 유지. 폰트 배포 파일·라이선스와 실제 한글 fallback은 확인 필요
- [ ] [C02] **색**: 배경 `#F7F7F4`, 카드 `#FFFFFF`, 패널 `#F2F1ED`, 본문 `#26251E`, 보조 `#5F5E56`, 브라운 `#543E35`, 오렌지 `#F4A983/#E8875A`, 선택 `#FBE3D5`, 주의 `#EFE6D6/#6E5520`, 오류 `#F3DEDA/#7A3B30`로 통일. 기존 동일 토큰은 재사용하고 과거 테마의 개별 override가 남는지 제거·점검
- [ ] [C03] **버튼**: 40px·반경 8px·16px·좌우 16px는 유지. 현재 공통 hover `#CDD3DE`를 primary `#3A2A23`/흰 글자, secondary `#EBEAE5`로 분리. 비활성 채움 유지+opacity .45, 실제 처리 상태의 문구+spinner 유지. 일반 동작 버튼의 방향 화살표는 제거하되, 명시된 사이드바 접기 화살표는 구현
- [ ] [C04] **입력**: 40px·반경 8px·16px·좌우 12px, 브라운 포커스+`#F6D3BF` 링 유지. 값과 단위 접미사를 한 입력 면에 배치. 단위 전환·readonly/편집 상태는 필드 계약에 따라 처리하고 빈칸을 0으로 바꾸지 않음
- [ ] [C05] **면·표**: 카드 반경 20px/패널 16px와 여백으로 구분. 현재 표 셀 border-bottom·카드 구분선·장식 그림자를 시안의 면/교차 행 배경으로 교체. 입력창 테두리와 사이드바 세로 안내선까지 일괄 삭제하지 않음
- [ ] [C06] **배지**: `neutral`·`sand`·`brown`·`muted` 4가지 디자인 변형을 13px 완전 둥근 형태로 정리. 기존 warning/error/unknown/unavailable/selected 상태와의 대응을 유지하고, 조회 오류를 정상 0건으로 합치지 않음. 오류 표시는 별도 오류 색을 유지
- [ ] [C07] **로고**: 텍스트 `peak` 워드마크를 [source/assets/peak-logo.png](source/assets/peak-logo.png)로 교체, 높이 28px·비율 유지·대체 텍스트 제공. 랜딩과 사이드바에서 공유하는 로고 컴포넌트/빌드 자산 연결을 새로 만들되 런타임 자산의 최종 경로는 개발 시 결정
- [ ] [C08] **사이드바**: 기존 고정 3그룹+사업 카드에서 로고→업무 홈→작업 단계→접을 수 있는 4그룹으로 변경. 후보 탐색(후보 목록·지도/자료 확인), 개발안 검토(물량 편집·A/B 비교/사업수지·자금), 판단 기록(판단 보고서), 사업관리(등록 사업명 목록). 하위 아이콘 없이 세로 안내선·들여쓰기·현재 항목 peach 배경 적용. 상단의 기존 `peak-project` 사업 카드는 제거
- [ ] [C09] **화면 이동**: 기존 7개 `WorkspacePage`에 관리 사업 ID와 선택 탭을 표현할 탐색 상태를 추가할 자리 마련. 최종 URL 규칙은 확인 필요. 지도/근거/당시 판단에서 닫기·뒤로가기·Escape 후 원래 사업·탭·선택 행·스크롤·포커스를 복원하고 단순 이동으로 검토 세션을 재생성하지 않음
- [ ] [C10] **문구**: 설명 끝 마침표 제거, 제목은 명사형/`~하기`, 메뉴의 불필요한 영어 단계명 제거. `source/`와 캡처의 문구를 적용하되 코드·금액 소수점·주소·판본의 기호를 기계적으로 삭제하지 않음
- [ ] [C11] **공통 노출 정리**: `main.tsx`의 단계 eyebrow·기술 ID 메타·상시 `#message` 박스, `WorkspaceShell`의 하단 장문 안내를 각 캡처의 배치로 정리. 상시 디버그 문구는 주 화면에서 제거하되, 저장 실패·계산 오류·자료 미확인·지원 범위는 해당 동작 주변에서 계속 알림. 지원하지 않는 기능을 지원하는 문구로 바꾸지 않음
- [ ] [C12] **실제 상태와 예시 분리**: 로딩/빈 목록/조회 실패/미입력/유효한 0/만료 결과를 구분. 사업관리 목록·현재 사업명·배지 숫자는 응답으로 렌더링하며 예시 사업을 초기 등록하지 않음. 신규 API가 없으면 확인 필요/미산정 상태로 남기고 모의 저장 성공·고정 시간 후 성공을 제품 상태로 쓰지 않음

## API·로컬 상태를 읽는 기준

기존 연결 근거: `frontend/src/api.ts`의 `createApiClient`, `frontend/src/contracts.ts`의 `sourceSchema`·`sessionSchema`·`requestSchema`·`comparisonSchema`, `frontend/src/state.ts`의 `reviewState`, `services/review_ui/API_CONTRACT.md`, `services/review_ui/server.py`, `services/x1_consumer/api.py`

| 표기 | 기존 호출/저장소 | 응답 또는 저장 필드 |
|---|---|---|
| 원천 응답 | `GET /api/review/source?case=…` | `response.records[]`, `response.state/mode/freshness/source_version/snapshot_id`, 각 행의 `site_id/version/fields` — 현재는 오프라인/시험 원천 선택이며 제품 주소 검색 API가 아님 |
| 검토 세션 | `GET /api/x1/sessions/{session_id}` 또는 생성·명령 응답 | `session_id`, `event_version`, `view.mapping`, `view.source`, `view.request`, `view.result`, `view.calculation_state/calculation_error`, `view.claim_boundary`, `view.finance_safety` |
| 선택·연결 | `POST /api/review/sessions` | `source_selection`, `view.mapping`, `view.request` 등. 입력은 기존 `SourceSelection`; 재연결은 `rebinding` 계약. 필지 ID 배열을 받는 계약은 확인되지 않음 |
| 편집·재계산 | `POST /api/x1/sessions/{session_id}/commands` | 기존 `edit/undo/attach_screening/calculate` 명령과 다음 세션 응답. 입력 버전·operation ID·결과 결속을 유지 |
| 두 조건 비교 | `POST /api/x1/compare` | `comparison.state/reason/metrics/periods/changed_input_paths/identities`, `baseline/alternative` 세션 참조 |
| 제안 registry | API 아님, `sessionStorage['urban-deal-pipeline-v1']` | `cases[].local_deal_id/display_name/identity/identityReason/lifecycle/created_at/provenance`와 `activeId` |
| 제안 검토 draft | API 아님, `draftKey(local_deal_id)` → `urban-deal-review-v1:{id}`. 독립 검토는 `urban-review-react-context` | 직렬화된 `baseline/alternative/decision/note/decisionBasis/judgmentEvidence/sourceSelection/sourceSnapshot`; 계산 결과·Δ는 저장하지 않음 |

**범위 주의:** `RiskWorkspace`와 `/risk/*`는 금융 민감도 계산이다. 사업관리의 업무 위험 등록/담당·기한 저장 API가 아니다. WMS/WFS 참고 지도와 SP2 실험도 실제 사업지 필지/법적 경계 API로 간주하지 않는다. 관리 사업·일정·업무 위험·변경 기록·실적·영구 판단 이력 API는 위 코드에서 확인되지 않았다. 아래의 “API 필요”는 이 비교 기준에서의 gap이며, 다른 브랜치나 별도 서비스가 있다면 담당자가 확인해야 한다

## 1 · Landing — 랜딩

기준: [캡처](screens/01-landing.png) · [원본](source/Landing.dc.html)

기존 코드: `frontend/src/features/landing/Landing.tsx`의 `Landing`, `content.ts`의 `content`, `frontend/src/shared/design/theme.css`의 `.peak-landing*`, `frontend/public/design/peak-v03/hero.svg` 등 정적 선화

- [ ] [L01] 헤더의 `주요 화면` 메뉴를 삭제하고 이용 흐름/근거 원칙/자주 묻는 질문만 배치. 로고는 C07 적용
- [ ] [L02] hero의 문장 줄바꿈·여백·설명 문구를 캡처에 맞추고 기존 `제품 둘러보기`/`이용 흐름 보기` hero 버튼을 삭제
- [ ] [L03] 현재 정적 `<img>` 선화를 크레인·케이블·슬래브·경계·창문 반복 애니메이션으로 교체. 원본 CSS/SVG 구조를 참고해 제품용으로 재구성하고 reduced-motion에서는 정지 상태 제공
- [ ] [L04] 사용자 질문 3개를 현재 독립 카드에서 원형 단계 번호+연결선+흰 말풍선으로 변경. 질문·제목 문구와 높이를 캡처에 맞춤
- [ ] [L05] “같은 건물을 지어도” 구역의 문단, 질문 상자 연결선, 아래 별도 설명 배치를 재구성. 기존 질문 번호/안쪽 면 반복을 제거
- [ ] [L06] `peak의 Pick`/`peak 타이밍`, 개념 잔액 그래프와 세 가지 관점 카드의 여백·강조 글자·구분을 갱신. `이익, 몫, 그리고 당장의 돈` 제목은 제거
- [ ] [L07] 기존 `peak의 주요 화면`/`peak-screen-explorer` 구역과 해당 화면 선택 state·렌더링용 `content.screens` 의존을 제거. 다른 곳에서 쓰는 데이터를 함께 삭제하지 않음
- [ ] [L08] 여섯 단계 흐름을 캡처의 색별 단계 선·6개 카드·문구로 조정
- [ ] [L09] 근거 원칙을 기존 3개에서 6개(관측과 가정/0과 값 없음/법적 판단/출처와 판본/재계산/판단 이력)로 확장하고 원본의 패턴·배경을 적용
- [ ] [L10] FAQ를 페이지 마지막으로 이동하고 기존 하단 CTA·소개 footer·저작권 표기를 시안 범위에서 제거. FAQ 펼침/접힘과 키보드 조작 유지. **확인 필요:** 새 시안에는 제품 진입 CTA가 없으므로 실제 앱 진입 경로는 임의로 버튼을 되살리지 말고 담당자 확인

신규 대상: 애니메이션 선화 구성, 말풍선/원칙 카드 표현. 별도 제품 API는 필요하지 않으며 소개 문구·개념 그림을 실제 사업 계산값으로 표시하지 않는다

## 2 · Workspace — 업무 시작하기

기준: [캡처](screens/02-workspace.png) · [원본](source/Workspace.dc.html)

기존 코드: `frontend/src/features/deal-pipeline/PipelineWorkspace.tsx`의 `PipelineWorkspace`, `pipeline.ts`, `proposal-overview.ts`, `frontend/src/main.tsx`의 진입 처리

- [ ] [W01] `업무 시작하기` 제목과 안내, 4개 건수/탭의 간격을 캡처대로 정리. 현재 각 건수 아래 보조 설명은 주 화면에서 제거
- [ ] [W02] 시작 카드 3개를 원본 그림·제목·설명·버튼 배치로 조정. 후보 탐색/제안 검토/가정 분석의 기존 진입 동작과 세션 분리 유지
- [ ] [W03] 업무 시작 탭 아래의 `현재 검토 대상` 제안 목록과 `목록에서 골라 이어가기` 안내를 제거. 제안 목록은 2-1 탭에 유지
- [ ] [W04] `관리 중인 사업`을 새로 만들고 사업명·기준계획 판본·미처리 변경 배지·관리 페이지 버튼을 사업별 한 줄로 렌더링
- [ ] [W05] 관리 페이지 버튼은 선택 관리 사업을 여는 실제 참조로 연결하고 사이드바 목록과 동일한 등록 사업 집합을 사용. 검토 계속/가정 분석 진입만으로 관리 사업을 생성하지 않음
- [ ] [W06] 관리 목록 로딩·없음·실패와 건수 확인 불가를 구별. 캡처의 3/2/1/0건이나 관리 사업 1건을 초기 데이터로 고정하지 않음

신규 대상: 관리 사업 한 줄 목록·관리 화면 진입과 데이터 어댑터(신규 코드 경로 미정)

| 실제 데이터로 연결할 자리 | 현재 이용 가능한 필드 | 부족한 연결 |
|---|---|---|
| 4개 건수 | 현재 코드는 `cases[].lifecycle`, `siteReference(identity)`, `proposalOverview(...).decision`으로 탭 내 집계 | 서버 기준 건수는 **API 필요**. 연결 건수의 중복 제안 포함 정책을 현재 코드와 맞출지 확인 필요 |
| 관리 중인 사업/사이드바 | 기존 registry에는 관리 사업 ID·기준계획·변경 건수 없음 | **API 필요**: 관리 사업 목록, 표시명, 기준계획 판본, 미처리 변경 건수, 상세 참조 |
| 시작 동작 | 기존 `entryRequest.mode`와 `createApiClient.create/select` 흐름 | 새 계산이나 시연 사업 자동 생성으로 대체하지 않음 |

## 2-1 · Workspace-Review — 기존 제안 검토

기준: [캡처](screens/02-1-workspace-review.png) · [원본](source/Workspace-Review.dc.html)

기존 코드: `PipelineWorkspace.tsx`의 목록·현재 제안 상세·`register/openDeal/changeArchiveState`, `pipeline.ts`의 `DealCase`·`draftKey`, `proposal-overview.ts`, `frontend/src/features/decision-brief/DecisionBrief.tsx`의 `readReview/saveReview`

- [ ] [R01] 현재 접힌 제안 등록 폼을 상단의 제안 이름+추가 버튼, 오른쪽 검색+보관함 건수로 재배치. 기존 출처/공식 ID 참고값 입력의 노출 위치·유지 여부는 **확인 필요**이며 저장된 값은 삭제하지 않음
- [ ] [R02] 현재 목록 아래에 있는 선택 제안 상세를 목록 오른쪽 패널로 이동. 왼쪽 선택 행과 오른쪽 상세가 같은 제안 ID를 참조하도록 구성
- [ ] [R03] 목록을 제안명·사업지·판단 배지 중심으로 줄이고 선택 행 배경을 적용. 기술적 식별 설명은 이력·출처 열람으로 이동. 같은 이름/사업지의 제안을 자동 통합하지 않음
- [ ] [R04] 상세의 제안명/출처 편집 폼을 시안의 `검토 메모` 입력+`메모 반영`으로 교체할 자리 마련. 메모를 `provenance`에 덮어쓰지 않고 선택 제안 draft의 `note`와 연결. 기존 제안 메타 편집의 후속 위치는 확인 필요
- [ ] [R05] 보관/보관 해제와 보관함 표시를 패널/목록에 맞추고, 재개 시 입력·수동 판단·메모를 보존. 보관을 삭제나 사업 부적합 판정으로 표시하지 않음
- [ ] [R06] 연결된 관리 사업이 있을 때 `연결된 관리 사업`과 열기 동작을 추가. 미연결 제안에 예시 관리 사업을 표시하지 않음
- [ ] [R07] 하단에 `이 제안으로 재개`/`근거 확인`/`독립 가정 분석`을 배치. 현재 2개 액션에 독립 가정 진입을 추가하되 원 제안의 입력·판단을 바꾸지 않도록 컨텍스트 분리
- [ ] [R08] 이력·출처·복원 범위 열람을 유지하고 실제 판단/변경 이력이 없으면 미연결 상태로 표시. 캡처의 과거 메모·보류 상태를 기본값으로 저장하지 않음

신규 대상: 상세 메모 반영 UI, 제안-관리 사업 연결 표시·이력 어댑터

| 실제 데이터로 연결할 자리 | 기존 필드/저장 위치 | 부족한 연결 |
|---|---|---|
| 제안명/사업지/상태 | `DealCase.display_name/identity/identityReason/lifecycle`; `local_deal_id`가 키. `proposalOverview`는 draft의 `decision`을 표시 | 서버 제안 목록·상세·검색·보관은 **API 필요**. 현재 로컬 목록을 서버 목록으로 오인하지 않음 |
| 메모/판단 | `draftKey(local_deal_id)`에 저장된 `note/decision/decisionBasis/judgmentEvidence` | 영구 저장·변경 이력·저장 시각 응답은 **API 필요**. `created_at`은 제안 생성일일 뿐 메모 이력 아님 |
| 연결된 관리 사업 | 기존 `DealCase`에 관리 사업 연결 필드 없음 | **API 필요**: 원 제안과 관리 사업의 명시적 연결·접근 가능한 상세 참조 |

## 3 · Atlas — 사업지 탐색

기준: [캡처](screens/03-atlas.png) · [원본](source/Atlas.dc.html)

기존 코드: `frontend/src/features/site-selection/CandidateSelection.tsx`의 `CandidateSelection/CandidateFacts/siteName`, `atlas-map.tsx`의 `AtlasMap/GuroDistrictReferenceMap`, `atlas-candidate.ts`, `frontend/src/main.tsx`의 `onSource`

- [ ] [A01] 제목을 `사업지 탐색`으로 바꾸고 시안의 설명 2줄과 등록 후보/지도 2열 배치를 적용. 기존 원천 설정·상태 시험·참고 지도 도구는 제품 주 화면에서 빼되 개발/검증용 노출 위치는 확인 필요
- [ ] [A02] 왼쪽 등록 후보 검색·매핑 배지·선택 행과 선택 후보 상세/확인 진행을 구성. 기존 사실과 미확인을 유지하며 `3/4 확인됨`의 집계 기준은 **확인 필요**. 이를 법적/금융 종합 적격 점수로 바꾸지 않음
- [ ] [A03] 기존 합성 Point 지도 대신 선택 가능한 필지 경계 지도를 새로 구성. 기존 행정구 WMS/WFS·실험 경계를 실제 필지 경계나 법적 승인으로 표시하지 않음
- [ ] [A04] 주소 검색·도시계획 레이어 켜기/끄기·지도 실패/재시도를 구현할 자리 마련. 지도만 실패해도 후보 목록·선택은 유지
- [ ] [A05] 선택 필지 요약에 필지 수·지도 산출 면적 합계·매핑 반영 건수를 표시하고 선택 해제/초기화를 구분. 지도 면적을 공식 지적 면적이나 개발/금융 입력으로 자동 치환하지 않음
- [ ] [A06] 필지별 펼침 상세(PNU·주소·지도/공식 면적·지정현황·출처·교차·기준일/판본·고시)를 추가. 경계 판본 미확인은 면적값과 별도 경고로 표시
- [ ] [A07] 미매핑 필지 건수와 경고를 추가하고 개발안·사업수지 연결 대상에서 제외. 매핑 규칙/면적 반영 분모·분자는 확인 필요이며 주소 유사성으로 자동 연결하지 않음
- [ ] [A08] 후보별 가정 분리 체크와 동적 `…로 개발안·사업수지 연결` 버튼을 연결. 기존 `SourceSelection` 검증을 보존하고 필지 선택 정보의 저장/전달 계약을 별도로 확인
- [ ] [A09] 사업관리에서 온 경우에만 관리 사업 출발 안내와 `닫고 돌아가기`를 표시. 경제성·자금의 기존 사업·월·스크롤로 돌아가는 진입 맥락을 추가
- [ ] [A10] 신규 지도/필지/매핑 응답의 로딩·없음·실패·권한/판본 미확인을 분리. 원본의 예시 PNU·주소·지도 도형을 제품 기본 후보로 넣지 않음

신규 대상: 필지 지도·주소 검색·레이어 제어, 선택 필지 요약/상세, 매핑 상태·관리 화면 복귀 어댑터

| 실제 데이터로 연결할 자리 | 기존 응답 필드 | 부족한 연결 |
|---|---|---|
| 후보명/식별·판본 | 원천 `response.records[].site_id/version/fields.site_name.value`, `fields`의 관할/유형/단계 값과 각 `evidence` | 제품 등록 후보 조회/검색은 오프라인 `case` 조회와 별개로 **API 필요** 또는 별도 서비스 확인 필요 |
| 후보 근거/출처 | `response.mode/state/freshness/source_version/snapshot_id`; 각 `fields[항목].evidence.reference_date/retrieved_at/source_id/source_version` | 확인 진행 분모·분자와 후보-필지 매핑은 **확인 필요 / API 필요** |
| 필지·주소·경계·면적·지정현황·교차·고시 | #152 지도는 합성 Point와 독립 행정구 참고 지도만 지원 | **API 필요**: 검색 결과, 필지 식별·도형·지도 면적/공식 면적·매핑·경계 판본·허용된 레이어/출처/표시 권한. 신규 필드명 미정 |
| 후보 연결 | 기존 `POST /api/review/sessions`의 `source_selection` 및 세션 응답 | 다중 필지·선택 면적의 반영·미매핑 제외·관리 사업과의 연결은 **API 필요**. 기존 호출에 임의 필드를 추가하지 않음 |

## 4 · Screening — 확인 항목 점검

기준: [캡처](screens/04-screening.png) · [원본](source/Screening.dc.html)

기존 코드: `frontend/src/features/screening/ScreeningSummary.tsx`의 `CandidateSummary`, `ClaimBoundary.tsx`의 `ClaimBoundary`, `frontend/src/features/evidence/EvidenceReader.tsx`의 `EvidenceReader`, `evidence-reader.ts`의 `projectEvidence/projectCandidateEvidence`

- [ ] [S01] 제목을 `확인 항목 점검`으로 변경하고 기존 선택 사업지/기술 메타 요약의 상시 노출을 캡처에 맞게 정리
- [ ] [S02] 법적 미판정 안내를 상단의 낮은 모래색 띠로 조정. 7개 확인 축을 하나의 성공/실패 판정으로 합치지 않음
- [ ] [S03] 확인 상태 목록을 항목/배지/`사유·기준일·범위` 3열로 정리하고 행 선을 제거. 현재 안내 문단·중첩 details는 선택/펼침 영역으로 옮김
- [ ] [S04] 오른쪽 `먼저 확인할 자료` 패널의 폭·순서·버튼·설명을 캡처에 맞추고 기존 근거 열람의 선택 맥락을 유지
- [ ] [S05] 현재 dialog 중심의 근거 열람을 화면 아래의 항목 목록+선택 근거 상세로 재배치. 선택 강조·메타 정보·원문·복귀 포커스를 제공하고 다른 Inspector/Brief 진입까지 일괄 바꿀지는 확인 필요
- [ ] [S06] 실제 원문/변경 계보가 없으면 “원문 없음/조회 실패”로 표시하고 재시도·원래 화면 복귀를 제공. 출처 URL만으로 원문 조회 성공을 만들지 않음
- [ ] [S07] `자료 요청하기`를 새로 만들 자리 표시. 요청 대상·내용·상태/담당 전달 방식은 **확인 필요 / API 필요**
- [ ] [S08] `파일 올리기`를 새로 만들 자리 표시. 업로드·파일 접근권·대상 사업지/판본 결속·오류 처리 계약은 **확인 필요 / API 필요**이며 원본의 빈 버튼을 완료 기능으로 취급하지 않음

신규 대상: inline 근거 열람 구성, 자료 요청·파일 업로드 UI/어댑터

| 실제 데이터로 연결할 자리 | 기존 응답 필드 | 부족한 연결 |
|---|---|---|
| 항목별 상태·사유·기준일·범위 | 세션 `view.claim_boundary.axes.{catalog,official_identity,spatial,administrative_edition,legal_applicability,finance_input,scenario}`의 `state/reason/source/as_of/scope/next_action`; `legal_rule_active/legal_threshold` | 기존 연결 재사용. 실제 법적 판정 활성화는 이 디자인의 범위가 아님 |
| 근거 메타 | `view.source.records[].fields[항목].evidence`의 `source_id/source_url/source_version/reference_date/retrieved_at/spatial_scope/status`; 허용된 `document_access/document_locator/conflicting_versions` | 없는 선택 필드는 확인 불가로 표시. 현재 응답에 일반 원문 본문 전체를 반환하는 공통 필드/조회 API는 확인되지 않아 **API 필요** |
| 고시·판본 | 조건부 `view.source.legal_notice_evidence.notices[]/change_record`; 기존 evidence projection의 결속·권한 검사 | 해당 사업지에서 실제 제공되는 범위만 열람. 전체 변경 계보/업로드/자료 요청은 **API 필요** |

## 5 · D-Final — 물량 편집

기준: [캡처](screens/05-quantity.png) · [원본](source/D-Final.dc.html)

기존 코드: `frontend/src/features/spatial-studio/SpatialStudio.tsx`의 `SpatialStudio`, `PlanViews.tsx`, `studio-model.ts`의 `quantityForPlan/appliedPlanQuantities`, `frontend/src/features/finance/FinanceAssumptionForm.tsx`의 `Composition`, `frontend/src/main.tsx`의 공용 footprint draft

- [ ] [Q01] 제목을 `물량 편집`으로 변경하고 `물량 편집/Plan A/B 비교` 전환 탭을 제거. 편집·상단 결과·하단 수량 대조를 한 페이지에서 함께 보이게 구성
- [ ] [Q02] B안 3개 입력을 단위 접미사와 함께 배치. 현재 세대수/단위면적은 readonly이므로 편집 가능 범위·복수 주택형 처리·C1 유효성 계약은 **확인 필요**. 시안의 한 주택형 예시를 전체 사업에 적용하지 않음
- [ ] [Q03] `B안에 적용`의 처리 중/적용됨/사업수지 재계산 필요와 `적용 취소` 상태를 추가. draft·서버 적용값·계산 결과를 분리. **확인 필요:** 원본은 입력에 따라 예시 표가 변하지만 HANDOFF는 적용 후 갱신이므로 구현은 적용 단계를 지키고 차이는 확인
- [ ] [Q04] 되돌리기·적용 취소를 기존 `undo`/draft 취소와 연결. 원본의 고정 A값으로 돌리는 시연 reset 함수를 복사하지 않고 대상 버전과 취소 범위를 확인
- [ ] [Q05] 현재 설명+링크뿐인 금융 가정 영역을 실제 4개 읽기 전용 값의 2×2 패널과 `사업수지에서 계산하기`로 교체
- [ ] [Q06] 상단 결과 표를 일반분양 세대수/단위면적/건축면적, A/B/차이 배치로 조정. 0 차이는 변화 없음, 미입력/미호환은 보류로 표시. 기존 GFA·공사비 기준면적의 정의/검증은 삭제하거나 다른 면적으로 치환하지 않음
- [ ] [Q07] 하단 A안·B안 수량 대조와 출처·범위 행, 오른쪽 비교 경계/금리 설명을 새로 배치. 금융 조건 비교와 물량 비교를 분리
- [ ] [Q08] 현재 3개 검증 카드를 `적용 전 확인` 패널의 출처/법적 적합/3D 열로 조정. 3D 미표시여도 2D 표·되돌리기·근거 상태를 유지
- [ ] [Q09] 물량 적용 직후 표를 갱신하면서 사업수지는 미산정 상태를 유지할 생산자 응답을 확인. #152는 유효한 DEV1 결과의 quantity에 의존하므로 독립 물량 산출/비교 계약은 **API 필요**. 시연용 단순 뺄셈을 공식 물량 출력으로 사용하지 않음

신규 대상: 탭 없는 복합 페이지, 단위 접미사 Plan 입력, 금융 가정 요약, 적용 상태·독립 물량 어댑터

| 실제 데이터로 연결할 자리 | 기존 응답/명령 필드 | 부족한 연결 |
|---|---|---|
| Plan B 입력/고정 A | `view.request.plan.products[].units/private_m2`, `plan.areas.building_footprint_m2`, `plan.plan_id/version/source_version`; A는 `baseline.current` | 현재 UI는 단일 product 읽기와 footprint 쓰기만 지원. 세대수·단위면적 쓰기의 보존식/price_rows 동기화/복수 주택형 의미는 **확인 필요**. 범용 edit API 존재만으로 편집 적합성을 확정하지 않음 |
| 적용 물량 | 현재 `view.result.quantity.values.general_sale_units/building_footprint_m2/total_gfa_m2/construction_basis_area_m2`와 quantity/Run binding | 단위면적은 `products[]` 입력값과 구분. 독립 quantity 출력·원천/Plan/model/hash 결속을 유지할 **API 필요** |
| 금융 가정 4개 | `view.request.scenario.price_rows[0].price_krw`, `construction_rate_krw_m2`, `view.request.finance.loan.annual_rate_bps.value`, `plan.areas.building_footprint_m2` | 원/세대→만원/평은 직접 대응 불가. 금리 bps/%·원/만원 표시는 단위 계약 확인 후 처리 |

## 6 · Finance — 사업수지와 월별 자금 흐름

기준: [캡처](screens/06-finance.png) · [원본](source/Finance.dc.html)

기존 코드: `frontend/src/main.tsx`의 finance 영역, `frontend/src/features/finance/FinanceAssumptionForm.tsx`의 `Composition`, `FinanceScheduleEditor.tsx`, `FinanceResults.tsx`의 `Finance/fundingSummary/CashFlowTable`, `CashFlowChart.tsx`, `frontend/src/features/scenario-comparison/ScenarioComparison.tsx`, `frontend/src/features/recorded-rebind/RecordedRebind.tsx`

- [ ] [F01] 제목을 `사업수지와 월별 자금 흐름`으로 정리하고 상단에 사업지 연결/가정 분석 모드 pill을 배치. 현재 `entryMode`·세션/제안 컨텍스트를 재사용하되 모드 클릭만으로 원 입력을 덮어쓰지 않음
- [ ] [F02] 현재 왼쪽 세로 입력/오른쪽 결과의 배치를 상단 가로 금융 가정 4개(평균 분양가·공사비·PF 금리·공사 기간)+재계산으로 변경. footprint를 금융 가정 4번째 입력으로 계속 노출하지 않음. 단위/공사 기간 의미는 아래 확인 필요 사항을 해결한 뒤 연결
- [ ] [F03] 미연결 안내와 사업지 연결 선택→옮길 값 미리보기→취소/확인을 시안 배치로 조정. 기존 Recorded rebind의 원본 보존·독립 대상 생성·확인 token 검증을 유지
- [ ] [F04] 요약을 사업수지/자금 2개 흰 면으로 재구성. 총수입·총사업비·사업이익과 최대 차입/해당 월·최초 부족월·미충당 부족액을 구분하고 현재 지원되는 모델 범위를 명시
- [ ] [F05] 스트레스 요약 띠+조건 비교 이동을 추가. 공사비 상승/분양 지연은 응답에 결속된 시나리오 입력으로 처리하고 원본의 고정 +10%/+3개월 결과를 복사하지 않음
- [ ] [F06] 현재 현금/부족액 선 그래프를 시안의 양·음 잔액 막대/최대 차입 월 강조/PF 한도 선으로 바꿀 자리 마련. 누적 잔액·차입·월말 현금·미충당 부족액의 정의를 맞춘 **API 필요 / 확인 필요**이며 기존 `closing_cash`를 음수 누적 자금으로 오인하지 않음
- [ ] [F07] 원장을 월/수입 수납/공사비/토지·기타/이자/순현금흐름/누적 잔액 7열과 최초 일부/전체 기간 보기로 구성. 기간·행 수는 응답에 따라 결정하고 최대 차입 행 강조·교차 배경 적용. 확인된 0을 미입력 대시와 섞지 않음
- [ ] [F08] 현재 일반 A/B 표를 기본 조건/스트레스 조건의 입력·결과 구분 표로 재구성. 같은 Site·같은 Plan 물량에서 비교하며 물량까지 바뀐 결과를 금융 조건만의 비교로 표시하지 않음
- [ ] [F09] 재계산 중/입력 변경/실패·재시도 상태를 실제 요청과 연결. **확인 필요:** 시안은 이전 값을 남기는 표현이 있으나 기존 제품은 무효 결과를 숨기므로, 회색 이전 결과의 표시 범위를 확정하기 전 현재 결과로 노출하지 않음
- [ ] [F10] 현재 raw 가정 JSON·세션 조회·장문 지원 범위·추가 Risk/정비사업 도구를 주 화면에서 정리. 기존 기능의 제거/다른 진입으로 이동 여부는 확인 필요이며 계산 안전 경계를 제거하지 않음
- [ ] [F11] 전체 사업 손익 미산정/부분 비용 범위/실제 PF 미판정/누락 조건을 요약과 비교에 유지. 시안의 500억 PF 한도·550억 자기자본·36개월 등은 데이터 자리이며 기본 금융 약정으로 넣지 않음

신규 대상: 가로 금융 입력, 기본/스트레스 비교 및 요약, 누적 자금 막대 그래프, 확장 원장/금액 단위 표시 어댑터

| 실제 데이터로 연결할 자리 | 기존 응답 필드 | 부족한 연결/확인 |
|---|---|---|
| 평균 분양가/공사비/금리 | `view.request.scenario.price_rows[].price_krw`, `construction_rate_krw_m2`, `view.request.finance.loan.annual_rate_bps.value` | 원/세대와 만원/평은 다른 가격 기준. 가격 집계·면적 기준과 단위 변환은 **확인 필요**. 임의 `3.3058` 산식 복사 금지 |
| 공사 기간 | 기존 `view.request.scenario.periods[]`, `receipt_weights/payment_weights`, `view.request.finance.schedule[]` | 계산 기간과 공사 기간은 동일 필드가 아님. 공사 시작/종료·단일 기간 입력의 일정 반영은 **확인 필요 / API 필요** |
| 수지·자금 요약 | `view.result.economics.revenue/cost_before_finance/finance_cost/project_profit`, `maximum_cash_deficit`, `periods[].cash_deficit/opening_debt/debt_draw/interest_paid`를 읽는 기존 selector/summary | 총사업비 정의·최대 차입 월/동률 기준·누적 자금 기준의 미충당 부족액은 **확인 필요**. 월말 부족액을 PF 한도 초과 부족액으로 바꾸지 않음 |
| PF 한도·자기자본 | 기존 요청의 `finance.loan.limit.value`, `finance.opening_cash.value`, `finance.schedule[]` | 시작 현금은 자기자본과 같지 않음. 실제 약정/자기자본 출자 범위·시점·근거 응답은 **확인 필요 / API 필요** |
| 원장·그래프 | `view.result.periods[].month/receipts/payments/debt_draw/principal_repayment/interest_paid/closing_cash/closing_debt/cash_deficit` | 월별 공사비와 토지·기타 분해, 시안 의미의 순현금흐름/누적 잔액·PF 한도 초과·최대 차입 월은 직접 필드가 확인되지 않아 **API 필요** 또는 승인된 projection 확인 필요 |
| 기본/스트레스 결과 | `comparison.metrics.{revenue,cost_before_finance,finance_cost,project_profit,closing_cash,maximum_cash_deficit,peak_debt_before_repayment}.{baseline,alternative,delta,reason}`와 `comparison.periods/changed_input_paths` | 비교 세션의 실제 입력을 함께 표시. 일반적인 복합 스트레스 생성/실행 연결은 **API 필요 / 확인 필요**. 특정 Recorded Site의 `/sales-timing`이나 단변량 `/risk/*`를 일반 복합 스트레스와 동일시하지 않음 |

## 7 · Decision — 판단과 근거

기준: [캡처](screens/07-decision.png) · [원본](source/Decision.dc.html)

기존 코드: `frontend/src/features/decision-brief/DecisionBrief.tsx`의 `DecisionBrief/readReview/saveReview`, `frontend/src/main.tsx`의 `persistReview`·판단 상태, `frontend/src/state.ts`의 `reviewState.saveInputs/restoreInputs`, `frontend/src/features/scenario-comparison/ScenarioComparison.tsx`의 `ComparisonSummary`

- [ ] [D01] 제목을 `판단과 근거`로 변경하고 왼쪽 대상/가정/결과/제약/다음 행동, 오른쪽 결정 지원, 하단 관리 등록 순서로 재배치
- [ ] [D02] 대상 요약을 사업지/선택 개발안/금융 조건 3열로 정리. 제안명·판본·세대수·면적은 현재 선택에서 읽고 시안의 계산 기록 번호를 만들어 넣지 않음
- [ ] [D03] 가정을 평균 분양가·공사비·금리·공사 기간·일반분양 물량·필지 경계의 행/배지로 재구성. 필지 판본 미확인은 별도 상태이며 기존 4개 입력값으로 채우지 않음
- [ ] [D04] 결과를 기본/스트레스의 PF 한도 초과 부족액·최대 차입과 월·사업이익·최초 부족월·누적 이자 표로 변경. Finance와 같은 결과 binding을 사용하고 Plan 물량 비교를 혼합하지 않음
- [ ] [D05] 제약을 간단한 배지로 정리하고 다음 행동 3개를 체크 가능한 항목으로 변경. 행동 내용은 실제 부족 근거/결과에서 구성하며 완료 상태 저장·공유 범위는 **확인 필요 / API 필요**
- [ ] [D06] 검토 계속/조건 수정/보류와 메모를 모두 입력해야 저장 가능하도록 UI 상태를 갱신. 원본의 stale/저장 중/변경 없음 제한을 확인하고, 기존 `disabled={!review.decision}`와 자동 임시 보관을 명시적 판단 저장과 구분
- [ ] [D07] 실제 저장 결과에 따른 저장 시각·미저장 변경·실패/재시도를 구현할 자리 마련. 현재 탭 draft 저장을 영구 판단 이력/계산 스냅샷 저장 성공으로 표시하지 않음
- [ ] [D08] `관리 사업으로 등록하기`와 확인 폼을 신규 구성. 사업지·원래 제안·선택 개발안·금융 조건·주요 일정·가정·미확정 약정·판단의 요약, 관리 시작일/책임자 입력을 표시. 요구 데이터가 없는 항목은 확인 필요로 남김
- [ ] [D09] 직접 등록할 때만 선택 안을 기준계획 v1로 고정하고 중복 요청은 같은 관리 사업으로 연결할 계약 마련. 같은 사업지의 다른 제안·원래 판단을 덮어쓰지 않으며 금융 조건 미확정이어도 일정/위험 관리는 별도로 시작하고 금액은 미산정 유지
- [ ] [D10] 등록 완료 후 일정/위험/경제성 탭 열기와 홈·원 제안의 재진입을 연결. 당시 판단·입력·결과를 나중에 다시 여는 불변 참조가 필요하며 현재 draft만으로 이를 대신하지 않음

신규 대상: 체크형 다음 행동, 명시적 판단 저장 상태/스냅샷 어댑터, 관리 사업 등록·확인·완료 UI/어댑터

| 실제 데이터로 연결할 자리 | 기존 응답/상태 필드 | 부족한 연결 |
|---|---|---|
| 대상·안·가정 | 세션 `view.mapping.site_id`, `view.source.records[].fields.site_name.value`, `view.request.plan`·`scenario`·`finance`, 선택 `DealCase.display_name` | 사람에게 읽을 제안/안 이름과 필지/공사 기간은 제공 여부 확인 필요. `plan_id/scenario_id`가 항상 표시명인 것은 아님 |
| 계산 결과·근거 | 유효한 `view.result`와 `comparison.metrics/identities`, `view.result.binding`, `judgmentEvidence` | F04~F08의 누락 지표는 동일하게 **API 필요/확인 필요**. `binding`에 시안의 `#A-03` 같은 표시용 Run 번호는 보장되지 않음 |
| 판단·메모 | 로컬 `review.decision/note`, 저장 `decisionBasis/judgmentEvidence/sourceSnapshot` | 명시적 영구 판단 저장·저장 시각·입력/결과의 불변 스냅샷·이력 조회는 **API 필요** |
| 관리 사업 등록/재진입 | 기존 `onCapture`는 입력 전용 제안 registry 보관이며 관리 사업 등록이 아님 | **API 필요**: 등록, 책임자/시작일, 선택 안 기준계획, 원 제안/판단 참조, 중복 요청 처리, 미확정 금융 상태, 목록/상세 재조회. 요청/응답 스키마는 미정 |

## 8-1 · MgA — 일정·선행조건

기준: [캡처](screens/08-1-mgmt-schedule.png) · [원본](source/MgA.dc.html)

기존 대응 화면: **없음**. 연결 지점은 `WorkspaceShell.tsx`의 탐색, `PipelineWorkspace.tsx`의 제안 진입, `DecisionBrief.tsx`의 신규 등록 영역, `EvidenceReader.tsx`의 열람/복귀 패턴. 기존 함수에 사업관리 저장 기능이 있다고 가정하지 않는다

- [ ] [M101] 관리 사업 단위의 신규 페이지와 일정·선행조건/위험·조치/경제성·자금 3개 탭을 구성. 별도 관리 사업 ID·선택 탭/행을 유지하고 키보드 좌우/Home/End 동작 제공
- [ ] [M102] 공통 헤더에 기준계획 판본/등록일·관리 시작일·책임자·원래 제안 배지와 지도/당시 판단 열기를 배치. 예시 날짜·PM 이름은 응답으로 대체
- [ ] [M103] 3개 탭 공통의 오른쪽 다음 조치와 변경 기록 패널을 구성. 변경 ID·시각·주체·내용·연결된 일정/위험/자금은 실제 기록에서 읽음
- [ ] [M104] 간트의 연/월 축, 기준일 빈 상자·현재 예상 채운 막대·변경 오렌지·미확정 점선·만기 마름모·오늘 선을 신규 구현. 고정 2026~2027 범위를 쓰지 않음
- [ ] [M105] 일정 선택 시 선행/연결 일정과 자금 행을 함께 강조하고 다른 탭 이동 후 선택을 복원. 원본의 배열 index 대신 실제 일정 참조를 사용
- [ ] [M106] 간트 아래 일정/연결 근거/기준일/현재 예상일/실제일/담당/상태 표를 구성. 실제일·예상일·미확정을 분리하고 날짜를 추정해 채우지 않음
- [ ] [M107] 선택 일정의 선행조건·연결 일정/자금·담당·근거 열기를 추가. 기존 EvidenceContext는 X1 세션 기준이므로 관리 기록용 열람 맥락/결속을 별도로 설계할 필요가 있음
- [ ] [M108] 사업지 지도 열기와 당시 판단 overlay를 신규 연결하고 닫으면 같은 사업·탭·행·스크롤로 복귀. 당시 조건은 현재 재계산 결과로 대체하지 않음
- [ ] [M109] 등록 사업 없음·불러오는 중·조회 실패·접근 불가·근거 없음의 구체 표현은 **확인 필요**. 원본의 정상 합성 상태만을 제품의 기본 상태로 구현하지 않음
- [ ] [M110] 탭 배지/다음 조치/변경 영향 건수의 집계 기준을 **확인 필요**로 남기고 서버 데이터와 연결. 배열 길이나 예시 2/1/1을 업무 상태 판정으로 복사하지 않음

신규 대상: 관리 페이지 공통 틀·탭, 관리 헤더/변경 기록/다음 조치, 간트·일정 표·선택 상세, 과거 판단/근거 열람 어댑터. 이름·신규 코드 경로는 개발 시 결정

| 실제 데이터로 연결할 자리 | #152의 직접 대응 | 필요한 연결 |
|---|---|---|
| 관리 헤더/원 제안/기준계획/당시 판단 | 관리 사업 객체·불변 판단 결과 저장 없음 | **API 필요**: 선택 사업 상세, 등록된 기준계획과 등록일, 시작일·책임자·원 제안·판단 스냅샷 참조 |
| 간트/표/선택 상세 | `scenario.periods`는 계산 기간이지 사업 일정·선행관계가 아님 | **API 필요**: 일정 식별·종류, 기준/예상/실제 날짜, 상태·담당·근거·선행/연결 일정·자금 참조 |
| 다음 조치/변경 기록/배지 | 기존 제안 생성일·입력 Undo는 관리 변경 기록이 아님 | **API 필요**: 미처리 조치·영향 건수, 변경 식별/시각/주체/변경 전후/영향 참조·근거 |
| 지도/과거 판단 복귀 | 기존 route와 EvidenceReader 복귀 패턴만 재사용 가능 | Atlas의 필지 API 및 판단 스냅샷 API가 추가로 필요. 관리 맥락/복귀 상태 형식은 확인 필요 |

## 8-2 · MgA-Risk — 위험·조치

기준: [캡처](screens/08-2-mgmt-risk.png) · [원본](source/MgA-Risk.dc.html)

기존 대응 화면: **없음**. `frontend/src/features/risk/RiskWorkspace.tsx`는 단변량 금융 민감도 화면으로 대체 구현 대상이 아니다. 공통 관리 틀은 8-1을 공유

- [ ] [M201] 위험 목록을 위, 선택 위험 상세를 아래에 배치. 목록/상세를 좌우로 바꾸거나 기존 민감도 실험 표를 재사용하지 않음
- [ ] [M202] 목록의 제목·상태·발생 원천·담당·기한과 선택 강조를 연결. 상세의 원인 일정·연결 자금·영향·담당/기한은 같은 위험 ID를 참조
- [ ] [M203] 담당자 선택과 대응 기한 입력을 신규 구성. 원본의 금융팀/사업개발팀 등의 선택지는 실제 담당 대상에서 공급하고 기한 유효성·시간대 규칙은 **확인 필요**
- [ ] [M204] `담당·기한 지정` 요청의 로딩·중복 방지·성공/실패를 실제 저장 응답으로 처리. `assigned` 로컬 map/고정 timer를 영구 저장으로 복사하지 않음
- [ ] [M205] `위험 직접 등록`을 신규 구성할 자리 표시. 원본/캡처에는 등록 폼 세부가 없어 필수 항목·분류·생성 권한·후속 화면은 **확인 필요**이며 임의 폼을 확정하지 않음
- [ ] [M206] 원인 일정 열기는 해당 일정 선택 상태로, 최신 경제성 보기는 연결된 전망/월 상태로 이동. 고정 행 번호를 이동 대상으로 쓰지 않음
- [ ] [M207] 근거 열람에 출처·기준일·판본·사유·기록·연결을 표시하고 닫기 복귀를 제공. 없는 원문·판본·계약을 만들어 표시하지 않음
- [ ] [M208] 미지정 담당/기한 미정/자료 미확인/변경 영향 상태와 위험 목록·탭 배지를 함께 갱신. 미확인 위험을 자동으로 조치 완료로 바꾸지 않으며 완료·상태 전이 기준은 **확인 필요**

신규 대상: 업무 위험 목록/상세, 담당·기한 지정, 직접 등록 진입, 일정·자금·근거 연결 어댑터

| 실제 데이터로 연결할 자리 | #152의 직접 대응 | 필요한 연결 |
|---|---|---|
| 위험 목록/선택 상세 | 없음. `/api/x1/sessions/{id}/risk/*`는 금융 민감도 Run | **API 필요**: 관리 사업별 위험 식별·제목·상태·원천·원인 일정·연결 자금·영향·담당·기한 |
| 담당·기한/직접 등록 | 없음 | **API 필요**: 담당 후보 조회, 위험 생성/수정, 저장된 상태/변경 기록. 요청 필드·권한·동시 수정 계약은 확인 필요 |
| 근거/연결 이동/배지 | 관리 위험용 EvidenceContext·영향 집계 없음 | **API 필요**: 실제 근거 메타·허용된 원문, 일정·전망 참조, 미처리 상태/집계 |

## 8-3 · MgA-Fund — 경제성·자금

기준: [캡처](screens/08-3-mgmt-fund.png) · [원본](source/MgA-Fund.dc.html)

기존 대응 화면: **없음**. `FinanceResults.tsx`·`CashFlowChart.tsx`·`ScenarioComparison.tsx`의 표현/현재 결과 검증 패턴을 참고할 수 있지만, 현재 Session의 기준/대안은 관리 사업의 기준계획/확인 실적/최신 전망과 동일하지 않다. 공통 관리 틀은 8-1을 공유

- [ ] [M301] 기준계획 v1/확인 실적/최신 전망/차이 표를 신규 구성. 등록 시점 고정 기준·확인된 실적·가정 전망을 별도로 표시하고 기존 A/B 세션을 해당 세 열로 이름만 바꾸지 않음
- [ ] [M302] 변경 미반영 시 한 줄 `재계산 필요` 안내, 재계산 중/완료 상태를 구성. 이전 전망의 표시 범위는 **확인 필요**이며 변경 전 수치를 최신 반영 완료로 보이지 않게 함
- [ ] [M303] 사업손익·최초 부족월·최대 차입과 해당 월·PF 한도 초과 부족액의 기준/실적/전망 값을 연결. 해당 없음·미산정·0을 구분하고 관리 사업용 지표 정의를 확인
- [ ] [M304] 총 사업비·계약 확정액·실지급액·앞으로 예상 비용·완료 예상 총사업비 카드 5개를 추가. 각각의 기간/포함 범위·집계 기준을 **확인 필요**로 남기고 중복 합산하지 않음
- [ ] [M305] 월별 사업비 지급/분양 수납/PF 인출/브릿지/월말 잔액 표를 신규 구현. 현재 단일 대출의 `debt_draw`를 PF와 브릿지 두 항목으로 임의 분할하지 않음
- [ ] [M306] 월 선택 강조와 `왜 달라졌나`/입력·근거 패널을 연결. 선택 월·반영 변경 기록·입력·계산 판본의 결속을 유지
- [ ] [M307] `최신 전망 재계산`을 선택 관리 사업·기준계획·변경 집합에 결속되는 실제 요청으로 연결할 자리 마련. 오래된/늦은 응답을 최신으로 적용하지 않고 원본의 고정 수치 전환을 복사하지 않음
- [ ] [M308] 입력·근거/변경 기록/당시 판단 열기와 탭 이동·복귀 상태를 연결. 기준계획과 당시 판단은 최신 전망 재계산으로 갱신하지 않음
- [ ] [M309] PF 약정 등 필수 금융 조건이 미확정이면 금액은 미산정으로 남기면서 일정·위험 화면은 계속 사용할 수 있게 구성. 미확정 조건의 가정 사용 여부와 계산 허용 범위는 **확인 필요**

신규 대상: 기준/실적/전망 요약, 사업비 확정·지급·예상 카드, 다중 자금 성격의 월별 표, 전망 재계산·변경 사유/근거 어댑터

| 실제 데이터로 연결할 자리 | 기존 필드의 재사용 한계 | 필요한 연결 |
|---|---|---|
| 기준계획/실적/최신 전망/차이 | `view.result`는 현재 가정 Run이며 확인 실적이나 등록 기준계획이 아님 | **API 필요**: 불변 기준계획·허용된 실적·최신 전망, 각 판본/기간/범위/계산 상태·차이의 정의 |
| 사업비 5개 카드 | 현재 `economics`·비용 lines는 해당 계약·실지급·향후 확정 범위를 제공하지 않음 | **API 필요**: 각 금액의 정의·원가 범위·계약/지급/예상 근거와 집계 결과 |
| 월별 자금/변경 사유 | 현재 `periods[]`만으로 PF/브릿지 분해·관리 실적·CH별 영향 연결 불가 | **API 필요**: 월별 사업비·수납·자금원별 인출·잔액·실적/전망 상태·변경 전후/근거·입력 참조 |
| 재계산/미반영 경고 | 현재 X1 명령은 검토 세션에 대한 계산 | 관리 사업 전망 재계산·반영 변경 판본·진행/실패/완료와 오래된 응답 차단 계약은 **API 필요** |

## 개발 전 확인이 필요한 경계

- v0.4는 화면·문구·시각 동작 확정안이다. 신규 필지/관리/판단 보존 기능의 데이터·저장·권한·계산 계약까지 기존 코드에 구현됐다는 뜻은 아니다
- `source/`의 하드코딩 예시·간이 합계·금융 모델·timer 저장을 복사하지 않는다. `HANDOFF.md`와 캡처가 다른 부분은 확인 필요로 남기고 임의 시안을 새로 확정하지 않는다
- 공통 확인: 실제 로고/폰트 제공 방식, 랜딩의 제품 진입 경로, 메모 임시 보관과 판단 확정 저장의 분리, 필지 면적/가격 단위, quantity 선계산, 누적 잔액/한도 부족 정의, 관리 사업의 영구 스냅샷·실적·변경 기록·권한
- 관리 화면의 `위험 직접 등록` 폼과 여러 실패/빈 상태는 상세 시안이 없어 확인 필요. 신규 endpoint·필드명·권한/업무 상태 전이를 이 문서에서 추측해 확정하지 않는다
- 후속 구현 검증: 1440px에서 캡처 11개와 나란히 비교하고 hover/focus/disabled/loading/미입력/0/만료/실패, 화면 이동·복귀, 중복 등록·제안별 기록 독립성을 확인. 이 PR에서 제품 실행·타입 검사·계산 검증 완료를 주장하지 않음

## 변경 개수 집계

집계 단위는 이 문서의 `- [ ] [ID]` 항목 1개다. 문장/세부 스타일/API 표의 각 행을 중복 집계하지 않는다. `8-1`의 10개에는 3개 사업관리 탭이 공유하는 페이지 틀·헤더·변경 기록·복귀 흐름이 포함된다. 공통 항목은 화면별 개수와 별도로 계산한다

| 구분 | 변경 항목 수 |
|---|---:|
| 공통 | 12 |
| 1 랜딩 | 10 |
| 2 업무 시작하기 | 6 |
| 2-1 기존 제안 검토 | 8 |
| 3 사업지 탐색 | 10 |
| 4 확인 항목 점검 | 8 |
| 5 물량 편집 | 9 |
| 6 사업수지와 월별 자금 흐름 | 11 |
| 7 판단과 근거 | 10 |
| 8-1 일정·선행조건 | 10 |
| 8-2 위험·조치 | 8 |
| 8-3 경제성·자금 | 9 |
| 화면별 합계 | 99 |
| 공통 포함 합계 | 111 |

