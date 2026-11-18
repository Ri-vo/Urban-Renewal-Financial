# D4 TSX preview v1.4 — version-sensitive handoff

Task/decisions: https://app.notion.com/p/c33974d21a6d839dac7481cf1960b7cd . Research, visual critique and acceptance disposition live there; this file describes only the runnable source boundary.

## Run

`npm --prefix frontend ci`, `npm --prefix frontend run dev`, then open `http://127.0.0.1:5173/atlas-screening.html`. Production build emits `frontend/dist/atlas-screening.html`. `?layout=a` starts the existing A structure; `?layout=b` starts the structural experiment. The original product entry and API/session/calculation flows are untouched.

## Owned source and upstream

- `frontend/src/previews/atlas-screening/`: typed synthetic view fixtures, presentation components, provisional v0.7 CSS and React entry.
- `frontend/atlas-screening.html`, one additional Vite entry, dedicated browser workflow and tests.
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

D13 최종 토큰 승인은 대기 중이다. main의 `frontend/src/shared/ui/StatusBadge.tsx`에서 `StatusBadge`를 직접 import하며 D4의 `Badge` 래퍼는 표시용 라벨만 전달한다. 공통 기호/라벨 코드를 복제하지 않는다. D13 `tokens.css`에는 전역 :root/body/h1 규칙이 있어 화면에 무조건 import하지 않고, 기존 임시 D4 팔레트를 명시해 유지한다. 최종 승인 후 scoped token/component/screen 회귀가 필요하다. P26의 Package B / Primary·Supporting·On-demand 및 UX-06/07 요구는 아래와 같이 제작 반영했다. 이는 P26 담당자의 최종 시각 수락을 대신하지 않는다. FM2-B must record actual receipt/Gap disposition and retain existing production data/session logic. Product integration/Release remains FM2-B/D4-B/I1; this design preview does not complete those tasks.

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

## v1.3 — D13 승인 #104 소비

상위 결정: Notion D13 「담당자 팔레트 조정 및 화면 구성 결정 — 네이비 틴트, 표 중심 구성」 및 #104 / 4e4f3ccb0d8dfa884082eb85c449df009bedef91. 앞선 v1.2의 최종 토큰 미수신 문구는 당시 이력이다. D13 전체 Done과 D4 자체 최종 시각 수락은 별도로 남는다.

| D13 product.css | D4 projection | 값 |
| --- | --- | --- |
| canvas / surface / surface-alt | --bg / --paper / --pale | #0B0D11 / #151922 / #1B202B |
| ink / muted / line | --ink / --muted / --line | #F4F5F7 / #A6ADBA / #2A313F |
| control-line / selection | 조작 경계 / 선택·포커스 | #6B7280 / #9FB0CF |
| accent | --blue (기존 이름 유지; 링크에만 사용) | #B7C5E0 |
| primary | 흰 바탕 / 어두운 글자 | #F4F5F7 / #0B0D11 |
| warning / error | 공통 StatusBadge 기호+문구 | #D9C7A3 / #DDA59D |

D13의 독립 Preview 레이아웃·전역 폰트 네트워크 요청은 import하지 않는다. Pretendard 우선 font-family와 시스템 한글 fallback을 지정한다. 이 독립 실행 묶음은 Pretendard 파일을 포함하지 않으므로 설치되지 않은 환경에서는 시스템 글꼴이며 Pretendard 다운로드 검증을 주장하지 않는다. native select는 D13 조작 경계·화살표·글꼴을 적용하고 forced-colors에서는 시스템 표시로 복귀한다. 공통 StatusBadge TSX import와 기존 A 병렬 구조·7축·null/0/stale·Rule OFF·API/세션 경계를 보존한다. D13 전체 앱 표 레이아웃으로 D4를 교체하지 않는다.

브라우저 검사에서는 실제 computed canvas/ink/primary 색, hover axe, dialog 대비를 새 어두운 표면에서 검사한다. 최신 v1.3은 색/글꼴이 바뀌므로 v1.2 Windows/NVDA 결과를 재사용하지 않는다. SR-01~16은 새 아티팩트 manifest head 대상으로 실행해야 한다. FM2-B는 기존 제품 상태/데이터 보호를 유지하며 이 매핑을 소비한다.


## v1.4 — 추가 댓글의 정보 정리·단계별 상세 열람

근거: D4의 2026-11-12 선영 추가 댓글과 P10-A/P12/P26. 기존 A 병렬 구조, 상태/선택/검색/근거 모달·복귀 및 D13 #104 승인 팔레트를 유지한다. B는 계속 미승인 비교 실험이다.

| 피드백 | v1.4 제작 반영 | 보존한 의미 |
| --- | --- | --- |
| 개발용 식별자·내부 상태명 | 후보·Inspector·Screening·모달에서 제거; 기본 닫힌 디자인 검토 설정에만 개발용 ID/Rule OFF/needs_expert 표시 | sourceProjection.site_id와 내부 Rule OFF 데이터 유지. API enum 변경 없음 |
| 중요도 차이 | 후보명 20px·주요 상태 16px 이상; 지역/사업유형을 별도 묶음, 기준일·출처는 낮은 강조로 유지 | 추진단계 미확인과 합성 출처/기준일/확인 범위를 숨기지 않음 |
| Inspector 간결화 | 공식 식별·문서 면적의 확인 상태와 중요한 미확인을 요약; 날짜/문서/수집일은 기존 상세에 보존 | 0/null/stale와 공식 식별≠법적 승인 구별 |
| Screening 반복 축소 | 법적 제한·필요 자료를 상단 한 곳에 통합. 1차 근거 CTA/별도 가정 안내 유지 | 법적 적용 미판정·자동 판정 꺼짐·전문가 검토 필요 항상 표시 |
| 7개 축 | A는 7행 표와 축별 사유 펼침, B는 7개 이름/현재 상태와 펼친 사유. 문서 관측값도 요청 시 열람 | 독립 축 전체 유지. 종합 적격 점수 없음 |
| D13 공통 규격 | StatusBadge 직접 재사용, Rule OFF는 공통 전문가 검토 필요 경고로 표시 | 승인 색상·경고 tone/기호 유지, 새 팔레트 생성 없음 |

D4 v1.3 SR-01~16 16/16 PASS는 사용자의 2026-11-12 직접 검증 보고다. SR-01~14는 주로 Edge+NVDA, SR-15~16은 Chrome+NVDA, Chrome 200%/400% PASS. 정확한 환경 버전·manifest/hash·발화 원문은 미제공이다. 이는 이 v1.4의 수동 결과가 아니다. v1.4에서 바뀐 상세/상태 문구/7축 경로는 NVDA_CHECKLIST의 영향 범위대로 재확인하며 자동 브라우저 결과와 구분한다.

제품 Source/Site/version/snapshot·세션·Finance 통합은 FM2-B, 전체 E2E는 I1, 실제 관찰은 D3 소관이다. 이 PR은 D4 합성 디자인 프리뷰와 그 검증/인계만 소유한다. 최종 시각 승인과 선영의 실제 수락은 대리 작성하지 않는다. Pretendard 파일 공급은 기존과 동일하게 미포함·시스템 fallback이며, D13 전체 컴포넌트 수락을 주장하지 않는다.

### D4에서 사용하는 D13 공통 규격 대조

| 사용 항목 | 확인한 D13 원본 | D4 소비 방식·남은 범위 |
| --- | --- | --- |
| 상태 배지 | components.tsx StatusBadge/tone/icon | 직접 import. 법적 OFF는 전문가 검토 필요 경고와 명시적인 자동 판정 꺼짐 문장으로 표시 |
| 주요/보조 버튼·검색/선택 | primitives.tsx Button/Input/Select, product.css | 기존 native 요소의 name·label·44px 조작 크기 유지, 승인 Primary/조작 경계/폰트 inherit 매핑. 독립 preview 전역 CSS는 import하지 않음 |
| 7축 표·상세 펼침 | primitives.tsx Table/Accordion | 같은 native table/thead/th scope와 details/summary 의미를 유지. D4 row 상태·사유 props는 기존 모델 재사용 |
| 근거 모달 | primitives.tsx Dialog, components.tsx EvidenceDialog | 기존 D4 native dialog의 후보 결속·Tab 가두기·Esc·opener 복귀 유지. 기존 검증 경로를 불필요하게 교체하지 않음 |
| 표면·글자·선택·포커스·경고 | PRODUCT_PREVIEW.md / product.css #104 | v1.3 승인 매핑 유지; 실제 computed paint/hover/forced-colors는 D4 브라우저 CI 대조 |
| 글꼴 | Pretendard 우선 및 시스템 fallback 계약 | 오프라인 묶음은 시스템 fallback 사용 가능. Pretendard 바이너리 로드 성공·전체 디자인 시스템 최종 수락은 미주장 |

위 대조는 D4 사용분의 구현 대응표다. 모든 primitive를 직접 import했다고 기록하거나 D13 전체 Done을 대신 처리하지 않는다. 실제 화면의 시각 수락과 담당자의 제품 수신은 별도다.
