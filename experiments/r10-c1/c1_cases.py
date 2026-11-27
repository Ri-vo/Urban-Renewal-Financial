"""C1 후보별 판정(c1_criteria.json 차원별)과 결측·상충 목록. 판정 근거는 접수번호와 검산 ID로 적는다."""
import csv

META = {
    'C1-C01': {'slot': 'R10-C C01', 'site_id': '서울 강남구 논현동 98 외 3필지(상지카일룸 에스칼라)', 'borrower': '㈜카일룸도산',
               'loan_type': 'bridge_refinancing', 'filer': '상지건설·카일룸도산'},
    'C1-C10': {'slot': 'R10-C C10', 'site_id': '서울 광진구 자양동 680-81 일대 자양5구역(자양파이브PFV 사업부지 680-25 등)',
               'borrower': '자양파이브피에프브이㈜', 'loan_type': 'pf_corporate_loan', 'filer': '자양파이브피에프브이'},
    'C1-C10adj': {'slot': '슬롯 밖(C10 인접 PFV)', 'site_id': '서울 광진구 자양동 680-81 부지(자양5구역피에프브이)',
                  'borrower': '자양5구역피에프브이㈜', 'loan_type': 'pf_corporate_loan', 'filer': '자양5구역피에프브이'},
    'C1-C11': {'slot': 'R10-C C11', 'site_id': '충남 당진 송산면 가곡리 송산2일반산업단지 2지구', 'borrower': '송산산업단지개발㈜',
               'loan_type': 'term_loan_single', 'filer': '송산산업단지개발'},
    'C1-C12': {'slot': 'R10-C C12', 'site_id': '경기 양주시 남방동 일원 양주역세권 개발사업', 'borrower': '양주역세권개발피에프브이㈜',
               'loan_type': 'pf_loan_syndicated', 'filer': '양주역세권개발피에프브이'},
    'C1-C14': {'slot': 'R10-C C14', 'site_id': None, 'borrower': None, 'loan_type': None, 'filer': None},
}

CASES = [
    {'case_id': 'C1-C01', 'tranche_structure': 'supported', 'priority': 'conditional', 'repayment_check': 'not_measured',
     'evidence_level': 'E4', 'counts_as_case': True, 'facility_ids': 'ESC-BR2',
     'key_receipts': '20261029000433;20260331000251;20260319001104;20261116001914(B2)',
     'checks': 'K01~K14,K17 일치; K15·K16 상충',
     'shareholder_vs_equity': 'Tranche B 대주가 최대주주(중앙첨단소재)·종속회사(오르개발)=계열 대여(shareholder_loan, 같은 대출 안의 후순위 트랜치). 별도로 상지건설 주주차입금(감사 L344~L355). 두산미래산업 29,785·6,507백만원은 공동사업 배분·정산 채권(joint_venture_allocation). 상지건설 유상증자 11,000백만원은 모회사 자본 조달 뒤 카일룸도산 대여 계획(SPV 자본투입 아님).',
     'reason': '투자설명서가 Tranche A-1·A-2·A-3·B 대주별 약정금·금리·채권최고액을, 카일룸도산 감사보고서가 2025-12-31 대주별 잔액·금리·만기와 담보신탁 1순위(A)·2순위(B)를 적는다. 순위는 연대보증 이행(A 전부 이행 뒤 B, 동순위 안분)과 담보권(근질권·우선수익권)에서만 명시되고, 차주의 원리금 지급 순서·분양수입 충당 순서는 원문에 없다 → 순위는 조건부.'},
    {'case_id': 'C1-C10', 'tranche_structure': 'supported', 'priority': 'conditional', 'repayment_check': 'not_measured',
     'evidence_level': 'E3', 'counts_as_case': True, 'facility_ids': 'JY5-PF',
     'key_receipts': '20260409002263', 'checks': 'K20~K25 일치(K24 파생), K26 불일치',
     'shareholder_vs_equity': '주주 양양홀딩스(50%)가 PF 총차입금 연대보증(344,500,000천원), 대우건설(45%, 제1종 종류주식)은 자금보충·조건부 채무인수. 설악플러스 일반자금대출 2,000,000천원은 관계 미기재. 자본금 5,000백만원.',
     'reason': '감사보고서 단기차입금 표가 Tranch A(10개 대주)·B(3개)·C(자양파이브제사차, 유동화 ABL)별 잔액·금리를 적고, 담보 주석이 A=선순위(공동1순위 우선수익자·주식근질권), B=중순위(2순위 근질권), 대우건설 구상금=3순위를 명시. 차주 지급 순서는 원문에 없고 Tranch C 순위 라벨도 없다 → 순위 조건부. 원금 검산은 당기·전기 합계 대조만(E3).'},
    {'case_id': 'C1-C10adj', 'tranche_structure': 'supported', 'priority': 'conditional', 'repayment_check': 'derived',
     'evidence_level': 'E3', 'counts_as_case': False, 'facility_ids': 'JY5G-PF',
     'key_receipts': '20260406003199', 'checks': 'K30~K35 일치, K36 파생 일치',
     'shareholder_vs_equity': '주주 호반건설·에이치원에스디아이·하림지주 일반자금대출 4.60%(shareholder_loan). 부국증권 제1종 종류주식(연 7% 누적 우선배당)=equity_injection(우선주).',
     'reason': '같은 자양5 재정비촉진구역의 인접 PFV(호반건설 주주). Tranch A(270,000,000)·B(150,000,000)·별건(60,000,000)과 제1·2·3순위 우선수익권·주식근질권이 원문에 있다. C10 슬롯(자양파이브PFV)과 다른 차주이므로 사례 수에서 빼고 슬롯 밖으로 둔다. 원문은 2025년 중 공동개발에서 단독개발로 바꿨다고 적는다(L399).'},
    {'case_id': 'C1-C11', 'tranche_structure': 'unavailable', 'priority': 'unavailable', 'repayment_check': 'not_measured',
     'evidence_level': 'E2', 'counts_as_case': True, 'facility_ids': 'SS-LOAN',
     'key_receipts': '20260407000982', 'checks': '-',
     'shareholder_vs_equity': '해당 원문에 주주대여금 없음. 자본금 1,680백만원.',
     'reason': '2025 감사보고서의 차입은 케이아이에스제이차 단일 17,700,000천원(금리 7.2%→4.6%)뿐이고 트랜치·순위 구분이 없다. 2019~2024 감사보고서 6건은 열지 않았다(이전 구조 미확인).'},
    {'case_id': 'C1-C12', 'tranche_structure': 'unavailable', 'priority': 'unavailable', 'repayment_check': 'not_measured',
     'evidence_level': 'E5_attempted', 'counts_as_case': True, 'facility_ids': 'YJ-PF',
     'key_receipts': '20260401000309(holdout)', 'checks': 'K40·K41(holdout 뒤 정의)',
     'shareholder_vs_equity': '주주 6개사가 보통주를 담보로 제공. 1종·2종 우선주(2종 연 7% 누적 우선배당)=equity. 주주대여금 행 없음.',
     'reason': 'holdout 차주. 감사보고서 단기차입금 표는 25개 대주의 "PF 대출" 행뿐이고 트랜치·순위 표기가 없다 → 트랜치 라벨 전이 정확도는 실제 정답 n=0으로 not_measured. 일반 파서의 금액·금리 전이는 validation_results.json → generic_parser.holdout.'},
    {'case_id': 'C1-C14', 'tranche_structure': 'unavailable', 'priority': 'unavailable', 'repayment_check': 'not_measured',
     'evidence_level': 'E0', 'counts_as_case': True, 'facility_ids': '',
     'key_receipts': '', 'checks': '-', 'shareholder_vs_equity': '-',
     'reason': '후보표에 사업지·차주·식별자가 없어 공시 검색어를 만들 수 없었다(DART 요청 0건). 식별 후 승격 대상.'},
]

GAPS = [
    ('C1-C01', 'priority:borrower_payment_waterfall', 'unknown', '대출약정상 차주 지급 순서(이자·원금·수수료 충당 순서, 분양수입 연계)는 공시에 없다. 투자설명서는 보증·담보 단계 순서만 적음', '대출약정서 원문(비공개), 본PF 전환 시 증권신고서'),
    ('C1-C01', 'conflict:tranche_b_implied_balance', 'conflict', 'K15: 2026-06-30 잔액 68,501 − A 잔액 합 59,255 = 9,246 > B 약정 9,000. A 잔액표 기준일 미기재', '회사 문의 또는 2026 3분기 보고서 대주별 표'),
    ('C1-C01', 'conflict:limit_exhausted_vs_undrawn', 'conflict', 'K16: 약정 69,000 − 잔액 68,501 = 499인데 원문은 "한도 소진"', '회사 문의'),
    ('C1-C01', 'conflict:a2_a3_maturity', 'conflict', '감사보고서는 조은·더블 행 만기 2027-02-19, 투자설명서는 대출기간 2025.11.19~2027.11.19(연장 시 A-2·A-3 13.0%)', 'C2와 함께 확인(연장 조건)'),
    ('C1-C01', 'item:jv_allocation_29785', 'unknown', '두산미래산업 배분 원금 29,785,048,173원의 산식(약정 69,000 × 45% = 31,050과 다름)은 원문에 없음', '중간정산합의서(비공개)'),
    ('C1-C10', 'priority:tranche_c_rank', 'unknown', 'Tranch C(자양파이브제사차 79,500,000천원)의 순위 라벨이 원문에 없다. 대우건설 구상금 근질권(200,850,000) = (B+C)×130%는 파생 해석', '자양파이브제사차 유동화증권 공시(사모면 비공개)'),
    ('C1-C10', 'mismatch:beneficiary_limit', 'mismatch', 'K26: 우선수익권 한도 143,760,500천원 ≠ A 잔액 × 130% 143,650,000천원(+110,500천원)', '담보신탁계약 원문'),
    ('C1-C10', 'item:commitment_vs_drawn', 'observed', '원문 "약정한도 및 실행금액은 동일"(L229). 약정액을 잔액과 같게 볼 수 있으나 기중 인출일은 없음', '-'),
    ('C1-C10', 'identity:two_pfv_same_zone', 'observed', '자양파이브PFV(대우건설, 680-25 등)와 자양5구역PFV(호반건설, 680-81)는 같은 재정비촉진구역의 다른 차주. 후보 C10은 자양파이브PFV로 두었다', '-'),
    ('C1-C11', 'history:earlier_structure', 'unknown', '2019~2024 감사보고서(6건)를 열지 않아 과거 다중 트랜치 여부 미확인', 'DART 20200407000284 등'),
    ('C1-C12', 'transfer:tranche_label', 'not_measured', 'holdout 원문에 트랜치 표기 없음(정답 n=0)', '트랜치가 있는 다른 미사용 차주'),
    ('C1-C14', 'identity:site', 'unavailable', '사업지·차주 미식별', '후보 식별(보도→차주명) 후 DART'),
]


def case_rows(checks):
    by_case = {}
    for c in checks:
        by_case.setdefault(c['case_id'], []).append(c['status'])
    rows = []
    for case in CASES:
        m = META[case['case_id']]
        st = by_case.get(case['case_id'], [])
        rows.append({**case, 'slot': m['slot'], 'site_name': m['site_id'], 'borrower': m['borrower'], 'filer': m['filer'],
                     'checks_match': sum(1 for s in st if s == 'match'), 'checks_derived_match': sum(1 for s in st if s == 'derived_match'),
                     'checks_mismatch': sum(1 for s in st if s == 'mismatch'), 'checks_conflict': sum(1 for s in st if s == 'conflict')})
    return rows


def evidence_count(rows):
    """실제 약정 근거는 대출(facility) 단위. 트랜치 구조가 supported인 대출만 센다."""
    in_slots = sorted({r['facility_ids'] for r in rows if r['tranche_structure'] == 'supported' and r['counts_as_case']})
    outside = sorted({r['facility_ids'] for r in rows if r['tranche_structure'] == 'supported' and not r['counts_as_case']})
    return {'facilities_in_slots': in_slots, 'n_in_slots': len(in_slots), 'facilities_outside_slots': outside,
            'n_outside_slots': len(outside), 'slot_denominator': 5,
            'shared_with_c2': ['ESC-BR2'],
            'note': '슬롯 분모 5 = C01·C10·C11·C12·C14(C1 페이지 배정). ESC-BR2는 C2와 같은 대출이라 상위 R10-C 분모에서 1건.'}


FIELDS = ['case_id', 'slot', 'site_name', 'borrower', 'filer', 'tranche_structure', 'priority', 'repayment_check',
          'evidence_level', 'counts_as_case', 'facility_ids', 'key_receipts', 'checks', 'checks_match',
          'checks_derived_match', 'checks_mismatch', 'checks_conflict', 'shareholder_vs_equity', 'reason']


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
