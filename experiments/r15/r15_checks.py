"""독립 검산과 후보 정의 비율(derived). 입력은 dev 관측값(exp_id → 값)과 원문 보조 줄뿐이다. 가정값을 넣지 않는다.

result: match / mismatch / plan_match / derived / null / conflict / different_basis
"""
import re
from datetime import date
from fractions import Fraction

import r15_extract as E
import r15_text as T
import rv_lender_ratio_helper

BD = '20260408003071_00760.xml'
ESC = '20261029000433.xml'


def _days(a, b):
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)


def candidate_ratio(name, num, den, num_date, den_date, scope_ok, scope_note, max_gap_days=31):
    """후보 정의 비율. 기준일 차이가 31일을 넘거나 범위가 다르면 값 없이 사유만 남긴다."""
    row = {'metric': name, 'definition_status': 'candidate_only(lender_ratio_helper 교과서식)', 'numerator': num,
           'denominator': den, 'numerator_as_of': num_date, 'denominator_as_of': den_date, 'scope_note': scope_note}
    if num is None or den is None:
        return {**row, 'value': None, 'bps': None, 'result': 'null', 'reason': 'MISSING_INPUT'}
    if not scope_ok:
        return {**row, 'value': None, 'bps': None, 'result': 'null', 'reason': 'SCOPE_MISMATCH'}
    if num_date and den_date and _days(num_date, den_date) > max_gap_days:
        return {**row, 'value': None, 'bps': None, 'result': 'null', 'reason': 'AS_OF_GAP>31d'}
    fr = Fraction(int(num), int(den))
    helper = rv_lender_ratio_helper.ratio(int(num), int(den))  # 후보 정의 계산기(읽기 전용 사본)와 같은 값인지 대조
    assert helper['value'] == fr
    return {**row, 'value': f'{float(fr):.6f}', 'bps': helper['bps'], 'result': 'derived',
            'evidence_status': 'derived', 'reason': None}


def _mult(a, pct):
    return Fraction(int(a)) * Fraction(pct, 100)


def run(obs):
    v = obs.get
    checks = []

    def add(cid, site, desc, result, inputs, computed=None, note=''):
        checks.append({'check_id': cid, 'site_id': site, 'description': desc, 'result': result,
                       'inputs': inputs, 'computed': computed, 'note': note})

    def eq(cid, site, desc, lhs_id, base_id, pct, note=''):
        lhs, base = v(lhs_id), v(base_id)
        comp = _mult(base, pct)
        add(cid, site, desc, 'match' if Fraction(int(lhs)) == comp else 'mismatch',
            {lhs_id: lhs, base_id: base, 'pct': pct}, str(comp), note)

    # 담보·보증 설정 배수 (약정액·잔액·담보가치와 섞지 않는 별도 검산)
    eq('K01', 'BUBAL', '1순위 우선수익권금액 = 2025-12-31 실행금액 합 × 130%', 'D019', 'D015', 130,
       '설정 기준이 약정한도가 아니라 실행금액이다(원문에 기준 문구 없음, 산술 일치만)')
    eq('K02', 'BUBAL', '1순위 우선수익권금액 = 약정한도 합 × 130%', 'D019', 'D014', 130, 'K01과 대조용 반례')
    eq('K03', 'HAPJ', '1순위 우선수익권 = Tranche A 약정 × 130%', 'D036', 'D032', 130, '원문 주석 "대출약정금액의 130%"(D038)과 일치')
    eq('K04', 'HAPJ', '2순위 우선수익권 = Tranche B 약정 × 130%', 'D037', 'D033', 130, '')
    add('K05', 'HAPJ', 'HL 책임준공약정금액 = PF 약정(A+B) × 130%',
        'match' if Fraction(int(v('D041'))) == _mult(v('D032') + v('D033'), 130) else 'mismatch',
        {'D041': v('D041'), 'D032+D033': v('D032') + v('D033')}, str(_mult(v('D032') + v('D033'), 130)))
    eq('K06', 'UJ', '보증금액 = 2026-09-30 대출잔액 × 120%', 'D046', 'D047', 120, '보증금액이 잔액을 따라 움직인다(산술 일치)')
    eq('K07', 'UJ', '보증한도 = 채무보증결정의 채무(차입)금액 70,000,000천원 × 120%', 'D045', 'S001', 120,
       '보충 원문(20250825800403 L20)이 "채무(차입)금액의 120% 한도"라고 적는다(S003). 2025-12-31 잔액도 70,000,000이라 같은 값이다(D048)')
    eq('K08', 'YJ7', '3단지 채무보증금액 = 중도금 유동화 대출금 × 130%', 'D055', 'D054', 130, '중도금 유동화 대출(수분양자 대출 성격)')
    eq('K09', 'YJ7', '1단지 본PF 보증한도 = 기말 차입금 × 120%', 'D057', 'D058', 120, '')
    lim, cur, prev = v('D061'), v('D059'), v('D060')
    add('K10', 'DONGIN', '우선수익한도금액 343억원 ÷ 차입 잔액(2025-12-31·2024-12-31)', 'mismatch',
        {'D061': lim, 'D059': cur, 'D060': prev},
        {'vs_2025': f'{lim / cur:.6f}', 'vs_2024': f'{lim / prev:.6f}'},
        '120%·130% 어느 정수 배수와도 맞지 않는다. 설정 기준(최초 약정액 등)은 원문에 없다 → 획일 담보비율 가정의 반례')

    # 문서 간 대사
    add('K11', 'HAPJ', '2025-12-31 PF 잔액: 디오로디엔씨 감사(A+B) = HL D&I 보증표 전기말',
        'match' if v('D034') + v('D035') == v('D040') else 'mismatch',
        {'D034+D035': v('D034') + v('D035'), 'D040': v('D040')})
    add('K12', 'BUBAL', '2025-12-31 PF 잔액: 빌더스개발원 감사 = HL D&I 보증표 전기말',
        'match' if v('D015') == v('D031') else 'mismatch', {'D015': v('D015'), 'D031': v('D031')})
    add('K13', 'HAPJ', 'PF 원금 감소 2025-12-31 → 2026-09-30', 'derived', {'D040': v('D040'), 'D039': v('D039')},
        v('D040') - v('D039'), '상환일·재원(분양 수납 여부)은 원문에 없다. 감소액만 파생')
    hl26 = '20261116001858.xml'
    c2524 = E.cells(T.line(hl26, 2524))
    add('K14', 'BUBAL', '2026-09-30 PF 잔액: 같은 보고서 안 두 표의 상충(R10-B1 인계 "잔액 0" 재확인)', 'conflict',
        {'D030(L6301 대출잔액 당분기말)': v('D030'), 'D031(L6301 전기말)': v('D031'),
         'L2524 보증한도·보증금액·실행금액': [E.parse_number(c2524[9]), E.parse_number(c2524[11]), E.parse_number(c2524[15])]}, None,
        'L2524(PF 보증 표)는 실행금액을 숫자 0으로, L6301(PF 보증 내역 표)은 당분기말 대출잔액을 "-"로 적는다. R10-B1은 L2524의 0을 썼다. '
        '같은 보고서 L6271은 당분기 변경계약으로 자금보충 등 의무가 면제됐다고 적고, 남은 책임준공 표(5)(L6312~L6319)는 사업장별 행 없이 합계만 있다. '
        '0이 대출 상환인지 보증 범위 이탈로 생긴 값인지 원문으로 가를 수 없어 R15는 잔액을 null로 둔다(확인 필요)')
    m = re.search(r'아파트\s*(\d+)세대, 업무시설\s*(\d+)실', T.line(BD, 351))
    apt, office = int(m[1]), int(m[2])
    add('K15', 'BUBAL', 'HL D&I 표 세대수 703 = 감사보고서 아파트 세대 + 업무시설 실', 'match' if apt + office == v('D028') else 'mismatch',
        {'L351_apt': apt, 'L351_office': office, 'D028': v('D028')}, apt + office, 'HL 표 "세대수"가 업무시설 실을 포함한다(산술 일치)')

    # 계획 재현
    lo = _mult(v('D008'), 8)
    hi = _mult(v('D009'), 13)
    add('K16', 'ESC', '12개월 이자 민감도 = 본PF 계획 하한×8% / 상한×13%',
        'plan_match' if (lo, hi) == (v('D010'), v('D011')) else 'mismatch',
        {'D008': v('D008'), 'D009': v('D009'), 'D010': v('D010'), 'D011': v('D011')}, [str(lo), str(hi)],
        '회사 민감도(계획값) 재현. 대주 약정 조건이 아니다(원문 "대주단 조건은 미확정")')

    # 분양 관련 회계값 (분양률이 아님)
    cf = T.load(BD)[0]
    rev = E.parse_number(E.cells(cf[122])[1])       # L123 분양수입금(원)
    d_recv = E.parse_number(E.cells(cf[191])[1])    # L192 분양미수금의 증가(원, 괄호 음수)
    d_adv = E.parse_number(E.cells(cf[205])[1])     # L206 분양선수금의 증가(원)
    proxy = rev + d_recv + d_adv
    add('K17', 'BUBAL', '2025년 분양대금 현금 유입 대리값 = 분양수입금 + 분양미수금 증감 + 분양선수금 증감(현금흐름표, 원)',
        'derived', {'L123': rev, 'L192': d_recv, 'L206': d_adv}, proxy // 1000,
        '천원 내림. 신탁계좌 수납·중도금대출 직접 입금·VAT 경로가 빠진 회계 항등식 값이다. 대주 약정의 "순수납"이 아니다')
    add('K18', 'BUBAL', '누적분양수익 ÷ 총분양가액(진행기준 회계값)', 'derived', {'D021': v('D021'), 'D020': v('D020')},
        f'{v("D021") / v("D020"):.6f}', '진행기준 수익 비율로 분양률(세대기준 56.2%)과 다른 값이다. 분양률 대용으로 쓰지 않는다')

    # 정의 대조 (등급 부여 없음)
    add('K19', 'HAPJ', '합정 책임분양 발동 조건 vs 금융위·금감원 본PF 분양 평가 예시', 'different_basis',
        {'contract': 'D043', 'fsc_caution': 'D063', 'fsc_distress': 'D064'},
        {'contract': '입주자모집공고일+12개월, 분양률 50% 미달 → 시공사 미분양분 분양계약', 'fsc': '분양개시+18개월, 60% 미만(유의)·50% 미만(부실우려) 예시, 2개 이상 해당 시 등급'},
        '기산일·기간·효과(시공사 의무 vs 감독 등급)가 다르다. 50%라는 숫자가 같아도 같은 기준이 아니다. 합정은 분양 개시 여부가 원문에 없어 어느 쪽도 적용하지 않았다')

    # 분양률 표 단위 표기 (holdout 실행 뒤 추가한 검산. 추출 규칙은 그대로)
    units = {}
    for doc in ('20240216001387.xml', '20240611000559.xml', '20250114000499.xml'):
        tb = E.parse_sales_rate_table(T.load(doc)[0])
        m = re.search(r'단위\s*:\s*([^,)]+)', tb['unit_text'])
        row = next(r for r in tb['rows'] if r['site_name'].startswith('시흥 은행2지구'))
        units[doc[:14]] = {'unit': m.group(1).strip(), '시흥 은행2지구 도급금액': row['contract_amount']}
    q = E.cells(T.line('20241114002216.xml', 145))
    add('K20', 'BUBAL', 'HL D&I 분양률 표 금액 단위: 2025-01 판본 "억 원" vs 2024 판본 "십억원"', 'conflict',
        {'tables': units, '20241114002216#L145 부발 도급금액(백만원)': E.parse_number(q[4])}, None,
        '같은 사업(시흥 은행2지구 293)이 세 판본에서 같은 숫자다. 부발 189는 2024-09-30 수주표 189,231백만원과 십억원 단위로만 맞는다. '
        '2025-01 판본의 "억 원" 표기가 틀린 것으로 보이며, 금액 열을 쓰려면 십억원으로 읽어야 한다(R15는 금액 열을 판정에 쓰지 않음)')

    # 책임준공약정금액의 두 기준 (holdout 실행 뒤 추가)
    c6317 = E.cells(T.line(hl26, 6317))
    tbl5 = {'공사건수': E.parse_number(c6317[1]), '도급금액': E.parse_number(c6317[2]), '약정금액': E.parse_number(c6317[3]), '대출잔액': E.parse_number(c6317[4])}
    add('K21', 'HAPJ', '책임준공약정금액: 보증표 L6294 260,000,000(약정×130%) vs 책임준공 표(5) 정비사업 1건 L6317 약정금액(잔액×130%)',
        'conflict' if tbl5['약정금액'] == _mult(tbl5['대출잔액'], 130) and v('D041') != tbl5['약정금액'] else 'mismatch',
        {'D041': v('D041'), 'L6317': tbl5}, str(_mult(tbl5['대출잔액'], 130)),
        '표(5) 정비사업 1건의 도급금액 142,533,000과 대출잔액 190,500,000이 합정 행(L5812 도급 142,533백만원, L6294 잔액)과 같아 합정으로 식별(파생). '
        '같은 보고서에서 책임준공 약정금액이 약정 기준 130%와 잔액 기준 130%로 갈린다')

    # 조기상환(EOD) 조항 전문에서 비율·분양 조건 탐색 (전문을 읽은 뒤 코드로 재확인)
    eod_cells = {('ESC', ESC, 2543): None, ('BUBAL', hl26, 2524): -1, ('BUBAL', hl26, 6302): None, ('HAPJ', hl26, 6295): None,
                 ('UJ', hl26, 2525): -1, ('YJ7', '20261113001569.xml', 6068): 16}
    ratio_words = ['%', '비율', 'LTV', 'LTC', 'DSCR', '분양률', '분양율', '담보가치', '부족']
    found = {}
    for (site, doc, ln), idx in eod_cells.items():
        text = T.line(doc, ln)
        clause = text if idx is None else E.cells(text)[idx]
        found[f'{site}:{doc[:14]}#L{ln}'] = {'chars': len(clause), 'ratio_terms': [w for w in ratio_words if w in clause]}
    add('K22', 'ALL', '조기상환(EOD) 조항 전문 6개에서 비율·분양률·담보가치·부족 조건 탐색', 'no_ratio_trigger'
        if not any(f['ratio_terms'] for f in found.values()) else 'found', found, None,
        'EOD는 지급불이행·부도·진술 허위·인허가·담보 압류 등 사건형 사유뿐이다. 양지7 1단지 조기상환 칸은 비어 있다(chars=0). '
        '에스칼라 (2)호의 "제7조 제2항 (3) 추가 자기자본"은 내용이 공시되지 않았다')

    # 보충 원문(holdout 뒤 추가) 검산
    eq('K23', 'HAPJ', '오피스텔 수분양자 중도금대출 보증 = 채무금액 × 130%', 'S006', 'S005', 130,
       '원문 문구 "당사 연대보증 해당 채무금액의 130%"(S007). 2026-07-30 이전에 오피스텔 분양계약자가 있다는 뜻이지만, 입주자모집공고일·분양률은 원문에 없다')
    eq('K24', 'YJ7', '1단지 채무보증결정: 보증 = 채무(차입)금액 × 120%', 'S010', 'S009', 120,
       '비율 문구는 없다(산술 일치). 대출 성격은 수시공시가 "중도금 유동화 대출"(S011), 서희 3분기 보증표가 "본PF"(L6068)로 갈린다. R10-B1의 3단지 상충과 같은 유형')

    # 후보 정의 비율
    ratios = [
        candidate_ratio('LTV', v('D002'), v('D004'), '2026-06-30', v('D005'), True,
                        'ESC: 브릿지 잔액(상지 보증표) ÷ 감정평가액(일단지, 시가참고 목적, 담보인정액 아님 L3680)'),
        candidate_ratio('LTV_commitment_basis', v('D001'), v('D004'), '2025-11-19', v('D005'), True,
                        'ESC: 브릿지 약정 ÷ 감정평가액. 약정 기준일(기표 25.11.19)과 평가 기준일 차이로 null 예상'),
        candidate_ratio('LTC', v('D008'), v('D007'), None, None, False,
                        'ESC: 본PF 계획은 변경안, 총지출 293,547백만원은 기존안(L3898 "변경안 기준 최종 사업성 평가 미완료")'),
        candidate_ratio('EXIT_SALES_RATE_lower_bound', v('D015'), v('D020'), '2025-12-31', '2025-12-31', True,
                        'BUBAL: 1순위 PF 원금 잔액만(이자·HL 2순위 공사비 수익권 520,547,819천원·VAT 제외) ÷ 총분양가액. 하한 후보값'),
        candidate_ratio('EXIT_SALES_RATE_commitment_basis', v('D014'), v('D020'), '2025-12-31', '2025-12-31', True,
                        'BUBAL: 1순위 PF 약정 ÷ 총분양가액'),
        candidate_ratio('LTV', v('D015'), None, '2025-12-31', None, True, 'BUBAL: 감정평가액 원문 없음(우선수익권금액은 담보가치가 아님)'),
        candidate_ratio('LTC', v('D015'), None, '2025-12-31', None, True, 'BUBAL: 총사업비 원문 없음(HL 도급금액 201,787백만원은 공사비)'),
        candidate_ratio('LTV', v('D039'), None, '2026-09-30', None, True, 'HAPJ: 감정평가액 원문 없음'),
        candidate_ratio('LTV', v('D059'), None, '2025-12-31', None, True, 'DONGIN: 사업부지 감정평가액 원문 없음(L634 감정평가는 투자부동산 근린생활시설)'),
        candidate_ratio('MATURITY_SHORTFALL', None, None, None, None, True, '모든 후보: 만기일 가용현금 원문 없음'),
        candidate_ratio('DSCR', None, None, None, None, True, '모든 후보: 상환 가능 현금흐름·약정 원리금 일정 원문 없음'),
    ]
    return checks, ratios
