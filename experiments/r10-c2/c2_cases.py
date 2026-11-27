"""C2 후보별 판정(c2_criteria.json)과 결측·상충 목록."""
import csv

META = {
    'C2-C01': {'slot': 'R10-C C01 / C2 배정', 'site_id': '서울 강남구 논현동 98 외 3필지(상지카일룸 에스칼라)', 'borrower': '㈜카일룸도산',
               'loan_type': 'bridge_refinancing', 'filer': '상지건설·카일룸도산'},
    'C2-C07': {'slot': 'R10-C C07 / C2 배정', 'site_id': '대구 중구 동인동2가 12번지 일원(시니어레지던스)', 'borrower': '에이자기관리부동산투자회사',
               'loan_type': 'bridge', 'filer': '에이리츠'},
    'C2-C04': {'slot': 'R10-C C04 / C2 배정', 'site_id': '경기 이천시 부발읍 아미리 737-6 일원(이천 부발역 에피트)', 'borrower': '㈜빌더스개발원',
               'loan_type': 'pf_main', 'filer': '빌더스개발원'},
    'C2-C06': {'slot': 'R10-C C06 / C2 배정(holdout)', 'site_id': '서울 마포구 합정동 381-25 외(마포합정7구역 복합건물)', 'borrower': '㈜디오로디엔씨',
               'loan_type': 'pf_main_tranched', 'filer': '디오로디엔씨'},
    'C2-C05': {'slot': 'R10-C C05 / C2 배정', 'site_id': '울산 중구 우정동 지역주택조합 공동주택', 'borrower': '울산우정동지역주택조합',
               'loan_type': 'pf_main', 'filer': 'HL D&I(시공사)'},
    'C2-YJ5': {'slot': 'C2 배정("남양주 양지5"; R10-C 후보표는 C02·C03 양지7)', 'site_id': '남양주 양지5지구 2블럭 지역주택조합',
               'borrower': '양지5지구 2블럭 지역주택조합', 'loan_type': 'bridge', 'filer': '서희건설(시공사)'},
}

CASES = [
    {'case_id': 'C2-C01', 'verdict': 'supported', 'evidence_level': 'E4', 'counts_as_case': True, 'facility_ids': 'ESC-BR2',
     'rate_type': 'fixed(원문)', 'rates': 'A-1 13.0% / A-2·A-3 7.5%(연장 시 13.0%) / B 7.5%',
     'payment_timing': 'A-1 1·2차 이자기간 선불(1년+3개월), 3차부터 월 후불 / A-2·A-3 월 후불(한도대출) / B 만기 일시',
     'day_count': 'null(원문 없음; act/365로 계산이 맞음 → derived)', 'fees': '대출 수수료 금액 원문 없음(present_amount_unknown)',
     'interest_reserve': '이자유보액 1,638백만원(2026.11.19~2027.02.18, 대주별 819,178천원)',
     'key_receipts': '20261029000433;20260331000251;20260319001104', 'checks': 'Q01·Q02·Q04 일치, Q03 파생 일치, Q05 범위 안, Q06~Q08 계획 재현, Q10 상충, Q11 미측정',
     'reason': '투자설명서가 트랜치별 고정금리·지급 방식, 선지급 이자 6,500백만원(2025.11.19~2026.11.18)과 이자유보액 1,638백만원(3개월)을 적고, 감사보고서가 이자예치금 근질권 819,178천원×2를 적는다. 선지급 3,250 = 25,000×13.0%가 맞고, 유보액은 act/365로만 맞는다. 계획 이자 4,210은 16개월차 이후 이자이며 7.5% 가정에서만 재현된다(실제 비용 아님). 2025 실제 이자비용과 약정 대조는 미측정.'},
    {'case_id': 'C2-C07', 'verdict': 'conditional', 'evidence_level': 'E4', 'counts_as_case': True, 'facility_ids': 'DI-BRIDGE;DI-DGB;DI-EDU',
     'rate_type': 'unknown(원문에 고정·변동 표기 없음). 대구은행 금리는 4.93%(2025.06)→5.28%(2025.12)→5.69%·5.84%(2026.06)로 바뀜',
     'rates': '신협 10곳 6.50% / 플랜업동인 7.50% / 대구은행 5.28%→5.69·5.84% / 에이에듀플라츠 6.50%',
     'payment_timing': 'null(원문 없음)', 'day_count': 'null(act/365 계산이 현금 지급과 맞음 → derived)',
     'fees': '대출수수료의 지급 125,664천원(2025 1~3분기 현금흐름표). 2026은 없음',
     'interest_reserve': '없음(원문에 이자유보 기재 없음). 에이에듀플라츠 차입 용도가 "금융비용 및 운전자금"',
     'key_receipts': '20260323000749;20260814000770;20261120000463;20250814002480;20260507800246(B2)',
     'checks': 'Q20 파생 일치(0.04%), Q22 일치, Q23·Q24 범위, Q21·Q24 불일치, Q25·Q26 상충, Q27 미측정',
     'reason': '금리·잔액·연장일은 원문에 있다. 고정 기준(c2_criteria cost_check: 이자비용+자본화 차입원가)으로는 2026 상반기 약정 이자 991,468천원이 손익 이자비용 1,438,656천원과 31% 불일치, 3분기도 불일치 → 기준대로 조건부. 규칙 고정 뒤 추가한 현금흐름표 이자지급(보충 S001) 기준으로는 991,841천원과 0.04% 차이(act/365 가정, derived)이나 판정 근거로 쓰지 않았다.'},
    {'case_id': 'C2-C04', 'verdict': 'conditional', 'evidence_level': 'E3', 'counts_as_case': True, 'facility_ids': 'BD-PF',
     'rate_type': 'unknown', 'rates': 'PF 8.50%(대주 10곳 합산 1행) / 특수관계자 4.6% / HL D&I 5.98~8.5%',
     'payment_timing': 'null', 'day_count': 'null', 'fees': '지급수수료 4,072,257천원(2025)·22,806,028천원(2024), 대출 수수료와 구분 안 됨',
     'interest_reserve': '없음(기재 없음)', 'key_receipts': '20260408003071', 'checks': 'Q30 범위 안(파생)',
     'reason': '빌더스개발원 감사보고서가 본PF(약정 150,000,000천원, 8.50%, 2028-06-15 일시상환)와 2025 이자비용 13,683,862천원을 적는다. 기중 잔액 경로·금리 변경이 없어 범위 대조만 가능(derived) → 조건부. 시공사 보증표(HL D&I)에는 금리 칸이 없다.'},
    {'case_id': 'C2-C06', 'verdict': 'conditional', 'evidence_level': 'E5_attempted', 'counts_as_case': True, 'facility_ids': 'DO-PF',
     'rate_type': 'unknown', 'rates': 'Tranche A 8.5% / Tranche B 9.0% / HL D&I 일반차입 4.25%',
     'payment_timing': 'null', 'day_count': 'null', 'fees': '자본화 차입원가에 "금융수수료 등" 포함(금액 미분리). 판관비 지급수수료 649,838천원',
     'interest_reserve': '없음(기재 없음)', 'key_receipts': '20260408001333(holdout)', 'checks': 'Q40 불일치(자본화액 > 약정 이자 상한)',
     'reason': 'holdout 차주. 감사보고서가 Tranche A(엘로알파제일차 외 6, 180,000,000천원, 8.5%)·B(베이스알파제일차, 20,000,000천원, 9.0%)를 적는다. 이자는 전액 자본화(20,910,001천원, 이자비용 및 금융수수료 등)라 약정 이자 상한보다 크고 수수료 금액이 없어 대조가 불일치로 남는다.'},
    {'case_id': 'C2-C05', 'verdict': 'unavailable', 'evidence_level': 'E1', 'counts_as_case': True, 'facility_ids': '',
     'rate_type': 'null', 'rates': 'null', 'payment_timing': 'null', 'day_count': 'null', 'fees': 'null', 'interest_reserve': 'null',
     'key_receipts': '20250825800403;20241114002216(B1 캐시)', 'checks': '-',
     'reason': '차주가 지역주택조합이라 외감 공시가 없고, 시공사 HL D&I 공시는 PF 대출 70,000백만원·보증 120% 한도만 적고 금리·수수료가 없다. 분기보고서 % 칸(2.36%·12.08% 등)은 공사 진행률이라 금리로 읽지 않았다.'},
    {'case_id': 'C2-YJ5', 'verdict': 'unavailable', 'evidence_level': 'E1', 'counts_as_case': True, 'facility_ids': '',
     'rate_type': 'null', 'rates': 'null', 'payment_timing': 'null', 'day_count': 'null', 'fees': 'null', 'interest_reserve': 'null',
     'key_receipts': '20260324000013(B2 캐시)', 'checks': '-',
     'reason': '서희건설 PF 보증표의 양지5 2블럭 브릿지 행(자금보충 5,000백만원, 잔액 4,939백만원)에 금리 칸이 없다. C2 페이지는 "양지5", R10-C 후보표는 C02·C03 "양지7"이라 범위가 상충한다(양지7도 같은 보증표라 금리 없음은 같을 것으로 보이나 확인하지 않음).'},
]

GAPS = [
    ('C2-C01', 'day_count', 'unknown', '일수 계산 관행이 원문에 없다. act/365로 이자유보액·계획 이자가 맞아 파생으로만 적음', '대출약정서(비공개)'),
    ('C2-C01', 'fees:loan', 'unknown', '대출 취급·주선 수수료 금액 없음. 투자설명서 모집주선수수료 198백만원은 유상증자 수수료라 대출 비용이 아님', '대출약정서·감사보고서 금융수수료 주석'),
    ('C2-C01', 'conflict:a2_a3_extension_rate', 'conflict', 'Q10: A-2·A-3 만기 2027-02-19(감사)와 연장 금리 13.0%(투자설명서)를 넣으면 계획 이자가 맞지 않음', '회사 문의'),
    ('C2-C01', 'actual_cost_2025', 'not_measured', '옛 브릿지 대주 금리 칸 병합 셀, 주주차입 기중 잔액 없음', '2026 감사보고서(새 브릿지 1년치)'),
    ('C2-C01', 'item:dsmi_rate_11.85', 'unknown', '두산미래산업 배분 원금 29,785백만원 이자율 11.85%의 산식 없음(가중평균 약정금리 11.49%와 다름)', '중간정산합의서'),
    ('C2-C07', 'mismatch:interest_expense_vs_contract', 'mismatch', 'Q21·Q24: 이자비용이 약정 이자·현금 지급보다 큼(상반기 +447,188천원). 차이 항목 원문 없음', '감사보고서 금융비용 주석, 회사 문의'),
    ('C2-C07', 'conflict:q3_note_repeats_h1', 'conflict', 'Q25: 3분기 주석 차입원가 991,841천원 = 반기 금액', '-'),
    ('C2-C07', 'conflict:lt_total_typo', 'conflict', 'Q26: 장기차입금 합계 칸 35,721,000 vs 행 합 35,721,500천원', '-'),
    ('C2-C07', 'rate_before_2025_extension', 'unknown', '2025-05-19 연장 전 신협 금리 미확보(2024 사업보고서 미수집) → 2025 대조 미측정', 'DART 에이리츠 2024 사업보고서'),
    ('C2-C07', 'edu_drawdown_date', 'unknown', '에이에듀플라츠 6,191,500천원 인출일 미기재(만기 2028-08-21만 있음) → 3분기는 범위 대조', '자금차입 공시'),
    ('C2-C04', 'rate_path', 'unknown', 'PF 8.50%가 연중 고정인지 원문에 없음. 10개 대주 합산 1행', '2024 감사보고서·대출약정'),
    ('C2-C04', 'fees_split', 'unknown', '지급수수료(2024 22,806,028천원)에 PF 취급수수료가 섞였는지 구분 없음', '감사보고서 주석'),
    ('C2-C06', 'fees_in_capitalized', 'unknown', '자본화 20,910,001천원에 금융수수료 포함, 금액 미분리', '감사보고서 주석·대출약정'),
    ('C2-C06', 'transfer:generic_rules', 'observed', 'holdout 첫 실행에서 대주 칸·트랜치 라벨·문장형 자본화·우선수익권(1순위) 표기를 못 읽음(validation_results)', '규칙 수정 후 새 미사용 차주'),
    ('C2-C05', 'rate', 'unavailable', '조합 차주, 시공사 공시에 금리 없음', '조합 결산 공고(비공시)·대주 공시'),
    ('C2-YJ5', 'rate', 'unavailable', '서희건설 보증표에 금리 칸 없음', '조합 결산·대주 공시'),
    ('C2-YJ5', 'scope:yangji5_vs_yangji7', 'conflict', 'C2 페이지 "양지5" vs R10-C 후보표 C02·C03 "양지7 1·3단지"', '책임자 결정'),
]

FIELDS = ['case_id', 'slot', 'site_name', 'borrower', 'filer', 'verdict', 'evidence_level', 'counts_as_case', 'facility_ids',
          'rate_type', 'rates', 'payment_timing', 'day_count', 'fees', 'interest_reserve', 'key_receipts', 'checks',
          'checks_match', 'checks_derived', 'checks_mismatch', 'checks_conflict', 'checks_not_measured', 'reason']


def case_rows(checks):
    by = {}
    for c in checks:
        by.setdefault(c['case_id'], []).append(c['status'])
    out = []
    for case in CASES:
        m = META[case['case_id']]
        st = by.get(case['case_id'], [])
        out.append({**case, 'slot': m['slot'], 'site_name': m['site_id'], 'borrower': m['borrower'], 'filer': m['filer'],
                    'checks_match': sum(s in ('match', 'plan_match') for s in st),
                    'checks_derived': sum(s in ('derived_match', 'derived_consistent') for s in st),
                    'checks_mismatch': sum(s == 'mismatch' for s in st), 'checks_conflict': sum(s == 'conflict' for s in st),
                    'checks_not_measured': sum(s == 'not_measured' for s in st)})
    return out


def evidence_count(rows):
    fac = sorted({r['facility_ids'] for r in rows if r['verdict'] in ('supported', 'conditional') and r['counts_as_case']})
    return {'facilities_with_rate_terms': fac, 'n': len(fac), 'slot_denominator': 6, 'supported': sum(r['verdict'] == 'supported' for r in rows),
            'conditional': sum(r['verdict'] == 'conditional' for r in rows), 'unavailable': sum(r['verdict'] == 'unavailable' for r in rows),
            'shared_with_c1': ['ESC-BR2'],
            'actual_cost_vs_contract': {'frozen_basis_measured': 3, 'frozen_basis_match': 0,
                                        'cash_basis_post_freeze_derived_match': 1},
            'note': '고정 기준(이자비용+자본화) 대조 3건(동인동 상반기·3분기, 합정) 모두 불일치. 보충(규칙 고정 뒤) 현금 이자지급 기준 동인동 상반기 1건만 0.04% 파생 일치. ESC-BR2는 C1과 같은 대출.'}


def write_tables(folder, rows):
    with open(folder / 'case_matrix.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator='\n')
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in FIELDS})
    with open(folder / 'coverage_gap.csv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        w.writerow(['case_id', 'item', 'status', 'reason', 'next_source'])
        w.writerows(GAPS)
