"""v2 파서·채점기 합성 표 시험(원문 불필요, 결정적). 값은 모두 가짜다(실증 분모에 넣지 않음).
첫 판 합성 표(test_parser_synthetic.py)도 v2 로 같은 결과가 나오는지 함께 본다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'tests'))
sys.path.insert(0, str(HERE.parent / 'r10-b1'))

import a_eval_v2  # noqa: E402
import a_grid  # noqa: E402
import a_parse  # noqa: E402
import a_parse_v2  # noqa: E402
import test_parser_synthetic as v1t  # noqa: E402


def _doc(body):
    return '<html><body>' + body + '</body></html>'


def _transposed(balance_rows, extra_head='', extra_cells=('', '', '')):
    rows = ''.join(f'<tr><te eng="Borrowings">{label}</te><te>{a}</te><te>{b}</te><te>{t}</te>{extra_head}</tr>'
                   for label, a, b, t in balance_rows)
    return _doc(f'''
<table><tr><td>당분기말</td><td>(단위 : 백만원)</td></tr></table>
<table>
<tr><th>　</th><th>본PF1</th><th>본PF2</th><th>합계</th></tr>
<tr><te eng="Classes of credit enhancements">신용보강 종류</te><te>연대보증</te><te>자금보충</te><te></te></tr>
<tr><te eng="Provision of guarantees">보증금액</te><te>900</te><te>100</te><te>1,000</te></tr>
<tr><te eng="Debtor">채무자</te><te>가조합</te><te>나조합</te><te></te></tr>
{rows}
<tr><te eng="Loan period">대출기간</te><te>25.01~27.06</te><te>24.03~26.12</te><te></te></tr>
</table>''')


def test_v1_synthetic_tables_same_under_v2():
    for markup, fam in ((v1t.TRANSPOSED, ('A', 'B')), (v1t.ROW_TWO_HEADER, ('A', 'B')), (v1t.ROW_EXTRA_CELL, ('A', 'B')),
                        (v1t.BORROWINGS, ('B',))):
        old = a_parse.parse_document(a_grid.parse(markup), as_of='2026-09-30', families=fam)['records']
        new = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30', families=fam)['records']
        assert [(r['values'], r['auto_use'], sorted(r['block'])) for r in old] == \
               [(r['values'], r['auto_use'], sorted(r['block'])) for r in new]


def test_begin_end_balance_rows_pick_end_value():
    """DL이앤씨 형태: '기초 차입금(사채 포함)'/'기말 차입금(사채 포함)' 이 ENG 둘 다 Borrowings. 첫 판은 기초(첫 행)를 썼다."""
    markup = _transposed([('기초 차입금(사채 포함)', '70', '0', '70'), ('기말 차입금(사채 포함)', '80', '20', '100')])
    old = a_parse.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records']
    assert old[0]['values']['loan_balance'] == 70  # 첫 판 결함 재현(fail-open)
    recs = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records']
    assert [r['values']['loan_balance'] for r in recs] == [80, 20]
    assert [r['values']['loan_balance_prior'] for r in recs] == [70, 0]
    assert all(r['auto_use'] for r in recs) and recs[0]['total_check'] == 'ok'


def test_prior_current_in_parentheses():
    """금호건설 형태: '대출잔액 (전기)'/'대출잔액 (당기)'."""
    markup = _transposed([('대출잔액 (전기)', '50', '10', '60'), ('대출잔액 (당기)', '45', '5', '50')])
    recs = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records']
    assert [r['values']['loan_balance'] for r in recs] == [45, 5] and all(r['auto_use'] for r in recs)


def test_duplicate_rows_without_period_fail_closed():
    markup = _transposed([('대출잔액', '50', '10', '60'), ('대출잔액', '45', '5', '50')])
    recs = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records']
    assert recs and all(not r['auto_use'] and 'duplicate_field_rows:loan_balance' in r['block'] for r in recs)


def test_transposed_column_beyond_header_width_unparsed():
    markup = _transposed([('대출잔액', '80', '20', '100')]).replace(
        '<te eng="Debtor">채무자</te><te>가조합</te><te>나조합</te><te></te>',
        '<te eng="Debtor">채무자</te><te>가조합</te><te>나조합</te><te></te><te>다조합</te>')
    out = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30')
    assert [r['values']['borrower'] for r in out['records']] == ['가조합', '나조합']
    assert any(u['reason'] == 'cells_beyond_header' for u in out['unparsed'])


def test_total_word_in_middle_of_path_with_borrower_is_record():
    """DL이앤씨 형태: '모든 공동영업의 합계' 아래 사업장 열(채무자 있음)은 레코드, 마지막 이름이 합계인 열은 합계."""
    markup = _doc('''
<table><tr><td>당분기말</td><td>(단위 : 백만원)</td></tr></table>
<table>
<tr><th>　</th><th>단독 사업</th><th>모든 공동영업의 합계</th><th>　</th></tr>
<tr><th>　</th><th>PF보증1</th><th>PF보증1</th><th>부동산 사업의 형태 합계</th></tr>
<tr><te eng="Provision of guarantees">보증금액</te><te>10</te><te>5</te><te>15</te></tr>
<tr><te eng="Debtor">채무자</te><te>가조합</te><te>시행자</te><te></te></tr>
<tr><te eng="Borrowings">대출잔액</te><te>8</te><te>4</te><te>12</te></tr>
<tr><te eng="Loan period">대출기간</te><te>25.01~27.06</te><te>26.09~27.03</te><te></te></tr>
<tr><te eng="Loan type">대출 유형</te><te>PF Loan</te><te>ABCP</te><te></te></tr>
</table>''')
    old = a_parse.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records']
    assert [r['values']['borrower'] for r in old] == ['가조합']  # 첫 판: 공동영업 사업장을 합계로 버림(row_not_found)
    recs = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records']
    assert [r['values']['borrower'] for r in recs] == ['가조합', '시행자'] and all(r['auto_use'] for r in recs)


ROW_MULTI_TOTAL = _doc('''
<table><tr><td>(단위 : 백만원)</td></tr></table>
<table>
<tr><th>사업지역</th><th>보증한도</th><th>보증금액</th><th>채무자</th><th>대출잔액</th><th>대출기간</th></tr>
<tr><td>서울</td><td>100</td><td>100</td><td>가조합</td><td>90</td><td>25.01~27.01</td></tr>
<tr><td>부산</td><td>50</td><td>50</td><td>나조합</td><td>40</td><td>25.02~27.02</td></tr>
<tr><td>단독사업 계</td><td>150</td><td>150</td><td></td><td>BAL1</td><td></td></tr>
<tr><td>대구</td><td>30</td><td>30</td><td>다조합</td><td>20</td><td>25.03~27.03</td></tr>
<tr><td>컨소시엄 계</td><td>30</td><td>30</td><td></td><td>20</td><td></td></tr>
<tr><td>총계</td><td>180</td><td>180</td><td></td><td>BAL2</td><td></td></tr>
</table>''')


def test_multiple_totals_checked_by_group_and_cumulative():
    good = ROW_MULTI_TOTAL.replace('BAL1', '130').replace('BAL2', '150')
    recs = a_parse_v2.parse_document(a_grid.parse(good), as_of='2026-09-30')['records']
    assert all(r['auto_use'] and r['total_check'] == 'ok' for r in recs)
    swapped = ROW_MULTI_TOTAL.replace('BAL1', '150').replace('BAL2', '170')  # IPARK 형태: 합계가 다른 칸의 합과 같다
    recs = a_parse_v2.parse_document(a_grid.parse(swapped), as_of='2026-09-30')['records']
    assert all(not r['auto_use'] and 'total_mismatch' in r['block'] for r in recs)
    old = a_parse.parse_document(a_grid.parse(swapped), as_of='2026-09-30')['records']
    assert all(r['auto_use'] for r in old)  # 첫 판은 합계가 여럿이면 검산하지 않았다


def test_early_redemption_amount_columns_not_duplicate_of_clause():
    """IPARK 형태: '조기상환 조항'·'전기말 조기상환 대상금액'·'조기상환 대상금액'. 첫 판은 표 전체를 중복 머리글로 차단했다."""
    markup = _doc('''<table><tr><td>(단위 : 백만원)</td></tr></table><table>
<tr><th>보증금액</th><th>채무자</th><th>대출잔액</th><th>조기상환 조항</th><th>전기말 조기상환 대상금액</th><th>조기상환 대상금액</th></tr>
<tr><td>10</td><td>가조합</td><td>8</td><td>부도 시 상환</td><td>5</td><td>3</td></tr></table>''')
    old = a_parse.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records'][0]
    assert not old['auto_use'] and any(b.startswith('duplicate_header') for b in old['block'])
    rec = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records'][0]
    assert rec['auto_use'] and rec['values']['early_redemption'] == 'present' and rec['values']['loan_balance'] == 8


def test_cross_table_mismatch_blocks_both_layouts():
    transposed = _transposed([('대출잔액', '80', '20', '100')])
    row = '''<table><tr><td>(단위 : 백만원)</td></tr></table><table>
<tr><th>사업지역</th><th>보증금액</th><th>채무자</th><th>대출잔액</th><th>대출기간</th></tr>
<tr><td>서울</td><td>900</td><td>가조합</td><td>VAL</td><td>25.01~27.06</td></tr></table>'''
    for val, blocked in (('80', False), ('81', True)):
        markup = transposed.replace('</body></html>', row.replace('VAL', val) + '</body></html>')
        out = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30')
        ga = [r for r in out['records'] if r['values']['borrower'] == '가조합']
        assert len(ga) == 2 and {r['layout'] for r in ga} == {'transposed', 'row'}
        assert all(('cross_table_mismatch' in r['block']) == blocked and r['auto_use'] != blocked for r in ga)
        na = [r for r in out['records'] if r['values']['borrower'] == '나조합']
        assert all(r['auto_use'] for r in na)


def test_same_layout_tables_not_cross_checked():
    """연결·별도 가로형 표는 별도 쪽 대출잔액이 다를 수 있어 비교하지 않는다(현대건설 도마변동1)."""
    a = _transposed([('대출잔액', '80', '20', '100')])
    b = _transposed([('대출잔액', '40', '20', '60')]).replace('<te>900</te><te>100</te><te>1,000</te>',
                                                          '<te>900</te><te>100</te><te>1,000</te>')
    markup = a.replace('</body></html>', b.split('<body>')[1])
    recs = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records']
    assert len(recs) == 4 and not any('cross_table_mismatch' in r['block'] for r in recs)


def test_pf_kind_used_as_loan_type_when_alone():
    markup = _doc('''<table><tr><td>(단위 : 백만원)</td></tr></table><table>
<tr><th>PF종류</th><th>보증금액</th><th>채무자</th><th>대출잔액</th></tr>
<tr><td>브릿지론</td><td>10</td><td>가조합</td><td>8</td></tr></table>''')
    rec = a_parse_v2.parse_document(a_grid.parse(markup), as_of='2026-09-30')['records'][0]
    assert rec['values']['loan_type'] == '브릿지론'


def test_eval_text_when_no_digits():
    assert a_eval_v2.same('기재사항없음', '기재사항없음', 'text', 'abs_maturity')
    assert not a_eval_v2.same('기재사항없음', '2026.12', 'text', 'abs_maturity')
    assert a_eval_v2.same('2026-12-31', '2026.12.31', 'text', 'abs_maturity')


def test_eval_prefers_record_on_expected_line():
    recs = [{'family': 'A_guarantor_pf', 'period': 'current', 'auto_use': True, 'fields': {'borrower': '가', 'loan_period': ''},
             'values': {'loan_balance': v}, 'field_lines': {'loan_balance': line}, 'line': line} for v, line in ((1, 10), (2, 20))]
    row = {'exp_id': 'X', 'family': 'A_guarantor_pf', 'match_on': 'row:가|', 'field': 'loan_balance', 'value': '2',
           'value_type': 'int', 'line': '20'}
    assert a_eval_v2.score_document([row], {'records': recs})[0]['status'] == 'ok'
    row_no_line = dict(row, line='')
    assert a_eval_v2.score_document([row_no_line], {'records': recs})[0]['status'] == 'wrong_auto'  # 줄 없으면 첫 판처럼 순서
