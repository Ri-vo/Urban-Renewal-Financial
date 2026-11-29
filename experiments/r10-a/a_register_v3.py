"""R10-A holdout v3 등록(공시목록만 본다. 원문은 받지 않고 열지 않는다). 11-29.

규칙(코드로 고정, 사람 선택 없음)
- A(시공사 보증 표): 두 번째 판(a_register_v2)과 같은 방식. 후보 10곳(두 번째 판과 같은 수)은 제외 목록 v3 에 없는 시공사 가운데
  정기보고서를 내는 회사로 이름만 보고 정했고, 순서는 회사 코드 오름차순이다. 이름이 같은 회사 코드가 여럿이면 상장 코드(stock_code 있음)를
  쓰고, 모두 비상장이면 코드 오름차순으로 시도해 처음 정기보고서가 나온 코드를 쓴다.
  공시목록(pblntf_ty=A) 2026-08-01~2026-11-29 에서 정기보고서(분기·반기·사업보고서)의 가장 최근 1건. 없으면 2024-01-01~2026-11-29 로
  한 번 넓힌다. 그래도 없으면 n=0 으로 기록하고 대체하지 않는다.
- B(차주 감사보고서 차입금 표): 두 번째 판과 같은 규칙과 수(B_TARGET 3, B_MAX_TRIES 6 상속). corpCode 의 '피에프브이' 회사 가운데
  modify_date 2026-03-01~05-31, R12 이름 없음, 제외 목록 v3 에 없음, 회사 코드 오름차순. 공시목록(pblntf_ty=F) 2025-01-01~2026-11-29 의
  가장 최근 '감사보고서' 1건.
- 등록 뒤 원문을 받아도 다른 공시로 바꾸지 않는다(대상 표가 없으면 n=0, not_measured).

  py -3.14 -I -X utf8 a_register_v3.py
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_h3_env  # noqa: E402,F401  (새 폴더 배선을 먼저)
from a_h3_env import dart_fetch, H3_RAW  # noqa: E402
import a_register_v2  # noqa: E402  (latest·pfv_candidates 만 쓴다)

CANDIDATES_A = [('남광토건', ['00107066']), ('동양건설산업', ['00117072']), ('동원개발', ['00117966']), ('서한', ['00131504']),
                ('에스케이에코플랜트', ['00131799']), ('일성건설', ['00146232']), ('진흥기업', ['00150828']),
                ('HS화성', ['00174527']), ('현대엔지니어링', ['00349927', '01229727', '01465666']), ('한양', ['01755392'])]
END = '20261129'
B_TARGET, B_MAX_TRIES = a_register_v2.B_TARGET, a_register_v2.B_MAX_TRIES
OUT = HERE / 'holdout_registry_v3.json'


def main():
    excl = json.loads((HERE / 'exclusion_list_v3.json').read_text(encoding='utf-8'))
    filings, skipped, tries = [], [], []
    for name, codes in CANDIDATES_A:
        pick = window = used = None
        for code in codes:
            if code in excl['excluded_corp_codes'] or name in excl['excluded_corp_names']:
                skipped.append({'corp_code': code, 'name': name, 'why': 'excluded_company'})
                continue
            for bgn in ('20260801', '20240101'):
                res = dart_fetch.list_disclosures(code, bgn, END, 'A')
                tries.append({'corp_code': code, 'bgn': bgn, 'end': END, 'pblntf_ty': 'A', 'total': res['total']})
                pick = a_register_v2.latest(res['list'], a_register_v2.PERIODIC)
                if pick:
                    window, used = bgn, code
                    break
            if pick:
                break
        if pick is None:
            filings.append({'family': 'A_guarantor_pf', 'corp_code': codes[0], 'filer': name, 'rcept_no': None,
                            'note': 'n=0: 정기보고서 없음'})
            continue
        filings.append({'family': 'A_guarantor_pf', 'corp_code': used, 'filer': pick['corp_name'].strip(),
                        'rcept_no': pick['rcept_no'], 'report': pick['report_nm'].strip(), 'rcept_dt': pick['rcept_dt'],
                        'list_window_bgn': window})
    got_b = 0
    for code, name in a_register_v2.pfv_candidates(excl)[:B_MAX_TRIES]:
        if got_b >= B_TARGET:
            break
        res = dart_fetch.list_disclosures(code, '20250101', END, 'F')
        tries.append({'corp_code': code, 'bgn': '20250101', 'end': END, 'pblntf_ty': 'F', 'total': res['total']})
        pick = a_register_v2.latest(res['list'], re.compile(r'^감사보고서|\]\s*감사보고서'))
        if pick is None:
            skipped.append({'corp_code': code, 'name': name, 'why': 'no_audit_report_2025-01_2026-11'})
            continue
        got_b += 1
        filings.append({'family': 'B_borrower_loans', 'corp_code': code, 'filer': pick['corp_name'].strip(),
                        'rcept_no': pick['rcept_no'], 'report': pick['report_nm'].strip(), 'rcept_dt': pick['rcept_dt']})
    for i, f in enumerate([f for f in filings if f['family'] == 'A_guarantor_pf'], 1):
        f['holdout_id'] = f'WA{i:02d}'
    for i, f in enumerate([f for f in filings if f['family'] == 'B_borrower_loans'], 1):
        f['holdout_id'] = f'WB{i:02d}'
    clash = [f['rcept_no'] for f in filings if f['rcept_no'] in excl['receipts']]
    reg = {'schema': 'r10-a-holdout-3', 'registered_at': datetime.now().isoformat(timespec='seconds'),
           'unseen_unit': '회사 단위이자 공시 단위. exclusion_list_v3.json 의 접수번호·회사 코드·회사 이름과 겹치지 않는다.',
           'raw_opened_before_registration': False,
           'selection': __doc__.split('규칙(코드로 고정, 사람 선택 없음)')[1].split('  py ')[0].strip(),
           'exclusion_sha256_of_sorted_list': excl['sha256_of_sorted_list'], 'receipt_clash_with_exclusion': clash,
           'list_requests': tries, 'list_folder': H3_RAW.name, 'skipped': skipped, 'filings': filings}
    OUT.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for f in filings:
        print(f.get('holdout_id'), f['family'][:1], f['corp_code'], f['filer'], f.get('rcept_no'), f.get('report'))
    print('skipped', skipped, 'clash', clash, 'list requests', len(tries))


if __name__ == '__main__':
    try:
        main()
    except dart_fetch.DartStopped as exc:
        print('STOPPED', exc)
        sys.exit(2)
