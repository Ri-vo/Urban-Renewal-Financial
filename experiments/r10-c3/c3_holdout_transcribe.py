"""holdout 정답 옮겨 적기 보조: 원문 줄을 ' | '로만 나눠 열별로 적는다(머리글 대응·일반 규칙 미사용)."""
import csv, re, sys
src, out_csv, prefix, start_no, source_file, as_of = sys.argv[1:7]
blocks = sys.argv[7:]   # 각 블록 'a-b'
FIELDS0 = {'c3': [('신용보강 종류', 'enhancement', 'text'), ('보증한도', 'limit', 'int'), ('보증금액', 'guaranteed', 'int'),
                 ('대출잔액', 'balance', 'int'), ('만기일', 'maturity', 'text'), ('책임준공약정금액', 'completion_amount', 'int')],
          'c4': [('대출 유형', 'loan_type', 'text'), ('유동화증권 만기일', 'abs_maturity', 'text'), ('조기상환 조항', 'early_redemption', 'presence'),
                 ('채권기관 종류', 'lender_type', 'text'), ('보증금액', 'guaranteed', 'int')]}
FIELDS = FIELDS0[sys.argv[-1]]
blocks = blocks[:-1]
L = open(src, encoding='utf-8').read().split('\n')
rows = []
n = int(start_no)
for blk in blocks:
    a, b = map(int, blk.split('-'))
    tbl = {}
    for ln in range(a, b + 1):
        c = [x.strip() for x in L[ln - 1].split('\t', 1)[1].split(' | ')]
        tbl[c[0]] = (ln, c[1:])
    bname = next(k for k in tbl if k.startswith('채무자'))
    pname = next(k for k in tbl if k == '대출기간')
    for col, borrower in enumerate(tbl[bname][1]):
        if not borrower:
            continue
        key = re.sub(r'\(주\)|㈜|주식회사|\s', '', borrower) + '|' + re.sub(r'\s', '', tbl[pname][1][col])
        for label, field, kind in FIELDS:
            name = next(k for k in tbl if k.startswith(label) and not (label == '만기일' and k != '만기일') and not (label == '유형' and k != '유형'))
            ln, vals = tbl[name]
            v = vals[col]
            if kind == 'int':
                v = '' if v in ('', '-') else str(int(v.replace(',', '')))
            if kind == 'presence':
                v = 'none' if v in ('', '-') else 'present'
            rows.append({'exp_id': f'{prefix}{n:03d}', 'case_id': prefix.upper() + '-HOLDOUT', 'facility_id': '', 'field': field,
                         'value': v, 'value_type': kind, 'unit': '백만원' if kind == 'int' else '', 'as_of_date': as_of,
                         'source_file': source_file, 'line': ln, 'evidence_status': 'observed',
                         'note': f'열 {col + 1}', 'row_key': key})
            n += 1
with open(out_csv, 'w', encoding='utf-8', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
print(len(rows), 'rows', len(rows) // len(FIELDS), 'facilities')
