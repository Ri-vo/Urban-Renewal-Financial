"""C2 일반 규칙(차주 이름을 넣지 않음). dev 공시로 만들고 해시를 고정한 뒤 holdout 차주에 한 번만 돌린다.

차입금 표는 R10-C1 c1_extract.parse_borrowing_tables(고정본)를 그대로 쓴다.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-c1'))
from c1_extract import parse_borrowing_tables, parse_value  # noqa: E402,F401

UNIT = re.compile(r'단\s*위\s*[:：]?\s*(백만원|천원|원)')
INTEREST = re.compile(r'^(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨ\d]+\.\s?)?(?:금융비용 \| )?이\s?자\s?비\s?용(?:\s?\(주석[^)]*\))? \| \(?([\d,]+)\)?')
FEES = re.compile(r'^(?:\d+\.\s?)?지급수수료(?:\s?\([^)]*\))? \| \(?([\d,]+)\)?')
CAP_ROW = re.compile(r'자본화(?:된|한)? 차입원가[^|]*\|(?: [^|\d][^|]* \|)? ([\d,]+)')
CAP_SENT = re.compile(r'차입원가(?: 등)? ([\d,]+)(천원|원|백만원)(?:\([^)]*\))?을 자본화')
CAP_RATE = re.compile(r'자본화\s?이자율[^|]*\| ([\d.]+)\s?%')
UNIT_FACTOR = {'원': 1, '천원': 1000, '백만원': 1_000_000}


def unit_before(lines, idx):
    """idx(0부터) 줄 위로 가장 가까운 '단위' 표기."""
    for j in range(idx, max(-1, idx - 400), -1):
        m = UNIT.search(lines[j])
        if m:
            return m.group(1)
    return None


def _first(lines, rx):
    for i, line in enumerate(lines):
        m = rx.search(line)
        if m:
            return i, m
    return None, None


def interest_expense(lines):
    """처음 나오는 이자비용 행의 첫 금액(당기)과 단위, 줄 번호. 원 단위로도 돌려준다."""
    i, m = _first(lines, INTEREST)
    if m is None:
        return None
    unit = unit_before(lines, i)
    value = parse_value(m.group(1), 'int')
    return {'value': value, 'unit': unit, 'krw': value * UNIT_FACTOR[unit] if unit else None, 'line': i + 1}


def fees_paid(lines):
    i, m = _first(lines, FEES)
    if m is None:
        return None
    unit = unit_before(lines, i)
    value = parse_value(m.group(1), 'int')
    return {'value': value, 'unit': unit, 'krw': value * UNIT_FACTOR[unit] if unit else None, 'line': i + 1}


def capitalized_cost(lines):
    """자본화 차입원가: 표 행('자본화된 차입원가 | ... | 금액') 또는 문장('차입원가 등 N천원을 자본화')."""
    i, m = _first(lines, CAP_SENT)
    if m is not None:
        return {'value': parse_value(m.group(1), 'int'), 'unit': m.group(2), 'line': i + 1}
    i, m = _first(lines, CAP_ROW)
    if m is not None:
        return {'value': parse_value(m.group(1), 'int'), 'unit': unit_before(lines, i), 'line': i + 1}
    # 표가 '자본화된 차입원가 | 자산 | - | -' 다음 줄에 자산별 금액을 잇는 형태: 첫 금액 칸을 더한다
    i = next((k for k, line in enumerate(lines) if line.startswith('자본화된 차입원가 |')), None)
    if i is None:
        return None
    total, used = 0, []
    for k in range(i, min(i + 6, len(lines))):
        if k > i and ('자본화' in lines[k] or '|' not in lines[k]):
            break
        cells = [c.strip() for c in lines[k].split(' | ')]
        amt = next((c for c in cells[1:] if re.fullmatch(r'[\d,]+|-', c)), None)
        if amt is None:
            break
        total += 0 if amt == '-' else parse_value(amt, 'int')
        used.append(k + 1)
    return {'value': total, 'unit': unit_before(lines, i), 'line': used[-1] if used else i + 1, 'rows': used}


def capitalization_rate(lines):
    i, m = _first(lines, CAP_RATE)
    return None if m is None else {'value': float(m.group(1)), 'line': i + 1}
