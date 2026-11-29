"""정답 대조 두 번째 판(v2). 첫 판 a_eval.py 를 복사해 a_criteria_v2.json 의 두 가지만 바꿨다:
(1) abs_maturity·date 에서 양쪽 다 숫자가 없으면 글자 비교, (2) 같은 키 후보가 여럿이면 정답 줄 번호와 같은 줄의 레코드를 먼저 고른다.

첫 판 설명: 정답 대조(dev·holdout). 결과 분류는 a_criteria.json scoring.outcomes 그대로: ok / blocked / wrong_auto / wrong_blocked / row_not_found.
정답표는 비교할 때만 읽는다(파서는 정답을 모른다)."""
import csv
import re
from collections import Counter, defaultdict

from a_parse_v2 import match_on, norm_name, squash

A_FIELDS = {'borrower', 'enhancement', 'guarantee_limit', 'guaranteed_amount', 'loan_balance', 'loan_period',
            'abs_maturity', 'loan_type', 'completion_amount', 'lender_type', 'early_redemption'}
B_FIELDS = {'lender', 'outstanding_current', 'outstanding_prior', 'interest_rate'}


def read_rows(path):
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def _digits(text):
    return re.sub(r'[^0-9]', '', text or '')


def same(expected, got, vtype, field, raw_text=None):
    """정답(문자열) vs 파서 값. 빈 정답은 None/빈 값과 같다."""
    exp = (expected or '').strip()
    if exp == '':
        return got in (None, '')
    if got is None:
        return False
    if vtype == 'int':
        try:
            return int(exp.replace(',', '')) == int(got)
        except ValueError:
            return False
    if vtype == 'rate':
        try:
            return float(exp) == float(got)
        except ValueError:
            return False
    if vtype == 'presence':
        return exp == got
    if vtype == 'date' or field == 'abs_maturity':
        if _digits(exp) == '' and _digits(str(got)) == '':  # v2: '기재사항없음' 같은 글자끼리는 글자 비교
            return squash(exp) == squash(str(got))
        return _digits(exp) == _digits(str(got)) and _digits(exp) != ''
    if field == 'early_redemption':
        # 앞 작업 dev 정답은 조항 원문(text). 파서는 present/none 과 원문을 함께 들고 있다 → 원문 앞부분 일치로 본다
        return squash(raw_text or '').replace(',', '').startswith(squash(exp).replace(',', ''))
    return squash(exp).replace(',', '') == squash(str(got)).replace(',', '')


def _outcome(rec, ok):
    if rec['auto_use']:
        return 'ok' if ok else 'wrong_auto'
    return 'blocked' if ok else 'wrong_blocked'


def score_document(expected, parsed_out):
    """한 공시의 정답 행들 vs 파서 출력 → 정답 행별 결과."""
    recs = parsed_out['records']
    a_cur = defaultdict(list)
    for rec in recs:
        if rec['family'] == 'A_guarantor_pf' and rec.get('period') == 'current':
            a_cur[match_on(rec['fields'].get('borrower'), rec['fields'].get('loan_period'))].append(rec)
    b_by_line = defaultdict(list)
    for rec in recs:
        if rec['family'] == 'B_borrower_loans':
            b_by_line[rec['line']].append(rec)
    order = Counter()
    line_order = Counter()
    out = []
    for row in expected:
        res = {'exp_id': row['exp_id'], 'field': row['field'], 'family': row['family'], 'match_on': row['match_on']}
        if row['family'] == 'C_single_disclosure':
            res['status'] = 'unsupported_family'
            out.append(res)
            continue
        rec = None
        mo = row['match_on']
        if mo.startswith('row:'):
            idx = order[(mo, row['field'])]
            order[(mo, row['field'])] += 1
            cands = a_cur.get(mo, [])
            rec = cands[idx] if idx < len(cands) else None
            # v2: 정답 줄 번호와 같은 줄에 그 필드가 있는 후보를 먼저(연결·별도·다른 장 표의 같은 키)
            exp_line = int(row['line']) if (row.get('line') or '').isdigit() else None
            on_line = [c for c in cands if exp_line is not None and c['field_lines'].get(row['field']) == exp_line]
            if on_line:
                k = line_order[(mo, row['field'], exp_line)]
                line_order[(mo, row['field'], exp_line)] += 1
                rec = on_line[k] if k < len(on_line) else rec
        elif mo.startswith('hint:'):
            hint, line = mo[5:].rsplit('|L', 1)
            line = int(line)
            cands = [r for r in recs if r['family'] == 'A_guarantor_pf' and hint in norm_name(r['fields'].get('borrower'))
                     and (r['field_lines'].get(row['field']) == line or r.get('line') == line)]
            rec = cands[0] if cands else None
        elif mo.startswith('L'):
            cands = b_by_line.get(int(mo[1:]), [])
            rec = cands[0] if cands else None
        if rec is None:
            res['status'] = 'row_not_found'
            out.append(res)
            continue
        field = row['field']
        if field not in rec['values']:
            res.update({'status': 'blocked' if not rec['auto_use'] else 'field_not_emitted', 'sub': 'field_not_emitted',
                        'auto_use': rec['auto_use'], 'line': rec.get('line')})
            if res['status'] == 'field_not_emitted':
                res['status'] = 'blocked'
            out.append(res)
            continue
        got = rec['values'][field]
        ok = same(row['value'], got, row['value_type'], field, rec['fields'].get(field))
        res.update({'status': _outcome(rec, ok), 'got': got, 'expected': row['value'], 'auto_use': rec['auto_use'],
                    'block': rec.get('block'), 'line': rec['field_lines'].get(field, rec.get('line')),
                    'layout': rec.get('layout')})
        if not ok and (row['value'] or '').strip() == '0' and got is None and (rec['fields'].get(field) or '').strip() == '-':
            res['sub'] = 'dash_zero_convention'  # 앞 작업 정답은 '-'를 0으로 적었다(R10-A 기준은 null)
        out.append(res)
    return out


def summarize(results):
    scored = [r for r in results if r['status'] != 'unsupported_family']
    c = Counter(r['status'] for r in scored)
    n = len(scored)
    return {'n': n, 'ok': c.get('ok', 0), 'blocked': c.get('blocked', 0), 'wrong_auto': c.get('wrong_auto', 0),
            'wrong_blocked': c.get('wrong_blocked', 0), 'row_not_found': c.get('row_not_found', 0),
            'accuracy': round(c.get('ok', 0) / n, 4) if n else 'not_measured',
            'unsupported_family_rows': sum(1 for r in results if r['status'] == 'unsupported_family'),
            'dash_zero_convention': sum(1 for r in results if r.get('sub') == 'dash_zero_convention')}


def spurious(expected, parsed_out):
    """정답 행에 없는 당기 auto_use 레코드(A)·줄(B). 같은 키 반복(연결·별도 중복 등)과 새 키를 나눠 센다."""
    keys = Counter(r['match_on'] for r in expected if r['match_on'].startswith('row:') and r['field'] == 'borrower')
    keys_any = {r['match_on'] for r in expected}
    seen = Counter()
    new_cnt = dup = 0
    for rec in parsed_out['records']:
        if not rec['auto_use']:
            continue
        if rec['family'] == 'A_guarantor_pf' and rec.get('period') == 'current':
            k = match_on(rec['fields'].get('borrower'), rec['fields'].get('loan_period'))
            seen[k] += 1
            if k not in keys_any:
                new_cnt += 1
            elif seen[k] > max(keys.get(k, 1), 1):
                dup += 1
        elif rec['family'] == 'B_borrower_loans' and f"L{rec['line']}" not in keys_any:
            new_cnt += 1
    return {'auto_records_with_new_key': new_cnt, 'auto_records_duplicate_key': dup}
