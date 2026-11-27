"""R10-C3·C4 규칙 기반 추출기 (결정적, 오프라인 시험 대상). 정답표(expected_values.csv)를 읽지 않는다.

두 층으로 나눈다.
1. spec 추출(extract_spec): 사업지·차주 이름을 넣은 행 정규식과 칸 번호로 값 하나를 뽑는다(dev 재현용).
2. 일반 규칙(parse_pf_tables): 이름을 넣지 않은 '부동산 PF(대출) 보증' 표준 표 파서.
   - 세로형(머리글 한 줄 + 데이터 행): 머리글 이름으로 열을 대응시키고 오른쪽 끝을 맞춘다(왼쪽 칸은 병합 셀의 맥락 라벨).
     행 칸 수가 머리글보다 적으면 밀어 맞추지 않고 unparsed 로 떨어뜨린다.
   - 가로형(전치; 첫 칸이 필드 이름, 이후 칸이 사업장): '채무자' 필드 행이 있는 묶음만 쓴다.
   - 단위는 표 바로 위 '(단위 : X)' 줄에서 읽어 레코드마다 들고 다닌다. 그 줄이 '전기'로 시작하면 period=prior.
   - R12 holdout(H01~H10) 사업지 이름이 든 행은 레코드로 내지 않고 개수만 센다.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-c1'))
from c1_extract import cells, find_line, parse_value  # noqa: E402,F401  (R10-C1 고정본 재사용)

UNIT = re.compile(r'\(\s*단위\s*:\s*([^)]+?)\s*\)')
SUBHEADER_CELLS = {'당분기', '당기', '전기', '당분기말', '전기말', '당반기말', '거래처명'}
R12_HOLDOUT_NAMES = ['고덕', '왕숙', '거모', '당왕', '삼성6', '용두', '정비창', '능곡', '구월', '신길우성', '우창']


def norm(text):
    """텍스트 비교용: 공백·쉼표 제거."""
    return re.sub(r'[\s,]', '', text or '')


def parse_cell(text, kind):
    """칸 값 해석. 정수에서 '-'·빈칸은 0이 아니라 None(미기재). 괄호는 음수."""
    text = (text or '').strip()
    if kind == 'int':
        if text in ('', '-'):
            return None
        return parse_value(text, 'int')
    if kind == 'date':
        if not re.search(r'\d{4}[-.]\d{2}[-.]\d{2}', text):
            return None
        return parse_value(text, 'date')
    return text


def extract_spec(lines, spec):
    """spec = {'row', 'nth', 'after', 'group' | 'cell', 'parse', 'zero_dash'} → (값, 줄 번호)."""
    lineno = find_line(lines, spec['row'], spec.get('nth', 0), spec.get('after'))
    line = lines[lineno - 1]
    if spec.get('parse') == 'date_kr':
        # 'YYYY년 M월 D일' — 정규식의 마지막 세 그룹을 날짜로 쓴다
        g = re.search(spec['row'], line).groups()[-3:]
        return f'{int(g[0]):04d}-{int(g[1]):02d}-{int(g[2]):02d}', lineno
    if 'cell' in spec:
        raw = cells(line)[spec['cell']]
    else:
        raw = re.search(spec['row'], line).group(spec.get('group', 1))
    if spec.get('zero_dash') and raw.strip() in ('-', ''):
        return 0, lineno
    return parse_cell(raw, spec.get('parse', 'text')), lineno


_RULES = [
    (lambda s: '유동화증권만기' in s, 'abs_maturity'),
    (lambda s: '보증한도' in s, 'limit'),
    (lambda s: s.startswith('보증금액') and '전체' in s, 'guaranteed_total'),
    (lambda s: s.startswith('보증금액'), 'guaranteed'),
    (lambda s: s.startswith('채무자'), 'borrower'),
    (lambda s: s.startswith('신용보강종류') or s == '신용보강', 'enhancement'),
    (lambda s: '채권기관' in s, 'lender_type'),
    (lambda s: s in ('차입금,기말', '대출잔액', '실행금액'), 'balance'),
    (lambda s: s == '차입금,기초', 'balance_begin'),
    (lambda s: s == '대출기간', 'loan_period'),
    (lambda s: s == '만기일', 'maturity'),
    (lambda s: s in ('대출유형', '유형'), 'loan_type'),
    (lambda s: '책임준공' in s, 'completion_amount'),
    (lambda s: '조기상환' in s, 'early_redemption'),
    (lambda s: s in ('사업지역', '지역'), 'region'),
    (lambda s: s == '사업장구분', 'site_kind'),
    (lambda s: s == 'PF종류', 'pf_kind'),
    (lambda s: '부담률' in s, 'ratio'),
    (lambda s: '특수관계' in s, 'related'),
    (lambda s: '담보와그밖의신용보강' in s, 'other_enhancement'),
]


def canonical(name):
    """머리글·필드 이름 → 표준 키. 모르는 이름은 None."""
    n = re.sub(r'\s', '', name or '')
    if not n:
        return None
    for test, key in _RULES:
        if test(n):
            return key
    return None


def _unit_before(lines, idx, back=4):
    """idx(0부터) 위쪽 몇 줄에서 단위·기간을 찾는다."""
    for j in range(idx - 1, max(-1, idx - 1 - back), -1):
        m = UNIT.search(lines[j])
        if m:
            period = 'prior' if lines[j].lstrip().startswith('전기') else 'current'
            return m.group(1).replace(' ', ''), period
    return None, 'current'


def _is_row_header(row):
    named = [canonical(c) for c in row]
    return 'limit' in named and 'borrower' in named and ('guaranteed' in named or 'guaranteed_total' in named)


def _r12_hit(values):
    joined = ''.join(norm(v) for v in values)
    return any(name in joined for name in R12_HOLDOUT_NAMES)


def _parse_row_table(lines, i, out):
    """세로형: lines[i] 가 머리글. 다음 표 시작 위치(0부터)를 돌려준다."""
    row = cells(lines[i])
    unit, period = _unit_before(lines, i)
    first = next(k for k, c in enumerate(row) if c)
    names = row[first:]
    keys = [canonical(c) for c in names]
    j = i + 1
    nxt = cells(lines[j]) if j < len(lines) else []
    if len(nxt) < 8 and any(c in SUBHEADER_CELLS for c in nxt):
        # 머리글이 두 줄(예: '대출잔액' 아래 '당분기 | 전기')이면 열 대응이 모호하다 → 표 전체를 미파싱으로 둔다
        k = j + 1
        while k < len(lines) and len(cells(lines[k])) >= 2 and not UNIT.search(lines[k]):
            k += 1
        out['unparsed'].append({'line': i + 1, 'reason': 'multi_row_header', 'rows_skipped': k - j - 1})
        return k
    while j < len(lines):
        text = lines[j]
        cur = cells(text)
        if UNIT.search(text) or text.startswith('보증 관련') or (len(cur) >= 8 and _is_row_header(cur)) or len(cur) < 2:
            break
        if len(cur) < len(names):
            if re.search(r'\d', text):
                out['unparsed'].append({'line': j + 1, 'reason': 'cell_count_short', 'cells': len(cur),
                                        'header_cells': len(names)})
            j += 1
            continue
        block = cur[len(cur) - len(names):]
        prefix = cur[:len(cur) - len(names)]
        fields = {k: v for k, v in zip(keys, block) if k}
        if any('합계' in c for c in prefix + block[:1]) or not fields.get('borrower'):
            j += 1
            continue
        if _r12_hit([fields.get('borrower', ''), fields.get('region', '')]):
            out['r12_filtered'] += 1
            j += 1
            continue
        flines = {k: j + 1 for k in fields}
        if 'region' not in fields and prefix and prefix[-1] and canonical(prefix[-1]) is None:
            fields['region'] = prefix[-1]
            flines['region'] = j + 1
        out['records'].append({'layout': 'row', 'period': period, 'unit': unit, 'line': j + 1,
                               'header_line': i + 1, 'fields': fields, 'field_lines': flines})
        j += 1
    return j


def _flush_transposed(block, meta, out):
    if 'borrower' not in block:
        block.clear()
        return
    width = len(block['borrower'][0])
    for col in range(width):
        fields, flines = {}, {}
        for key, (vals, ln) in block.items():
            if col < len(vals):
                fields[key] = vals[col]
                flines[key] = ln
        if not fields.get('borrower'):
            continue
        if _r12_hit([fields.get('borrower', ''), fields.get('region', '')]):
            out['r12_filtered'] += 1
            continue
        out['records'].append({'layout': 'transposed', 'period': meta['period'], 'unit': meta['unit'],
                               'line': flines['borrower'], 'column': col + 1, 'title_line': meta['title_line'],
                               'fields': fields, 'field_lines': flines})
    block.clear()


def _parse_transposed(lines, i, out):
    """가로형: lines[i] 가 '...세부 내역에 대한 공시' 제목. 다음 위치(0부터)를 돌려준다."""
    block, meta = {}, {'period': 'current', 'unit': None, 'title_line': i + 1}
    j = i + 1
    while j < len(lines):
        text = lines[j]
        cur = cells(text)
        if text.startswith('보증 관련'):
            break
        m = UNIT.search(text)
        if m:
            _flush_transposed(block, meta, out)
            meta['unit'] = m.group(1).replace(' ', '')
            meta['period'] = 'prior' if text.lstrip().startswith('전기') else 'current'
            j += 1
            continue
        if len(cur) < 2:
            break
        key = canonical(cur[0])
        if key:
            block[key] = (cur[1:], j + 1)
        j += 1
    _flush_transposed(block, meta, out)
    return j


def parse_pf_tables(lines):
    """→ {'records': [...], 'unparsed': [...], 'r12_filtered': n}."""
    out = {'records': [], 'unparsed': [], 'r12_filtered': 0}
    i = 0
    while i < len(lines):
        row = cells(lines[i])
        if len(row) >= 8 and _is_row_header(row):
            i = _parse_row_table(lines, i, out)
            continue
        if '세부 내역에 대한 공시' in lines[i] and 'PF' in lines[i]:
            i = _parse_transposed(lines, i, out)
            continue
        i += 1
    return out


def row_key(fields):
    """holdout 채점 키(등록부 고정): 채무자명(공백·(주)·㈜·주식회사 제거) + 대출기간(공백 제거)."""
    borrower = re.sub(r'\(주\)|㈜|주식회사|\s', '', fields.get('borrower') or '')
    return borrower + '|' + re.sub(r'\s', '', fields.get('loan_period') or '')
