# 월별 현금흐름 계산 계약 v0.1

원 단위 정수, 월별 연속 기간. 각 입력은 value/status/source_ref 또는 가정 note를 함께 보관합니다.
출력은 입력 스냅샷과 모델 버전을 포함합니다. 실제 사업의 미확보 입력은 계산을 차단합니다.

| 입력 | 의미 |
| --- | --- |
| opening_cash / opening_debt | 분석 시작 전 현금·사업비 차입 잔액 |
| sale_receipts | 해당 월 일반분양 현금수납 |
| member_other_receipts | 조합원·기타 현금수납. 상세항목 확장은 후속 |
| project_payments | 금융이자·금융수수료·상환을 제외한 사업지급 |
| equity_injection / equity_distribution | 자기자본 투입 / 투자자 회수 |
| debt_draw / principal_repayment | 사업비 차입실행 / 원금상환 |
| interest_paid / fees_paid | 해당 월 실제 또는 가정 이자·수수료 지급액 |

월말차입 = 전월말차입 + 차입실행 - 원금상환.
사업CF = 일반분양수납 + 조합원·기타수납 - 비금융사업지급.
조달CF = 자기자본투입 + 차입실행 - 원금상환 - 이자 - 수수료 - 투자자회수.
월말현금 = 전월말현금 + 사업CF + 조달CF.

- 현금 음수를 숨기거나 자동으로 차입하지 않습니다.
- 최대 월말 현금부족은 max(0, -월말현금)의 최댓값이며, 월내 최고 필요자금이나 만기상환부족과는 다릅니다.
- 계산한 사업CF 순합계는 회계손익이나 전체사업 이익이 아닙니다.
- 이자는 입력된 지급액을 합산합니다. 대출 일수·금리·미지급이자·이자자본화를 구현한 엔진이 아닙니다.
- 대출별 트랜치/차주·중도금 개인대출·이주비는 미지원입니다.
- 숫자0은 명시적 입력일 때만 인정하고 결측을0으로 치환하지 않습니다.

## 실행

실제 입력 누락 확인:
`python scripts/run_cashflow.py`

합성 사례:
`python scripts/run_cashflow.py scenarios/synthetic_ledger_test.json --output derived/synthetic_cashflow_result.json`

검증:
`python -m unittest discover -s tests -v`

