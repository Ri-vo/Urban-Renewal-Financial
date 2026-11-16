# RV2 · Atlas·Screening 문구·상태 표시 검증

[Notion 과업](https://app.notion.com/p/4e5719944ae4831b833e81c0fd766769)의 Atlas·Screening 범위. D7/D8의 별도 개선 항목과 실제 사용자 관찰은 이 결과로 완료 처리하지 않는다.

## 화면 전후

동일 1440×1000 CSS px, 동일 오프라인 합성 자료. 제품 이미지는 해당 영역 전체 캡처, 프리뷰 이미지는 뷰포트 캡처다. before는 main `f010968d65b4de59b4c39723744b8cd207b14b7d`, after는 이 변경의 빌드다. 위치·관할이 미확인인 합성 후보를 실제 사업지로 간주하지 않는다.

| 화면 | 전 | 후 |
| --- | --- | --- |
| 실제 제품 Atlas | ![전](before-atlas.png) | ![후](after-atlas.png) |
| 실제 제품 Screening | ![전](before-screening.png) | ![후](after-screening.png) |
| 독립 D4 Atlas 시안 | ![전](before-preview-atlas.png) | ![후](after-preview-atlas.png) |
| 독립 D4 Screening 시안 | ![전](before-preview-screening.png) | ![후](after-preview-screening.png) |

연결 버튼은 계획·수지 검토 시작, 근거 버튼은 검토 근거 보기로 바꿨다. Screening은 다음 확인 자료를 3묶음으로 유지하면서 도입 문장 반복을 줄이고, 미확인·차단 사유와 행동을 펼침 밖에 배치했다. 상세 출처는 계속 펼쳐 볼 수 있다. 원천 오류 종류와 정상 0건을 구별한다. `stale` 계산 상태는 미실행도 포함하므로 입력 변경으로 단정하지 않는다. 배지의 밝은 배경/밝은 글자 충돌을 D4 범위에서 수정했다.

## 재현과 결과

- `npm --prefix frontend run typecheck`, `npm --prefix frontend test` (54/54), `npm --prefix frontend run build` 통과.
- `python -m tests.rv2_browser`: 실제 Review API의 오프라인 fixture, 7축, Reader 3곳 키보드 복귀, 메모/세션 보존, 빈 검색/초기화, 인증/시간초과/실패/오래된 자료/판본 변경, stale 수치 비노출 통과. [결과](after-report.json).
- `python -m tests.design_layout_browser`: 11개 접근성 스캔, CSS 200/400% 확대 reflow, 강제 색상, 합성 다중 후보 전환/동의 초기화 통과. [결과](layout-report.json).
- `python -m tests.product_matrix_browser`: 제한된 비교 셀의 값·원문 링크 비노출과 복귀 통과.
- `python -m tests.product_reader_browser`: 세 진입 Reader 확대/복귀/메모 보존 및 실제 오프라인 API의 금융 기준값·Undo·중단 후 복구 회귀 통과.
- `node frontend/tests/atlas-search.browser.mjs`: 관측된 유효 0, stale 값 비노출, 정상 0건/실패/명시 Recorded fallback, 검색과 원본 연결 통과.
- 로컬 Chromium은 `/tmp/chromium` headless shell. 기존 테스트에는 실행 경로만 지정하는 로컬 launcher를 사용했으며 assertion은 유지했다. CI는 Playwright Chromium을 설치하여 실행한다.

## 검증 한계

자동 axe 위반은 0건이다. 장식 기호의 색 대비는 axe가 수동 확인 대상으로 남겼으며 layout 검사에서 계산 대비를 추가 검증했다. 이는 Windows NVDA 음성, 운영 서비스 배포, 실제 사용자 이해도 검증을 대체하지 않는다. 로컬에 프리뷰 전용 폰트 파일이 없어 시스템 한글 폰트로 렌더링했다. 외부 실데이터 조회·공식 사업 식별·법적 적합성은 검증하지 않았다. 법적 Rule OFF, null/0 구분, 가정과 관측값의 분리를 유지한다.

기존 회귀 검사에서 검색 버튼을 후보 선택으로 오인한 선택자를 후보 목록 범위로 한정했다. 이미 적용된 현재 제품 동작(수정 중 이전 계산 숨김, 잘못된 원천 스냅샷의 구체적 오류)에 맞춰 오래된 assertion도 정정했다. 금융·원천 처리 제품 코드는 이 변경에서 수정하지 않았다.
