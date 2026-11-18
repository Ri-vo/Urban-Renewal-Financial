# D7 React + TypeScript 시안 v1 — 댓글 반영 인계

P28의 승인 의미 및 D7 최신 댓글을 소비한다. 기존 README/research.html/references.json/copy-experiments.svg의 시각 연구·실험은 보존하고 실제 TSX와 그 구조 대안을 별도 검증한다.

## 실행·소유 범위

`npm --prefix frontend ci`, `npm --prefix frontend run dev` 후 `/workspace-pipeline.html?layout=a` 또는 `?layout=b`. 기존 frontend/Vite에 새 진입점만 추가한다. 신규 프레임워크·제품 API·계산·Registry/영속 DB를 만들지 않는다.

- 소스: `frontend/src/previews/workspace-pipeline/WorkspacePipelinePreview.tsx`, `model.ts`, `workspace-pipeline.html`.
- 공통: `frontend/src/previews/shared/shared.tsx`/`shared.css`는 이름 있는 native dialog·공통 프레임만 공유. D4 scoped CSS와 D13 StatusBadge를 직접 재사용한다.
- 승인 D13 #104의 네이비 틴트·흰 주요버튼·조작 경계·링크/선택/포커스·경고 tone을 소비한다. 별도 팔레트나 D13의 독립 전체 앱 레이아웃을 만들지 않는다.
- Pretendard 우선 및 한글 시스템 fallback. 바이너리 공급/실제 Pretendard 로드 성공은 미확인이다.

## 댓글·기획 반영

Workspace의 3가지 동등 진입·현재 제안 조망. A 목록+상세 병렬 / B 독립 상세 전환. 같은 이름/사업지라도 별도 제안·메모 유지. 보류/보관/stale 분리, 저장실패 시 입력·기존 제안 유지.

핵심 상태는 상세 펼침 밖에서 읽히고, 날짜/출처/판본/이력은 필요 시 열람한다. 첫 CTA와 취소·닫기·복귀를 실제 typed state로 제공한다. 모션은 사용하지 않아 reduced-motion에서도 같은 내용·행동을 유지한다. 장식적인 이동/전환은 근거 읽기와 초점 복귀에 이점이 확인되지 않아 이번 제작안에서 제외한다.

## 검증·채택 경계

대표 1440 CSS px에서 A/B 각각 실제 Chromium, 정상/반례·키보드·dialog/Escape·포커스·개별 값 유효성·axe를 검사한다. `frontend/tests/design-remaining.test.ts`, `tests/design_remaining_browser.py` 및 해당 Actions artifact가 실행 정본이다. 기존 HTML은 Before 비교만; 새 TSX·실제 API 결과와 혼용하지 않는다.

2026-11-12 사용자가 채택·수정 판단을 위임하여 A(목록+선택 상세 병렬)를 제품 적용 기준으로 채택했다. 제안별 판단을 목록에서 비교하면서 선택 상세를 확인하는 업무에 맞고, B의 상세 전환·목록 복귀 단계를 줄이기 때문이다. B는 비교 이력으로 보존한다. 이는 위임받은 설계 결정이며 사용자가 직접 사용한 수락이나 FS5 담당자의 수락은 아니다. 첫 시선 개선·성공률은 D3 실제 사용자 관찰 전 미실측이며 실제 Windows NVDA·확대는 자동검사로 대체하지 않는다.

## 후속 제품 소비

FS5는 시안의 상태·필드 대응을 기존 Source/Claim/Site/version/snapshot/Run·입력/메모 보호 계약으로 연결하고 실제 제품 경로를 회귀한다. 합성 enum·이름·수치·날짜·ID를 제품 기본값으로 이식하지 않는다. 기존 native dialog와 제품 저장/API/계산 로직은 재사용하며 동일 기능을 다시 작성하지 않는다.

필요한 실제 수락 기록: D7 TSX v1 / 검토자·일시 / 수락·보완·보류 / Gap별 판단 / 적용 제품 PR·버전 / 지원·미지원·제외사항. 문서 전달은 실제 담당자 수락 응답이 아니다. 통합 E2E는 I1, 실제 사용자 관찰은 D3 소유다.

## 제품 소비 대조 — P28 정보 위계

기존 시안 A/B의 최종 시각 채택과 제품 기능 소비는 별도다. `deal-pipeline.tsx`는
기존 DEV6 Registry/draftKey를 사용하고, `proposal-overview.ts`는 제안별 저장 입력을
읽어 목록에 필요한 수동 판단/다음 행동만 투영한다. 새 저장소나 계산은 없다.

| P28/D7 요구 | 실제 제품 소비 | 미완료/수락 경계 |
| --- | --- | --- |
| 동등한 3개 업무 진입 | 기존 App 연결, 3개 CTA 같은 강조 | A 병렬 구조 채택. 제품의 전체 공간 배치·D13 시각 일치 검증은 잔여 Gap |
| 제안·수동 판단·다음 행동 우선 | 제안 번호, 이름/열기, 제안별 저장 판단과 현재 조건 재확인 | 저장 판단은 과거 조건이며 현재 Run/공식 승인으로 승격하지 않음 |
| 메모·이력·기술 상태 과밀 축소 | 메모는 제안 상세에서, 원천/식별/복원 범위는 펼침 상세 | 메모 전문·금액·Run은 목록 투영에 포함하지 않음 |
| 같은 이름·같은 Site의 독립 제안 | 기존 고유 key/메모 격리 + 제안 번호/버튼의 고유 설명 | Site 참조 정규화가 제안·판단을 합치지 않음 |
| 보류/보관/계산 유효성 분리 | 수동 판단·보관 위치·목록의 결과 미복원 안내를 별개 표시 | 현재 Run을 저장된 판단으로 추정하지 않음 |
| 저장 실패·새로고침 | 기존 제품 입력 보존/명시 재구성/재계산 재사용 | 다른 탭·기기·영구 저장 미보장 |

직접 검사: `frontend/tests/proposal-overview.test.ts`, 실제 제품/기존 offline HTTP의
`tests/d7_product_overview_browser.py` 및 기존 `product_workspace_browser.py`.
합성 동일 이름 두 제안의 서로 다른 판단/메모, 저장 후 목록 즉시 갱신,
상세 왕복 후 이전 계산 미복원, 비공개 메모 비노출, 동등한 CTA 강조를 확인한다.
문서의 과거 미연결 표시는 해당 시점의 이력이며 현재 기능/시각/사람 수락을 분리한다.

A 채택 이후 제품의 전체 공간 배치·시각 일치 검증, FS5 담당자의 버전별 수락,
변경 경로 실제 Windows NVDA/200·400% 확대 및 D3 관찰 결과는 남아 있다.
PR #122의 제품 브라우저 검사는 CI 실패 원인 확인 및 정상 실행 전까지 NOT RUN이다.
