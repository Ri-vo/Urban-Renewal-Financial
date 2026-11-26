"""앞 작업의 손 정답 → R10-A dev 정답(expected_dev_import.csv). 결정적, 원문 불필요.

R10-A에서는 아래 공시가 모두 dev다(앞 작업이 열었고, R10-A 규칙도 이 공시들의 실패를 보고 만든다).
- C3 holdout H001~H186: 대우건설 2026.09 표준 표(31열 × 6필드). 행 대응 = 채무자|대출기간.
- C4 holdout H001~H040: 코오롱글로벌 2026.09 표준 표(8열 × 5필드).
- C3 dev E·C4 dev F 중 표준 표에서 나온 필드(C3·C4 GENERIC_FIELD·BORROWER_HINT 범위): 행 대응 = 차주 힌트 + 줄.
- C1·C2 차입금 표(대주·잔액·금리; dev E와 holdout H): 행 대응 = 줄 번호.
정답 값은 바꾸지 않고 필드 이름만 R10-A 이름으로 옮긴다(옮긴 표: FIELD_A·FIELD_B).

  py -3.14 -I -X utf8 a_answers_import.py
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
COLUMNS = ['exp_id', 'split', 'family', 'doc_id', 'source_file', 'match_on', 'field', 'value', 'value_type', 'unit',
           'as_of_date', 'line', 'origin', 'note']

FIELD_A = {'enhancement': 'enhancement', 'limit': 'guarantee_limit', 'guaranteed': 'guaranteed_amount',
           'balance': 'loan_balance', 'maturity': 'abs_maturity', 'completion_amount': 'completion_amount',
           'loan_type': 'loan_type', 'abs_maturity': 'abs_maturity', 'early_redemption': 'early_redemption',
           'lender_type': 'lender_type', 'loan_period': 'loan_period', 'guarantee_limit': 'guarantee_limit',
           'guaranteed_amount': 'guaranteed_amount', 'loan_balance': 'loan_balance',
           'enhancement_type': 'enhancement'}
FIELD_B = {'borrowing_row_lender': 'lender', 'interest_rate': 'interest_rate'}


def _read(path):
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def _hints(task):
    sys.path.insert(0, str(EXP / task))
    mod = __import__({'r10-c3': 'c3_specs', 'r10-c4': 'c4_specs'}[task])
    sys.path.pop(0)
    return mod.BORROWER_HINT, mod.GENERIC_FIELD


def rows_a():
    out = []
    for task, prefix in (('r10-c3', 'C3'), ('r10-c4', 'C4')):
        hint, generic = _hints(task)
        for r in _read(EXP / task / 'expected_values.csv'):
            src = r['source_file']
            base = {'split': 'dev', 'family': 'A_guarantor_pf', 'doc_id': src[5:19] if src.startswith('kind_') else src[:14],
                    'source_file': src, 'value': r['value'], 'value_type': r['value_type'], 'unit': r['unit'],
                    'as_of_date': r['as_of_date'], 'line': r['line'], 'note': r['note']}
            if r['exp_id'].startswith('H'):
                base.update({'match_on': 'row:' + r['row_key'], 'field': FIELD_A[r['field']],
                             'origin': f'{task}/expected_values.csv#{r["exp_id"]}(holdout 손 정답)'})
            elif r['field'] in generic and r['field'] in FIELD_A and r['facility_id'] in hint:
                base.update({'match_on': f'hint:{hint[r["facility_id"]]}|L{r["line"]}', 'field': FIELD_A[r['field']],
                             'origin': f'{task}/expected_values.csv#{r["exp_id"]}(dev 손 정답)'})
            else:
                continue
            if base['doc_id'][8] in '89':
                # 접수번호 9번째 자리 8·9 = 거래소 수시공시(유가·코스닥)(채무보증결정 등 단일 키-값 표). R10-A 표 파서 범위 밖 계열
                base['family'] = 'C_single_disclosure'
            out.append(base)
    return out


def rows_b():
    out = []
    for task in ('r10-c1', 'r10-c2'):
        rows = [r for r in _read(EXP / task / 'expected_values.csv') if r['source_file'].endswith('_00760.xml')]
        fy_end = {}
        for r in rows:
            fy_end[r['source_file']] = max(fy_end.get(r['source_file'], ''), r['as_of_date'])
        for r in rows:
            if not r['lender'] or r['field'] not in ('borrowing_row_lender', 'outstanding_amount', 'interest_rate'):
                continue
            if r['field'] == 'outstanding_amount':
                field = 'outstanding_current' if r['as_of_date'] == fy_end[r['source_file']] else 'outstanding_prior'
                vtype = 'int'
            else:
                field = FIELD_B[r['field']]
                vtype = 'rate' if field == 'interest_rate' else 'text'
            line = r['locator'].lstrip('L')
            if not line.isdigit():
                continue
            out.append({'split': 'dev', 'family': 'B_borrower_loans', 'doc_id': r['source_file'][:14],
                        'source_file': r['source_file'], 'match_on': f'L{line}', 'field': field,
                        'value': r['expected_value'], 'value_type': vtype, 'unit': r['unit'],
                        'as_of_date': r['as_of_date'], 'line': line,
                        'origin': f'{task}/expected_values.csv#{r["exp_id"]}({r["split"]} 손 정답)', 'note': r['note']})
    return out


def build(path=HERE / 'expected_dev_import.csv'):
    rows = rows_a() + rows_b()
    for i, r in enumerate(rows, 1):
        r['exp_id'] = f'D{i:04d}'
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    return rows


if __name__ == '__main__':
    rows = build()
    from collections import Counter
    print(len(rows), Counter((r['family'], r['doc_id']) for r in rows))
