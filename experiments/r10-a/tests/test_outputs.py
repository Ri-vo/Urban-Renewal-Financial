"""커밋된 산출물의 계약 시험(원문·네트워크 불필요)."""
import csv
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ENUM = {'observed', 'derived', 'assumed', 'unknown'}


def _json(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'))


def _csv(name):
    with open(HERE / name, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def _digest(path):
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def _frozen_digest(path):
    """동결 뒤 지역 변수 이름만 바꾼 파일은 이름을 되돌려 동결 해시를 다시 만든다(freeze_log post_freeze_renames)."""
    data = path.read_bytes().replace(b'\r\n', b'\n')
    for new_name, old_name in _json('freeze_log.json').get('post_freeze_renames', {}).get('renames', {}).get(path.name, []):
        data = data.replace(new_name.encode(), old_name.encode())
    return hashlib.sha256(data).hexdigest()


def test_freeze_order_and_hashes():
    steps = _json('freeze_log.json')['steps']
    assert [s['step'] for s in steps] == [1, 2, 3, 4]
    assert [s['at'] for s in steps] == sorted(s['at'] for s in steps)
    last = {}
    for s in steps:
        last.update(s['files'])
    for name, sha in last.items():
        assert _frozen_digest(HERE / name) == sha, name
    # 정답(2·3단계)은 파서 고정(4단계)보다 먼저다
    assert 'expected_holdout.csv' in steps[2]['files'] and 'a_parse.py' in steps[3]['files']


def test_holdout_first_run_used_frozen_code():
    first = _json('holdout_first_run.json')
    step4 = _json('freeze_log.json')['steps'][3]['files']
    for name, sha in first['code_sha256'].items():
        assert step4[name] == sha
    steps = _json('freeze_log.json')['steps']
    assert first['expected_sha256'] == steps[2]['files']['expected_holdout.csv']
    # 정답 고정(3단계)은 첫 실행보다 먼저다. 4단계는 훅 차단으로 사후 기록(첫 실행의 code_sha256 과 같은지만 본다)
    assert steps[2]['at'] < first['run_at']
    assert '사후 기록' in steps[3]['what']


def test_holdout_unseen_by_previous_tasks():
    excluded = set(_json('exclusion_list.json')['receipts'])
    for f in _json('holdout_registry.json')['filings']:
        assert f['rcept_no'] not in excluded


def test_expected_values_is_union_of_frozen_answers():
    parts = sum(len(_csv(n)) for n in ('expected_dev_import.csv', 'expected_dev_manual.csv', 'expected_holdout.csv'))
    rows = _csv('expected_values.csv')
    assert len(rows) == parts
    assert {r['split'] for r in rows} == {'dev', 'holdout'}


def test_observation_contract():
    obs = _json('observations.json')['observations']
    assert obs
    for o in obs:
        assert o['evidence_status'] in ENUM
        if not o['auto_use']:
            assert o['evidence_status'] == 'unknown' and o['verification_status'] == 'blocked_fail_closed'
        if o['family'] == 'A_guarantor_pf':
            assert o['commitment_amount'] is None  # 보증한도·보증금액을 약정으로 쓰지 않는다
            assert o['interest_rate'] is None
        for f in ('site_id', 'borrower_id', 'facility_id', 'loan_type', 'tranche_id', 'as_of_date', 'event_date',
                  'commitment_amount', 'outstanding_amount', 'interest_rate', 'maturity_date', 'source_document_id',
                  'source_location', 'source_version', 'evidence_status', 'verification_status'):
            assert f in o


def test_zero_balance_not_promoted_to_event():
    ce = _json('validation_results.json')['counterexamples']['bubal_zero_balance']
    assert all(x['event_date'] is None for x in ce)


def test_validation_denominators_and_first_run_copied():
    v = _json('validation_results.json')
    first = _json('holdout_first_run.json')
    assert v['accuracy']['holdout_first_run']['summary'] == first['summary']
    s = first['summary']
    assert s['ok'] + s['blocked'] + s['wrong_auto'] + s['wrong_blocked'] + s['row_not_found'] == s['n']
    acq = v['acquisition']
    assert acq['documents_retrieved'] <= acq['documents_attempted']
    assert v['denominators']['slots'] == 15 and len(_csv('case_matrix.csv')) == 15


def test_manifest_has_no_key_and_urls_sanitized():
    for r in _csv('source_manifest.csv'):
        assert 'crtfc_key' not in (r['api_url_sanitized'] or '')


def test_no_key_value_in_outputs():
    key = os.environ.get('DART_API_KEY') or os.environ.get('OPENDART_API_KEY')
    if not key:
        return
    for p in HERE.rglob('*'):
        if p.is_file() and p.suffix in ('.py', '.json', '.csv', '.md'):
            assert key not in p.read_text(encoding='utf-8', errors='ignore'), p.name


def test_post_freeze_renames_only_identifiers():
    ren = _json('freeze_log.json')['post_freeze_renames']
    for name, pairs in ren['renames'].items():
        assert _digest(HERE / name) == ren['committed_sha256'][name], name
        text = (HERE / name).read_text(encoding='utf-8')
        for new_name, old_name in pairs:
            assert new_name in text and old_name not in text
