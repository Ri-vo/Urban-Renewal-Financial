## A 구조 유지 후속 보완 · 2026-11-14

사용자가 A 병렬 구조 유지를 지시한 뒤 기존 #129 head `78943b9`를 기준으로 후보 선택 중복과 Screening 실사 행동, Pipeline 상단 밀도를 보완했습니다. 최종 시각/인계 수락을 대신 기록한 것은 아닙니다.

| 화면 | 직전 #129 | A 보완 후 | 실제 변경 |
|---|---|---|---|
| Atlas 제품 | ![직전](refinement/before-atlas.jpg) | ![보완](refinement/after-atlas.jpg) | 후보 선택을 목록 버튼 한곳으로 통일. 표시 용어 정리. 선택 변경 시 동의 해제·연결 보호 유지. |
| Screening 제품 | ![직전](refinement/before-screening.jpg) | ![보완](refinement/after-screening.jpg) | 기존 Reader 옆에 사업지/대지·인가판본·법적 근거의 실사 자료 3묶음. 경고·7축 독립 상태 유지. Brief에는 새 실사 목록을 적용하지 않음. |
| Pipeline 독립 TSX | ![직전](refinement/before-pipeline-a.jpg) | ![보완](refinement/after-pipeline-a.jpg) | 요약·제목·검색 영역을 압축해 선택 제안과 메모를 앞당김. 요약 수치·제안별 메모·보관/실패 계약 유지. |

두 버전 모두 동일 1440×1000 CSS px, Chrome Headless Shell 151.0.7922.34, 오프라인 Mock 후보·D7 제안2/같은 초기 메모입니다. Atlas/Screening은 영역 캡처, Pipeline은 전체 페이지입니다. 동일 픽셀 크기의 JPEG quality85 파생본이며 포커스 테두리는 키보드 조작 후 상태입니다. 실사업 관찰/음성/Windows 확대 증거가 아닙니다.

[후속 레이아웃 원본 검사](refinement/layout-report.json) · [제품/Reader 원본 검사](refinement/product-report.json)

후속 로컬 확인: 타입·빌드·기본 단위33건 PASS, 레이아웃11스캔+제품6스캔 axe 위반0, pageerror0. 자동 판정불가 원본과 계산 대비 대조를 보존했습니다. 다후보 키보드 선택·선택 시 동의 해제·원천 변경 시 이전 목록 폐기, Screening Reader Escape/호출 복귀, D7 A/B 메모 독립·요약/보관·실패 보존 및 기존 제품 Matrix/Reader/정확 월별 golden 회귀를 확인했습니다. 코드·CI·수락 상태는 PR #129를 따릅니다.

#122/#123 및 해당 브랜치는 접근/소비/변경하지 않았습니다. D7 제품 연결은 FS5 소관으로 남습니다.

---

# D4·D7 화면 배치 검토안 / 2026-11-14

코드 기준: `caf01384020f73af5a9c3b03e78578c918f7bc2b`, [PR #129](https://github.com/Ri-vo/Urban-Renewal-Financial/pull/129).
D4는 실제 제품 경로의 로컬 적용 검토안, D7은 독립 TSX Preview입니다. main/배포·최종 시각 채택·수신자 수락은 완료가 아닙니다.

## 실제 브라우저 비교
1440×1000 CSS px / Chrome Headless Shell 151.0.7922.34. PNG 원본에서 동일 픽셀 크기로 JPEG(quality 85) 변환한 파생본입니다. D4는 영역 캡처, D7은 전체 페이지입니다. 합성 자료이며 실사업 데이터 검증이 아닙니다.
Before D4: #124 e7a97fa, D7: main 34368976. After는 위 코드 기준이며 후보·가정·제안 2 메모를 동일하게 유지했습니다. 새 후보 버튼에 표시된 초점은 키보드 선택 후 상태입니다.

| 화면 | Before | After | 변경 이유 |
|---|---|---|---|
| Atlas 제품 | ![Before](before-atlas.jpg) | ![After](after-atlas.jpg) | 목록/Inspector 병렬. 출처 모드·자료 기준일·미확인 보존. D8 Matrix는 다음 독립 카드로 이동, 내부 변경 없음. |
| Screening 제품 | ![Before](before-screening.jpg) | ![After](after-screening.jpg) | 7축/근거 행동 병렬. 법적 경고는 항상 상단. |
| Workspace Preview | ![Before](before-workspace.jpg) | ![After](after-workspace-a.jpg) | 실제 시안 rows의 현황 요약, 세 업무 동등 진입. 시장 수치를 합성하지 않음. |
| Pipeline Preview | ![Before](before-pipeline.jpg) | ![After](after-pipeline-a.jpg) | 같은 중앙역 제안 2. 이름/선택/경고/메모/행동 위계. |

## 검증
- 타입·빌드·기본 단위 33건 PASS.
- `python -m tests.design_layout_browser`: D7 A/B 메모·보관·요약 집계·저장 실패·초점/복귀, D4 선택·병렬·7축·경고, CSS zoom 2/4 및 forced colors PASS.
- [새 레이아웃 검사 원본](layout-report.json): axe 10스캔 위반 0, pageerror 0. incomplete 3스캔 보존, 해당 6요소 computed 대비 8.36~16.12:1 별도 대조.
- `tests/d4_product_ux_browser.py`: 제품 Reader 3진입·계산/A-B/무효화/Undo 등 PASS, axe 6문맥 위반 0.
- `tests.product_hierarchy_browser`, `tests.product_matrix_browser`, `tests.product_reader_browser` PASS. Matrix/RT6의 #124 이전 문구 selector만 갱신, 권리/계산/golden/복귀/실패 보호 assertion 유지.
- 실행: frontend에서 npm ci, npm install --no-save --package-lock=false axe-core, npm run typecheck/test/build. 저장소 루트에서 Python requirements와 playwright 설치 후 위 검사 실행.
- 로컬 브라우저 선택은 D4_CHROMIUM_EXECUTABLE 환경변수 또는 기존 BrowserType.launch의 실행 경로만 지정하는 일회성 런처 사용. 제품/데이터 계약을 변경한 우회가 아님.
- 원격 CI 결과는 PR/Actions 정본을 따릅니다. 로컬 결과를 원격 PASS로 대체하지 않습니다.

## 소유권·인계
- D4 → FM2-B: candidate.tsx, d4-product.css. 현재 목록/Inspector·7축/행동 검토안을 버전별 수락. 새 API·지도 레이어·Rule 없음.
- D7 → FS5: d7/main.tsx, workspace-layout.css. 제품 Pipeline의 검증된 cases/수동 판단/보관 상태로 요약을 매핑할 것. Preview rows는 제품 저장이 아님. 공통 상단 셸과 제품 연결은 잔여 Gap.
- D6: Reader 내부 불변, Inspector/Screening/Brief 진입·Escape/메모 보존 회귀.
- D8/FS1: Matrix 내부 불변, #125 기능 중복 없음. 정량 권리 제한 유지.
- D9/FS5: Finance는 실제 currentResult.periods receipts/payments/closing_debt와 월/KRW/표 일치를 보장하는 그래프 제안만 준비. 내부 수정 없음.
- D10/FS4: 규모·상품·분양가·공사비 묶음과 Plan/Quantity 매핑 제안. 미지원 값을 0으로 채우지 않음. 내부 수정 없음.
- D14/FS3: 2안 계약 내 차트·Brief 5구역 제안. 5안 동시 비교는 별도 승인 기능. 내부 수정 없음.
- D13 토큰/공통 부품 미변경. #122·#123/해당 브랜치 접근·소비·검증 없음. #126·#127 소비 없음.

## 사용자 확인 / 미완료
1. A 병렬 배치 및 현황 요약의 채택·수정 판단.
2. 변경 범위만 Windows 내레이터, 실제 Chrome 200/400%에서 새 후보 선택·경고·7축/근거 행동·제안 요약/복귀 확인.
3. FM2-B/FS5 버전별 수락, D7 제품 통합, D3 실제 관찰은 해당 담당자 결과가 필요합니다. 사용자 성공률·시간은 미측정이며 대신 기록하지 않습니다.
4. PDF 10~16쪽 직접 확인. Claude 시안 2개 접근 실패, Notion 댓글은 upgrade_required 반환으로 미확인. 문서 Done 변경 없음.
