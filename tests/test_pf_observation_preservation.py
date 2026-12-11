"""#297: untrusted parsed evidence must survive without becoming active input."""
from contextlib import contextmanager
from copy import deepcopy

import pytest

from services.source_geo.pf_parser import parse_member
from services.source_geo.pf_ingest import ingest
from services.review_ui.pf_evidence import _present
from services.review_ui.pf_validation import assess

META = {'report_nm': '분기보고서 (2026.09)', 'as_of_date': '2026-09-30', 'corp_name': '시험회사'}


def guarantor(current='-', prior='690', unit='천원', total='', merged=False):
    return f'''<p>당분기말 (단위: {unit})</p><table>
    <tr><th rowspan="2">채무자</th><th colspan="2">대출잔액</th><th rowspan="2">만기일</th></tr>
    <tr><th>당분기말</th><th>전기말</th></tr>
    <tr><td{' rowspan="2"' if merged else ''}>가조합</td><td>{current}</td><td>{prior}</td><td>2027-05-29</td></tr>
    {'<tr><td>20</td><td>10</td><td>2028-05-29</td></tr>' if merged else ''}
    {total}</table>'''


def parse(markup, meta=META):
    return list(parse_member(markup.encode(), 'synthetic.xml', meta))


def item(row):
    return {'observation_id': 'a'*64, 'observation': deepcopy(row), 'facility_id': None,
            'metadata': {'source_url': 'https://example.invalid/source', 'publication_date': '2026-11-10'},
            'snapshot_id': 'synthetic-snapshot', 'site_links': []}


def test_prior_amount_survives_no_current_amount_without_promoting_period_or_input():
    rows = parse(guarantor())
    prior = next(r for r in rows if r['field'] == 'outstanding_prior')
    assert prior['parsed_value'] == 690000
    assert prior['parsed_unit'] == 'KRW'
    assert prior['original_value'] == '690' and prior['original_unit'] == '천원'
    assert prior['value'] is None and prior['verification_status'] == 'blocked_fail_closed'
    assert prior['reasons'] == ['no_amount']
    assert prior['period'] == 'prior' and prior['as_of_date'] is None
    assert prior['evidence_status'] == 'unavailable'
    assert assess(item(prior), purpose='opening_debt', as_of='2026-09-30')['adoption_eligibility'] == 'ineligible'
    current = next(r for r in rows if r['field'] == 'outstanding_amount')
    assert current['parsed_value'] is None  # '-' is never zero.


def test_total_mismatch_preserves_date_candidate_and_keeps_every_safety_gate():
    rows = parse(guarantor(current='100', total='<tr><td>합계</td><td>999</td><td>690</td><td></td></tr>'))
    date = next(r for r in rows if r['field'] == 'unspecified_maturity')
    assert date['parsed_value'] == '2027-05-29'
    assert date['value'] is None and date['verification_status'] == 'blocked_fail_closed'
    assert 'total_mismatch' in date['reasons']
    assert assess(item(date), purpose='maturity', as_of='2026-09-30')['adoption_eligibility'] == 'ineligible'


def test_field_columns_are_exact_and_legacy_row_alias_location_stays_unchanged():
    rows = parse(guarantor(current='100'))
    fields = {r['field']: r for r in rows}
    for name, column in [('borrower', 1), ('outstanding_amount', 2), ('outstanding_prior', 3), ('unspecified_maturity', 4)]:
        row = fields[name]
        assert row['field_source']['column'] == column
        assert row['field_source']['row'] == 3
        assert row['field_source']['line'] == row['record_line']
        assert row['field_source']['source_location'].endswith(f':C{column}')
        assert row['source_location'].endswith(':C') and row['column'] is None
    assert fields['outstanding_amount']['value'] == 100000
    assert fields['outstanding_amount']['parser_version'] == 'r10-a-parse-3+production.2'


def test_rowspan_cites_original_cell_not_repeated_row():
    rows = parse(guarantor(current='100', merged=True))
    borrowers = [r for r in rows if r['field'] == 'borrower']
    assert len(borrowers) == 2
    assert borrowers[0]['field_source'] == borrowers[1]['field_source']
    amounts = [r for r in rows if r['field'] == 'outstanding_amount']
    assert amounts[0]['field_source']['row'] == 3
    assert amounts[1]['field_source']['row'] == 4


def test_transposed_two_facilities_have_distinct_columns_and_lines():
    rows = parse('''<p>당분기말 (단위: 백만원)</p><table>
    <tr><th></th><th>본PF1</th><th>본PF2</th><th>합계</th></tr>
    <tr><td>채무자</td><td>가조합</td><td>나조합</td><td></td></tr>
    <tr><td>보증금액</td><td>90</td><td>10</td><td>100</td></tr>
    <tr><td>대출잔액</td><td>80</td><td>20</td><td>100</td></tr>
    <tr><td>대출기간</td><td>25.01~27.06</td><td>24.03~26.12</td><td></td></tr></table>''')
    amounts = [r for r in rows if r['field'] == 'outstanding_amount']
    assert [(r['borrower'],r['parsed_value'],r['field_source']['column']) for r in amounts] == [('가조합',80000000,2),('나조합',20000000,3)]
    assert all(r['field_source']['row'] == 4 for r in amounts)


@pytest.mark.parametrize(('rate','expected'), [('4.25%','4.25'), ('CD + 1.5%',None), ('5.5~8.0%',None)])
def test_borrower_cells_and_unsupported_rate_keep_correct_provenance(rate, expected):
    rows = parse(f'''<p>(단위: 천원)</p><table>
    <tr><th>내역</th><th>차입처</th><th>연이자율</th><th>당기</th><th>전기</th></tr>
    <tr><td>Tranche A</td><td>가은행</td><td>{rate}</td><td>150</td><td>120</td></tr></table>''', {**META, 'report_nm':'감사보고서'})
    rate_row = next(r for r in rows if r['field'] == 'interest_rate')
    assert rate_row['parsed_value'] == expected
    assert rate_row['field_source']['column'] == 3
    assert next(r for r in rows if r['field'] == 'tranche')['field_source']['column'] == 1
    prior = next(r for r in rows if r['field'] == 'outstanding_prior')
    assert prior['period'] == 'prior' and prior['as_of_date'] is None
    assert prior['field_source']['column'] == 5


@pytest.mark.parametrize('unit', ['알수없음', ''])
def test_unknown_units_do_not_create_normalized_amount(unit):
    row = next(r for r in parse(guarantor(current='100', unit=unit)) if r['field'] == 'outstanding_amount')
    assert row['parsed_value'] is None and row['value'] is None
    assert row['verification_status'] == 'blocked_fail_closed'


def test_presentation_never_falls_back_to_parsed_candidate():
    row = next(r for r in parse(guarantor()) if r['field'] == 'outstanding_prior')
    result = item(row)
    _present(result)
    assert result['observation']['value'] is None
    assert result['observation']['parsed_value'] == 690000
    assert 'value_unavailable' in result['validation']['reasons']


def test_ingest_payload_preserves_fields_and_new_version_has_new_immutable_identity(monkeypatch):
    from services.source_geo import pf_ingest
    captured = []
    monkeypatch.setattr(pf_ingest, 'immutable', lambda db,table,values,counts: captured.append((table, values)))
    class DB:
        @contextmanager
        def transaction(self): yield
        def execute(self, *args): return self
        def fetchone(self): return ('source_geo',)
    rows = parse(guarantor())
    meta = {'source_url':'https://example.invalid/source','publication_date':'2026-11-10'}
    batch = ('original-v3','20261110000001','c'*64,meta,rows)
    ingest(DB(),[batch])
    payloads = [values for table,values in captured if table == 'pf.observations']
    prior = next(v for v in payloads if v['field'] == 'outstanding_prior')
    assert prior['payload'].obj['parsed_value'] == 690000
    assert prior['payload'].obj['field_source']['column'] == 3
    assert prior['payload'].obj['value'] is None and prior['as_of_date'] is None
    captured.clear()
    ingest(DB(),[batch])
    assert [v['observation_id'] for t,v in captured if t=='pf.observations'] == [v['observation_id'] for v in payloads]
    legacy = deepcopy(rows)
    for r in legacy: r['parser_version'] = 'r10-a-parse-3+production.1'
    captured.clear()
    ingest(DB(),[(*batch[:4],legacy)])
    assert not ({v['observation_id'] for t,v in captured if t=='pf.observations'} & {v['observation_id'] for v in payloads})
