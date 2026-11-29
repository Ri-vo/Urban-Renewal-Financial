"""R10-A 두 번째 판 holdout 등록(공시목록만 본다. 원문은 받지 않고 열지 않는다).

규칙(코드로 고정, 사람 선택 없음)
- A(시공사 보증 표): CANDIDATES_A 순서대로. 제외 목록(exclusion_list_v2.json)에 회사 코드·이름이 있으면 건너뛴다.
  공시목록(pblntf_ty=A) 2026-08-01~2026-11-26 에서 정기보고서(분기·반기·사업보고서)의 가장 최근 1건.
  없으면 2024-01-01~2026-11-26 로 한 번 넓힌다(첫 판 신세계건설과 같은 규칙). 그래도 없으면 n=0 으로 기록하고 대체하지 않는다.
- B(차주 감사보고서 차입금 표): corpCode 의 '피에프브이' 회사 가운데 modify_date 2026-03-01~05-31, R12 이름 없음,
  제외 목록에 없음, 회사 코드 오름차순. 공시목록(pblntf_ty=F) 2025-01-01~2026-11-26 의 가장 최근 '감사보고서' 1건.
  감사보고서가 있는 회사 B_TARGET 곳을 얻을 때까지, 최대 B_MAX_TRIES 회사까지 본다.
- 등록 뒤 원문을 받아도 다른 공시로 바꾸지 않는다(대상 표가 없으면 n=0, not_measured).

  py -3.14 -I -X utf8 a_register_v2.py
"""
import json
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_fetch  # noqa: E402  (5.2초 공유 간격)
from a_fetch import BASE_DIR, dart_fetch  # noqa: E402

CANDIDATES_A = [('00102432', '계룡건설산업'), ('00115612', '동부건설'), ('00162063', '한신공영'), ('00102760', '두산건설'),
                ('00138206', '쌍용건설'), ('00633835', 'HJ중공업'), ('00105466', 'KCC건설'), ('00120438', '롯데건설'),
                ('00100814', '포스코이앤씨'), ('00115977', '아이에스동서')]
R12_NAMES = ['고덕', '왕숙', '거모', '당왕', '삼성6', '용두', '정비창', '능곡', '구월', '신길우성', '우창']
B_TARGET, B_MAX_TRIES = 3, 6
PERIODIC = re.compile(r'(분기보고서|반기보고서|사업보고서)')
OUT = HERE / 'holdout_registry_v2.json'


def latest(rows, pattern):
    hits = [r for r in rows if pattern.search(r['report_nm']) and '첨부' not in r['report_nm']]
    return max(hits, key=lambda r: (r['rcept_dt'], r['rcept_no'])) if hits else None


def pfv_candidates(excl):
    zf = zipfile.ZipFile(BASE_DIR / 'r10b1_raw' / 'corpCode.zip')
    text = zf.read(zf.namelist()[0]).decode('utf-8')
    out = []
    for blk in re.findall(r'<list>(.*?)</list>', text, re.S):
        get = lambda t: re.search(f'<{t}>(.*?)</{t}>', blk).group(1).strip()  # noqa: E731
        code, name, mod = get('corp_code'), get('corp_name'), get('modify_date')
        if '피에프브이' in name and '20260301' <= mod <= '20260531' and not any(n in name for n in R12_NAMES) \
                and code not in excl['excluded_corp_codes'] and name not in excl['excluded_corp_names']:
            out.append((code, name))
    return sorted(out)


def main():
    excl = json.loads((HERE / 'exclusion_list_v2.json').read_text(encoding='utf-8'))
    filings, skipped, tries = [], [], []
    for code, name in CANDIDATES_A:
        if code in excl['excluded_corp_codes'] or name in excl['excluded_corp_names']:
            skipped.append({'corp_code': code, 'name': name, 'why': 'excluded_company'})
            continue
        pick, window = None, None
        for bgn in ('20260801', '20240101'):
            res = dart_fetch.list_disclosures(code, bgn, '20261126', 'A')
            tries.append({'corp_code': code, 'bgn': bgn, 'pblntf_ty': 'A', 'total': res['total']})
            pick = latest(res['list'], PERIODIC)
            if pick:
                window = bgn
                break
        if pick is None:
            filings.append({'family': 'A_guarantor_pf', 'corp_code': code, 'filer': name, 'rcept_no': None,
                            'note': 'n=0: 정기보고서 없음'})
            continue
        filings.append({'family': 'A_guarantor_pf', 'corp_code': code, 'filer': pick['corp_name'].strip(),
                        'rcept_no': pick['rcept_no'], 'report': pick['report_nm'].strip(), 'rcept_dt': pick['rcept_dt'],
                        'list_window_bgn': window})
    got_b = 0
    for code, name in pfv_candidates(excl)[:B_MAX_TRIES]:
        if got_b >= B_TARGET:
            break
        res = dart_fetch.list_disclosures(code, '20250101', '20261126', 'F')
        tries.append({'corp_code': code, 'bgn': '20250101', 'pblntf_ty': 'F', 'total': res['total']})
        pick = latest(res['list'], re.compile(r'^감사보고서|\]\s*감사보고서'))
        if pick is None:
            skipped.append({'corp_code': code, 'name': name, 'why': 'no_audit_report_2025-01_2026-11'})
            continue
        got_b += 1
        filings.append({'family': 'B_borrower_loans', 'corp_code': code, 'filer': pick['corp_name'].strip(),
                        'rcept_no': pick['rcept_no'], 'report': pick['report_nm'].strip(), 'rcept_dt': pick['rcept_dt']})
    for i, f in enumerate([f for f in filings if f['family'] == 'A_guarantor_pf'], 1):
        f['holdout_id'] = f'VA{i:02d}'
    for i, f in enumerate([f for f in filings if f['family'] == 'B_borrower_loans'], 1):
        f['holdout_id'] = f'VB{i:02d}'
    clash = [f['rcept_no'] for f in filings if f['rcept_no'] in excl['receipts']]
    reg = {'schema': 'r10-a-holdout-2', 'registered_at': datetime.now().isoformat(timespec='seconds'),
           'unseen_unit': '회사 단위이자 공시 단위. exclusion_list_v2.json 의 접수번호·회사 코드·회사 이름과 겹치지 않는다.',
           'selection': __doc__.split('규칙(코드로 고정, 사람 선택 없음)')[1].split('  py ')[0].strip(),
           'exclusion_sha256_of_sorted_list': excl['sha256_of_sorted_list'], 'receipt_clash_with_exclusion': clash,
           'list_requests': tries, 'skipped': skipped, 'filings': filings}
    OUT.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for f in filings:
        print(f.get('holdout_id'), f['family'][:1], f['corp_code'], f['filer'], f.get('rcept_no'), f.get('report'))
    print('skipped', skipped, 'clash', clash, 'list requests', len(tries))


if __name__ == '__main__':
    try:
        main()
    except a_fetch.dart_fetch.DartStopped as exc:
        print('STOPPED', exc)
        sys.exit(2)
