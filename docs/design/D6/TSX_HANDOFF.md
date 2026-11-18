# D6 React + TypeScript 시안 v1 — 댓글 반영 인계

P27의 승인 의미 및 D6 최신 댓글을 소비한다. 기존 README/research.html/references.json/copy-experiments.svg의 시각 연구·실험은 보존하고 실제 TSX와 그 구조 대안을 별도 검증한다.

## 실행·소유 범위

`npm --prefix frontend ci`, `npm --prefix frontend run dev` 후 `/evidence-reader.html?layout=a` 또는 `?layout=b`. 기존 frontend/Vite에 새 진입점만 추가한다. 신규 프레임워크·제품 API·계산·Registry/영속 DB를 만들지 않는다.

- 소스: `frontend/src/previews/evidence-reader/EvidenceReaderPreview.tsx`, `model.ts`, `evidence-reader.html`.
- 공통: `frontend/src/previews/shared/shared.tsx`/`shared.css`는 이름 있는 native dialog·공통 프레임만 공유. D4 scoped CSS와 D13 StatusBadge를 직접 재사용한다.
- 승인 D13 #104의 네이비 틴트·흰 주요버튼·조작 경계·링크/선택/포커스·경고 tone을 소비한다. 별도 팔레트나 D13의 독립 전체 앱 레이아웃을 만들지 않는다.
- Pretendard 우선 및 한글 시스템 fallback. 바이너리 공급/실제 Pretendard 로드 성공은 미확인이다.

## 댓글·기획 반영

법적 적용 미판정·접근 실패/판본 충돌·현재/당시 근거 우선. A 연속 전체 Reader / B 출처와 본문 분할. 9개 필드군, 10개 상태, native dialog와 history 뒤로가기·메모/호출포커스 복귀.

핵심 상태는 상세 펼침 밖에서 읽히고, 날짜/출처/판본/이력은 필요 시 열람한다. 첫 CTA와 취소·닫기·복귀를 실제 typed state로 제공한다. 모션은 사용하지 않아 reduced-motion에서도 같은 내용·행동을 유지한다. 장식적인 이동/전환은 근거 읽기와 초점 복귀에 이점이 확인되지 않아 이번 제작안에서 제외한다.

## 검증·채택 경계

대표 1440 CSS px에서 A/B 각각 실제 Chromium, 정상/반례·키보드·dialog/Escape·포커스·개별 값 유효성·axe를 검사한다. `frontend/tests/design-remaining.test.ts`, `tests/design_remaining_browser.py` 및 해당 Actions artifact가 실행 정본이다. 기존 HTML은 Before 비교만; 새 TSX·실제 API 결과와 혼용하지 않는다.

A는 제작자 추천안이며 B는 구조 대안이다. 기존 HTML과 같은 데이터 의미를 유지하되 A/B 중심 콘텐츠·분할·탐색을 변경했다. 첫 시선 개선·성공률은 D3 실제 사용자 관찰 전 미실측이다. 최종 검토자 시각 수락과 실제 Windows NVDA·확대는 자동검사로 대체하지 않는다.

## 후속 제품 소비

DEV10는 시안의 상태·필드 대응을 기존 Source/Claim/Site/version/snapshot/Run·입력/메모 보호 계약으로 연결하고 실제 제품 경로를 회귀한다. 합성 enum·이름·수치·날짜·ID를 제품 기본값으로 이식하지 않는다. 기존 native dialog와 제품 저장/API/계산 로직은 재사용하며 동일 기능을 다시 작성하지 않는다.

필요한 실제 수락 기록: D6 TSX v1 / 검토자·일시 / 수락·보완·보류 / Gap별 판단 / 적용 제품 PR·버전 / 지원·미지원·제외사항. 문서 전달은 실제 담당자 수락 응답이 아니다. 통합 E2E는 I1, 실제 사용자 관찰은 D3 소유다.
