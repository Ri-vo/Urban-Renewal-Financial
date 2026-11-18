# D10 · 2D Composition / Plan A-B 디자인 실험

## 범위

독립 React+TypeScript 디자인 시안: `frontend/spatial-studio.html`. A는 4변수/Plan B 편집 중심의 3열 작업대, B는 같은 Site의 두 Plan을 행 단위로 대조하는 표 중심 화면이다. 제품 API가 연결되지 않은 합성 Fixture다. 입력→로컬 draft→Undo/적용과 입력 결측·교차 Site·출처 불일치·C1 범위 밖을 실제 버튼/화면에서 재현한다. 3D를 사용하지 않고 2D 표를 유지한다.

## R1 · 새 레퍼런스 (2026-11-12 확인)

| 원본 | 원문/권리 | 추출한 화면 원리 | 사용 범위 |
|---|---|---|---|
| USGS Land Cover Class Legend | https://www.usgs.gov/media/images/land-cover-class-legend · Public Domain | 색만이 아니라 범례의 이름과 경계를 같이 표시 | A 기준/B 가정/Δ 차단의 의미 구획; 실제 지도·이미지 복제 없음 |
| The Met, *A Plan of the Gallery Floor over Offices* | https://www.metmuseum.org/art/collection/search/386462 · Public Domain | 평면 전체보다 구획 인덱스로 다른 영역을 따라 읽기 | A의 편집→2D 수치→다음 확인 3열, B의 행별 비교; 원본 도면 미복제 |
| GOV.UK Check answers | https://design-system.service.gov.uk/patterns/check-answers/ · 원본 라이선스 확인 전, 직접 화면 링크만 | 값 옆에 되돌아가 변경할 동선 유지 | A의 Undo/원복과 검토 질문; 원본 코드·브랜드 미사용 |
| Storybook Controls | https://storybook.js.org/docs/essentials/controls · 원본 이용권 확인 전, 직접 링크만 | 입력 변경과 화면 피드백을 같은 문맥에서 확인 | 편집 패널과 2D 출력의 인접 배치; UI 픽셀 미복제 |

위의 USGS·Met은 소프트웨어 외 시각 자료이고 GOV.UK·Storybook은 전체 화면 입력/검토 동선 사례다. 사용자 대화의 생성 이미지는 외부 원본 레퍼런스로 취급하거나 노션에 업로드하지 않는다. 어두운 제품 셸은 사용자가 제시한 방향을 텍스트로만 반영한 임시 스타일이다.

## R2 · Copy/독립 변형

- `copy-legend.svg`: 원본 지도 범례의 색·문구 공존 원리를 A 기준/B draft/Δ 차단의 세 의미로 재해석한 자작 SVG. 원본 픽셀 재사용 없음.
- `copy-plan-index.svg`: 도면 구획 인덱스 원리를 3열 편집 흐름에 옮긴 자작 SVG.
- A는 입력과 2D 결과, 다음 확인을 같은 화면에 놓는다. B는 비교 표를 중심에 놓고 편집은 A로 복귀하도록 동선을 바꾼다. 단순 색 전환 두 안이 아니다.

## 상태 / 구현 경계

| 상태 | A 편집 | B 비교 | 제품 구현 Gap |
|---|---|---|---|
| 정상 합성 Site | B 명시 입력·Undo·로컬 적용 | A/B 세대수·건축면적 차이 *단순 뺄셈* | C1 정식 QuantityOutputs·단위/범위/hash 결속 없음 |
| 0세대 / null / 면적 0 | 0세대 유효, null 미입력, 면적 0 적용 불가 | null이면 Δ 보류 | 백엔드 검증·제품 인라인 오류 연결 |
| 다른 Site/Source/면적 정의/unsupported | 수치 입력은 draft로만 남음 | 물량 Δ 숨김+사유 | 동일 판본·scope·quantity hash 확인 필요 |
| 금리만 변경 | 금융 가정 별도 섹션·Undo | Plan 물량 그대로 | Finance Run 재실행·stale 결속 필요 |
| 3D·권리/Rule OFF | 2D 수치와 복귀 동선 유지 | 2D 표 유지 | 실제 원문/권리·3D 후행 D5/FM3 |

Alpha 4변수는 금융/가정이며 Plan 제품 수량 변경으로 표시하지 않는다. 건축면적 입력은 C1 법정 사업지·공사비 기준면적·GFA와 자동 동일시하지 않는다. Geometry-only 수정은 정량/Finance에 반영하지 않는다. 기존 Plan·Run을 서버에 저장했다는 표현도 금지한다.

## R3/R4 검증과 후속 인계

기존 D4 UI-04는 기능·의미 비교 기준이지 동일 과업의 사용자 성공률 측정 기준이 아니다. 1440px 실제 Chrome 결과를 확인한 A는 입력값과 2D 결과의 인접성·분리된 다음 확인이 장점이다. 다만 왼쪽 편집 영역에서 금융 가정은 `details` 안에 있으므로 처음 방문한 사용자가 4변수와 Plan 제품 수량의 차이를 학습해야 한다. B는 같은 Site·물량·차단 사유가 한 표에 보이지만 값 변경은 A로 돌아가야 한다. B의 Source/Scope 문자열은 길고 더 긴 실데이터에선 잘림/줄바꿈이 후속 FS4 검토 과제다. 두 안 모두 1440px 가로 넘침은 없었고 키보드 동선/0·null·cross-site·unsupported·금리 단독 변경을 브라우저에서 확인했다. NVDA/실사용자 성공률은 미측정이다.

동일 합성 Fixture의 실제 Chrome 1440px [A 편집](screenshots/d10-a-edit-1440.jpg) / [B 대안 비교](screenshots/d10-b-compare-1440.jpg) / [B 교차 Site 차단](screenshots/d10-b-cross-site-1440.jpg)은 원본 PNG에서 폭 1100px로 축소한 **브라우저 파생본**이다. 1440px 원본 PNG는 PR Actions의 `d10-react-1440-evidence` artifact. 생성 이미지 레퍼런스를 노션에 올리지 않고 이 재현 가능한 코드·캡처만 GitHub에 둔다.

D13 최종 팔레트/컴포넌트는 미승인이고 이 스타일은 D10 내부 임시값이다. 선택 후보의 제품 채택, 실제 Site/Plan/source/Quantity API 및 Run 연결, 저장·재계산·E2E는 FS4, 3D는 D5→FM3/DEV9의 별도 수락이다.
