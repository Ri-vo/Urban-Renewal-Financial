import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import a_grid  # noqa: E402
import a_parse_v3  # noqa: E402


def _result(header, rows):
    doc = f'<p>(단위: 천원)</p><table>{header}{rows}</table>'
    return a_parse_v3.parse_document(a_grid.parse(doc), families=('A',))


@pytest.mark.parametrize(('combined', 'flag', 'borrower'), [
    ('N ㈜가개발', 'N', '㈜가개발'),
    ('N㈜가개발', 'N', '㈜가개발'),
    ('Y가조합', 'Y', '가조합'),
])
def test_combined_related_column_uses_the_flag_and_name_separately(combined, flag, borrower):
    result = _result('''
<tr><th rowspan="2">사업지역</th><th rowspan="2">보증한도(전체)</th>
<th rowspan="2">특수 관계자유무</th><th colspan="2">대출잔액</th>
<th rowspan="2">대출기간</th><th rowspan="2">책임준공 약정금액</th></tr>
<tr><th>당반기말</th><th>전기말</th></tr>''', f'''
<tr><td>가시</td><td>150</td><td>{combined}</td><td>140</td><td>40</td><td>24.04~28.06</td><td>182</td></tr>
<tr><td>나시</td><td>50</td><td>Y</td><td>40</td><td>30</td><td>24.04~28.06</td><td>55</td></tr>''')
    record, = result['records']
    assert record['values']['borrower'] == borrower
    assert record['values']['related'] == flag
    assert record['values']['loan_balance'] == 140
    assert record['values']['loan_balance_prior'] == 40
    assert record['values']['completion_amount'] == 182
    assert record['field_lines']['borrower'] == record['field_lines']['loan_balance']
    assert record['auto_use']
    assert any(r['reason'] == 'row_without_borrower' for r in result['unparsed'])


def test_unlabeled_prefix_or_unrelated_table_does_not_invent_borrower():
    header = ('<tr><th>사업지역</th><th>보증한도</th><th>특수관계 여부</th>'
              '<th>대출잔액</th><th>대출기간</th></tr>')
    row = '<tr><td>가시</td><td>150</td><td>{}</td><td>140</td><td>24.04~28.06</td></tr>'
    assert not _result(header, row.format('설명 ㈜가개발'))['records']
    assert not _result(header, row.format('NewCorp Ltd'))['records']
    assert not _result(header.replace('대출기간', '비고'), row.format('N ㈜가개발'))['records']
