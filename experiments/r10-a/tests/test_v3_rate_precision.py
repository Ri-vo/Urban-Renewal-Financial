import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import a_grid  # noqa: E402
import a_parse_v3  # noqa: E402


@pytest.mark.parametrize(('raw_rate', 'expected'), [
    ('5.5~8.0%', None),
    ('CD 91일 + 1.5%', None),
    ('8.0%', '8.0'),
    ('7.0', '7.0'),
])
def test_borrowing_does_not_promote_rate_fragment_to_scalar(raw_rate, expected):
    grid = a_grid.parse(f'''
<p>(단위: 천원)</p><table>
<tr><th>내역</th><th>차입처</th><th>연이자율</th><th>당기</th><th>전기</th></tr>
<tr><td>Tranche A</td><td>가은행</td><td>{raw_rate}</td><td>150</td><td>120</td></tr>
</table>''')
    record, = a_parse_v3.parse_document(grid, families=('B',))['records']
    assert record['values']['interest_rate'] == expected
    assert record['values']['interest_rate_text'] == raw_rate
    assert record['values']['outstanding_current'] == 150
    assert record['auto_use']
