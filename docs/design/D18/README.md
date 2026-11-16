# D18 · peak UI 시안 v0.4.4 (검토 전)

작성: 이유경 (화면 설계). 상태: **검토 전 초안**이며 팀 승인본이 아니다. 작업 기록: Notion Session Tracker의 D18 페이지.

## 흐름
홈(소개) → 출발점 Dashboard → 1 Atlas → 2 Screening → 3 Composition → 4 Finance(하위: 사업지 없이 계산 Direct) → 5 A/B 비교 → 6 Decision Brief. 보조: Run 유효성. 각 단계 하단의 "다음 단계로 넘길 값" 바는 다음 화면에 전달할 값을 보여 준다.

## 구성
- `prototypes/peak_tsx_v0.4.4_interactive.html`: 인터랙티브 시안(TSX 빌드 결과). 브라우저로 열면 동작한다.
- `prototypes/peak_first_click_v0.4.2_drop.html`: 첫 클릭 프로토타입(정적 HTML, 밝은 테마, Drop 버튼 포함).
- `src/`, `style.css`: TSX 소스(React 18 + TypeScript). `main.tsx` 앱 셸, `flow.tsx` 홈·Dashboard·Atlas·Screening·Composition, `d9.tsx` Finance·Direct Finance, `d14.tsx` A/B 비교·Decision Brief·Drop·Run 유효성, `data.ts` 시안용 fixture, `ui.tsx` 공통 요소.

## 실행
```
cd docs/design/D18
npm install && npm run typecheck && npm run build   # → dist/index.html
```

## 알려진 한계
- 숫자와 사업지는 **시안용 fixture**이며 엔진 산출값이 아니다.
- Drop 화면은 팀 D17(P25 사업 종료)과 다르다. 위치(Brief 안), 대안(즉시 중단만), 당사자별 금액 합산이 미정리 상태다.
- D13 공통 컴포넌트(PR #97)와 대조하지 않았다. 화면낭독기 테스트를 하지 않았다.
- 일부 값(Finance 시나리오, A/B 대안 B)은 다음 화면으로 실제 전달되지 않는다. 새로고침하면 마지막 위치를 제외한 상태가 초기화된다.
