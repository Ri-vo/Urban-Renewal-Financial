"""holdout v2 손 정답 조각(part_*.csv, 저장소 밖)을 합쳐 expected_holdout_v2.csv 를 만든다. 값은 바꾸지 않고 exp_id 만 붙인다.
규칙 작성자는 값을 출력하지 않는다(형식 점검과 개수만).

  py -3.14 -I -X utf8 a_answers_v2_merge.py <part 폴더>
"""
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLS = ['exp_id', 'split', 'family', 'doc_id', 'source_file', 'match_on', 'field', 'value', 'value_type', 'unit',
        'as_of_date', 'line', 'origin', 'note']
FIELDS = {'A_guarantor_pf': {'borrower', 'enhancement', 'guarantee_limit', 'guaranteed_amount', 'loan_balance', 'loan_period',
                             'abs_maturity', 'loan_type', 'completion_amount', 'lender_type'},
          'B_borrower_loans': {'lender', 'outstanding_current', 'outstanding_prior', 'interest_rate'}}


def main(folder):
    reg = json.loads((HERE / 'holdout_registry_v2.json').read_text(encoding='utf-8'))
    docs = {f['rcept_no']: f for f in reg['filings'] if f['rcept_no']}
    rows, parts = [], {}
    for p in sorted(Path(folder).glob('part_*.csv')):
        with open(p, encoding='utf-8-sig', newline='') as fh:
            rd = csv.DictReader(fh)
            assert rd.fieldnames == COLS, (p.name, rd.fieldnames)
            got = list(rd)
        parts[p.name] = {'rows': len(got), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
        rows.extend(got)
    problems = Counter()
    for r in rows:
        if r['doc_id'] not in docs:
            problems['doc_not_registered'] += 1
        elif docs[r['doc_id']]['family'] != r['family']:
            problems['family_mismatch'] += 1
        if r['field'] not in FIELDS.get(r['family'], ()):
            problems['unknown_field'] += 1
        if r['family'] == 'A_guarantor_pf' and not r['match_on'].startswith('row:'):
            problems['A_match_on'] += 1
        if r['family'] == 'B_borrower_loans' and not (r['match_on'].startswith('L') and r['match_on'][1:].isdigit()):
            problems['B_match_on'] += 1
        if not r['line'].isdigit():
            problems['line_not_int'] += 1
        if r['value_type'] == 'int' and r['value'].strip():
            try:
                int(r['value'])
            except ValueError:
                problems['int_not_int'] += 1
        if not r['source_file'].startswith(r['doc_id']):
            problems['source_file'] += 1
    keyfield = Counter((r['doc_id'], r['match_on'], r['field']) for r in rows)
    for i, r in enumerate(rows, 1):
        r['exp_id'] = f'V{i:04d}'
        r['split'] = 'holdout_v2'
    out = HERE / 'expected_holdout_v2.csv'
    with open(out, 'w', encoding='utf-8', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=COLS, lineterminator='\n')
        wr.writeheader()
        wr.writerows(rows)
    print('parts', parts)
    print('rows', len(rows), 'problems', dict(problems))
    print('per doc', dict(Counter(r['doc_id'] for r in rows)))
    print('per family/field', dict(Counter((r['family'][:1], r['field']) for r in rows)))
    print('records(A borrower rows)', sum(1 for r in rows if r['field'] == 'borrower'), 'B lender rows',
          sum(1 for r in rows if r['field'] == 'lender'))
    print('repeated key+field (같은 키 레코드 여럿)', sum(1 for v in keyfield.values() if v > 1))
    print('empty values', sum(1 for r in rows if not r['value'].strip()), 'units', dict(Counter(r['unit'] for r in rows)),
          'as_of', dict(Counter(r['as_of_date'] for r in rows)))
    print('sha256', hashlib.sha256(out.read_bytes()).hexdigest())


if __name__ == '__main__':
    main(sys.argv[1])
