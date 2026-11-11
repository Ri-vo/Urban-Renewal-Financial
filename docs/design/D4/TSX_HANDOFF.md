# D4 TSX preview v1.2 — version-sensitive handoff

Task/decisions: https://app.notion.com/p/c33974d21a6d839dac7481cf1960b7cd . Research, visual critique and acceptance disposition live there; this file describes only the runnable source boundary.

## Run

`npm --prefix frontend ci`, `npm --prefix frontend run dev`, then open `http://127.0.0.1:5173/d4.html`. Production build emits `frontend/dist/d4.html`. `?layout=a` starts the existing A structure; `?layout=b` starts the structural experiment. The original product entry and API/session/calculation flows are untouched.

## Owned source and upstream

- `frontend/src/d4/`: typed synthetic view fixtures, presentation components, provisional v0.7 CSS and React entry.
- `frontend/d4.html`, one additional Vite entry, dedicated browser workflow and tests.
- Baseline main: `dacb9c3765bdb188a3c389c21ec26c73219e642e` / approved HTML A v0.7.
- Does not include or require the unmerged HTML/Pipeline changes in #93/#94. Those PRs remain independent and are not bypassed by this new preview.
- Does not import product CSS or change product API/wire enums. `sourceProjection` is a typechecked shape example using the existing `Source` type, not a live adapter or mapping verification claim.

## Consumer mapping

| Design projection | Existing product boundary | Consumer action |
| --- | --- | --- |
| Candidate id/name/type/date | Source records `site_id/version/fields.*.value/evidence` | FM2-B must pass validated provider fields; do not use fixtures as production defaults |
| Independent seven axes | Session `claim_boundary.axes` | Consume state/reason/source/as_of/scope/next_action independently |
| State messages | Source state + request lifetime | Keep Loading local; successful empty distinct from failure; outside is synthetic-only here |
| Document area | field value + explicit evidence unit | Preserve null/0, unit and stale invalidation; do not infer legal area |
| Evidence dialog | Existing evidence/source context | Preserve Site/version/snapshot binding, clear invalid context |
| Finance guidance | Existing explicit assumptions + D9 session flow | This preview does not create sessions, save inputs or calculate |

A keeps list/Inspector parallel on desktop and separate detail at 390px; Screening uses independent-axis table plus next actions. B uses full-width list → independent dossier → facts/constraints/actions sequence with expandable axis details. B is an unapproved experiment; CSS palette inherits A and is not a new brand decision.

## Validation and open handoff

Local typecheck/build, existing frontend tests and `node --import tsx --test tests/d4-model.test.ts` (inside frontend). Dedicated CI runs built React in Chromium at 390/768/1440 for both layouts, keyboard focus/dialog/Escape/table scroll, source errors/empty/stale/unknown/zero/search exclusion and axe WCAG tags. JSON/screenshots are uploaded even on failure. Do not infer real NVDA speech from DOM or axe.

D13 최종 토큰 승인은 대기 중이다. main의 `frontend/src/d13/components.tsx`에서 `StatusBadge`를 직접 import하며 D4의 `Badge` 래퍼는 표시용 라벨만 전달한다. 공통 기호/라벨 코드를 복제하지 않는다. D13 `tokens.css`에는 전역 :root/body/h1 규칙이 있어 화면에 무조건 import하지 않고, 기존 임시 D4 팔레트를 명시해 유지한다. 최종 승인 후 scoped token/component/screen 회귀가 필요하다. P26의 Package B / Primary·Supporting·On-demand 및 UX-06/07 요구는 아래와 같이 제작 반영했다. 이는 P26 담당자의 최종 시각 수락을 대신하지 않는다. FM2-B must record actual receipt/Gap disposition and retain existing production data/session logic. Product integration/Release remains FM2-B/D4-B/I1; this design preview does not complete those tasks.

## v1.2 댓글·P26·D13 적용 계약

| 요구 | 실제 소비·변경 | 검증 경계 |
| --- | --- | --- |
| Atlas 탐색·선택 우선 | 기존 A 목록/Inspector 병렬 유지, 검색·선택 가드 재사용 | 합성 Fixture, 실제 사용자 발견 시간은 D3 |
| Inspector 사실/미확인 우선 | `.judgment-summary`, 문서값·출처·판본은 native details | 열기/접기·후보/근거 일치·null/0 검사 |
| Screening 법적 미판정·추가 확인 우선 | `.legal`, 1차 `확인할 근거·판본 보기 →`, 2차 `독립 가정 분석 안내` | Rule OFF 유지, 세션/계산 미연결 |
| 독립 7축 유지 | 기존 axes 표/접힘 + D13 StatusBadge | 종합 적격 점수·실제 지도 없음 |
| 공통 디자인 수신 | D13 main 컴포넌트 실물 소비; 전역 CSS와 미승인 팔레트 적용은 보류 | D13 최종 승인 ≠ 코드 병합 |
| 1440px Before/After | v1.1 #95 vs v1.2 #101 동일 합성 후보 캡처 | 인쇄 렌더·실사용자 성공률로 치환 금지 |

브라우저 검증 정본은 PR #101의 현재 head Actions artifact `report.json`이다. hover 상태를 포함해 axe 규칙을 비활성화하지 않는다. native dialog의 자동 대비 판정불가 기록은 보존하고 computed-style/text hit-test로 따로 대조한다. Windows Chrome/NVDA 발화, 최종 시각 승인, D13 토큰 승인, FM2-B 실제 수락은 별도 Gate다. main 통합 시 D11/D13의 Vite 입력을 보존한다.
