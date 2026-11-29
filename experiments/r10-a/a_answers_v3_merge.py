"""holdout v3 손 정답 조각(part_*.csv, 저장소 밖 r10a_h3_raw/answers_v3)을 합쳐 expected_holdout_v3.csv 를 만든다. 11-29.
값은 바꾸지 않는다. exp_id·split·match_on 만 붙이고, 조각의 rec 칸은 match_on 을 만든 뒤 버린다(열 형식은 v2 와 같다).

match_on(a_criteria_v3.json transcription_rules_v3.match_on, 기준 문장대로 따로 구현 — 파서 코드를 쓰지 않는다)
- A: 'row:' + 같은 rec 의 borrower 값에서 공백·'(주)'·'㈜'·'주식회사' 를 지운 것 + '|' + 같은 rec 의 loan_period 값에서 공백을 지운 것
  (loan_period 행이 없거나 비었으면 빈 문자열).
- B: 'L' + 레코드 행 줄 번호. 같은 rec 의 금액 행(outstanding_current, 없으면 outstanding_prior)의 줄 번호. 금액 행이 없으면
  그 rec 행들에서 가장 많은 줄 번호(같으면 작은 것). 병합 칸(차입처·이자율)은 앞 줄에 있을 수 있어 금액 줄을 레코드 줄로 본다.

기계 점검(파서 출력을 보지 않는다): 형식·등록·필드 이름·value_type, rec 묶음(레코드마다 borrower/lender 1행),
값 글자가 line 줄 텍스트에 있는지(int 는 쉼표 표기·괄호 음수도 본다). 문제 행은 exp_id·줄 번호·종류만 출력한다.

  py -3.14 -I -X utf8 a_answers_v3_merge.py [--check-only]
"""
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from a_h3_env import H3_RAW, LINES  # noqa: E402

PARTS = H3_RAW / 'answers_v3'
OUT = HERE / 'expected_holdout_v3.csv'
COLS = ['exp_id', 'split', 'family', 'doc_id', 'source_file', 'match_on', 'field', 'value', 'value_type', 'unit',
        'as_of_date', 'line', 'origin', 'note']
MAIN = {'A_guarantor_pf': {'borrower': 'text', 'enhancement': 'text', 'guarantee_limit': 'int', 'guaranteed_amount': 'int',
                           'loan_balance': 'int', 'loan_period': 'text', 'abs_maturity': 'text', 'loan_type': 'text',
                           'completion_amount': 'int', 'lender_type': 'text'},
        'B_borrower_loans': {'lender': 'text', 'outstanding_current': 'int', 'outstanding_prior': 'int', 'interest_rate': 'rate'}}
V3_ONLY = {'A_guarantor_pf': {'loan_maturity': 'date', 'completion_guarantee_limit': 'int'},
           'B_borrower_loans': {'loan_maturity': 'date', 'commitment_amount': 'int'}}


def norm_borrower(text):
    t = re.sub(r'\s+', '', text or '')
    for tok in ('(주)', '㈜', '주식회사'):
        t = t.replace(tok, '')
    return t


def line_text(source_file, line, cache={}):
    if source_file not in cache:
        path = LINES / (source_file + '.lines.txt')
        cache[source_file] = {} if not path.exists() else {
            int(x.split('\t', 1)[0][1:]): (x.split('\t', 1)[1] if '\t' in x else '')
            for x in path.read_text(encoding='utf-8').splitlines() if x.startswith('L')}
    return cache[source_file].get(line)


def value_on_line(row):
    text = line_text(row['source_file'], int(row['line']))
    if text is None:
        return 'line_missing'
    v = row['value'].strip()
    if not v:
        return None
    if row['value_type'] == 'int':
        n = int(v)
        forms = {v, f'{n:,}', f'({abs(n):,})', f'({abs(n)})', f'-{abs(n):,}', f'△{abs(n):,}'}
        cells = [c.strip() for c in text.split('|')]
        return None if any(c in forms for c in cells) else 'int_not_in_line'
    return None if re.sub(r'\s+', '', v) in re.sub(r'\s+', '', text) else 'text_not_in_line'


def load_parts():
    rows, parts = [], {}
    for p in sorted(PARTS.glob('part_*.csv')):
        with open(p, encoding='utf-8-sig', newline='') as fh:
            rd = csv.DictReader(fh)
            assert rd.fieldnames == COLS + ['rec'], (p.name, rd.fieldnames)
            got = list(rd)
        parts[p.name] = {'rows': len(got), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
        for r in got:
            r['_part'] = p.name
        rows.extend(got)
    return rows, parts


def main(check_only=False):
    reg = json.loads((HERE / 'holdout_registry_v3.json').read_text(encoding='utf-8'))
    docs = {f['rcept_no']: f for f in reg['filings'] if f['rcept_no']}
    rows, parts = load_parts()
    problems, detail = Counter(), []
    recs = defaultdict(list)
    for i, r in enumerate(rows):
        r['_i'] = i
        recs[(r['doc_id'], r['rec'])].append(r)
        fam = r['family']
        if r['doc_id'] not in docs:
            problems['doc_not_registered'] += 1
        elif docs[r['doc_id']]['family'] != fam:
            problems['family_mismatch'] += 1
        want = {**MAIN.get(fam, {}), **V3_ONLY.get(fam, {})}.get(r['field'])
        if want is None:
            problems['unknown_field'] += 1
            detail.append((i, r['line'], 'unknown_field'))
        elif want != r['value_type']:
            problems['value_type'] += 1
            detail.append((i, r['line'], 'value_type'))
        if not r['line'].isdigit():
            problems['line_not_int'] += 1
            continue
        if r['value_type'] == 'int' and r['value'].strip():
            try:
                int(r['value'])
            except ValueError:
                problems['int_not_int'] += 1
                detail.append((i, r['line'], 'int_not_int'))
                continue
        if not r['source_file'].startswith(r['doc_id']) or not (LINES / (r['source_file'] + '.lines.txt')).exists():
            problems['source_file'] += 1
            continue
        bad = value_on_line(r)
        if bad:
            problems[bad] += 1
            detail.append((i, r['line'], bad))
    for (doc, rec), rs in recs.items():
        fam = rs[0]['family']
        key_field = 'borrower' if fam == 'A_guarantor_pf' else 'lender'
        keyrows = [x for x in rs if x['field'] == key_field]
        dup = [f for f, c in Counter(x['field'] for x in rs).items() if c > 1]
        if len(keyrows) != 1 or dup:
            problems['rec_shape'] += 1
            detail.append((rs[0]['_i'], rs[0]['line'], f'rec_shape:{doc}:{rec}'))
            continue
        if fam == 'A_guarantor_pf':
            per = [x for x in rs if x['field'] == 'loan_period']
            mo = 'row:' + norm_borrower(keyrows[0]['value']) + '|' + (re.sub(r'\s+', '', per[0]['value']) if per else '')
        else:
            amt = [int(x['line']) for f in ('outstanding_current', 'outstanding_prior') for x in rs
                   if x['field'] == f and x['line'].isdigit()]
            ls = Counter(int(x['line']) for x in rs if x['line'].isdigit())
            mo = 'L' + str(amt[0]) if amt else ('L' + str(min(ls, key=lambda k: (-ls[k], k))) if ls else '')
            if not ls:
                problems['B_no_line'] += 1
        for x in rs:
            x['match_on'] = mo
    print('parts', parts)
    print('rows', len(rows), 'records', len(recs), 'problems', dict(problems))
    for i, line, kind in detail:
        print(' problem row', i, rows[i]['_part'], rows[i]['doc_id'], 'L' + str(line), rows[i]['field'], kind)
    if check_only:
        return
    for n, r in enumerate(rows, 1):
        r['exp_id'] = f'W{n:04d}'
        r['split'] = 'holdout_v3'
    with open(OUT, 'w', encoding='utf-8', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=COLS, lineterminator='\n', extrasaction='ignore')
        wr.writeheader()
        wr.writerows(rows)
    keyfield = Counter((r['doc_id'], r['match_on'], r['field']) for r in rows)
    print('per doc', dict(Counter(r['doc_id'] for r in rows)))
    print('per family/field', dict(Counter((r['family'][:1], r['field']) for r in rows)))
    print('main rows', sum(1 for r in rows if r['field'] in MAIN[r['family']]),
          'v3_only rows', sum(1 for r in rows if r['field'] in V3_ONLY[r['family']]))
    print('repeated key+field (같은 키 레코드 여럿)', sum(1 for v in keyfield.values() if v > 1))
    print('empty values', sum(1 for r in rows if not r['value'].strip()), 'units', dict(Counter(r['unit'] for r in rows)),
          'as_of', dict(Counter(r['as_of_date'] for r in rows)))
    print('sha256(raw bytes)', hashlib.sha256(OUT.read_bytes()).hexdigest())


if __name__ == '__main__':
    main('--check-only' in sys.argv)
