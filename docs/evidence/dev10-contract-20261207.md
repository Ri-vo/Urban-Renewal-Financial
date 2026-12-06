# DEV10 근거 열람 계약 회귀 수정

기준 main a2fecaf (#381). 사용자 배정 Notion DEV10 및 법적 적용 미확인 화면 표시 검증 과업의 기존 필수 명령을 실행해 두 검증 코드 결함을 확인했다.

- `python -m tests.dev10_reader_runner --http`: 4/5 통과. Recorded 고척4의 미입력 면적·분양가격을 synthetic fixture와 같다고 요구하는 오래된 단언이 실패했다. 현재 `catalog_only_request` 및 선택 경로는 미확인 입력을 null로 보존한다. 이를 합성값으로 채우도록 제품 코드를 되돌리지 않는다.
- `python -m tests.dev10_reader_runner`: 직접 Handler의 dict 헤더가 실제 Origin 검사에서 요구하는 get_all을 제공하지 않아 source_selection_failed(500)가 발생했다. 테스트 더블을 실제 HTTP 헤더와 같은 email.message.Message로 바꿨다. 제품 Origin 검사는 유지한다.

수정 후 직접 5/5 및 실제 HTTP 5/5 통과. Recorded 6개 면적과 가격행 null, 명시적인 synthetic 면적/가격 및 계산 허용, needs_expert/Rule OFF, 고시 판본·접근제한·stale/다른 사업 결속·과거 판단 보존을 함께 검증한다. 단언을 삭제하거나 약화하지 않는다.

추가 관련 회귀: `python -m pytest tests/test_legal_history.py tests/test_administrative_identity.py tests/test_restore_evidence.py -q` → 23 passed, 4 subtests passed.

제품 코드·계산·원천 자료 변경 없음. 운영·법적 적격·실제 원문 이용권 승인 아님. 아래 제한된 브라우저 검증 외의 전체 상태·D6/D7/D9 최종 디자인 수락 및 전체 Notion DoD 완료는 주장하지 않는다. main 병합·원격 CI 결과는 GitHub에서 별도로 확인한다.


## 현행 제품 1440px Chrome

실제 Vite production build와 격리 루프백 Review 서버(임시 management memory, 기본 파일/저장자료 모드)를 Chrome에서 실행했다. 운영 DB·배포 없음.

1. `/#/atlas`에서 고척4 후보 상세를 열었다. 로컬에서 실제 검토 입력은 미연결이며, 지도 위치 자료 실패·일반 필지 미확인 상태를 그대로 표시했다. 이를 정상 실원천/운영 지도 검증으로 집계하지 않는다.
2. ‘선택 후보 근거·판본 열람’을 열었다. 고시별 공개 수치와 ‘현재 적용 고시 확인 필요’, 현재 법적 적용 미판정·법적 상한 미확인, 후속 변경 원문·효력일·현재 공개 여부 미확인을 실제 렌더링에서 확인했다. 고시 원문 링크 방문은 수행하지 않았다.
3. Escape로 닫고 호출 버튼으로 포커스 복귀를 확인했다. 사용자가 열어 둔 Chrome 세션과 분리된 임시 headless Chrome은 종료했다.

캡처: [후보 미연결](dev10-current-20261207/gocheok-unconnected.png), [현행 근거 Reader](dev10-current-20261207/gocheok-reader.png). 실제 1440×1000 CSS px이며 full-page 캡처 높이는 내용에 따라 다르다. 모든 상태/Screening/Brief 왕복 및 실제 스크린리더·최종 디자인 수락을 이 두 장으로 대신하지 않는다.
