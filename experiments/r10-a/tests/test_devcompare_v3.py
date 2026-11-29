"""The offline development scan must not open either registered holdout."""

import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import a_devcompare_v3 as compare  # noqa: E402


def test_raw_dev_scan_skips_registered_receipts_before_opening(tmp_path, monkeypatch):
    monkeypatch.setenv('CROSSREVIEW_DIR', str(tmp_path))
    cache = tmp_path / 'r10a_raw'
    cache.mkdir()
    for receipt in ('20261116001025', '20261112000284'):
        (cache / f'doc_{receipt}.zip').write_bytes(b'Not a zip: must not be opened.')
    receipt = '20260813001577'
    with zipfile.ZipFile(cache / f'doc_{receipt}.zip', 'w') as archive:
        archive.writestr(f'{receipt}.xml', '<document/>')
        archive.writestr('metadata.txt', '')
    assert list(compare.raw_docs()) == [f'{receipt}.xml']


def test_raw_diff_distinguishes_null_from_unemitted_field():
    rec = {'family': 'B_borrower_loans', 'auto_use': True, 'line': 1, 'values': {}}
    after = {**rec, 'values': {'loan_maturity': None}}
    assert compare.record_diff([rec], [after])['value_changes'] == {'loan_maturity:new': 1}


def test_diff_raw_respects_monkeypatched_crossreview_dir_and_missing_env(tmp_path, monkeypatch):
    monkeypatch.delenv('CROSSREVIEW_DIR', raising=False)
    monkeypatch.setattr(compare, '_DATA', tmp_path / 'absent_data')
    monkeypatch.setattr(compare.a_fetch, 'BASE_DIR', tmp_path / 'absent_base')
    assert list(compare.raw_docs()) == []

    monkeypatch.setenv('CROSSREVIEW_DIR', str(tmp_path))
    cache = tmp_path / 'r10a_raw'
    cache.mkdir()
    receipt = '20260813001577'
    xml = (
        '<html><body><table><tr><td>(단위 : 백만원)</td></tr></table>'
        '<table><tr><th>채무자</th><th>보증금액</th><th>대출잔액</th><th>대출기간</th></tr>'
        '<tr><td>테스트조합</td><td>100</td><td>80</td><td>25.01~26.12</td></tr></table></body></html>'
    )
    with zipfile.ZipFile(cache / f'doc_{receipt}.zip', 'w') as archive:
        archive.writestr(f'{receipt}.xml', xml)
    (cache / 'list_test.json').write_text(
        '{"list": [{"rcept_no": "20260813001577", "corp_code": "00000000", '
        '"corp_name": "테스트", "report_nm": "반기보고서 (2026.06)", "rcept_dt": "20260813"}]}',
        encoding='utf-8',
    )
    diff = compare.diff_raw()
    assert len(diff) == 1
    assert diff[0]['totals']['v3'] == {'n': 1, 'auto': 1}


def test_record_diff_does_not_overwrite_duplicate_rkey():
    r1 = {'family': 'B_borrower_loans', 'table': 0, 'line': 10, 'column': None, 'period': None,
          'auto_use': True, 'values': {'lender': 'A은행'}}
    r2 = {'family': 'B_borrower_loans', 'table': 0, 'line': 10, 'column': None, 'period': None,
          'auto_use': True, 'values': {'lender': 'B은행'}}
    d = compare.record_diff([r1, r2], [r1])
    assert d['only_before'] == 1
    assert d['only_after'] == 0


def test_run_part_handles_bad_zip_unsupported_family_and_status_changes(tmp_path, monkeypatch):
    monkeypatch.setenv('CROSSREVIEW_DIR', str(tmp_path))
    cache = tmp_path / 'r10a_raw'
    cache.mkdir()
    (cache / 'doc_99999999000001.zip').write_bytes(b'corrupt')
    csv_path = tmp_path / 'exp.csv'
    csv_path.write_text(
        'exp_id,doc_id,source_file,family,match_on,field,value,value_type,line\n'
        'E1,99999999000001,99999999000001.xml,A_guarantor_pf,row:가|1,loan_balance,10,int,1\n'
        'E2,99999999000002,99999999000002.xml,C_single_disclosure,L1,guaranteed_amount,10,int,1\n'
        'E3,20261116001025,20261116001025.xml,A_guarantor_pf,row:나|1,loan_balance,10,int,1\n',
        encoding='utf-8',
    )
    monkeypatch.setattr(compare, 'HERE', tmp_path)
    (tmp_path / 'holdout_registry.json').write_text('{"filings": [{"rcept_no": "20261116001025"}]}', encoding='utf-8')
    (tmp_path / 'holdout_registry_v2.json').write_text('{"filings": []}', encoding='utf-8')
    monkeypatch.setitem(compare.PARTS, 'test_part', ['exp.csv'])
    res = compare.run_part('test_part')
    by_id = {r['exp_id']: r for r in res['v3']}
    assert 'E3' not in by_id
    assert by_id['E1']['status'] == 'missing_source'
    assert by_id['E2']['status'] == 'unsupported_family'
    s = compare.summarize(res['v3'])
    assert s == {'n': 1, 'ok': 0, 'blocked': 0, 'wrong_auto': 0, 'wrong_blocked': 0, 'row_not_found': 0,
                 'accuracy': 0.0, 'unsupported_family_rows': 1, 'dash_zero_convention': 0,
                 'parse_error': 0, 'missing_source': 1}
    moves, rows = compare.status_changes(
        [{'source_file': 'a.xml', 'exp_id': '1', 'field': 'f', 'match_on': 'm', 'status': 'ok'}],
        [{'source_file': 'a.xml', 'exp_id': '1', 'field': 'f', 'match_on': 'm', 'status': 'blocked', 'block': ['x']}],
    )
    assert moves == {'ok->blocked': 1}
    assert len(rows) == 1 and rows[0]['to'] == 'blocked'
