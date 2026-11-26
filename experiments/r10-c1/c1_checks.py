"""C1 독립 산술 검산. 입력은 원문 관측값(obs_id → 값)과 일반 파서 표뿐이다. 가정 값은 쓰지 않는다.

status: match / mismatch / conflict(원문끼리 상충, 원인 추정 안 함) / derived_match(결속·해석이 파생 판단인 일치).
합성 시나리오(synthetic_scenarios)는 실증 분모에 넣지 않는다.
"""
from fractions import Fraction
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rv5_repayment_waterfall import allocate_waterfall  # noqa: E402

# R10-B2 관측값(같은 대출의 이전 사건). 출처: R10-B2 observations.json, 20250911900381 L19
B2_ESC_REPAID_2025_09_11_KRW = 13_000_000_000


def _chk(cid, case_id, what, lhs, rhs, inputs, status=None, tol=0, note=''):
    if status is None:
        status = 'match' if abs(lhs - rhs) <= tol else 'mismatch'
    return {'check_id': cid, 'case_id': case_id, 'what': what, 'computed': lhs, 'observed': rhs,
            'diff': lhs - rhs, 'tolerance': tol, 'inputs': inputs, 'status': status, 'note': note}


def _pct_round(num, den, digits=1):
    return float(round(Fraction(num) * 100 / Fraction(den), digits))


def tranche_sums(rows):
    out = {}
    for r in rows:
        if r.get('ambiguous') or r['current'] is None:
            continue
        key = r['tranche'] or 'none'
        cur, prior = out.get(key, (0, 0))
        out[key] = (cur + r['current'], prior + (r['prior'] or 0))
    return out


def run_all(v, parsed):
    c = []
    # ---- C01 에스칼라 리파이낸싱 브릿지(2025-11-19, 69,000백만원) ----
    c.append(_chk('K01', 'C1-C01', 'Tranche A 대주별 약정금 합 = Tranche A 약정금', v['E004'] + v['E005'] + v['E006'] + v['E007'], v['E002'], 'E004~E007,E002'))
    c.append(_chk('K02', 'C1-C01', 'Tranche B 대주별 약정금 합 = Tranche B 약정금', v['E008'] + v['E009'], v['E003'], 'E008,E009,E003'))
    c.append(_chk('K03', 'C1-C01', 'Tranche A + B = 대출약정금', v['E002'] + v['E003'], v['E001'], 'E002,E003,E001'))
    for cid, (amt, cap, pct) in {'K04a': ('E004', 'E016', 150), 'K04b': ('E005', 'E017', 150), 'K04c': ('E006', 'E018', 150),
                                 'K04d': ('E007', 'E019', 150), 'K04e': ('E008', 'E020', 120), 'K04f': ('E009', 'E021', 120)}.items():
        c.append(_chk(cid, 'C1-C01', f'채권최고액 = 약정금 × {pct}% (원문 책임범위)', v[amt] * pct // 100, v[cap], f'{amt},{cap}'))
    c.append(_chk('K05', 'C1-C01', '채권최고액 합 = 보증한도 100,800', sum(v[k] for k in ('E016', 'E017', 'E018', 'E019', 'E020', 'E021')), v['E022'], 'E016~E022'))
    c.append(_chk('K06', 'C1-C01', '주식근질권 담보설정액 = Tranche A 약정금 × 150%', v['E002'] * 150 // 100, v['E023'], 'E002,E023'))
    c.append(_chk('K07', 'C1-C01', 'SC Lowy 3개 대주 약정 비중(%) 반올림', _pct_round(v['E004'] + v['E005'] + v['E006'], v['E002']), v['E031'], 'E004~E006,E002,E031', tol=1e-9))
    c.append(_chk('K08', 'C1-C01', 'SC Lowy 3개 대주 잔액 비중(%) 반올림', _pct_round(v['E024'] + v['E025'] + v['E026'], v['E033']), v['E032'], 'E024~E026,E033,E032', tol=1e-9))
    c.append(_chk('K09', 'C1-C01', 'Tranche A 대주별 잔액 합 = 원문 Tranche A 잔액 합(기준일 미기재)', v['E024'] + v['E025'] + v['E026'] + v['E027'], v['E033'], 'E024~E027,E033'))
    lend = v['E034'] + v['E035'] + v['E036'] + v['E037'] + v['E038'] + v['E039']
    c.append(_chk('K10', 'C1-C01', '2025-12-31 대주별 잔액 합(감사보고서) = 담보신탁 관련 채무 합계', lend, v['E049'], 'E034~E039,E049'))
    c.append(_chk('K11', 'C1-C01', 'Tranche A 대주 잔액 합 = 1순위 우선수익권 관련 채무', v['E034'] + v['E035'] + v['E036'] + v['E037'], v['E046'], 'E034~E037,E046'))
    c.append(_chk('K12', 'C1-C01', 'Tranche B 대주 잔액 합 = 2순위 우선수익권 관련 채무', v['E038'] + v['E039'], v['E048'], 'E038,E039,E048'))
    c.append(_chk('K13', 'C1-C01', '감사보고서 잔액 합(천원→백만원 반올림) = 상지건설 PF 보증표 대출잔액', round(lend / 1000), v['E052'], 'E034~E039,E052'))
    c.append(_chk('K14', 'C1-C01', '상지건설 연결 장기차입금 = 대주별 잔액 합 − ㈜오르개발(연결 종속회사, 내부거래) 1,000,000천원',
                  lend - v['E039'], v['E050'], 'E034~E039,E050', status=None, tol=1,
                  note='오르개발 제거는 파생 해석(원문이 제거를 명시하지 않음). 차이 1천원은 단수 차이로 본다.'))
    c[-1]['status'] = 'derived_match' if abs(c[-1]['diff']) <= 1 else 'mismatch'
    implied_b = v['E028'] - v['E033']
    c.append(_chk('K15', 'C1-C01', '2026-06-30 잔액 − Tranche A 잔액 합(기준일 미기재) = 함의된 Tranche B 잔액 vs B 약정 9,000', implied_b, v['E003'],
                  'E028,E033,E003', status='conflict',
                  note='함의된 B 잔액 9,246 > B 약정 9,000. A 잔액표의 기준일이 원문에 없어 기준일이 다를 수 있다. 원인 추정 안 함.'))
    c.append(_chk('K16', 'C1-C01', '대출약정금 − 2026-06-30 잔액 = 미인출 한도 vs 원문 "잔여 대출한도는 소진"', v['E001'] - v['E028'], 0,
                  'E001,E028', status='conflict', note='계산 미인출 499백만원. 원문은 한도 소진이라고 적음(L2576·L2595).'))
    c.append(_chk('K17', 'C1-C01', '2025-09-11 일부상환 13,000백만원 × 두산미래산업 지분 45% = 두산 부담 원금',
                  B2_ESC_REPAID_2025_09_11_KRW * int(v['E054'].split(':')[1]) // 100, v['E053'],
                  'B2:20250911900381 L19,E054,E053'))
    # ---- C10 자양파이브PFV (대우건설 자금보충·조건부 채무인수) ----
    jf = tranche_sums(parsed['20260409002263_00760.xml']['tables'])
    a, b, cc = jf['Tranch A'], jf['Tranch B'], jf['Tranch C']
    c.append(_chk('K20', 'C1-C10', 'Tranch A+B+C 당기 잔액 합 = PF차입금 합계', a[0] + b[0] + cc[0], v['E063'], '일반 파서 L214~L227,E063'))
    c.append(_chk('K21', 'C1-C10', 'Tranch A+B+C 전기 잔액 합 = PF차입금 전기 합계', a[1] + b[1] + cc[1], v['E064'], '일반 파서 L214~L227,E064'))
    c.append(_chk('K22', 'C1-C10', '선순위(A) 주식근질권 채권최고액 = A 잔액 × 130%', a[0] * 13 // 10, v['E071'], 'Tranch A 합,E071'))
    c.append(_chk('K23', 'C1-C10', '중순위(B) 근질권 채권최고액 = B 잔액 × 130%', b[0] * 13 // 10, v['E068'], 'Tranch B 합,E068'))
    c.append(_chk('K24', 'C1-C10', '대우건설 구상금 근질권 채권최고액 = (B + C) × 130%', (b[0] + cc[0]) * 13 // 10, v['E069'], 'Tranch B·C 합,E069',
                  status=None, note='B+C 결속은 파생 해석(원문은 구상금채무라고만 적음).'))
    c[-1]['status'] = 'derived_match' if c[-1]['diff'] == 0 else 'mismatch'
    c.append(_chk('K25', 'C1-C10', '주주 연대보증 한도 = 총 PF차입금 × 130%', v['E063'] * 13 // 10, v['E070'], 'E063,E070'))
    c.append(_chk('K26', 'C1-C10', '선순위 우선수익권 한도금액 = A 잔액 × 130%', a[0] * 13 // 10, v['E067'], 'Tranch A 합,E067',
                  note='원문 143,760,500천원은 130%(143,650,000천원)와 110,500천원 다르다. 원인 추정 안 함.'))
    # ---- C10 인접(슬롯 밖) 자양5구역PFV (호반건설) ----
    j5 = tranche_sums(parsed['20260406003199_00760.xml']['tables'])
    c.append(_chk('K30', 'C1-C10adj', '제1순위 우선수익권 = Tranch A 잔액 × 130%', v['E075'] * 13 // 10, v['E083'], 'E075,E083'))
    c.append(_chk('K31', 'C1-C10adj', '제2순위 우선수익권 = Tranch B 잔액 × 130%', v['E077'] * 13 // 10, v['E084'], 'E077,E084'))
    c.append(_chk('K32', 'C1-C10adj', '제3순위 우선수익권 = 별건 잔액 × 130%', v['E078'] * 13 // 10, v['E085'], 'E078,E085'))
    c.append(_chk('K33', 'C1-C10adj', '예금 근질권 = (A + B) × 130%', (v['E075'] + v['E077']) * 13 // 10, v['E086'], 'E075,E077,E086'))
    c.append(_chk('K34', 'C1-C10adj', '개별대주 약정금 합 = 약정 합계', v['E087'] + v['E077'] + v['E078'], v['E088'], 'E087,E077,E078,E088',
                  note='B·별건 약정금은 잔액과 같다고 원문 표(L270~L271)에 적힘. 여기서는 잔액 관측값으로 대신했다.'))
    c.append(_chk('K35', 'C1-C10adj', '차입금 행 합 = 차입금 합계(502,100,000천원)', sum(t[0] for t in j5.values()), v['E082'], '일반 파서 L212~L224,E082'))
    c.append(_chk('K36', 'C1-C10adj', '전기 Tranch A 7개 대주 잔액 합 = 당기 Tranch A(브라이트자양제일차) 잔액 (원금 보존 대환)',
                  j5['Tranch A'][1], v['E075'], '일반 파서 L212~L219 전기,E075', status=None,
                  note='대환 여부는 원문에 문장이 없다(대주 교체·같은 금액에서 파생).'))
    c[-1]['status'] = 'derived_match' if c[-1]['diff'] == 0 else 'mismatch'
    # ---- C12 양주역세권PFV (holdout, 검산 정의는 holdout 열람 뒤 작성) ----
    yj = parsed['20260401000309_00760.xml']['tables']
    c.append(_chk('K40', 'C1-C12', 'PF 대출 행 당기 합 = 단기차입금 합계 124,141,670천원 (holdout 열람 뒤 정의)',
                  sum(r['current'] for r in yj if r['current'] is not None), 124_141_670, '일반 파서 L301~L325, 원문 L326'))
    c.append(_chk('K41', 'C1-C12', 'PF 대출 행 전기 합 = 136,300,000천원 (holdout 열람 뒤 정의)',
                  sum(r['prior'] or 0 for r in yj), 136_300_000, '일반 파서 L301~L325, 원문 L326'))
    return c


def synthetic_scenarios():
    """RV5 합성 waterfall: 실제 트랜치 약정금에 '가정 회수액'을 넣은 예시. 실증 아님(assumed)."""
    dues = {'A-1a': 25_000, 'A-1b': 25_000, 'A-2': 5_000, 'A-3': 5_000, 'B-1': 8_000, 'B-2': 1_000}
    priority = [['A-1a', 'A-1b', 'A-2', 'A-3'], ['B-1', 'B-2']]
    out = []
    for assumed in (30_000, 64_500):
        res = allocate_waterfall(assumed, dues, priority)
        out.append({'scenario': f'SYNTH_recovery_{assumed}', 'evidence_status': 'assumed',
                    'assumed_available_krw_million': assumed, 'dues_source': '약정금(E004~E009)',
                    'priority_source': '연대보증 이행 순서(E029)·동순위 안분(E030). 차주 지급 순서가 아님',
                    'allocations': res['allocations'], 'residual': res['residual']})
    return out
