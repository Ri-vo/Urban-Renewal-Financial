# #275 세션 JSON 전송량 측정

기준 main: b80c42fb395ff7c270a1afb6e8dc84a486e7b30f. 선행 #244는 #333으로 병합·종료됐다.

## 변경과 소비 계약

`ApiHandler.respond`의 JSON 구분자 공백만 제거한다. Review 제품 Handler도 이 메서드를 상속하므로 초기 세션·수정·계산·Undo·복원·A/B 및 오류 응답에 적용된다. `ensure_ascii=False`, `allow_nan=False`, Decimal의 정확한 문자열, UTF-8, no-store, Content-Length 계약을 유지한다. Atlas 전용 gzip 응답과 프런트엔드 소비 코드는 변경하지 않는다.

현재 `frontend/src/contracts.ts`의 sessionSchema/viewSchema는 source·request·result·screening·claim·finance_safety를 검증하고 `api.ts`의 refresh/command는 event/revision/request_sequence를 대조한다. `state.ts`의 복원·입력 무효화와 Evidence Reader·Finance·비교가 같은 세션을 소비한다. 전체 응답 필드를 삭제하거나 추가 네트워크 조회를 도입하면 이 계약과 #381의 진행 중인 금융 변경에 영향을 줄 수 있다. 이번에는 기존 snapshot을 보존하고 전송 표현만 줄인다. 요청 수와 Session.view/Pipeline.view의 객체 구성 비용은 그대로다.

## 재현

저장소 개발 의존성을 설치한 Python 3.13.1에서:

```
python -m tools.measure_session_payload > payload-measurement.json
python -m pytest tests/test_review_ui.py services/x1_consumer/test_api.py -q
```

`docs/evidence/session-payload-275.json`은 이번 로컬 측정 결과다. 도구는 8개 offline 사례의 초기/수정/재계산/Undo, 초기 A/B와 무효화 이후 A/B, Screening 재결속 필요 오류를 포함한 50개 응답을 비교한다. JSON 파싱 결과 전체 동등성을 확인하고 실제 루프백 HTTP로 각 응답의 JSON 동등성·Content-Length·no-store를 검증한다. 모든 예시는 합성 또는 저장 자료 재생이며 운영 DB·실제 PF/법규 승인 증거가 아니다.

- 50개 응답 합계: 1,911,190 → 1,799,752 bytes, 111,438 bytes(5.83%) 감소.
- 고척4 R5 초기: 301,932 → 284,521 bytes(5.77%).
- 고척4 R5 수정: 235,315 → 222,162 bytes(5.59%).
- 100회씩 5회 반복의 중앙값으로 직렬화·역직렬화 시간을 기록했다. 구간별 증가/감소가 혼재하므로 CPU·응답 속도 개선을 주장하지 않는다. 전송 바이트 감소만 확정한다.
- 제품·독립 HTTP 기존 회귀: 16 passed, 1 skipped, 8 subtests passed. skip은 격리 PostgreSQL 미설정이다.
- 세션 회귀 포함: 27 passed, 4 failed, 1 skipped, 8 subtests passed. 변경 전의 respond를 주입한 동일 실행에서도 정확히 같은 4개 실패가 재현됐다. 모두 기존 closing_cash 기대값 522와 현행 422 불일치다. PR #381의 fixture 정렬 범위와 중복 수정하지 않는다.

## 수락 범위 및 잔여

전송 표현의 계약 동등성과 바이트 절감은 검증했다. 전체 DoD 종료를 주장하지 않는다. #381 통합 후 최신 금융 계약에서 전체 회귀·판본 변경/복원·부분 오류와 실제 프런트 소비를 다시 확인해야 한다. 프런트 렌더링/조작은 이번 변경에서 바뀌지 않았으므로 새 브라우저 검증은 수행하지 않았다. 운영 실측과 원격 CI 결과는 로컬 결과로 대신하지 않는다. 운영 배포·DB·정책 변경 없음.
