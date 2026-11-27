"""C2 약정 이자 산식 검산. 입력은 원문 관측값(obs_id → 값)과 C1 일반 표 파서 결과뿐이다.

계산 이자 = Σ(잔액 × 연이자율 × 일수 / 365), RV5 period_interest(정수 단리, half_up)로 계산한다.
일수 계산(act/365)은 어느 원문에도 명시가 없어 assumed다. 그래서 일수 가정에 기대는 일치는 derived_match로 적는다.
status: match / derived_match / derived_consistent(관측값이 계산 범위 안, 일치 판정 아님) / mismatch / conflict / plan_match / not_measured.
"""
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rv5_interest_fee_schedule import period_interest  # noqa: E402

TOL = 0.005  # 상대오차 0.5% (c2_criteria.json cost_check.match)
# 다른 산출물의 관측값(인용). C1: 20260331000251_00760.xml L357 조은저축은행 행 만기
C1_E043_A2_MATURITY = '2027-02-19'
# R10-B2 관측값: 20260507800246 L7 차입일(연장일) 2026-05-17, 20260323000749 L836 대구은행 만기 2026-06-03
B2_DI_EXTENSION_2026 = date(2026, 5, 17)
DGB_OLD_MATURITY = date(2026, 6, 3)


def days(a, b):
    """a부터 b까지 양끝 포함 일수."""
    return (b - a).days + 1


def period_days(text):
    a, b = text.split('~')
    return days(date(*map(int, a.split('.'))), date(*map(int, b.split('.'))))


def interest(principal, rate_pct, n_days):
    return period_interest(int(principal), int(round(rate_pct * 100)), int(n_days), 365, 'half_up')


def _rel(a, b):
    return abs(a - b) / b if b else None


def _chk(cid, case_id, what, computed, observed, inputs, status, note=''):
    diff = None if computed is None or observed is None or isinstance(computed, list) else computed - observed
    return {'check_id': cid, 'case_id': case_id, 'what': what, 'computed': computed, 'observed': observed,
            'diff': diff, 'rel_diff': None if diff is None else round(_rel(computed, observed), 6),
            'inputs': inputs, 'status': status, 'note': note}


def rows_where(table, pred):
    return [r for r in table if r.get('current') is not None and pred(r)]


def run_all(v, parsed, holdout_hand):
    c = []
    # ---------------- C01 에스칼라 (ESC-BR2) ----------------
    n1 = period_days(v['F012'])
    q01 = interest(25_000, v['F001'], n1)
    c.append(_chk('Q01', 'C2-C01', 'A-1 대주별 1차 이자기간 선지급 이자 = 25,000 × 13.0% × 365/365', q01, v['F011'],
                  f'E004(C1) 25,000, F001, F012 {n1}일', 'match' if q01 == v['F011'] else 'mismatch'))
    c.append(_chk('Q02', 'C2-C01', '선지급 이자 합 = 대주별 × 2(코리아6호·에스씨엘2호)', 2 * v['F011'], v['F010'], 'F011,F010',
                  'match' if 2 * v['F011'] == v['F010'] else 'mismatch'))
    n2 = period_days(v['F014'])
    q03 = interest(25_000_000, v['F001'], n2)
    c.append(_chk('Q03', 'C2-C01', f'이자유보액(대주별) = 25,000,000천원 × 13.0% × {n2}/365', q03, v['F015'],
                  'F001, F014 기간, F015', 'derived_match' if q03 == v['F015'] else 'mismatch',
                  '기간(2026.11.19~2027.02.18)은 원문 관측. 일수 계산 act/365는 원문에 없어 가정(act/360이면 830,556천원).'))
    c.append(_chk('Q04', 'C2-C01', '이자유보액 대주별 합 = 근질권 합계 = 상지 연결 이자예치금', [v['F015'] + v['F016'], v['F017']], v['F018'],
                  'F015~F018', 'match' if v['F015'] + v['F016'] == v['F017'] == v['F018'] and round(v['F017'] / 1000) == v['F013'] else 'mismatch',
                  '투자설명서 1,638백만원(F013)과도 반올림 일치.'))
    remain = days(date(2026, 1, 1), date(2026, 11, 18))
    q05 = 6_500_000 * remain // 365
    c.append(_chk('Q05', 'C2-C01', f'2025-12-31 미경과 선지급 이자 = 6,500,000천원 × {remain}/365 vs 카일룸도산 선급비용', q05, round(v['F025'] / 1000),
                  'F010, F012, F025', 'derived_consistent' if q05 <= round(v['F025'] / 1000) else 'mismatch',
                  '선급비용의 구성은 원문에 없다. 계산값이 선급비용 안에 들어가는지만 본다(차이 = 다른 선급 항목).'))
    plan = {'F020': days(date(2027, 2, 19), date(2027, 3, 18)), 'F021': days(date(2027, 3, 19), date(2027, 6, 18)),
            'F022': days(date(2027, 6, 19), date(2027, 9, 18))}
    for cid, (key, nd) in zip(('Q06', 'Q07', 'Q08'), plan.items()):
        comp = round((interest(50_000_000, v['F001'], nd) + interest(10_000_000, v['F005'], nd)) / 1000)  # 천원 합산 뒤 백만원 반올림
        c.append(_chk(cid, 'C2-C01', f'계획 이자({key}) = (A-1 50,000×13.0% + A-2·A-3 10,000×7.5%) × {nd}/365', comp, v[key],
                      f'F001,F005,F024(16개월차 이후),{key}', 'plan_match' if comp == v[key] else 'mismatch',
                      '계획값 재현(실제 비용 아님). 가정: A-2·A-3 잔액=약정 10,000, 월 단위 19일 기산, Tranche B는 만기 일시납이라 제외, act/365.'))
    c.append(_chk('Q09', 'C2-C01', '계획 이자 분기 합 = 4,210', v['F020'] + v['F021'] + v['F022'], v['F023'], 'F020~F023',
                  'match' if v['F020'] + v['F021'] + v['F022'] == v['F023'] else 'mismatch'))
    alt = round((interest(50_000_000, v['F001'], 92) + interest(10_000_000, v['F006'], 92)) / 1000)
    c.append(_chk('Q10', 'C2-C01', 'A-2·A-3 만기(감사보고서 2027-02-19) 뒤 연장 금리 13.0%를 넣은 2027Q2 계획 이자 vs 계획값', alt, v['F021'],
                  f'C1 E043 {C1_E043_A2_MATURITY}, F006, F021', 'conflict',
                  '계획값은 A-2·A-3에 7.5%를 그대로 쓴 값과만 맞는다. 연장 여부·만기 상충은 원인 추정 안 함.'))
    c.append(_chk('Q11', 'C2-C01', '2025 카일룸도산 이자비용(전 차입) vs 약정 이자 합', None, v['F026'], 'F026',
                  'not_measured', '옛 브릿지 대주 12곳의 금리 칸이 병합 셀로 비어 있고(감사 L327~L338), 주주차입 15행의 기중 잔액 경로가 없다.'))
    # ---------------- C07 대구 동인동2가 (에이리츠) ----------------
    ar25 = parsed['20260323000749.xml']['tables']
    ah26 = parsed['20260814000770.xml']['tables']
    aq26 = parsed['20261120000463.xml']['tables']
    cu25 = rows_where(ar25, lambda r: '신용협동조합' in r['lender'] and r['line'] < 833)
    cu26 = rows_where(ah26, lambda r: '신용협동조합' in r['lender'] and r['line'] > 765)
    cu_bal25, cu_bal26 = sum(r['current'] for r in cu25), sum(r['current'] for r in cu26)
    cu_rate = {float(r['rate_text'].rstrip('%')) for r in cu25 + cu26}
    plan_bal = next(r['current'] for r in ar25 if r['lender'].startswith('플랜업동인'))
    d1 = days(date(2026, 1, 1), date(2026, 5, 16))  # 연장일 전날까지
    d2 = days(B2_DI_EXTENSION_2026, date(2026, 6, 30))
    g1, g2 = days(date(2026, 1, 1), DGB_OLD_MATURITY), days(date(2026, 6, 4), date(2026, 6, 30))
    rate_cu = cu_rate.pop() if len(cu_rate) == 1 else None
    h1 = (interest(cu_bal25, rate_cu, d1) + interest(cu_bal26, rate_cu, d2) + interest(plan_bal, v['G003'], d1)
          + interest(3_000_000, v['G005'], g1) + interest(v['G016'], v['G015'], g2) + interest(v['G018'], v['G017'], g2))
    paid_h1 = round(v['S001'] / 1000)
    c.append(_chk('Q20', 'C2-C07', '2026 상반기 약정 이자(신협 10곳·플랜업·대구은행, 잔액·금리·기간 원문) vs 현금흐름표 이자지급', h1, paid_h1,
                  f'신협 {cu_bal25}→{cu_bal26}천원 {rate_cu}%(파서 L816~L825·L767~L776), 플랜업 G003·G004, 대구 G005·G015~G018, S001, 연장일 2026-05-17(B2)',
                  'derived_match' if _rel(h1, paid_h1) <= TOL else 'mismatch',
                  '현금 지급 기준 대조. act/365와 대구은행 새 대출 시작일 2026-06-04(옛 만기 다음 날)는 파생. 반기 주석의 "당반기 차입원가 991,841천원"(S005)도 같은 값.'))
    c.append(_chk('Q21', 'C2-C07', '같은 약정 이자 vs 2026 상반기 손익 이자비용', h1, v['G012'], 'Q20 계산, G012', 'mismatch',
                  '이자비용이 약정 이자·현금 지급보다 크다. 원문에 차이 항목(수수료 상각·미지급이자 등) 설명 없음. 원인 추정 안 함.'))
    c.append(_chk('Q22', 'C2-C07', '반기 주석 차입원가(천원) = 현금 이자지급(원)/1000', v['S005'], paid_h1, 'S005,S001',
                  'match' if v['S005'] == paid_h1 else 'mismatch'))
    edu = v['G023']
    q3_lo = interest(cu_bal26, rate_cu, 92) + interest(v['G016'], v['G015'], 92) + interest(v['G018'], v['G017'], 92)
    q3_hi = q3_lo + interest(edu, v['G022'], 92)
    paid_q3 = round((v['S003'] - v['S001']) / 1000)
    c.append(_chk('Q23', 'C2-C07', '2026 3분기 약정 이자 범위(에이에듀플라츠 인출일 미기재: 0~92일) vs 3분기 현금 이자지급(누적−반기)', [q3_lo, q3_hi], paid_q3,
                  'cu_bal26, G015~G018, G022·G023, S003−S001', 'derived_consistent' if q3_lo <= paid_q3 <= q3_hi else 'mismatch',
                  '범위 안이면 일치 판정 없이 consistent로만 적는다.'))
    c.append(_chk('Q24', 'C2-C07', '2026 3분기 약정 이자 상한 vs 3분기 손익 이자비용', q3_hi, v['G019'], 'Q23 상한, G019',
                  'mismatch' if v['G019'] > q3_hi else 'derived_consistent', '상반기와 같은 방향(이자비용 > 약정 이자).'))
    c.append(_chk('Q25', 'C2-C07', '3분기 주석 "당분기에 발생한 차입원가" vs 반기 주석 금액', v['G021'], v['S005'], 'G021,S005', 'conflict',
                  '3분기 보고서가 반기 금액(991,841천원)을 그대로 적었다. 3분기 현금 이자지급은 약 537,886천원.'))
    lt = rows_where(aq26, lambda r: r['line'] >= 812 and r['line'] <= 824)
    c.append(_chk('Q26', 'C2-C07', '2026-09-30 장기차입금 행 합 vs 원문 합계 칸', sum(r['current'] for r in lt), v['G025'],
                  '파서 L812~L824, G025', 'conflict' if sum(r['current'] for r in lt) != v['G025'] else 'match',
                  '행 합 35,721,500천원, 합계 칸 35,721,000천원. 비유동성잔액 32,721,500천원(L827)은 행 합과 맞는다.'))
    c.append(_chk('Q27', 'C2-C07', '2025 약정 이자 vs 실제 비용(이자비용+자본화) ', None, v['G006'] + v['G007'], 'G006,G007,S004',
                  'not_measured', '2025-05-19 연장 전 신협 금리가 원문(받은 공시)에 없다. 2025 현금 이자지급 2,083,003천원(S004).'))
    # ---------------- C04 이천 부발 (빌더스개발원) ----------------
    bd = parsed['20260408003071_00760.xml']['tables']
    st = rows_where(bd, lambda r: r['line'] <= 309)
    st_lo, st_hi = sum(min(r['current'], r['prior'] or 0) for r in st), sum(max(r['current'], r['prior'] or 0) for r in st)
    lo = interest(v['B002'], v['B001'], 365) + interest(st_lo, 4.6, 365)
    hi = (interest(v['B003'], v['B001'], 365) + interest(st_hi, 4.6, 365) + interest(v['B011'], v['B010'], 365)
          + interest(v['B013'], 8.5, 365))
    obs = round(v['B006'] / 1000)
    c.append(_chk('Q30', 'C2-C04', '2025 약정 이자 범위(PF 8.50%·특수관계자 4.6%·HL 5.98~8.5% 상단, 기초·기말 잔액 사이) vs 이자비용', [lo, hi], obs,
                  'B001~B003, B010~B018, B006', 'derived_consistent' if lo <= obs <= hi else 'mismatch',
                  '기중 잔액 경로·금리 변경이 원문에 없어 범위로만 본다(c2_criteria derived). 자본화 여부 미기재.'))
    # ---------------- C06 마포 합정 (디오로디엔씨, holdout; 정의는 holdout 열람 뒤) ----------------
    a_lo = interest(178_580_000, 8.5, 365)
    a_hi = interest(180_000_000, 8.5, 365)
    rng = [a_lo + interest(20_000_000, 9.0, 365), a_hi + interest(20_000_000, 9.0, 365) + interest(34_613_107, 4.25, 365) + interest(300_000, 4.6, 365)]
    capd = holdout_hand['capitalized_borrowing_cost']
    c.append(_chk('Q40', 'C2-C06', '2025 약정 이자 범위(A 8.5%·B 9.0%·HL 4.25%·단기 4.6%, 인비에스티 금리 미기재 제외) vs 자본화 차입원가 (holdout 열람 뒤 정의)',
                  rng, capd, '손 읽음 L299~L307, H021(L276)', 'mismatch' if capd > rng[1] else 'derived_consistent',
                  '원문은 자본화 차입원가가 "이자비용 및 금융수수료 등"이라고 적는다. 수수료 금액은 따로 없다. 원인 추정 안 함.'))
    return c
