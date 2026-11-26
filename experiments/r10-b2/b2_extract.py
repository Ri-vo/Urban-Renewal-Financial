"""R10-B2 규칙 기반 추출기. 정답표(expected_values.csv)를 읽지 않는다.

R10-B1의 extract.py(보증표 잔액·만기·한도)를 그대로 쓰고, 수시공시 본문·차입처 표·변동표용 방법을 더한다.
값을 찾지 못하면 LookupError/ValueError를 낸다(fail-closed). '-' 같은 미기재 칸은 None을 돌려준다.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-b1'))
import extract as b1  # noqa: E402  (R10-B1 규칙 재사용)

ISO = re.compile(r'(\d{4})[-.](\d{2})[-.](\d{2})')
YYMMDD = re.compile(r"'?(\d{2})\.(\d{2})\.(\d{2})")
NUMCELL = re.compile(r'^\(?-?[\d,]+\)?$')


def to_int(text):
    return b1.num(text)


def iso(text):
    """'2024-05-21' / '2024.05.21' / '2024.05.21.' → '2024-05-21'. '-'·빈칸 → None."""
    text = text.strip()
    if text in ('-', '', '미정'):
        return None
    m = ISO.search(text)
    if not m:
        raise ValueError('date_not_found')
    return '-'.join(m.groups())


def korean_money(number, unit):
    """'4.4','억' → 440000000 / '6,000','백만원' → 6000000000 (원 단위 정수)."""
    value = float(number.replace(',', ''))
    scale = {'억': 10 ** 8, '억원': 10 ** 8, '백만원': 10 ** 6, '천원': 10 ** 3, '원': 1}[unit]
    return int(round(value * scale))


def _date_index(row):
    for i, c in enumerate(row):
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', c.strip()):
            return i
    return None


def lender_rows(lines, name_rx):
    """차입처 표에서 name_rx가 맞고 만기일(YYYY-MM-DD) 칸이 있는 첫 연속 묶음을 돌려준다: [(줄번호, cells)]."""
    rx = re.compile(name_rx)
    block = []
    for i, line in enumerate(lines):
        row = b1.cells(line)
        ok = rx.search(line) and _date_index(row) is not None
        if ok:
            block.append((i + 1, row))
        elif block:
            break
    if not block:
        raise LookupError('lender_block_not_found')
    return block


def _after_date_numbers(row):
    idx = _date_index(row)
    nums = []
    for c in row[idx + 1:]:
        c = c.strip()
        if c == '-':
            nums.append(0)
        elif NUMCELL.match(c):
            nums.append(to_int(c))
        else:
            break
    return idx, nums


def lender_sum(lines, spec):
    block = lender_rows(lines, spec['names'])
    which = 0 if spec.get('which', 'current') == 'current' else 1
    total = 0
    for _, row in block:
        _, nums = _after_date_numbers(row)
        if len(nums) <= which:
            raise ValueError('lender_amount_missing')
        total += nums[which]
    return total, f'L{block[0][0]}'


def lender_row_field(lines, spec):
    for lineno, row in lender_rows(lines, spec['names']):
        if re.search(spec['row_name'], ' | '.join(row)):
            idx = _date_index(row)
            if spec['field'] == 'maturity':
                return row[idx].strip(), f'L{lineno}'
            if spec['field'] == 'rate':
                rate = row[idx - 1].strip()
                if not re.fullmatch(r'\d+(?:\.\d+)?%', rate):
                    raise ValueError('rate_not_found')
                return rate, f'L{lineno}'
    raise LookupError('lender_row_not_found')


def period_range(row):
    for c in row:
        m = re.fullmatch(r"'?(\d{2})\.(\d{2})\.(\d{2})\s*[~-]\s*'?(\d{2})\.(\d{2})\.(\d{2})", c.strip())
        if m:
            a, b = m.groups()[:3], m.groups()[3:]
            return f'20{a[0]}-{a[1]}-{a[2]}~20{b[0]}-{b[1]}-{b[2]}'
    raise ValueError('period_not_found')


def number_after(row, keyword):
    for i, c in enumerate(row):
        if c.strip() == keyword:
            for d in row[i + 1:]:
                if NUMCELL.match(d.strip()):
                    return to_int(d)
            break
    raise ValueError('number_after_keyword_not_found')


def _find(lines, spec):
    """행 정규식의 첫 일치(skip 지원). last=True면 마지막 일치: 정정공시는 정정표(정정전·정정후 칸) 뒤의 본문이 현행이다."""
    rx = re.compile(spec['row'])
    if spec.get('last'):
        hits = [(i, line) for i, line in enumerate(lines) if rx.search(line)]
        if not hits:
            raise LookupError('row_not_found')
        return hits[-1]
    skip = spec.get('skip', 0)
    for i, line in enumerate(lines):
        if rx.search(line):
            if skip:
                skip -= 1
                continue
            return i, line
    raise LookupError('row_not_found')


def extract(lines, spec):
    """spec: dict(method, ...). 반환 (value, 'L<줄>')."""
    method = spec['method']
    if method == 'lender_sum':
        return lender_sum(lines, spec)
    if method == 'lender_row':
        return lender_row_field(lines, spec)
    if method in ('balance', 'maturity', 'limit', 'regex', 'literal_if_match', 'first_iso_date', 'iso_range'):
        return b1.extract(lines, spec)
    i, line = _find(lines, spec)
    loc = f'L{i + 1}'
    row = b1.cells(line)
    if method == 'cell_amount':  # '라벨 | 1,234' 꼴의 마지막 칸 금액
        m = re.search(spec.get('pattern', r'\| ([\d,]+)$'), line)
        if not m:
            raise ValueError('amount_not_found')
        return to_int(m.group(1)), loc
    if method == 'cell_date':  # 마지막 칸 날짜, '-'면 None
        return iso(row[-1]), loc
    if method == 'regex_date':
        m = re.search(spec['pattern'], line)
        if not m:
            raise ValueError('pattern_not_found')
        return iso(m.group(1)), loc
    if method == 'regex_money':  # 숫자+단위(억·백만원) → 원
        m = re.search(spec['pattern'], line)
        if not m:
            raise ValueError('pattern_not_found')
        return korean_money(m.group(1), m.group(2)), loc
    if method == 'regex_int':
        m = re.search(spec['pattern'], line)
        if not m:
            raise ValueError('pattern_not_found')
        return int(m.group(1).replace(',', '')), loc
    if method == 'flag_if_match':
        if not re.search(spec['pattern'], line):
            raise ValueError('flag_pattern_not_found')
        return 'true', loc
    if method == 'text_if_match':
        if not re.search(spec['pattern'], line):
            raise ValueError('text_pattern_not_found')
        return spec['value'], loc
    if method == 'flow_change':  # '차주 | 대주 | 종류 | 기초 | 기초 | 증감 | 증감 | 기말 | 기말'
        nums = [c for c in row if NUMCELL.match(c.strip()) or c.strip() == '-']
        if len(nums) < 6:
            raise ValueError('flow_cells_missing')
        return (0 if nums[2] == '-' else to_int(nums[2])), loc
    if method == 'number_after':
        return number_after(row, spec['keyword']), loc
    if method == 'period_range':
        return period_range(row), loc
    raise ValueError('unknown_method:' + method)
