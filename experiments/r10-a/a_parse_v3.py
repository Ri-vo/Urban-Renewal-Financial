"""R10-A 일반 표 파서 세 번째 판(v3, 결정적, 오프라인 시험 대상).

v2 변경(근거는 모두 dev 공시: 첫 판 dev + 첫 판 holdout(첫 실행 뒤 dev 로 전환)):
  1. 같은 표준 필드가 가로형 행·세로형 칸에 둘 이상이면 행/칸 이름의 기간 표시(기말·당기 / 기초·전기)로 당기를 정하고,
     못 정하면 표 레코드를 차단한다(duplicate_field_rows, fail-closed). 근거: DL이앤씨 20261113001106 '기초/기말 차입금(사채 포함)',
     금호건설 20261112000211 '대출잔액 (전기)/(당기)'. 첫 판은 첫 행을 써서 22행이 틀린 값으로 자동 사용됐다.
  2. '조기상환 대상금액'(금액 칸)을 조기상환 조항과 다른 키로 둔다(IPARK 20261113001082). ENG 'Borrowings, beginning/end balance' 대응.
  3. 합계가 여럿이면 각 합계를 바로 앞 묶음 합 또는 처음부터 누적 합과 대조한다(첫 판은 검산하지 않음). 어긋나면 차단.
  4. 가로형 열 경로 중간에 '합계'가 있어도 마지막 이름이 합계가 아니고 채무자가 있으면 레코드로 본다(DL '모든 공동영업의 합계' 아래 사업장).
  5. 가로형 표에서 머리글 폭보다 오른쪽 칸에 값이 있으면 그 열을 미파싱으로 기록하고 표 레코드도 차단한다(R10-C ②의 가로형 판).
  6. 같은 공시 안 다른 표의 같은 (채무자, 대출기간) 당기 대출잔액이 서로 엇갈리면 차단(cross_table_mismatch).
  7. PF종류 칸만 있고 대출유형 칸이 없으면 PF종류를 loan_type 으로 쓴다(a_criteria 정의, 신세계건설 20260316001043).

v3 추가:
  - 책임준공 보증한도를 보증한도와 분리하고 '(주N)'·'(*N)' 각주를 뗀 뒤 머리글을 대응한다.
  - '대출만기일'과 일반 '만기일'을 구분하고, B 계열에서 머리글 위치로 대출 만기·약정 한도를 읽는다.

첫 판 설명: 정답표를 읽지 않는다. 사업지·차주 이름을 넣지 않는다.

입력은 a_grid.parse() 결과(줄 + COLSPAN/ROWSPAN 을 펼친 격자 + ENG 라벨). 두 계열을 다룬다.

A. 시공사 부동산 PF(대출) 보증 표
   - 가로형: 첫 열에 필드 이름이 4개 이상(채무자 포함)이면 제목과 무관하게 가로형으로 본다(R10-C handoff ①).
     열마다 레코드 하나. 머리글 행(필드 이름 행 위)의 같은 열 글자를 '열 경로'로 모은다. 경로에 '합계'가 있는 열은
     레코드로 내지 않고 합계 검산에 쓴다.
   - 세로형: 한 행에 필드 이름이 3개 이상(채무자 + 금액 1개 이상)이면 머리글. 바로 아래 행의 글자가 모두 머리글의
     가로 병합 칸 아래에만 있으면 둘째 머리글로 합친다(대우 II장 '채무자|채무자명·특수관계자', '대출잔액|날짜' 형태).
   - 머리글 없는 열(머리글 오른쪽)에 값이 있는 행은 레코드로 내지 않고 미파싱(fail-closed)으로 떨어뜨린다(handoff ②).
     칸 위치는 격자 열 번호로만 정한다(handoff ③: 오른쪽 맞춤·칸 수 세기를 쓰지 않는다).
B. 차주 감사보고서 차입금 표
   - 머리글에 대주 칸(차입처·금융기관·대주·차입기관)과 이자율 칸이 있는 표. 대주는 머리글 위치의 칸에서 읽는다.
     대주 칸 이름이 없고 '구분'+'내역' 칸이 있으면 '구분'을 대주 칸으로 쓰되 조직명 비율로 확인한다.
   - 병합으로 빠진 대주는 격자(ROWSPAN)가 채운다. 트랜치 라벨은 어느 칸에 있든 'Tranch(e) X' 를 찾는다.

공통: '-'·빈칸은 null(0 아님), 괄호는 음수, 단위는 표 위 '(단위 : X)'. 필수 필드가 없거나 검산이 어긋나면 auto_use=False.
필드 이름 대응(ENG·한글)은 모두 dev 공시에서 본 것이다(주석의 근거 공시 참고).
"""
import re

from a_grid import cell_text

PARSER_VERSION = 'r10-a-parse-3'
UNIT = re.compile(r'\(\s*단위\s*[:：]\s*([^)]+?)\s*\)')
FOOTNOTE = re.compile(r'\((?:주\d+|\*\d+)\)')
UNIT_SCALE = {'원': 1, '천원': 1_000, '백만원': 1_000_000, '억원': 100_000_000, '십억원': 1_000_000_000}
AMOUNT = re.compile(r'^\(?-?[\d,]+(?:\.\d+)?\)?$')
DATE_HDR = re.compile(r'^(\d{4})[.\-/]\s?(\d{1,2})[.\-/]\s?(\d{1,2})\.?$')
TOTAL = re.compile(r'합\s*계|소\s*계|총\s*계|^계$|\s계$')  # '계'·'단독사업 계'(GS 20261113000557, HL D&I 20261116001858)
R12_NAMES = ['고덕', '왕숙', '거모', '당왕', '삼성6', '용두', '정비창', '능곡', '구월', '신길우성', '우창']

# ENG 라벨 → 표준 키. 근거: 대우 20261113001461·태영 20261116001348·HL D&I 20261116001858·서희 20261113001569·코오롱 20261117000120
ENG_A = [
    (r'^Debtor', 'borrower'),
    (r'^Classes of credit enhancements', 'enhancement'),
    (r'^Other types of credit reinforcement', 'enhancement_other'),
    (r'^Guarantee limit amount', 'guarantee_limit'),
    (r'^Guarantee burden rate', 'burden_ratio'),
    (r'^(Guarantee amount|Provision of guarantees)', 'guaranteed_amount'),
    (r'^Whether it is a related party', 'related'),
    (r'^Type of creditor institution', 'lender_type'),
    (r'^Borrowings, maturity', 'abs_maturity'),
    (r'^Borrowings, beginning', 'loan_balance_begin'),  # v2: IPARK 20261113001082 '전기말 대출잔액'
    (r'^Borrowings, end', 'loan_balance'),  # 같은 표 '대출잔액'
    (r'^Amount subject early repayment, beginning', 'early_redemption_amount_begin'),  # 같은 표
    (r'^Amount subject early repayment', 'early_redemption_amount'),
    (r'^Borrowings$', 'loan_balance'),
    (r'^Loan period', 'loan_period'),
    (r'^Securitized securities maturity date', 'abs_maturity'),
    (r'^Maturity date', 'maturity_generic'),  # HL D&I 20260317000824·GS 20261113000557: 뜻은 _maturity_keys 가 정한다
    (r'^Loan type', 'loan_type'),
    (r'^Commitments for responsibility completion', 'completion_amount'),
    (r'^Early repayment clause', 'early_redemption'),
    (r'^Business area', 'region'),
    (r'^Business place type', 'site_kind'),
    (r'^(Other matters|Description of commitments|Remarks)', 'other'),
]
# 한글 필드 이름(공백 제거) → 표준 키. 위에서부터 먼저 맞는 것. 근거 공시는 ENG_A 와 같고 GS 20261113000557(세로형) 추가
KO_A = [
    (lambda s: s.startswith('채무자'), 'borrower'),
    (lambda s: '담보와그밖의신용보강' in s, 'other'),
    (lambda s: s.startswith('기타신용보강'), 'enhancement_other'),
    (lambda s: s.startswith('신용보강'), 'enhancement'),
    (lambda s: s.startswith('보증한도'), 'guarantee_limit'),
    (lambda s: '부담률' in s or '부담율' in s, 'burden_ratio'),
    (lambda s: s.startswith('보증금액'), 'guaranteed_amount'),
    (lambda s: s.startswith('기업의보증금액'), 'guaranteed_amount'),  # HL D&I 20261116001858 '제공한 채무보증 약정내역'
    (lambda s: s.startswith('피보증처'), 'borrower'),  # 같은 표
    (lambda s: s == '보증내역', 'enhancement'),  # 같은 표('조건부 채무인수 및 자금보충')
    (lambda s: s == '채권자', 'creditor'),  # 서희 20260814002224 지급보증 세부내역
    (lambda s: s == '보증내용', 'guarantee_content'),  # 같은 표
    (lambda s: s.startswith('특수관계') or s.startswith('특관자'), 'related'),
    (lambda s: s.startswith('채권기관') or s.startswith('채권기간'), 'lender_type'),  # GS 원문 '채권기간 종류'
    (lambda s: s.startswith('전기대출잔액') or s.startswith('전기말대출잔액'), 'loan_balance_prior'),  # v2: IPARK
    (lambda s: s.startswith('당기대출잔액'), 'loan_balance'),
    (lambda s: s.startswith('대출잔액') or s.startswith('실행금액') or s in ('차입금,기말', '차입금(사채포함)'), 'loan_balance'),
    (lambda s: s == '차입금,기초', 'loan_balance_begin'),
    (lambda s: s == '차입금,만기' or s.startswith('유동화증권만기'), 'abs_maturity'),
    (lambda s: s == '만기일', 'maturity_generic'),
    (lambda s: s.startswith(('대출만기일', '차입만기일')), 'loan_maturity'),
    (lambda s: s.startswith('대출기간'), 'loan_period'),
    (lambda s: s.startswith('대출유형') or s == '유형', 'loan_type'),
    (lambda s: s.startswith('PF종류'), 'pf_kind'),
    (lambda s: s.startswith('책임준공'), 'completion_amount'),
    (lambda s: s.startswith('조기상환') and '금액' in s, 'early_redemption_amount'),  # v2: IPARK '조기상환 대상금액'
    (lambda s: s.startswith('조기상환'), 'early_redemption'),
    (lambda s: s.startswith('사업지역'), 'region'),
    (lambda s: s.startswith('사업장구분') or s == '사업구분', 'site_kind'),
    (lambda s: s.startswith('기타사항') or s.startswith('약정에대한설명') or s.startswith('지급보증에대한비고'), 'other'),
]
INT_FIELDS = {'guarantee_limit', 'guaranteed_amount', 'loan_balance', 'loan_balance_prior', 'loan_balance_begin',
              'completion_amount', 'completion_guarantee_limit'}
AMOUNT_KEYS = {'guarantee_limit', 'guaranteed_amount', 'loan_balance'}
SUBHEADER_CURRENT = re.compile(r'^(당기|당분기|당반기)(말)?$')
SUBHEADER_PRIOR = re.compile(r'^전기(말)?$')


def squash(text):
    return re.sub(r'\s', '', text or '')


def norm_name(text):
    """채무자·대주 비교용: 공백·(주)·㈜·주식회사 제거."""
    return re.sub(r'\(주\)|㈜|주식회사|\s', '', text or '')


def match_on(borrower, period):
    return 'row:' + norm_name(borrower) + '|' + squash(period)


KO_SPECIFIC = {'loan_balance_begin', 'loan_balance_prior', 'pf_kind', 'loan_maturity'}

# v2: 같은 키가 둘 이상일 때 행/칸 이름의 기간 표시
LABEL_CUR = re.compile(r'기말|당기|당분기|당반기')
LABEL_PRI = re.compile(r'기초|전기|전분기|전반기')
# 중복이면 차단할 키(값을 내는 필드). 그 밖의 키(사업지역·비고 등)는 첫 행을 쓰고 차단하지 않는다
DUP_CORE = {'borrower', 'enhancement', 'guarantee_limit', 'guaranteed_amount', 'loan_balance', 'loan_period', 'abs_maturity',
            'loan_maturity', 'maturity_generic', 'loan_type', 'completion_amount', 'completion_guarantee_limit',
            'lender_type', 'pf_kind', 'early_redemption'}


def label_period(label):
    s = squash(label)
    cur, pri = bool(LABEL_CUR.search(s)), bool(LABEL_PRI.search(s))
    if cur and not pri:
        return 'current'
    if pri and not cur:
        return 'prior'
    return None


def resolve_duplicates(entries):
    """entries = [(키, 이름 글자)] 순서대로 → (새 키 목록, 못 정한 키 집합).
    같은 키가 둘 이상이면 이름의 기간 표시로 당기 하나를 정한다. 당기 1개 + 나머지 전기면 나머지는 '_prior'(정수 필드) 또는 None.
    못 정하면 그 키를 ambiguous 로 돌려준다(DUP_CORE 키만; 호출한 쪽이 차단한다)."""
    keys = [k for k, _ in entries]
    out, ambiguous = list(keys), set()
    for key in sorted({k for k in keys if k and keys.count(k) > 1}):
        idx = [i for i, k in enumerate(keys) if k == key]
        periods = [label_period(entries[i][1]) for i in idx]
        cur = [i for i, per in zip(idx, periods) if per == 'current']
        if len(cur) == 1 and all(per == 'prior' for i, per in zip(idx, periods) if i != cur[0]):
            for i in idx:
                if i != cur[0]:
                    out[i] = (key + '_prior') if key in INT_FIELDS else None
        elif key in DUP_CORE:
            ambiguous.add(key)
    return out, ambiguous


def _ko_key(label):
    s = FOOTNOTE.sub('', squash(label))
    if not s:
        return None
    for test, key in KO_A:
        if test(s):
            return key
    return None


def canon_a(label, eng=''):
    """ENG 라벨 우선(같은 한글 '만기일'이 유동화증권 만기·대출 만기로 갈린다, HL D&I 20260317000824).
    단 한글이 더 좁은 뜻(기초·전기·PF종류)이면 한글을 쓴다(서희 '차입금, 기초/기말'이 ENG 둘 다 Borrowings, 20250321001971)."""
    ko = _ko_key(label)
    if ko and '책임준공' in squash(label) and '보증한도' in squash(label):
        return 'completion_guarantee_limit'
    eng_key = None
    if eng:
        for pattern, key in ENG_A:
            if re.search(pattern, eng):
                eng_key = key
                break
    if ko in KO_SPECIFIC:
        return ko
    return eng_key or ko


def parse_int(text):
    """'1,234'→1234, '(1,234)'→-1234, '-'·''→None. 소수·글자가 섞이면 ValueError."""
    t = (text or '').strip()
    if t in ('', '-', '－', '—'):
        return None
    if not AMOUNT.match(t) or '.' in t:
        raise ValueError('not_int:' + t[:20])
    neg = t.startswith('(') and t.endswith(')')
    v = int(re.sub(r'[^\d]', '', t))
    return -v if neg or t.startswith('-') else v


def _unit_period(lines, start_line, back=4):
    """start_line(1부터; 표 첫 줄 또는 머리글 줄) 바로 위 back 줄에서 단위와 기간(current/prior)을 찾는다.
    머리글 위 표 안 줄('(단위: 천원)' 칸)도 포함하려면 머리글 줄을 넘기고 back 을 늘린다."""
    for j in range(start_line - 2, max(-1, start_line - 2 - back), -1):
        if j < 0:
            break
        m = UNIT.search(lines[j])
        if m:
            text = lines[j]
            period = 'prior' if re.search(r'^\s*전기|^\s*\|?\s*전기', text) else 'current'
            return m.group(1).replace(' ', ''), period, j + 1
    return None, None, None


def _row_texts(row):
    return [cell_text(c) for c in row]


def _first_line(table, r):
    return table['row_lines'][r]


def _r12_hit(*values):
    joined = ''.join(squash(v) for v in values)
    return [n for n in R12_NAMES if n in joined]


# ---------------------------------------------------------------- A. 가로형
def _transposed_labels_full(table):
    """첫 열의 표준 키 → 행 번호, 당기를 못 정한 중복 키, 만기 뜻 미정 여부."""
    entries, rows = [], []
    for r, row in enumerate(table['grid']):
        if not row or row[0] is None:
            continue
        key = canon_a(cell_text(row[0]), row[0]['eng'])
        if key:
            entries.append((key, cell_text(row[0])))
            rows.append(r)
    maturity_keys, unspecified_maturity = _maturity_keys([key for key, _ in entries])
    keys, ambiguous = resolve_duplicates([(key, label) for key, (_, label) in zip(maturity_keys, entries)])
    out = {}
    for key, r in zip(keys, rows):
        if key and key not in out:
            out[key] = r
    if 'pf_kind' in out and 'loan_type' not in out:
        out['loan_type'] = out.pop('pf_kind')  # v2: a_criteria loan_type 정의(유형·대출유형·PF종류)
    return out, ambiguous, unspecified_maturity


def _transposed_labels(table):
    return _transposed_labels_full(table)[0]


def is_transposed(table):
    labels = _transposed_labels(table)
    return 'borrower' in labels and len(labels) >= 4


def _parse_transposed(table, lines, out):
    grid = table['grid']
    labels, ambiguous, unspecified_maturity = _transposed_labels_full(table)
    first_field_row = min(labels.values())
    unit, period, unit_line = _unit_period(lines, table['start_line'])
    width = max(len(r) for r in grid)
    # v2: 머리글(필드 이름 행 위) 폭. 머리글 행이 있으면 그보다 오른쪽 열의 값은 열 대응을 믿을 수 없다
    # (격자는 행 길이를 맞추므로 글자가 있는 머리글 칸의 오른쪽 끝으로 잰다)
    head_width = max((c + 1 for r in range(first_field_row) for c, cell in enumerate(grid[r])
                      if cell is not None and cell_text(cell).strip(' 　')), default=None)
    totals, records, others = [], [], []
    has_extra_cells = False
    for c in range(1, width):
        if head_width is not None and c >= head_width:
            if any(row[c] is not None and row[c]['origin'] and squash(cell_text(row[c])) not in ('', '-', '－', '—')
                   for row in grid[first_field_row:] if c < len(row)):
                has_extra_cells = True
                out['unparsed'].append({'table': table['index'], 'line': table['start_line'], 'column': c + 1,
                                        'reason': 'cells_beyond_header'})
            continue
        path = []
        for r in range(first_field_row):
            if c < len(grid[r]) and grid[r][c] is not None:
                t = cell_text(grid[r][c])
                if t and t != '　' and (not path or path[-1] != t):
                    path.append(t)
        fields, flines, raw = {}, {}, {}
        for key, r in labels.items():
            cell = grid[r][c] if c < len(grid[r]) else None
            if cell is None or not cell['origin']:
                continue
            raw[key] = cell_text(cell)
            fields[key] = raw[key]
            flines[key] = table['row_lines'][r]
        has_borrower = bool(squash(fields.get('borrower'))) and fields.get('borrower') != '-'
        # v2: 마지막 경로 이름이 합계면 합계 열. 중간 이름에만 합계가 있으면 채무자가 없을 때만 합계로 본다
        is_total = bool(path) and bool(TOTAL.search(path[-1]) or (not has_borrower and any(TOTAL.search(p) for p in path)))
        if is_total:
            totals.append({'column': c + 1, 'path': path, 'fields': fields, 'pos': c})
            continue
        if not squash(fields.get('borrower')) or fields.get('borrower') in ('-',):
            if any(squash(v) not in ('', '-') for k, v in fields.items() if k in AMOUNT_KEYS):
                out['unparsed'].append({'table': table['index'], 'line': flines.get('loan_balance') or table['start_line'],
                                        'column': c + 1, 'reason': 'amount_without_borrower'})
                others.append({'fields': fields, 'pos': c})
            continue
        records.append({'layout': 'transposed', 'table': table['index'], 'column': c + 1, 'header_path': path,
                        'line': flines.get('borrower'), 'fields': fields, 'field_lines': flines,
                        'unit': unit, 'period': period, 'unit_line': unit_line, 'pos': c,
                        'maturity_semantics': 'unspecified_maturity_column' if unspecified_maturity else None,
                        'block': ['duplicate_field_rows:' + ','.join(sorted(ambiguous))] if ambiguous else []})
    if has_extra_cells:
        for rec in records:
            rec['block'].append('cells_beyond_header')
    _finish(records, totals, table, out, others)


# ---------------------------------------------------------------- A. 세로형
PERIOD_TOP_CUR = re.compile(r'^(당기|당분기|당반기)말?$|^기말$')
PERIOD_TOP_PRI = re.compile(r'^전기말?$|^기초$')
PERIOD_TOP_CHG = re.compile(r'^증감$|^변동$')
# 근거: 서희 20260814002224 '타인을 위하여 제공한 지급보증의 세부내역'(전기말|증감|당반기말 × 대출금액|보증금액)
MEASURE_SUB = [(lambda s: s.startswith('대출금액') or s.startswith('대출잔액'), 'loan_balance'),
               (lambda s: s.startswith('보증금액'), 'guaranteed_amount')]


def _origin_text(row, c):
    cell = row[c] if c < len(row) else None
    return cell_text(cell) if cell is not None and cell['origin'] else ''


def _spanned(row, c):
    cell = row[c] if c < len(row) else None
    if cell is None:
        return False
    return any(0 <= k < len(row) and k != c and row[k] is not None and row[k]['cell'] == cell['cell']
               for k in (c - 1, c + 1))


def _is_subheader(head, nxt):
    """nxt 의 원래 칸 글자가 모두 head 의 가로 병합 칸 아래에 있고 금액이 없으면 둘째 머리글."""
    cols = [c for c, cell in enumerate(nxt) if cell is not None and cell['origin'] and cell_text(cell)]
    if not cols:
        return False
    if any(AMOUNT.match(cell_text(nxt[c])) and not DATE_HDR.match(squash(cell_text(nxt[c]))) for c in cols):
        return False
    return all(c < len(head) and _spanned(head, c) for c in cols)


def _column_keys(head, sub, as_of):
    """머리글(1~2줄) → 열별 표준 키. 둘째 머리글은 당기/전기·날짜·채무자명/특수관계를 가르고,
    첫째 머리글이 기간(당반기말·전기말·증감)이면 둘째 머리글의 측정값(대출금액·보증금액)을 키로 쓴다."""
    keys = []
    for c, cell in enumerate(head):
        top = cell_text(cell) if cell is not None else ''
        key = canon_a(top, cell['eng'] if cell else '')
        if sub is not None and c < len(sub) and sub[c] is not None and sub[c]['origin']:
            s = squash(cell_text(sub[c]))
            t = squash(top)
            m = DATE_HDR.match(s)
            measure = next((k for test, k in MEASURE_SUB if test(s)), None)
            if measure and (PERIOD_TOP_CUR.match(t) or PERIOD_TOP_PRI.match(t) or PERIOD_TOP_CHG.match(t)):
                if PERIOD_TOP_CHG.match(t):
                    key = None
                elif PERIOD_TOP_PRI.match(t):
                    key = 'loan_balance_prior' if measure == 'loan_balance' else None
                else:
                    key = measure
            elif SUBHEADER_PRIOR.match(s):
                key = (key + '_prior') if key in INT_FIELDS else None
            elif SUBHEADER_CURRENT.match(s):
                pass
            elif m:
                d = f'{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'
                if as_of and d != as_of:
                    key = (key + '_prior') if key in INT_FIELDS else None
                elif not as_of:
                    key = None
            else:
                sub_canon = canon_a(s)
                if sub_canon:
                    key = sub_canon
        keys.append(key)
    return keys


DUP_FIRST = {'guaranteed_amount', 'guarantee_limit', 'burden_ratio'}


def _first_wins(keys):
    """보증금액·보증한도·부담률 칸이 둘 이상이면 앞 칸이 표준 키, 뒤 칸은 '_2'(정답 전사 규칙과 같은 '둘이면 첫째').
    머리글 원문은 레코드의 header_text 에 남는다."""
    seen, out = set(), []
    for k in keys:
        if k in DUP_FIRST and k in seen:
            out.append(k + '_2')
        else:
            out.append(k)
            if k:
                seen.add(k)
    return out


def _maturity_keys(keys):
    """'만기일'은 명시적 유동화·대출 만기를 덮지 않는다. 유동화 만기가 없으면 기존 abs_maturity 표기와 의미 미정 표시를 유지한다."""
    if 'maturity_generic' not in keys:
        return keys, False
    has_abs = 'abs_maturity' in keys
    if has_abs and 'loan_maturity' in keys:
        return keys, True
    generic_key = 'loan_maturity' if has_abs else 'abs_maturity'
    return [generic_key if k == 'maturity_generic' else k for k in keys], not has_abs


def _origin_cells(row):
    """글자가 있는 원래 칸의 (열, 가로 폭) 목록."""
    out, seen = [], set()
    for c, cell in enumerate(row):
        if cell is None or not cell['origin'] or not cell_text(cell) or cell['cell'] in seen:
            continue
        seen.add(cell['cell'])
        out.append((c, sum(1 for x in row if x is not None and x['cell'] == cell['cell'])))
    return out


def is_note_row(row):
    """원래 칸이 2개 이하이고 그중 하나가 3열 이상 가로 병합이면 주석 행(대우 II장 '조기상환조항 | 문장' 행)."""
    cells = _origin_cells(row)
    return 0 < len(cells) <= 2 and max(w for _, w in cells) >= 3


COMBINED_RELATED_HEADERS = {'특수관계여부', '특수관계자유무'}
RELATED_BORROWER = re.compile(r'([YN])(?:\s+|(?=[가-힣㈜]|\(주\)))(\S.*)')


def header_keys(grid, r, as_of):
    """r 행이 세로형 머리글이면 (열 키, 둘째 머리글 여부, 열별 머리글 글자, 만기 뜻 미정) 을, 아니면 None.
    머리글 행에는 글자 있는 원래 칸이 3개 이상 있어야 한다(전폭 '(단위: 백만원)' 행을 머리글로 잡지 않는다, 태영 20261116001348)."""
    head = grid[r]
    if len(_origin_cells(head)) < 3:
        return None
    sub = grid[r + 1] if r + 1 < len(grid) and _is_subheader(head, grid[r + 1]) else None
    texts = []
    for c in range(len(head)):
        parts = [_origin_text(head, c) or (cell_text(head[c]) if head[c] is not None else '')]
        if sub is not None:
            parts.append(_origin_text(sub, c))
        texts.append(' / '.join(p for p in parts if p))
    keys = _first_wins(_column_keys(head, sub, as_of))
    keys, generic = _maturity_keys(keys)
    # v2: 같은 키 칸이 둘 이상이면 머리글 글자의 기간 표시로 가른다(못 가르면 _parse_row_table 이 중복 머리글로 차단)
    keys, _ = resolve_duplicates([(k, texts[c] if c < len(texts) else '') for c, k in enumerate(keys)])
    if 'pf_kind' in keys and 'loan_type' not in keys:
        keys = ['loan_type' if k == 'pf_kind' else k for k in keys]  # v2: 신세계건설 20260316001043 'PF종류'
    named = {k for k in keys if k}
    if len(named) < 3 or not (AMOUNT_KEYS & named):
        return None
    if 'borrower' not in named:
        if not {'guarantee_limit', 'loan_balance', 'loan_period'} <= named or keys.count('related') != 1:
            return None
        related = keys.index('related')
        if squash(texts[related]) not in COMBINED_RELATED_HEADERS:
            return None
        keys[related] = 'related_with_borrower'
    return keys, sub is not None, texts, generic


def is_row_header(row):
    return header_keys([row], 0, None) is not None


def _parse_row_table(table, lines, out, as_of):
    grid = table['grid']
    unit, period, unit_line = _unit_period(lines, table['start_line'])
    r = 0
    while r < len(grid):
        hk = header_keys(grid, r, as_of)
        if hk is None:
            r += 1
            continue
        keys, two_rows, head_texts, generic = hk
        named = [c for c, k in enumerate(keys) if k]
        first_named = min(named)
        last_header = max(c for c, t in enumerate(head_texts) if t)
        dup = sorted({k for k in keys if k and keys.count(k) > 1})
        header_line = table['row_lines'][r]
        if header_line:
            u2, p2, ul2 = _unit_period(lines, header_line, back=header_line - table['start_line'] + 4)
            if u2:
                unit, period, unit_line = u2, p2, ul2
        r += 2 if two_rows else 1
        records, totals, others = [], [], []
        while r < len(grid) and header_keys(grid, r, as_of) is None:
            row = grid[r]
            line = table['row_lines'][r]
            texts = _row_texts(row)
            if line is None:
                r += 1
                continue
            if any(TOTAL.search(t) for t in texts[:first_named + 1]):
                totals.append({'line': line, 'pos': r, 'fields': {keys[c]: texts[c] for c in named if c < len(texts)}})
                r += 1
                continue
            if is_note_row(row):
                out['unparsed'].append({'table': table['index'], 'line': line, 'reason': 'note_row'})
                r += 1
                continue
            # 머리글 글자가 없는 칸(오른쪽 끝 포함)에 원래 값이 있으면 열 대응을 믿을 수 없다(fail-closed, handoff ②)
            orphan = [c for c in range(first_named, len(row)) if texts[c] and row[c] is not None and row[c]['origin']
                      and (c >= len(head_texts) or not head_texts[c])]
            fields = {keys[c]: texts[c] for c in named if c < len(texts) and keys[c] not in dup}
            label_map = {keys[c]: head_texts[c] for c in named if c < len(head_texts)}
            if 'related_with_borrower' in fields:
                # HL D&I puts the flag and the debtor together under a related-party header.
                combined = RELATED_BORROWER.fullmatch(fields.pop('related_with_borrower'))
                if combined:
                    fields['related'], fields['borrower'] = combined.groups()
                    label_map['related'] = label_map['borrower'] = label_map.pop('related_with_borrower')
            flines = {k: line for k in fields}
            context = [t for t in texts[:first_named] if t]
            if not squash(fields.get('borrower')):
                if any(AMOUNT.match(t) for t in texts if t):
                    out['unparsed'].append({'table': table['index'], 'line': line, 'reason': 'row_without_borrower'})
                    others.append({'fields': fields, 'pos': r})  # v2: 합계 검산에는 넣는다(현대건설 '기타(*)' 행)
                r += 1
                continue
            rec = {'layout': 'row', 'table': table['index'], 'line': line, 'header_line': header_line, 'pos': r,
                   'header_rows': 2 if two_rows else 1, 'context': context, 'fields': fields, 'field_lines': flines,
                   'header_text': label_map,
                   'unit': unit, 'period': period, 'unit_line': unit_line, 'block': [],
                   'maturity_semantics': 'unspecified_maturity_column' if generic else None}
            if any(c > last_header for c in orphan):
                rec['block'].append('cells_beyond_header')
            elif orphan:
                rec['block'].append('cells_under_empty_header')
            if dup:
                rec['block'].append('duplicate_header:' + ','.join(dup))
            records.append(rec)
            r += 1
        _finish(records, totals, table, out, others)


# ---------------------------------------------------------------- A. 공통 마무리
def _finish(records, totals, table, out, others=()):
    """단위·필수 필드·숫자 해석·합계 검산 → auto_use 판정. others = 채무자 없이 금액만 있는 열(합계에는 들어간다)."""
    total_check = 'no_total'
    if totals and records:
        total_check = _check_totals(list(records) + list(others), totals)
    for rec in records:
        rec.setdefault('block', [])
        values = {}
        for key, text in rec['fields'].items():
            if key in INT_FIELDS:
                try:
                    values[key] = parse_int(text)
                except ValueError:
                    values[key] = None
                    rec['block'].append('non_integer:' + key)
            elif key == 'early_redemption':
                t = squash(text)
                values[key] = 'none' if t in ('', '-', '없음', '해당없음') or re.search(r'조기상환조항없음', t) else 'present'  # C4 정답 규칙
            else:
                values[key] = None if squash(text) in ('', '-') else re.sub(r'\s+', ' ', text).strip()
        rec['values'] = values
        hits = _r12_hit(rec['fields'].get('borrower', ''), rec['fields'].get('region', ''))
        if hits:
            out['r12_filtered'] += 1
            continue
        if not rec.get('unit') or rec['unit'] not in UNIT_SCALE:
            rec['block'].append('unit_missing_or_unknown')
        if rec.get('period') is None:
            rec['block'].append('period_unknown')
        if not any(values.get(k) is not None for k in AMOUNT_KEYS):
            rec['block'].append('no_amount')
        if total_check == 'mismatch':
            rec['block'].append('total_mismatch')
        rec['total_check'] = total_check
        rec['auto_use'] = not rec['block']
        rec['family'] = 'A_guarantor_pf'
        out['records'].append(rec)


def _sum(recs, key):
    return sum(parse_int(r['fields'].get(key)) or 0 for r in recs)


def _check_totals(records, totals):
    """합계 열/행과 레코드 합 대조(보증금액·대출잔액).
    v2: 합계가 여럿이면 각 합계를 앞선 어느 합계(또는 표 처음) 뒤부터의 합 가운데 하나와, 채무자 없는 금액 열(소계)을
    넣은 합과 뺀 합 모두로 대조한다. 어느 것과도 맞지 않으면 mismatch(차단)."""
    if len(totals) > 1:
        return _check_multi_totals(records, totals)
    tot = totals[0]['fields']
    checked = 0
    for key in ('guaranteed_amount', 'loan_balance'):
        if key not in tot:
            continue
        try:
            want = parse_int(tot[key])
            got = sum(parse_int(r['fields'].get(key)) or 0 for r in records)
        except ValueError:
            return 'not_checked_parse'
        if want is None:
            continue
        checked += 1
        if want != got:
            return 'mismatch'
    return 'ok' if checked else 'not_checked_empty'


def _check_multi_totals(records, totals):
    if any('pos' not in x for x in list(records) + list(totals)):
        return 'not_checked_multiple_totals'
    recs = sorted(records, key=lambda x: x['pos'])
    named = [x for x in recs if 'layout' in x]  # 채무자 있는 레코드(others 는 fields·pos 만)
    checked, bounds = 0, [-1]
    for tot in sorted(totals, key=lambda x: x['pos']):
        for key in ('guaranteed_amount', 'loan_balance'):
            if key not in tot['fields']:
                continue
            try:
                want = parse_int(tot['fields'][key])
                if want is None:
                    continue
                # 앞선 합계 위치 하나하나(표 처음 포함)부터 이 합계까지의 합: 묶음 합계·상위 합계(누적) 모두 덮는다
                cands = {_sum([x for x in pool if b < x['pos'] < tot['pos']], key) for pool in (named, recs) for b in bounds}
            except ValueError:
                return 'not_checked_parse'
            checked += 1
            if want not in cands:
                return 'mismatch'
        bounds.append(tot['pos'])
    return 'ok' if checked else 'not_checked_empty'


def _cross_table_check(records):
    """v2: 같은 공시 안 가로형 표와 세로형 표(배치가 다른 두 표)의 같은 (채무자, 대출기간) 당기 대출잔액 비교.
    어느 쪽도 다른 쪽의 부분집합이 아니면(값이 엇갈리면) 엇갈린 두 표의 그 키 레코드를 차단한다. 차단 전 auto_use 레코드만 본다.
    같은 배치끼리(연결·별도 가로형)는 비교하지 않는다: 별도 표는 연결 대상 회사 몫이 빠져 대출잔액이 다를 수 있다
    (현대건설 20261116001025 도마변동1 연결 227,818 / 별도 116,192)."""
    by_key = {}
    for rec in records:
        if rec.get('family') != 'A_guarantor_pf' or rec.get('period') != 'current' or not rec.get('auto_use'):
            continue
        v = amount_krw(rec['values'].get('loan_balance'), rec['unit'])
        if v is None:
            continue
        k = match_on(rec['fields'].get('borrower'), rec['fields'].get('loan_period'))
        by_key.setdefault(k, {}).setdefault((rec['table'], rec['layout']), set()).add(v)
    bad = set()
    for k, tables in by_key.items():
        items = list(tables.items())
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                (ti, li), si = items[i]
                (tj, lj), sj = items[j]
                if li != lj and not (si <= sj or sj <= si):
                    bad.update({(k, ti), (k, tj)})
    n = 0
    for rec in records:
        key = (match_on(rec['fields'].get('borrower'), rec['fields'].get('loan_period')), rec.get('table'))
        if rec.get('family') == 'A_guarantor_pf' and rec.get('period') == 'current' and rec.get('auto_use') and key in bad:
            rec['block'].append('cross_table_mismatch')
            rec['auto_use'] = False
            n += 1
    return n


# ---------------------------------------------------------------- B. 차입금 표
LENDER_HDR = re.compile(r'^(차입처|금융기관|금융기관명|대주|차입기관|대출기관)')
RATE_HDR = re.compile(r'이자율')
KIND_HDR = re.compile(r'^(내역|구분|종류|PF차입금|차입금종류)')
CUR_HDR = re.compile(r'^(당기|당기말|당분기말|당반기말)(금액)?$')
PRI_HDR = re.compile(r'^(전기|전기말)(금액)?$')
MATURITY_HDR = re.compile(r'^(대출|차입)?만기(일)?$|^상환기일$')
COMMITMENT_HDR = re.compile(r'^(약정(액|금액|한도)?|차입한도(액)?|차입금한도|한도(액)?)$')
TRANCHE = re.compile(r'Tranch(?:e)?\s?([A-Z](?:-\d)?)')
ORG = re.compile(r'\(주\)|㈜|주식회사|은행|증권|캐피탈|금고|조합|보험|투자|제\S*차|유한회사|PFV|피에프브이|공사|금융')
RATE_NUM = re.compile(r'([0-9]{1,2}(?:\.[0-9]+)?)\s*%?')


def _b_header(row):
    """→ (대주·이자율·잔액·종류·만기·한도 열과 대주 열 근거) 또는 None."""
    texts = [FOOTNOTE.sub('', squash(cell_text(c))) if c is not None and c['origin'] else '' for c in row]
    rate = next((c for c, t in enumerate(texts) if RATE_HDR.search(t)), None)
    if rate is None:
        return None
    lender = next((c for c, t in enumerate(texts) if LENDER_HDR.match(t)), None)
    basis = 'header_name'
    kinds = [c for c, t in enumerate(texts) if KIND_HDR.match(t)]
    if lender is None:
        # 근거: 디오로디엔씨 20260408001333_00760 '구 분 | 내 역 | 연이자율'(구분 칸이 대주 이름)
        if any(t == '구분' for t in texts) and any(t == '내역' for t in texts):
            lender = texts.index('구분')
            basis = 'gubun_with_naeyeok'
        else:
            return None
    cur = next((c for c, t in enumerate(texts) if CUR_HDR.match(t)), None)
    pri = next((c for c, t in enumerate(texts) if PRI_HDR.match(t)), None)
    kind = next((c for c in kinds if c != lender), None)
    maturity = next((c for c, t in enumerate(texts) if MATURITY_HDR.match(t)), None)
    commitment = next((c for c, t in enumerate(texts) if COMMITMENT_HDR.match(t)), None)
    single = None
    if cur is None and pri is None:
        single = next((c for c, t in enumerate(texts) if t in ('금액', '차입금액', '장부금액')), None)
        if single is None:
            return None
    return lender, rate, cur, pri, kind, basis, single, maturity, commitment


def _parse_b_table(table, lines, out):
    grid = table['grid']
    unit, _, unit_line = _unit_period(lines, table['start_line'], back=3)
    for r, row in enumerate(grid):
        hdr = _b_header(row)
        if hdr:
            break
    else:
        return
    lender_c, rate_c, cur_c, pri_c, kind_c, basis, single_c, maturity_c, commitment_c = hdr
    single_period = None
    if single_c is not None:
        for j in range(table['start_line'] - 2, max(-1, table['start_line'] - 5), -1):
            found = re.findall(r'당기말|전기말', lines[j])
            if found:
                single_period = 'current' if found[-1] == '당기말' else 'prior'
                break
        if single_period == 'current':
            cur_c = single_c
        elif single_period == 'prior':
            pri_c = single_c
    header_line = table['row_lines'][r]
    if header_line:
        u2, _, ul2 = _unit_period(lines, header_line, back=header_line - table['start_line'] + 3)
        if u2:
            unit, unit_line = u2, ul2
    header_width = max((c for c, cell in enumerate(grid[r]) if cell is not None and cell['origin'] and cell_text(cell)),
                       default=-1) + 1
    recs = []
    for rr in range(r + 1, len(grid)):
        row = grid[rr]
        line = table['row_lines'][rr]
        if line is None:
            continue
        texts = _row_texts(row)
        if any(TOTAL.search(t) for t in texts[:max(lender_c, kind_c or 0) + 1]):
            break
        if _b_header(row):
            break
        lender = texts[lender_c] if lender_c < len(texts) else ''
        if not lender:
            continue
        rec = {'layout': 'row', 'table': table['index'], 'line': line, 'header_line': header_line,
               'family': 'B_borrower_loans', 'unit': unit, 'unit_line': unit_line, 'lender_basis': basis,
               'lender_merged': row[lender_c] is not None and not row[lender_c]['origin'], 'block': []}
        kind_text = texts[kind_c] if kind_c is not None and kind_c < len(texts) else ''
        tranche = next((m.group(1) for t in texts for m in [TRANCHE.search(t)] if m), None)
        rate_text = texts[rate_c] if rate_c < len(texts) else ''
        m = RATE_NUM.fullmatch(rate_text)
        vals = {'lender': lender, 'kind': kind_text or None, 'tranche': ('Tranche ' + tranche) if tranche else None,
                'interest_rate': m.group(1) if m else None, 'interest_rate_text': rate_text or None}
        maturity_text = texts[maturity_c] if maturity_c is not None and maturity_c < len(texts) else ''
        vals['loan_maturity'] = None if squash(maturity_text) in ('', '-', '－', '—') else maturity_text
        commitment_text = texts[commitment_c] if commitment_c is not None and commitment_c < len(texts) else ''
        try:
            vals['commitment_amount'] = parse_int(commitment_text)
        except ValueError:
            vals['commitment_amount'] = None
            rec['block'].append('non_integer:commitment_amount')
        for key, c in (('outstanding_current', cur_c), ('outstanding_prior', pri_c)):
            if c is None or c >= len(texts):
                vals[key] = None
                continue
            try:
                vals[key] = parse_int(texts[c])
            except ValueError:
                vals[key] = None
                rec['block'].append('non_integer:' + key)
        rec['values'] = vals
        rec['fields'] = {'lender': lender, 'interest_rate': rate_text,
                         'outstanding_current': texts[cur_c] if cur_c is not None and cur_c < len(texts) else None,
                         'outstanding_prior': texts[pri_c] if pri_c is not None and pri_c < len(texts) else None,
                         'loan_maturity': maturity_text or None, 'commitment_amount': commitment_text or None}
        if single_c is not None and single_period is None:
            rec['block'].append('period_unknown')
        # 머리글 너비를 넘는 칸에 값이 있으면 열 대응을 믿을 수 없다(fail-closed, 행 표와 같은 기준)
        if any(c >= header_width and cell is not None and cell['origin']
               and squash(cell_text(cell)) not in ('', '-', '－', '—') for c, cell in enumerate(row)):
            rec['block'].append('cells_beyond_header')
            out['unparsed'].append({'table': table['index'], 'line': line, 'reason': 'cells_beyond_header'})
        rec['field_lines'] = {k: line for k in ('lender', 'outstanding_current', 'outstanding_prior', 'interest_rate',
                                                'loan_maturity', 'commitment_amount')}
        recs.append(rec)
    if basis == 'gubun_with_naeyeok' and recs:
        org_share = sum(1 for x in recs if ORG.search(x['values']['lender'])) / len(recs)
        if org_share < 0.5:
            for x in recs:
                x['block'].append('lender_column_not_org_names')
    for rec in recs:
        if _r12_hit(rec['values']['lender']):
            out['r12_filtered'] += 1
            continue
        if not rec['unit'] or rec['unit'] not in UNIT_SCALE:
            rec['block'].append('unit_missing_or_unknown')
        if rec['values']['outstanding_current'] is None and rec['values']['outstanding_prior'] is None:
            rec['block'].append('no_amount')
        rec['auto_use'] = not rec['block']
        out['records'].append(rec)


# ---------------------------------------------------------------- 진입점
def parse_document(parsed, as_of=None, families=('A', 'B')):
    """a_grid.parse 결과 → {'records': [...], 'unparsed': [...], 'r12_filtered': n, 'tables_seen': {...}}."""
    out = {'records': [], 'unparsed': [], 'r12_filtered': 0, 'tables_seen': {'transposed': 0, 'row': 0, 'borrowings': 0},
           'parser_version': PARSER_VERSION}
    lines = parsed['lines']
    for table in parsed['tables']:
        grid = table['grid']
        if not grid:
            continue
        if 'A' in families and is_transposed(table):
            out['tables_seen']['transposed'] += 1
            _parse_transposed(table, lines, out)
            continue
        if 'A' in families and any(header_keys(grid, r, as_of) for r in range(len(grid))):
            out['tables_seen']['row'] += 1
            _parse_row_table(table, lines, out, as_of)
            continue
        if 'B' in families and any(_b_header(row) for row in grid):
            out['tables_seen']['borrowings'] += 1
            _parse_b_table(table, lines, out)
    out['cross_table_blocked'] = _cross_table_check(out['records'])
    return out


def amount_krw(value, unit):
    """표 단위 정수 → 원(derived). 단위를 모르면 None."""
    if value is None or unit not in UNIT_SCALE:
        return None
    return value * UNIT_SCALE[unit]


def families_for(report_nm):
    """공시 종류 → 돌릴 표 계열. 감사보고서(차주 PFV·시행사)는 B(차입금), 그 밖의 정기보고서는 A(보증).
    시공사 정기보고서의 자기 차입금 표를 차주 대출로 섞지 않기 위해서다."""
    return ('B',) if '감사보고서' in (report_nm or '') else ('A',)
