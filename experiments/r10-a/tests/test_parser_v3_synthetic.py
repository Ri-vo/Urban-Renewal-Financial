"""v3 parser regression cases with synthetic, non-production tables."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'r10-b1'))

import a_eval_v3  # noqa: E402
import a_grid  # noqa: E402
import a_parse_v3  # noqa: E402


def _doc(body):
    return '<html><body>' + body + '</body></html>'


def _transposed(balance_rows=None, borrower_row=None, extra_rows=''):
    balance_rows = balance_rows or [('대출잔액', '80', '20', '100')]
    rows = ''.join(
        f'<tr><te eng="Borrowings">{label}</te><te>{a}</te><te>{b}</te><te>{total}</te></tr>'
        for label, a, b, total in balance_rows
    )
    borrower_row = borrower_row or (
        '<tr><te eng="Debtor">채무자</te><te>가조합</te><te>나조합</te><te></te></tr>'
    )
    return _doc(f'''
<table><tr><td>당분기말</td><td>(단위 : 백만원)</td></tr></table>
<table>
<tr><th></th><th>본PF1</th><th>본PF2</th><th>합계</th></tr>
<tr><te eng="Provision of guarantees">보증금액</te><te>90</te><te>10</te><te>100</te></tr>
{borrower_row}
{rows}
<tr><te eng="Loan period">대출기간</te><te>25.01~27.06</te><te>24.03~26.12</te><te></te></tr>
{extra_rows}
</table>''')


def test_transposed_balance_rows_choose_current_and_fail_closed_when_ambiguous():
    current = _transposed([
        ('대출잔액 (전기)', '70', '10', '80'),
        ('대출잔액 (당기)', '80', '20', '100'),
    ])
    result = a_parse_v3.parse_document(a_grid.parse(current), as_of='2026-09-30')
    assert result['parser_version'] == 'r10-a-parse-3'
    assert [r['values']['loan_balance'] for r in result['records']] == [80, 20]
    assert all(r['layout'] == 'transposed' for r in result['records'])
    assert [r['values']['loan_balance_prior'] for r in result['records']] == [70, 10]
    assert all(r['auto_use'] for r in result['records'])

    ambiguous = _transposed([
        ('대출잔액', '70', '10', '80'),
        ('대출잔액', '80', '20', '100'),
    ])
    result = a_parse_v3.parse_document(a_grid.parse(ambiguous), as_of='2026-09-30')
    assert all(not r['auto_use'] and 'duplicate_field_rows:loan_balance' in r['block']
               for r in result['records'])


def test_transposed_extra_column_blocks_the_table():
    borrower_row = (
        '<tr><te eng="Debtor">채무자</te><te>가조합</te><te>나조합</te><te></te>'
        '<te>예상 밖 조합</te></tr>'
    )
    result = a_parse_v3.parse_document(
        a_grid.parse(_transposed(borrower_row=borrower_row)), as_of='2026-09-30'
    )
    assert any(item['reason'] == 'cells_beyond_header' for item in result['unparsed'])
    assert result['records'] and all(
        not r['auto_use'] and 'cells_beyond_header' in r['block'] for r in result['records']
    )


def test_transposed_extra_cell_is_not_ignored_for_unrecognized_field():
    extra = '<tr><te>부가정보</te><te></te><te></te><te></te><te>{}</te></tr>'
    for text, blocked in (('-', False), ('예상 밖 약정', True)):
        result = a_parse_v3.parse_document(a_grid.parse(_transposed(extra_rows=extra.format(text))))
        assert len(result['records']) == 2
        assert all(r['auto_use'] != blocked for r in result['records'])
        assert [x['column'] for x in result['unparsed'] if x['reason'] == 'cells_beyond_header'] == (
            [5] if blocked else []
        )


def test_responsibility_completion_guarantee_limit_is_separate():
    markup = _doc('''<table><tr><td>당분기말</td><td>(단위 : 백만원)</td></tr></table><table>
<tr><th></th><th>본PF</th><th>합계</th></tr>
<tr><te eng="Guarantee limit amount">보증한도(전체)</te><te>100</te><te>100</te></tr>
<tr><te eng="Guarantee limit amount(company)">책임준공 보증한도(당사분)</te><te>30</te><te>30</te></tr>
<tr><te eng="Provision of guarantees">보증금액</te><te>80</te><te>80</te></tr>
<tr><te eng="Debtor">채무자</te><te>가조합</te><te></te></tr>
<tr><te eng="Borrowings">대출잔액</te><te>70</te><te>70</te></tr>
<tr><te eng="Loan period">대출기간</te><te>25.01~27.06</te><te></te></tr>
</table>''')
    result = a_parse_v3.parse_document(a_grid.parse(markup), as_of='2026-09-30')
    record = result['records'][0]
    assert record['values']['guarantee_limit'] == 100
    assert record['values']['completion_guarantee_limit'] == 30
    assert record['auto_use']


def test_footnoted_maturity_and_loan_maturity_are_distinct():
    assert a_parse_v3.canon_a('만기일(*2)') == 'maturity_generic'
    markup = _doc('''<table><tr><td>(단위 : 백만원)</td></tr></table><table>
<tr><th>채무자</th><th>보증금액</th><th eng="Securitized securities maturity date">유동화증권 만기일</th>
<th>만기일(주1)</th><th>대출잔액</th><th>대출기간</th></tr>
<tr><td>가조합</td><td>10</td><td>2028.01</td><td>2027.12.31</td><td>8</td><td>25.01~27.06</td></tr>
</table>''')
    result = a_parse_v3.parse_document(a_grid.parse(markup), as_of='2026-09-30')
    values = result['records'][0]['values']
    assert values['abs_maturity'] == '2028.01'
    assert values['loan_maturity'] == '2027.12.31'


def test_explicit_loan_maturity_header_is_not_abs_maturity():
    markup = _doc('''<table><tr><td>(단위 : 백만원)</td></tr></table><table>
<tr><th>채무자</th><th>보증금액</th><th>대출만기일</th><th>대출잔액</th><th>대출기간</th></tr>
<tr><td>가조합</td><td>10</td><td>2027.06.30</td><td>8</td><td>25.01~27.06</td></tr>
</table>''')
    result = a_parse_v3.parse_document(a_grid.parse(markup), as_of='2026-09-30')
    values = result['records'][0]['values']
    assert values['loan_maturity'] == '2027.06.30'
    assert 'abs_maturity' not in values


def test_generic_maturity_does_not_replace_explicit_loan_maturity():
    extra = '''
<tr><te>유동화증권 만기일</te><te>2028.01</te><te></te><te></te></tr>
<tr><te>대출만기일</te><te>2027.06.30</te><te></te><te></te></tr>
<tr><te>만기일(주1)</te><te>2029.03</te><te></te><te></te></tr>
'''
    result = a_parse_v3.parse_document(a_grid.parse(_transposed(extra_rows=extra)))
    record = result['records'][0]
    assert record['values']['abs_maturity'] == '2028.01'
    assert record['values']['loan_maturity'] == '2027.06.30'
    assert record['maturity_semantics'] == 'unspecified_maturity_column'
    assert record['auto_use']


def test_cross_table_balance_comparison_uses_currency_amount():
    row = '''<table><tr><td>(단위 : 천원)</td></tr></table><table>
<tr><th>보증금액</th><th>채무자</th><th>대출잔액</th><th>대출기간</th></tr>
<tr><td>90,000</td><td>가조합</td><td>{}</td><td>25.01~27.06</td></tr></table>'''
    for balance, blocked in (('80,000', False), ('80', True)):
        markup = _transposed().replace('</body>', row.format(balance) + '</body>')
        result = a_parse_v3.parse_document(a_grid.parse(markup))
        matches = [r for r in result['records'] if r['values']['borrower'] == '가조합']
        assert {r['layout'] for r in matches} == {'transposed', 'row'}
        assert all(('cross_table_mismatch' in r['block']) == blocked for r in matches)
        assert result['cross_table_blocked'] == (2 if blocked else 0)


def _borrowing_table(maturity='2027.12.31', extra_cells=''):
    return _doc(f'''<table><tr><td>(단위 : 백만원)</td></tr></table><table>
<tr><th>상세</th><th>차입기관</th><th>이자율</th><th>당기말</th><th>전기말</th>
<th>대출만기일(주1)</th><th>약정한도</th></tr>
<tr><td>PF차입금(Tranche A)</td><td>가은행</td><td>5.0%</td><td>80</td><td>60</td>
<td>{maturity}</td><td>100</td>{extra_cells}</tr>
</table>''')


def test_borrowing_lender_column_is_selected_by_header_and_reads_maturity_limit():
    result = a_parse_v3.parse_document(a_grid.parse(_borrowing_table()), as_of='2026-09-30', families=('B',))
    record = result['records'][0]
    assert record['values']['lender'] == '가은행'
    assert record['values']['tranche'] == 'Tranche A'
    assert record['values']['outstanding_current'] == 80
    assert record['values']['loan_maturity'] == '2027.12.31'
    assert record['values']['commitment_amount'] == 100
    assert record['auto_use']


def test_borrowing_extra_value_blocks_the_row():
    result = a_parse_v3.parse_document(a_grid.parse(_borrowing_table(extra_cells='<td>예상 밖 약정</td>')),
                                         families=('B',))
    record = result['records'][0]
    assert not record['auto_use'] and 'cells_beyond_header' in record['block']
    assert [(r['line'], r['reason']) for r in result['unparsed']] == [(record['line'], 'cells_beyond_header')]


def test_borrowing_maturity_dash_is_unknown():
    result = a_parse_v3.parse_document(a_grid.parse(_borrowing_table(maturity='-')), families=('B',))
    record = result['records'][0]
    assert record['values']['loan_maturity'] is None
    assert record['fields']['loan_maturity'] == '-'
    assert record['auto_use']


def test_scoring_does_not_fall_back_to_record_order():
    table = '''<table><tr><td>(단위 : 백만원)</td></tr></table><table>
<tr><th>보증금액</th><th>채무자</th><th>대출잔액</th></tr>
<tr><td>90</td><td>가조합</td><td>60</td></tr>
<tr><td>90</td><td>가조합</td><td>80</td></tr></table>'''
    result = a_parse_v3.parse_document(a_grid.parse(_doc(table)))
    first, second = result['records']
    row = {'exp_id': 'synthetic', 'family': 'A_guarantor_pf', 'match_on': 'row:가조합|',
           'field': 'loan_balance', 'value': '80', 'value_type': 'int'}
    rows = [dict(row, line=str(first['line'] - 1)), dict(row, line=str(second['line'])), dict(row, line='')]
    scored = a_eval_v3.score_document(rows, result)
    assert [r['status'] for r in scored] == ['row_not_found', 'ok', 'row_not_found']
    assert scored[1]['got'] == 80


def test_scoring_requires_unique_record_at_the_same_line():
    markup = _transposed().replace('나조합', '가조합').replace('24.03~26.12', '25.01~27.06')
    result = a_parse_v3.parse_document(a_grid.parse(markup))
    first, second = result['records']
    line = first['field_lines']['loan_balance']
    assert line == second['field_lines']['loan_balance']
    row = {'exp_id': 'synthetic', 'family': 'A_guarantor_pf', 'match_on': 'row:가조합|25.01~27.06',
           'field': 'loan_balance', 'value': '80', 'value_type': 'int', 'line': str(line)}
    assert a_eval_v3.score_document([row], result)[0]['status'] == 'row_not_found'
