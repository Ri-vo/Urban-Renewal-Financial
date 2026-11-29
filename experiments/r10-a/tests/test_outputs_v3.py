"""holdout v3 산출물 계약(원문 없이 동작). 동결 순서·해시, 등록 미사용, 정답 형식, 첫 실행 요약 재계산, 요청 기록."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
MAIN = {'A_guarantor_pf': {'borrower', 'enhancement', 'guarantee_limit', 'guaranteed_amount', 'loan_balance', 'loan_period',
                           'abs_maturity', 'loan_type', 'completion_amount', 'lender_type'},
        'B_borrower_loans': {'lender', 'outstanding_current', 'outstanding_prior', 'interest_rate'}}
V3_ONLY = {'A_guarantor_pf': {'loan_maturity', 'completion_guarantee_limit'},
           'B_borrower_loans': {'loan_maturity', 'commitment_amount'}}


def _json(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'))


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def test_freeze_steps_and_hashes():
    steps = _json('freeze_log_v3.json')['steps']
    assert [s['step'] for s in steps] == [8, 9, 10]
    assert steps[0]['at'] < steps[1]['at'] < steps[2]['at'] < _json('holdout_v3_first_run.json')['run_at']
    for s in steps:
        for name, sha in s['files'].items():
            if name == 'freeze_log_v3.json':
                continue
            assert _digest(HERE / name) == sha, name
    assert 'holdout_registry_v3.json' in steps[0]['files'] and 'expected_holdout_v3.csv' in steps[1]['files']
    assert 'a_parse_v3.py' in steps[2]['files'] and 'a_eval_v3.py' in steps[2]['files']


def test_first_run_matches_frozen_code_and_answers():
    run = _json('holdout_v3_first_run.json')
    step9, step10 = _json('freeze_log_v3.json')['steps'][1:]
    assert run['expected_sha256'] == step9['files']['expected_holdout_v3.csv']
    for name, sha in run['code_sha256'].items():
        if name in step10['files']:
            assert sha == step10['files'][name], name
    assert run['official'] == 'v3+eval_v3'


def test_registry_unseen():
    reg = _json('holdout_registry_v3.json')
    excl = _json('exclusion_list_v3.json')
    old = {f['rcept_no'] for n in ('holdout_registry.json', 'holdout_registry_v2.json') for f in _json(n)['filings']}
    got = [f for f in reg['filings'] if f['rcept_no']]
    assert reg['raw_opened_before_registration'] is False and reg['receipt_clash_with_exclusion'] == []
    for f in got:
        assert f['rcept_no'] not in excl['receipts'] and f['rcept_no'] not in old
        assert f['corp_code'] not in excl['excluded_corp_codes']
    assert len(got) == 12 and len(reg['filings']) == 13


def test_expected_format():
    with open(HERE / 'expected_holdout_v3.csv', encoding='utf-8', newline='') as fh:
        rows = list(csv.DictReader(fh))
    reg = {f['rcept_no']: f['family'] for f in _json('holdout_registry_v3.json')['filings'] if f['rcept_no']}
    v2cols = open(HERE / 'expected_holdout_v2.csv', encoding='utf-8').readline().strip()
    assert open(HERE / 'expected_holdout_v3.csv', encoding='utf-8').readline().strip() == v2cols
    assert len({r['exp_id'] for r in rows}) == len(rows) == 609
    for r in rows:
        assert reg[r['doc_id']] == r['family'] and r['split'] == 'holdout_v3' and r['line'].isdigit()
        assert r['field'] in MAIN[r['family']] | V3_ONLY[r['family']]
        assert r['match_on'].startswith('row:' if r['family'] == 'A_guarantor_pf' else 'L')
    assert sum(1 for r in rows if r['field'] in MAIN[r['family']]) == 575


def test_first_run_summary_recount():
    run = _json('holdout_v3_first_run.json')
    for name, combo in run['combos'].items():
        res = combo['results']
        main = [r for r in res if r['field'] in MAIN[r['family']]]
        c = Counter(r['status'] for r in main)
        tot = combo['main']['total']
        assert tot['n'] == len(main) == 575, name
        for k in ('ok', 'blocked', 'wrong_auto', 'wrong_blocked', 'row_not_found', 'parse_error'):
            assert tot[k] == c.get(k, 0), (name, k)
    off = run['combos']['v3+eval_v3']['main']['total']
    assert (off['ok'], off['wrong_auto'], off['blocked'], off['wrong_blocked'], off['row_not_found']) == (451, 1, 109, 5, 9)


def test_manifest_sanitized_and_ok():
    with open(HERE / 'source_manifest_holdout_v3.csv', encoding='utf-8', newline='') as fh:
        rows = list(csv.DictReader(fh))
    assert Counter(r['kind'] for r in rows) == {'list': 15, 'document': 12}
    for r in rows:
        assert 'crtfc_key' not in r['api_url_sanitized'] and r['http'] == '200'
