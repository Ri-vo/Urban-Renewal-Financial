"""두 번째 판 산출물 계약 시험(원문·네트워크 불필요). 첫 판 증거 파일이 그대로인지도 본다."""
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def _json(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'))


def _digest(path):
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def test_v2_freeze_order_and_hashes():
    steps = _json('freeze_log_v2.json')['steps']
    assert [s['step'] for s in steps] == [5, 6, 7]
    assert [s['at'] for s in steps] == sorted(s['at'] for s in steps)
    assert steps[0]['at'] > _json('freeze_log.json')['steps'][-1]['at']  # 첫 판 4단계 뒤
    for s in steps:
        for name, sha in s['files'].items():
            assert _digest(HERE / name) == sha, name
    assert 'holdout_registry_v2.json' in steps[0]['files'] and 'expected_holdout_v2.csv' in steps[1]['files']
    assert 'a_parse_v2.py' in steps[2]['files'] and 'a_eval_v2.py' in steps[2]['files']


def test_v2_first_run_used_frozen_code_after_answers():
    first = _json('holdout_v2_first_run.json')
    steps = _json('freeze_log_v2.json')['steps']
    for name, sha in first['code_sha256'].items():
        assert steps[2]['files'][name] == sha, name
    assert first['expected_sha256'] == steps[1]['files']['expected_holdout_v2.csv']
    assert steps[1]['at'] < steps[2]['at'] < first['run_at']
    s = first['summary']
    assert s['ok'] + s['blocked'] + s['wrong_auto'] + s['wrong_blocked'] + s['row_not_found'] + s['parse_error'] == s['n']
    assert s['n'] == sum(1 for _ in csv.DictReader(open(HERE / 'expected_holdout_v2.csv', encoding='utf-8', newline='')))


def test_v2_holdout_unseen():
    excl = _json('exclusion_list_v2.json')
    for r in excl['main_session_receipts']:
        assert r in excl['receipts']
    v1 = {f['rcept_no'] for f in _json('holdout_registry.json')['filings']}
    assert v1 <= set(excl['receipts'])
    for f in _json('holdout_registry_v2.json')['filings']:
        assert f['rcept_no'] is None or f['rcept_no'] not in excl['receipts']
        assert f['corp_code'] not in excl['excluded_corp_codes'] and f['filer'] not in excl['excluded_corp_names']


def test_v2_answers_are_holdout_v2_only():
    rows = list(csv.DictReader(open(HERE / 'expected_holdout_v2.csv', encoding='utf-8', newline='')))
    reg = {f['rcept_no'] for f in _json('holdout_registry_v2.json')['filings'] if f['rcept_no']}
    assert rows and {r['split'] for r in rows} == {'holdout_v2'} and {r['doc_id'] for r in rows} <= reg


def test_first_edition_evidence_untouched():
    """첫 판 증거(holdout_first_run.json·freeze_log.json 1~4단계·post_freeze_renames)는 두 번째 판에서 바꾸지 않는다."""
    log = _json('freeze_log.json')
    assert [s['step'] for s in log['steps']] == [1, 2, 3, 4] and 'post_freeze_renames' in log
    assert _json('holdout_first_run.json')['summary']['ok'] == 620


def test_validation_v2_copies_first_run_and_excludes_main_session():
    v = _json('validation_v2.json')
    assert v['accuracy']['holdout_v2_first_run_official']['summary'] == _json('holdout_v2_first_run.json')['summary']
    api = v['api_access_evidence_v2']
    assert api['excluded_main_session_requests'] == 8 and api['failures'] == 0 and api['gap_violations_under_5s'] == 0
    review = _json('holdout_v2_post_review.json')
    assert review['official_summary'] == _json('holdout_v2_first_run.json')['summary']
