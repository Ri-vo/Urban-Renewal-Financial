# C1 → DEV1 실제 코드 연결 (후보 구현)

2026-11-05. 기반 main: `0442c66851233c1e8ffe16c9a95d77825525616d`.

## 연결 범위

`scripts/c1_finance_bridge.py`는 활성 엔진 `domain/quantity/c1_engine.py`를 로드한다 (역사적 원본: Git `0442c66851233c1e8ffe16c9a95d77825525616d:experiments/c1-quantity-validation/quantity.py`). C1 `calculate`로 QuantityOutputs를 계산하고 `mock_finance`의 가격행·호수 검증 및 수입/공사비 평가 결과를 소비한 뒤, DEV1의 `cashflow_model.evaluate`로 원화 정수 월별 원장을 평가한다. 원본 C1 계약·코드는 변경하지 않는다. 기존 `quantity_finance_adapter.py`는 과거 문서 기반 재구성 검증용으로 유지하며, 신규 연결 경로의 입력 계약으로 사용하지 않는다. 공통으로 사용하는 정수 배분 함수만 재사용한다.

이 구현은 후보 어댑터이며 X1 승인 공유 계약·서비스 API·UI/DB 연결은 아니다. API 수집기, 원천자료 대조, 시나리오 작성기와 테스트를 같은 저장소에서 재현할 수 있게 묶었다.

## 함수 계약

`run(plan, scenario, funding, config, expected)`:

- `plan`, `scenario`: C1 CONTRACT.md의 원본 객체. JSON 면적은 십진 문자열, 원화/호수/버전은 정수. C1의 검증을 그대로 적용한다.
- `expected`: `site_id`, `plan_id`, `plan_version`, `source_version`, `scenario_id`, `scenario_version` 전부 필요. 타입까지 일치하지 않으면 `status=stale`, 금융 계산 결과는 null이다. 버전이 같은 본문 변경은 실행 해시로 구분하지만 DB 차원의 동시성 제어를 보장하지 않는다.
- `funding.opening_debt`, `funding.schedule`: 최초 부채와 월별 `member_other_receipts`, `equity_injection`, `debt_draw`, `principal_repayment`, `interest_paid`, `fees_paid`, `equity_distribution`을 명시 입력. 각 금액은 `{value, status, source_ref 또는 note}`. 누락은 Unknown이며 0원으로 보충하지 않는다.
- `config.schema_version=dev1-c1-bridge-1`, `assumption_note` 필수. `receipt_scope`는 일반분양만 또는 일반분양+상가를 명시한다. 후자의 상가 수입은 C1 실험의 FAR 면적×단가 가정이며 실제 매각면적·상품 계약이 아니다.
- `config.construction_pricing`: `c1_selected_area_times_rate` 또는 `explicit_document_total`. 후자는 `construction_total` 근거 봉투가 필수다. `construction_vat_basis`는 included/excluded를 명시한다. VAT·세금 금액을 자동 추정하지 않는다.
- 수납/지급 월·가중치는 C1 scenario에서 받는다. 합계 1 및 원화 합계 보존. 금융 일정은 같은 월 순서여야 하며 DEV1 원장은 연속 월만 허용한다. 월을 생략하면 오류로 거부한다.

출력은 C1 수량, 평가 금액, 원장 입력/결과, Plan·Scenario·원본 버전 및 해시를 포함한다. 원본 입력은 수정하지 않는다. 합성 조달 입력을 실제 금융조건으로 승격하지 않는다.

## 재현 및 검증

저장소 루트에서 `python -m tools.replay_dev1`.

- C1 원본 테스트 46개, C1의 독립 정수 산술 비교 24건.
- DEV1·수집기 테스트 33개: 기존 24개와 실제 C1 연결 9개. 이는 V1 독립 담당자의 검증 완료를 의미하지 않는다.
- 합성 A/B: 수입 700/760억원, 공사비 580/618억원, 첫 달 현금 -220/-233억원, 마지막 달 120/142억원. 숫자는 손으로 계산 가능한 별도 기대 상수로 대조한다. 전체 프로젝트 이익 또는 고척 실사업 값이 아니다.
- 고척 C1 33개 가격행과 로컬 데이터의 유형·호수·가격 다중집합 일치, 576세대·584,993,500,000원 일치. 동일 공고의 두 전사본 대조이지 서로 독립된 원천 증거는 아니다.
- 고척 실제 입력 경로는 초기 잔액·공사비 일정·실제 수납과 금융조건 미확인으로 계속 차단한다. 비용 총액의 문서 관측과 실제 월별 현금 지급을 구분한다.
- 별도로 기존의 가정 기반 제한 범위 민감도 5개를 재실행한다. 수납/공사비만 포함하며 실제 PF 전체를 검증하지 않는다.

CI는 원본 C1 테스트와 DEV1 테스트·오프라인 재현을 실행한다. 실 API 호출은 하지 않는다. 공공 API 원본·개인 인증자료·대용량 원천 문서는 Git에 포함하지 않는다. 공개자료에서 정리한 표와 출처만 포함한다.

## 남은 Gate

X1 공유 계약 채택, DEV2 UI/API/DB 소비, V1 독립 기준표 검증, 전체 수입·비용·세금·권리 범위 정의가 남아 있다. 실제 사업자료는 `data/required_inputs.json`을 참조한다. DEV1 Done은 계속 false다.
