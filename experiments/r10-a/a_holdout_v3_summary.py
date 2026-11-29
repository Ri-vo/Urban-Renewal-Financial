"""holdout_v3_first_run.json 을 다시 세어 보고서용 표를 출력한다(파일만 읽는다. 파서를 다시 돌리지 않는다). 11-29.

  py -3.14 -I -X utf8 a_holdout_v3_summary.py [--fails]
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIRST = HERE / 'holdout_v3_first_run.json'
EXPECTED = HERE / 'expected_holdout_v3.csv'
REG = HERE / 'holdout_registry_v3.json'
MAIN = {'A_guarantor_pf': {'borrower', 'enhancement', 'guarantee_limit', 'guaranteed_amount', 'loan_balance', 'loan_period',
                           'abs_maturity', 'loan_type', 'completion_amount', 'lender_type'},
        'B_borrower_loans': {'lender', 'outstanding_current', 'outstanding_prior', 'interest_rate'}}
ST = ('ok', 'blocked', 'wrong_auto', 'wrong_blocked', 'row_not_found', 'parse_error')


def count(rs):
    c = Counter(r['status'] for r in rs)
    n = len(rs)
    return {**{k: c.get(k, 0) for k in ST}, 'n': n, 'acc': round(c.get('ok', 0) / n, 4) if n else 'not_measured'}


def fmt(name, s):
    return f"| {name} | {s['ok']}/{s['n']} | {s['acc']} | {s['wrong_auto']} | {s['blocked']} | {s['wrong_blocked']} | {s['row_not_found']} |"


def main(show_fails):
    run = json.loads(FIRST.read_text(encoding='utf-8'))
    exp = {r['exp_id']: r for r in csv.DictReader(open(EXPECTED, encoding='utf-8', newline=''))}
    reg = {f['rcept_no']: f for f in json.loads(REG.read_text(encoding='utf-8'))['filings'] if f['rcept_no']}
    head = '| 구분 | 정확 일치/분모 | 정확도 | 틀린 값 자동 사용 | 차단 | 차단된 틀린 값 | 행 못 찾음 |\n|---|---|---|---|---|---|---|'
    print('## 조합별(주 분모 / v3 전용)')
    print(head)
    for k, v in run['combos'].items():
        res = v['results']
        print(fmt(k + ' 주', count([r for r in res if r['field'] in MAIN[r['family']]])))
        print(fmt(k + ' v3전용', count([r for r in res if r['field'] not in MAIN[r['family']]])))
    res = run['combos'][run['official']]['results']
    main_rs = [r for r in res if r['field'] in MAIN[r['family']]]
    print('\n## 공식(v3+eval_v3) 주 분모 공시별')
    print(head)
    per = defaultdict(list)
    for r in main_rs:
        per[r['doc_id']].append(r)
    for rc, f in reg.items():
        s = count(per.get(rc, []))
        print(fmt(f"{f['holdout_id']} {f['filer']} {rc}", s))
    accs = [count(v)['acc'] for v in per.values()]
    big = max(per, key=lambda d: len(per[d]))
    print('공시별 단순 평균', round(sum(accs) / len(accs), 4), '(정답 있는 공시', len(accs), '건)')
    print(fmt(f'가장 큰 공시({big}) 제외', count([r for r in main_rs if r['doc_id'] != big])))
    nonempty = [r for r in main_rs if exp[r['exp_id']]['value'].strip()]
    print('빈 정답 행', len(main_rs) - len(nonempty))
    print(fmt('빈 정답 제외', count(nonempty)))
    print('\n## 공식 주 분모 필드별')
    print(head)
    byf = defaultdict(list)
    for r in main_rs:
        byf[(r['family'][:1], r['field'])].append(r)
    for k in sorted(byf):
        print(fmt(f'{k[0]} {k[1]}', count(byf[k])))
    print('\n## 공식 v3 전용 필드')
    print(head)
    byf = defaultdict(list)
    for r in res:
        if r['field'] not in MAIN[r['family']]:
            byf[(r['doc_id'], r['field'])].append(r)
    for k in sorted(byf):
        print(fmt(f'{k[0]} {k[1]}', count(byf[k])))
    print('\n## 자동 사용 레코드(정답 대조 없음 포함, v3)')
    for src, m in run['parsed']['v3']['docs'].items():
        sp = run['parsed']['v3']['spurious'].get(src, {})
        print(src, 'answer_rows', m.get('answer_rows'), 'records', m.get('records'), 'auto', m.get('auto_use'),
              'autoA_cur', m.get('auto_use_current_A'), 'spurious', sp, 'block', m.get('block_reasons'),
              'unparsed', m.get('unparsed'), 'error', 'error' in m)
    if show_fails:
        print('\n## 공식 실패 행(주+v3 전용)')
        for r in res:
            if r['status'] != 'ok':
                e = exp[r['exp_id']]
                print(r['exp_id'], r['doc_id'], r['field'], r['status'], 'exp_line', e['line'], 'exp', repr(e['value']),
                      'got', repr(r.get('got')), 'got_line', r.get('line'), 'auto', r.get('auto_use'), 'block',
                      r.get('block'), e['match_on'][:40], e['note'][:40])


if __name__ == '__main__':
    main('--fails' in sys.argv)
