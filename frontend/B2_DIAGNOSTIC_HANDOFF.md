# B2 진단 데이터 인계

`createApiClient().diagnoseRatio(session, evidence, signal)`은 선택된 Site, 버전, snapshot 및 고시 이력의 단일 수치와 입력을 대조한 뒤 `/api/b2/evaluate`를 호출한다. `RatioEvidenceInput`, `RatioDiagnostic`, `RatioDiagnosticState`가 재사용 타입이다. 출처·판본·범위는 `evidence`에, 사업지 결합은 `binding`에 있다. reason은 알려지지 않은 문자열도 보존한다.

화면 소유자는 `createRatioDiagnosticState(publish)` 인스턴스를 선택 영역별로 만들고 Site, snapshot, 고시 판본 또는 입력이 바뀌는 즉시 `select({session, evidence})`를 호출한다. 근거가 없거나 기능이 지원되지 않으면 각각 `unavailable('missing_evidence')`, `unavailable('unsupported_operation')`을 호출하고 해제 시 `dispose()`를 호출한다. 선택 변경을 이 컨트롤러에 알리지 않으면 이전 결과의 무효화를 보장할 수 없다. loading은 이전 결과를 포함하지 않으며 이전 요청의 성공과 실패는 게시되지 않는다. error의 `ApiError.kind`는 `http`, `network`, `timeout`, `cancelled`, `invalid_response`, `binding_mismatch`를 구분하고 예기치 못한 예외는 `unexpected`다. HTTP 오류의 status/code도 보존한다.

success는 전송과 파싱 성공이며 법률 적합을 뜻하지 않는다. `comparison.state`, reason, delta와 `arithmetic`을 별도로 읽고 `null`, `needs_expert`, `active_real_rules=0`을 유지한다. `unavailable`을 호출자가 지정하므로 결측 근거와 미지원 여부는 실제 선택 데이터에 근거해 결정해야 한다. 현재 원대2가 site에 결합된 고시 패킷은 없으며 API 반례 테스트는 실사업 데이터 연동 검증이 아니다.
