"""R10-C1·C2 규칙 기반 추출기 (결정적, 오프라인 시험 대상).

두 층으로 나눈다.
1. spec 추출(extract_spec): 사업지·대주 이름을 넣은 행 정규식으로 값 하나를 뽑는다(dev 재현용, R10-B2 방식).
2. 일반 규칙(parse_borrowing_tables, priority_labels, trust_ranks): 이름을 넣지 않은 표 파서. dev 공시로 만들고
   해시를 고정한 뒤 처음 보는 차주(holdout) 공시에 한 번만 돌려 차주 단위 전이(E5)를 잰다.
정답표(expected_values.csv)를 읽지 않는다. 값 비교는 파이프라인이 한다.
"""
import re

AMOUNT = re.compile(r'^\(?-?[\d,]+\)?$')
RATE_CELL = re.compile(r'^(?:연\s*)?\d{1,2}(?:\.\d+)?\s*%?(?:\s*[~∼-]\s*\d{1,2}(?:\.\d+)?\s*%?)?$')
TRANCHE_CELL = re.compile(r'^(Tranch(?:e)?\s?[A-Z](?:-\d)?|별건)$')
TOTAL_CELL = re.compile(r'^(?:합\s*계|소\s*계)')
HEADER_HINT = re.compile(r'차\s*입\s*처|대주|금융기관')
HEADER_RATE = re.compile(r'이자율')


def cells(line):
    return [c.strip() for c in line.split(' | ')]


def parse_value(text, kind):
    text = text.strip()
    if kind == 'int':
        neg = text.startswith('(') and text.endswith(')')
        value = int(re.sub(r'[^\d]', '', text))
        return -value if neg else value
    if kind == 'float':
        return float(re.search(r'\d+(?:\.\d+)?', text).group(0))
    if kind == 'date':
        m = re.search(r'(\d{4})[-.](\d{2})[-.](\d{2})', text)
        return '-'.join(m.groups())
    return text


def find_line(lines, row, nth=0, after=None):
    """row 정규식이 맞는 줄 번호(1부터). after 정규식이 있으면 그 줄 뒤에서만 찾는다."""
    start = 0
    if after:
        rx_after = re.compile(after)
        start = next(i for i, line in enumerate(lines) if rx_after.search(line)) + 1
    rx = re.compile(row)
    hits = [i for i in range(start, len(lines)) if rx.search(lines[i])]
    if not hits:
        raise ValueError('row_not_found')
    return hits[nth] + 1


def extract_spec(lines, spec):
    """spec = {'row', 'group'(기본 1), 'parse', 'nth', 'after'} → (값, 줄 번호)."""
    lineno = find_line(lines, spec['row'], spec.get('nth', 0), spec.get('after'))
    m = re.search(spec['row'], lines[lineno - 1])
    raw = m.group(spec.get('group', 1))
    return parse_value(raw, spec.get('parse', 'text')), lineno


def _is_header(row):
    joined = ' '.join(row)
    return bool(HEADER_HINT.search(joined) and HEADER_RATE.search(joined))


def parse_borrowing_tables(lines):
    """차입처·이자율 머리글이 있는 표의 행을 (트랜치, 대주, 이자율 원문, 당기, 전기, 줄)로 돌려준다.

    - 트랜치 라벨(Tranch A·Tranche B·별건)은 나온 행부터 다음 라벨 전까지 이어 붙인다(병합 셀 대응).
    - 대주 칸이 비고 이자율·금액만 있는 행(같은 대주의 둘째 행)은 직전 대주를 잇는다.
    - 합계·소계 행에서 표가 끝난다. 금액 칸이 '-'이면 0.
    """
    out, in_table, tranche, lender = [], False, None, None
    for i, line in enumerate(lines, 1):
        row = cells(line)
        if _is_header(row):
            in_table, tranche, lender = True, None, None
            continue
        if not in_table:
            continue
        if TOTAL_CELL.match(row[0]):
            in_table = False
            continue
        rate_idx = next((k for k, c in enumerate(row) if RATE_CELL.match(c) or c == '-'), None)
        if rate_idx is None:
            in_table = False  # 표 밖 문장
            continue
        label = next((c for c in row if TRANCHE_CELL.match(c)), None)
        names = [c for c in row[:rate_idx] if c and not TRANCHE_CELL.match(c) and not AMOUNT.match(c)]
        if label:
            tranche = 'Tranch ' + re.sub(r'^Tranch(?:e)?\s?', '', label) if label != '별건' else '별건'
        elif len(names) >= 2:
            tranche = None  # 차입 종류 칸 + 대주 칸이 새로 나오면 새 묶음(라벨 없음)
        if names:
            lender = names[-1]
        amounts = [c for c in row[rate_idx + 1:] if AMOUNT.match(c) or c == '-']
        if not amounts or lender is None:
            continue
        if row[rate_idx] == '-' and len(amounts) == 1:
            # 병합 셀로 칸이 빠진 행: '-'가 이자율인지 당기 잔액인지 알 수 없다
            out.append({'tranche': tranche, 'lender': lender, 'rate_text': None, 'current': None,
                        'prior': None, 'line': i, 'ambiguous': True})
            continue
        cur = 0 if amounts[0] == '-' else parse_value(amounts[0], 'int')
        prior = None
        if len(amounts) > 1:
            prior = 0 if amounts[1] == '-' else parse_value(amounts[1], 'int')
        out.append({'tranche': tranche, 'lender': lender, 'rate_text': row[rate_idx],
                    'current': cur, 'prior': prior, 'line': i})
    return out


PRIORITY_LABEL = re.compile(r'Tranch(?:e)?\s?([A-Z])\s?\(([가-힣]+순위)\)')
TRUST_RANK = re.compile(r'제?\s?(\d)\s?순위\s?우선수익권')


def priority_labels(lines):
    """'Tranch A(선순위)' 형태의 순위 라벨 → [(트랜치, 라벨, 줄)] (중복 제거, 처음 나온 줄)."""
    seen, out = set(), []
    for i, line in enumerate(lines, 1):
        for m in PRIORITY_LABEL.finditer(line):
            key = (m.group(1), m.group(2))
            if key not in seen:
                seen.add(key)
                out.append({'tranche': 'Tranch ' + m.group(1), 'label': m.group(2), 'line': i})
    return out


def trust_ranks(lines):
    """'제 1순위 우선수익권(증서)' 행의 (순위, 우선수익자, 금액, 줄). 같은 (순위, 수익자)는 처음만."""
    seen, out = set(), []
    for i, line in enumerate(lines, 1):
        row = cells(line)
        for k, c in enumerate(row):
            m = TRUST_RANK.search(c)
            if not m or k + 1 >= len(row):
                continue
            rest = row[k + 1:]
            holder = next((x for x in rest if x and not AMOUNT.match(x)), None)
            amount = next((parse_value(x, 'int') for x in rest if AMOUNT.match(x) and x != '-'), None)
            key = (m.group(1), holder)
            if holder and amount is not None and key not in seen:
                seen.add(key)
                out.append({'rank': int(m.group(1)), 'holder': holder, 'amount': amount, 'line': i})
            break
    return out
