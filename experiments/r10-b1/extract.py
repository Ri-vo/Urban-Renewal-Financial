"""R10-B1 규칙 기반 추출기.

원문 줄 목록(doc_text.to_lines 결과)에서 행 정규식과 추출 방법으로 값을 뽑는다.
정답표(expected_values.csv)를 읽지 않는다. 값 비교는 validate.py가 한다.
"""
import re

NUM = re.compile(r'^\(?-?[\d,]+\)?$')
RATIO = re.compile(r'^(?:\d{1,3}(?:\.\d+)?%|1\.0+|0\.\d+)$')
PERIOD = re.compile(r"^'?\d{2}\.\d{2}(?:\.\d{2})?\s*[~-]\s*(?:'?\d{2}\.\d{2}(?:\.\d{2})?|공사착공\s*시)$")
DATE_ISO = re.compile(r'(\d{4})[-.](\d{2})[-.](\d{2})')
DATE_KO = re.compile(r'(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일')
DATE_YYMMDD = re.compile(r"^'?(\d{2})\.(\d{2})\.(\d{2})$")


def num(cell):
    text = cell.strip().replace(',', '')
    if text in ('-', ''):
        return 0
    neg = text.startswith('(') and text.endswith(')')
    value = int(text.strip('()'))
    return -value if neg else value


def cells(line):
    return [c.strip() for c in line.split(' | ')]


def _period_index(row):
    for i, c in enumerate(row):
        if PERIOD.match(c):
            return i
    raise ValueError('loan_period_not_found')


def balances(row, n, order):
    """대출기간 칸 바로 앞의 숫자 칸 n개를 (당기, 전기)로 돌려준다."""
    idx = _period_index(row)
    found = []
    for c in reversed(row[:idx]):
        if NUM.match(c) or c == '-':
            found.append(num(c))
            if len(found) == n:
                break
        elif found:
            break  # 숫자 묶음이 끊기면 멈춘다
        # 숫자 묶음 시작 전의 비숫자 칸(차주명 등)은 건너뛴다
    found.reverse()  # 원래 칸 순서
    if len(found) < n:
        raise ValueError('balance_cells_missing')
    if n == 1:
        return {'current': found[0]}
    first, second = found
    return {'current': first, 'prior': second} if order == 'current_first' else {'current': second, 'prior': first}


def guarantee_limit(row):
    for i, c in enumerate(row):
        if RATIO.match(c) and i > 0 and NUM.match(row[i - 1]):
            return num(row[i - 1])
    raise ValueError('limit_not_found')


def maturity(row):
    idx = _period_index(row)
    for c in row[idx + 1:]:
        m = DATE_YYMMDD.match(c)
        if m:
            return f'20{m.group(1)}-{m.group(2)}-{m.group(3)}'
        m = DATE_ISO.search(c)
        if m:
            return '-'.join(m.groups())
    raise ValueError('maturity_not_found')


def ko_date(text):
    m = DATE_KO.search(text)
    if not m:
        raise ValueError('ko_date_not_found')
    return f'{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'


def iso_dates(row):
    return ['-'.join(m.groups()) for c in row for m in [DATE_ISO.fullmatch(c.strip())] if m]


def footnote_segment(line, site_regex):
    for seg in re.split(r'\(\*\d+\)', line):
        if re.search(site_regex, seg):
            return seg
    raise ValueError('footnote_segment_not_found')


def extract(lines, spec):
    """spec: dict(row, method, [args]). 반환: (value, locator)."""
    rx = re.compile(spec['row'])
    skip = spec.get('skip', 0)
    for i, line in enumerate(lines):
        if not rx.search(line):
            continue
        if skip:
            skip -= 1
            continue
        row = cells(line)
        method = spec['method']
        if method == 'balance':
            value = balances(row, spec.get('n', 2), spec.get('order', 'current_first'))[spec['which']]
        elif method == 'limit':
            value = guarantee_limit(row)
        elif method == 'maturity':
            value = maturity(row)
        elif method == 'conversion_footnote':
            m = re.search(r'([\d,]+)천원은 브릿지론 대출잔액으로 (\d{4})년 (\d{1,2})월 (\d{1,2})일 본PF로 전환', line)
            value = num(m.group(1)) if spec['which'] == 'amount' else f'{m.group(2)}-{int(m.group(3)):02d}-{int(m.group(4)):02d}'
        elif method == 'repaid_footnote':
            seg = footnote_segment(line, spec['site'])
            if '전부 상환되어 해제' not in seg:
                raise ValueError('not_released')
            value = 'repaid_by_as_of'
        elif method == 'regex':
            value = re.search(spec['pattern'], line).group(1)
            if spec.get('as_int'):
                value = num(value)
        elif method == 'literal_if_match':
            value = spec['value']
        elif method == 'ko_date_cell':
            value = ko_date(row[spec['cell']])
        elif method == 'first_iso_date':
            value = iso_dates(row)[0]
        elif method == 'iso_range':
            dates = iso_dates(row)
            value = f'{dates[0]}~{dates[1]}'
        elif method == 'month_range':
            m = re.search(r'(\d{2}\.\d{2})-(\d{2}\.\d{2})', line)
            if m:
                value = f'{m.group(1)}-{m.group(2)}'
            else:
                months = [c for c in row if re.fullmatch(r'\d{2}\.\d{2}', c)]
                value = f'{months[0]}-{months[1]}'
        else:
            raise ValueError('unknown_method')
        return value, f'L{i + 1}'
    raise LookupError('row_not_found')
