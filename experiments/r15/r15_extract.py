"""R15 추출 규칙(사업지·대주 이름을 넣지 않은 일반 규칙).

- cells(line): ' | ' 로 나눈 칸.
- parse_number(text): '1,234' → 1234, '(1,234)' → -1234, '38.8%' → Decimal('38.8'), '-'·'' → None.
- to_iso(text): '27.02.26'·'2027-02-26'·'2027년 02월 26일' → '2027-02-26'.
- parse_sales_rate_table(lines): HL D&I 증권신고서식 '[최근 주택사업 분양률 현황]' 표 → 행 목록.
"""
import re
from decimal import Decimal, InvalidOperation

SEP = ' | '
_NUM = re.compile(r'^\(?-?[\d,]+(\.\d+)?\)?%?$')


def cells(text):
    return [c.strip() for c in text.split('|')]


def parse_number(text):
    if text is None:
        return None
    t = text.strip().replace(' ', '')
    if t in ('', '-', '－', '—'):
        return None
    if not _NUM.match(t):
        return None
    neg = t.startswith('(') and t.endswith(')')
    t = t.strip('()').rstrip('%').replace(',', '')
    try:
        val = Decimal(t)
    except InvalidOperation:
        return None
    if neg:
        val = -val
    return int(val) if val == val.to_integral_value() and '.' not in t else val


def to_iso(text):
    t = text.strip()
    m = re.match(r'^(\d{4})[-.](\d{2})[-.](\d{2})$', t)
    if m:
        return f'{m[1]}-{m[2]}-{m[3]}'
    m = re.match(r'^(\d{2})\.(\d{2})\.(\d{2})$', t)
    if m:
        return f'20{m[1]}-{m[2]}-{m[3]}'
    m = re.match(r'^(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일$', t)
    if m:
        return f'{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}'
    return None


_RATE = re.compile(r'^\d+(\.\d+)?%$')


def _rate_or_text(text):
    t = text.strip()
    if _RATE.match(t):
        return Decimal(t.rstrip('%'))
    return t or None


def parse_sales_rate_table(lines):
    """'분양률 현황' 제목 뒤 첫 '사업명' 머리글 행부터 '자료'로 시작하는 줄 전까지 읽는다.

    각 행의 마지막 5칸을 도급금액·세대수·진행률·분양률(기준일)·분양률(제출일)로, 그 앞 칸을 사업명으로 본다.
    병합 셀(구분·연도)이 빠진 행도 같은 규칙으로 읽는다. 반환: {'title_line', 'header_line', 'unit_text', 'rows'}.
    """
    title = next((i for i, t in enumerate(lines) if '분양률 현황' in t and t.strip().startswith('[')), None)
    if title is None:
        return None
    header = next((i for i in range(title, min(title + 6, len(lines)))
                   if '사업명' in lines[i] and '분양률' in lines[i]), None)
    if header is None:
        return None
    unit_text = next((lines[i] for i in range(title, header) if '단위' in lines[i]), None)
    rows = []
    i = header + 1
    while i < len(lines):
        t = lines[i]
        if t.strip().startswith('자료') or '|' not in t:
            break
        c = cells(t)
        if len(c) >= 6:
            rows.append({'line': i + 1, 'site_name': c[-6], 'contract_amount': parse_number(c[-5]),
                         'units_total': parse_number(c[-4]), 'construction_progress': _rate_or_text(c[-3]),
                         'sales_rate_as_of': _rate_or_text(c[-2]), 'sales_rate_filing': _rate_or_text(c[-1])})
        i += 1
    return {'title_line': title + 1, 'header_line': header + 1, 'header': lines[header],
            'unit_text': unit_text, 'rows': rows}


DEFINITION_TERMS = ['LTV', 'LTC', 'DSCR', '담보인정비율', '분양률', '분양율', '부족액', '상환재원', '대출비율', '담보비율', '사업성 평가', '사업성평가']


def definition_scan(lines):
    """정의 탐색어별 적중 줄 번호(1부터)."""
    return {term: [i + 1 for i, t in enumerate(lines) if term in t] for term in DEFINITION_TERMS}
