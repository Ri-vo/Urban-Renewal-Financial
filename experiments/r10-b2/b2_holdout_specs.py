"""holdout 대상(holdout_registry.json). 규칙은 b2_specs.py의 고정 상수만 쓴다(새 규칙 없음, freeze_log step 4 해시).

대상(파일·기준일·필드)만 정한다. 이 파일을 만든 뒤 추출기를 한 번 돌린 결과를 validation_results.json의 holdout으로 보고한다.
"""
from b2_specs import DI_LENDERS, ESC, YJ5

DI_SUM = {'method': 'lender_sum', 'names': DI_LENDERS, 'which': 'current'}
DI_MAT = {'method': 'lender_row', 'names': DI_LENDERS, 'row_name': '청운신용협동조합', 'field': 'maturity'}
DI_RATE = {'method': 'lender_row', 'names': DI_LENDERS, 'row_name': '청운신용협동조합', 'field': 'rate'}

HOLDOUT_SPECS = []
for doc, as_of in (('20250814002480.xml', '2025-06-30'), ('20260814000770.xml', '2026-06-30')):
    HOLDOUT_SPECS += [('B2-05', 'DI-BRIDGE', 'lender_table_sum', as_of, doc, DI_SUM, 'holdout'),
                      ('B2-05', 'DI-BRIDGE', 'maturity_date', as_of, doc, DI_MAT, 'holdout'),
                      ('B2-05', 'DI-BRIDGE', 'interest_rate', as_of, doc, DI_RATE, 'holdout')]
for doc, as_of in (('20240814001586.xml', '2024-06-30'), ('20250515001627.xml', '2025-03-31')):
    HOLDOUT_SPECS += [('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', as_of, doc, {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'holdout'),
                      ('B2-06', 'YJ5-BRIDGE', 'maturity_date', as_of, doc, {'row': YJ5, 'method': 'maturity'}, 'holdout'),
                      ('B2-06', 'YJ5-BRIDGE', 'guarantee_limit', as_of, doc, {'row': YJ5, 'method': 'limit'}, 'holdout')]
for doc, as_of in (('20260319001104.xml', '2025-12-31'), ('20260513000857.xml', '2026-03-31')):
    HOLDOUT_SPECS += [('B2-08', 'ESC-BRIDGE2', 'outstanding_amount', as_of, doc, {'row': ESC, 'method': 'balance', 'which': 'current'}, 'holdout'),
                      ('B2-08', 'ESC-BRIDGE2', 'loan_period', as_of, doc, {'row': ESC, 'method': 'period_range'}, 'holdout'),
                      ('B2-08', 'ESC-BRIDGE2', 'guarantee_limit', as_of, doc, {'row': ESC, 'method': 'number_after', 'keyword': '연대보증'}, 'holdout')]
