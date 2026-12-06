# DEV10 근거 열람 계약 회귀 수정

기준 main a2fecaf (#381). 사용자 배정 Notion DEV10 및 법적 적용 미확인 화면 표시 검증 과업의 기존 필수 명령을 실행해 두 검증 코드 결함을 확인했다.

- `python -m tests.dev10_reader_runner --http`: 4/5 통과. Recorded 고척4의 미입력 면적·분양가격을 synthetic fixture와 같다고 요구하는 오래된 단언이 실패했다. 현재 `catalog_only_request` 및 선택 경로는 미확인 입력을 null로 보존한다. 이를 합성값으로 채우도록 제품 코드를 되돌리지 않는다.
- `python -m tests.dev10_reader_runner`: 직접 Handler의 dict 헤더가 실제 Origin 검사에서 요구하는 get_all을 제공하지 않아 source_selection_failed(500)가 발생했다. 테스트 더블을 실제 HTTP 헤더와 같은 email.message.Message로 바꿨다. 제품 Origin 검사는 유지한다.

수정 후 직접 5/5 및 실제 HTTP 5/5 통과. Recorded 6개 면적과 가격행 null, 명시적인 synthetic 면적/가격 및 계산 허용, needs_expert/Rule OFF, 고시 판본·접근제한·stale/다른 사업 결속·과거 판단 보존을 함께 검증한다. 단언을 삭제하거나 약화하지 않는다.

추가 관련 회귀: `python -m pytest tests/test_legal_history.py tests/test_administrative_identity.py tests/test_restore_evidence.py -q` → 23 passed, 4 subtests passed.

제품 코드·계산·원천 자료 변경 없음. 운영·법적 적격·실제 원문 이용권 승인 아님. 1440px 브라우저 캡처·D6/D7/D9 최종 디자인 수락 및 전체 Notion DoD 완료는 이 검증만으로 주장하지 않는다. main 병합·원격 CI 결과는 GitHub에서 별도로 확인한다.
