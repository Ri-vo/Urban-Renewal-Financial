"""R10-B2 후보 판정표. 판정 기준은 b2_criteria.json(고정본). 근거는 observations.json·expected_values.csv의 행.

verdict: supported / conditional / not_supported / unavailable
evidence_level: 공통 계약 E0~E5 중 도달 단계
"""

FILER = {'B2-05': '에이리츠(00860730)', 'B2-06': '서희건설(00219848)', 'B2-08': '상지건설(00232007)',
         'B2-12': '대우건설(00124540)', 'B2-TY': '태영건설(00153861)'}
BORROWER = {'B2-05': '에이자기관리부동산투자회사(에이리츠)', 'B2-06': '양지5지구 2블럭 지역주택조합',
            'B2-08': '㈜카일룸도산', 'B2-12': '둔촌주공아파트 주택재건축정비사업조합', 'B2-TY': '서울 송정역 지역주택조합'}
LOAN_TYPE = {'DI-BRIDGE': 'bridge', 'DI-PLAN': 'planned_limit', 'DI-DGB': 'other_secured_loan', 'DI-SITE': None,
             'YJ5-BRIDGE': 'bridge', 'ESC-BRIDGE1': 'bridge', 'ESC-BRIDGE2': 'bridge_refinancing', 'ESC-PF': 'main_pf_planned',
             'DC-PF-DAEWOO': 'union_project_pf', 'DC-REFI1-DAEWOO': 'union_project_pf_refinancing',
             'DC-REFI2-DAEWOO': 'union_project_pf_refinancing', 'TY-SONGJEONG': 'project_loan_type_unknown'}

TRIED_UNAVAILABLE = 'corpCode.xml 이름 전수 검색(로컬, 이름별 건수 기록), 웹 검색 1회(실마리용). onbid·reits 출발점은 조회하지 않음(사업지 식별자 없음)'

CASES = [
    {
        'case_id': 'B2-05', 'notion_slot': 'R10-B B05', 'site_name': '대구 중구 동인동2가 12번지 일원(주상복합 → 시니어레지던스)',
        'filer': '에이리츠', 'corp_code': '00860730', 'borrower': BORROWER['B2-05'], 'loan_type': 'bridge',
        'verdict': 'supported', 'evidence_level': 'E4', 'counts_as_case': True, 'caveat_flags': ['date_conflict_bridge_start', 'date_conflict_5th_extension'],
        'event_types_observed': ['extension', 'partial_repayment', 'plan_change', 'delay_stated', 'conversion_planned'],
        'event_types_derived': [],
        'land_date': '2021-05-28(7필지 취득, 1필지는 2021-03-26)', 'permit_date': '2025-02-14(국토부 변경인가), 2025-03-31(건축심의 완료)',
        'construction_start': None, 'bridge_maturity_latest': '2028-05-17', 'pf_expected_date': None,
        'key_receipts': '20210528800398;20220516800527;20230522800223;20240517800213;20240604800238;20250514800354(KIND 20250513000280);20260507800246;20260323000749;20261120000463',
        'reason': '자금차입 공시가 브릿지 40,000백만원(2021-05-28) 뒤 12개월 연장 4회·24개월 연장 1회와 일부 상환(6,000/3,500/1,500/440/2,030백만원)을 날짜와 함께 명시. 본PF는 매 공시 "본PF 실행 시 정정 예정"으로 미실행. 사업계획을 주상복합에서 시니어레지던스로 변경(2025 공시), 2026 3분기 보고서가 착공 지연으로 차입원가 자본화 중단을 명시. 상장폐지 결정(2025-08-20)과 정리매매로 이사회가 별도 대출 연장을 선처리(2026-06-04).',
        'event_sources': {'plan_change': '20250514800354 L11(자금차입목적 정정: 주상복합신축사업 → 시니어레지던스 개발사업)', 'delay_stated': '20261120000463 L790', 'conversion_planned': '20220225800522 L23(본PF 실행 시 차입한도 공시), 각 자금차입 공시 기타 4항("본PF 실행으로 차입금액 변동시 정정공시 예정")'},
        'gaps': [
            ('amount:interest_and_fees_paid', 'unknown', '연장 수수료·실제 이자 지급액 원문 없음(금리 6.50%·7.50%만 있음)', '감사보고서 금융비용 주석(사업장 단위 분리 불가)'),
            ('conflict:bridge_start_date', 'conflict', '공시 차입일 2021-05-28 vs 사업보고서 "2021.05.26. 브릿지론 실행"', '회사 문의'),
            ('conflict:5th_extension_date', 'conflict', '2026-05-07 공시 차입일 2026-05-17 vs 2026 3분기 보고서 "2026.05.15. 연장"', '회사 문의'),
            ('allocation:2026_repayment_by_lender', 'unknown', '2,030백만원 상환의 대주별 배분 원문 없음. 플랜업동인 행(2,000)은 2026-09-30 표에 없고 전주덕진 730→700이지만 배분은 추정하지 않음', '대출 약정 변경 계약(비공개)'),
            ('conflict:dgb_loan_rows', 'conflict', '대구은행 대출(별도 시설): 2025 사업보고서는 1행 3,000,000천원(5.28%, 만기 2026-06-03), 2026 3분기는 700,000+2,300,000천원 2행(5.69%·5.84%)이고 전기말 칸도 2행. 합계는 같음', '회사 문의'),
            ('event:main_pf', 'not_observed', '본PF 약정·실행 공시 없음(2026-11-26 조회 기준). 본PF 예상일 원문 없음', '후속 자금차입 공시'),
            ('later:new_lender_2026', 'observed', '2026 3분기 장기차입금에 에이에듀플라츠 6,191,500천원(2028-08-21) 신규. 사업장 대출인지 미확인', '2026 사업보고서'),
        ],
    },
    {
        'case_id': 'B2-06', 'notion_slot': 'R10-B B06 (R10-B1 handoff의 "양지7"과 다른 사업지)', 'site_name': '남양주 양지5지구 2블럭 지역주택조합',
        'filer': '서희건설', 'corp_code': '00219848', 'borrower': BORROWER['B2-06'], 'loan_type': 'bridge',
        'verdict': 'conditional', 'evidence_level': 'E3', 'counts_as_case': True, 'caveat_flags': ['extension_from_snapshots_only', 'period_start_inconsistent'],
        'event_types_observed': [], 'event_types_derived': ['extension', 'extension', 'extension'],
        'land_date': None, 'permit_date': None, 'construction_start': None,
        'bridge_maturity_latest': '2027-07-19', 'pf_expected_date': None,
        'key_receipts': '20240516000947;20241114000924;20250321001971;20250814003824;20251114001233;20260324000013;20260515001955;20260814002224;20261113001569',
        'reason': '서희건설 PF 보증표의 같은 브릿지 행(엠에스상호저축, 자금보충 한도 5,000백만원)에서 만기 칸이 2024-07-19 → 2025-07-19 → 2026-07-19 → 2027-07-19로 세 번 바뀌고 잔액은 4,790~4,943백만원 사이에 머문다. 연장 문장·날짜가 원문에 없어 스냅숏 추정(derived), 조건부. 본PF 행은 관측 기간(2023-12~2026-09)에 없다.',
        'gaps': [
            ('event_date:extensions', 'unknown', '세 번의 만기 변경 모두 사건일 미기재(기준일 스냅숏만)', '서희건설 수시공시(보증 규모가 작아 공시 대상 아님으로 보임, 확인 필요)'),
            ('conflict:loan_period_start', 'conflict', '대출기간 시작 23.07.19(2023·2024 3분기 표) vs 23.04.19(2024 사업보고서 이후 표), 같은 보고서 안 두 표도 다름', '서희건설 문의'),
            ('amount:flow_reason', 'unknown', '변동표 증감(-22, -25, +21백만원)의 사유(상환·이자 가산 등) 미기재', '조합 결산자료'),
            ('board:2023-07-18', 'observed', '서희건설 이사회 "양지5지구2블럭지역주택조합추진위원회 대출조건 변경 승인의 건"(2023-07-18, 20240516000947 L6457). 변경 내용 미기재', '이사회 의사록'),
            ('event:main_pf', 'not_observed', '본PF 행 없음', '후속 분기보고서'),
        ],
    },
    {
        'case_id': 'B2-08', 'notion_slot': 'R10-B B08', 'site_name': '상지카일룸 에스칼라(서울 강남구 논현동 98 외 3필지)',
        'filer': '상지건설', 'corp_code': '00232007', 'borrower': BORROWER['B2-08'], 'loan_type': 'bridge',
        'verdict': 'supported', 'evidence_level': 'E4', 'counts_as_case': True, 'caveat_flags': ['balance_rose_after_limit_exhausted'],
        'event_types_observed': ['extension', 'partial_repayment', 'refinancing_bridge_to_bridge', 'conversion_planned'],
        'event_types_derived': [],
        'land_date': '98-5 잔금일 2029-12-30(계약상, 미이전)', 'permit_date': None, 'construction_start': '철거·토목 선행공사 가능 조건(2025-11 리파이낸싱)',
        'bridge_maturity_latest': '2027-11-19', 'pf_expected_date': '2027-06-10',
        'key_receipts': '20250911900381;20251119900562;20261029000433;20261116001914',
        'reason': '채무보증 공시가 브릿지 68,000백만원(2024-09-30 기표, 만기 2025-09-30)을 2025-09-11 13,000백만원 상환·만기 2026-09-30 연장으로 바꿨다고 명시하고, 정정공시가 2025-11-19 리파이낸싱으로 만기 전 전액 변제를 명시. 투자설명서가 새 브릿지(약정 69,000백만원, 2025-11-19~2027-11-19, 본PF 전환 전 리파이낸싱)와 본PF 기표 "목표" 2027-06-10을 적음. 본PF는 계획값이며 실행 아님. 종상향·역세권 활성화 변경안은 추진 중이라 plan_change(사실로 명시된 변경)로 세지 않음.',
        'event_sources': {'conversion_planned': '20261029000433 L3864("BL대출 상환 및 PF 기표 | 2027.06.10 목표")'},
        'gaps': [
            ('conflict:balance_after_limit_exhausted', 'conflict', '투자설명서는 대출한도 소진(추가 인출 없음)인데 잔액이 67,939(2025-12-31) → 68,501(2026-06-30) → 68,681백만원(2026-09-30)으로 증가. 원인 미기재', '분기보고서 차입금 주석·회사 문의'),
            ('allocation:refinancing_use', 'unknown', '새 브릿지 69,000백만원 중 기존 55,000백만원 상환 외 사용처 금액 미분해(투자설명서에 목적만)', '대출약정서(비공개)'),
            ('event:main_pf', 'planned_only', '본PF 기표 2027-06-10 목표. 실행 아님', '2027 공시'),
            ('risk_language', 'not_event', '투자설명서의 EOD·담보권 실행 서술은 위험 요인이며 사건이 아님', '-'),
            ('amount:interest', 'observed_partial', 'Tranche A-1 연 13.0% 선취 등 약정금리는 있으나 실제 지급액은 선지급 이자 6,500백만원 서술뿐(L2761)', '감사보고서'),
        ],
    },
    {
        'case_id': 'B2-12', 'notion_slot': 'R10-B B12', 'site_name': '둔촌주공아파트 주택재건축정비사업',
        'filer': '대우건설(시공사업단 4사 중 1사)', 'corp_code': '00124540', 'borrower': BORROWER['B2-12'], 'loan_type': 'union_project_pf',
        'verdict': 'supported', 'evidence_level': 'E3', 'counts_as_case': True, 'caveat_flags': ['not_bridge_loan', 'single_guarantor_share_only'],
        'event_types_observed': ['restructuring'], 'event_types_derived': [],
        'land_date': None, 'permit_date': None, 'construction_start': None,
        'bridge_maturity_latest': None, 'pf_expected_date': None,
        'key_receipts': '20220811800671;20220822800531;20220822800529;20221027800811',
        'reason': '대우건설 공시가 "대주단의 PF 만기연장 불가 및 대출금 상환 통보"로 보증분 164,493백만원 대위변제를 결정(2022-08-11, 예정일 2022-08-23)했다가 공사재개 중재안 합의로 취소(2022-08-22)하고, 같은 날 기존 PF의 리파이낸싱(스토크제오차, 164,500백만원, 보증 종료 2022-10-28), 다시 2022-10-27 리파이낸싱(오메가트러스트, 170,800백만원, 보증 종료 2023-01-19)을 보증했다고 명시. 조합 사업비 PF이며 브릿지론이 아니다. 금액은 대우건설 보증분만.',
        'gaps': [
            ('scope:other_guarantors', 'unknown', '현대건설·HDC현대산업개발·롯데건설 보증분 원문 미수집', '각 사 수시공시'),
            ('later:after_2023-01-19', 'unknown', '2023-01-19 이후 후속 차환 공시 미수집(대우건설 목록 2023-01-31까지만 조회)', '대우건설 2023-01~ 공시목록'),
            ('loan_maturity', 'unknown', '리파이낸싱 대출(ABSTB 등) 자체 만기 미기재. 보증 종료일만 있음', 'SPC 공시'),
        ],
    },
    {
        'case_id': 'B2-TY', 'notion_slot': 'R10-B2 범위 "태영건설 사업장"(R10-B 15개 슬롯 밖)', 'site_name': '서울 송정역 지역주택조합 사업(태영건설 보증 사업장 중 하나)',
        'filer': '태영건설', 'corp_code': '00153861', 'borrower': BORROWER['B2-TY'], 'loan_type': 'project_loan_type_unknown',
        'verdict': 'conditional', 'evidence_level': 'E3', 'counts_as_case': False, 'caveat_flags': ['guarantor_level_event', 'loan_type_unknown', 'outside_15_slots'],
        'event_types_observed': ['restructuring'], 'event_types_derived': [],
        'land_date': None, 'permit_date': None, 'construction_start': None,
        'bridge_maturity_latest': None, 'pf_expected_date': None,
        'key_receipts': '20240530800642',
        'reason': '태영건설 정정공시가 기업개선계획 이행 약정(MOU, 2024-05-30)에 따라 "체결일로부터 3년간 금융채권의 행사가 유예"되어 송정역 지역주택조합 사업비 대출(175,000백만원) 자금보충 보증기간 종료일을 2026-05-31에서 2027-05-30으로 바꿨다고 명시. 같은 날 정정 20여 건은 하나의 MOU 사건이다. 보증기간 변경이지 대출 만기 변경이 아니고, 대출이 브릿지인지 원문에 없다 → 조건부, 사례 수 제외.',
        'gaps': [
            ('loan_type', 'unknown', '"사업비 대출(2022.11.17 공시 기존 대출은 대환)"만 있고 브릿지·본PF 구분 없음', '태영건설 2022-11-17·2023-05-11 원 공시, 분기보고서 PF 보증표'),
            ('loan_maturity', 'unknown', '대출 자체 만기 미기재', '분기보고서 PF 보증표'),
            ('scope:other_sites', 'not_examined', '같은 MOU로 정정된 다른 보증 건(프로젝트티와이 등)은 사업지 단위 표본으로 쓰지 않음', '-'),
        ],
    },
]

for _slot, _name, _why in [
    ('B09', '회현동 삼부빌딩', 'corpCode "회현" 1건(회현상사), "삼부" 35건(제조·유동화 회사명, 사업지 연결 없음). 보도상 PFV·펀드(이지스·신한자산운용) 사업. "남산피에프브이"(01613607) 감사보고서 20260403000990을 받아 확인했으나 충무로2가 오피스 사업으로 다른 사업지'),
    ('B10', '이태원역 인근 오피스', 'corpCode "이태원" 10건 중 PFV 2곳. 스타로드인피니티제2호이태원피에프브이(01535938) 2025 감사보고서 20260413000218: 용산구 이태원동 123-1 개발, 특수관계자 장기차입 57,500백만원(담보 없음)만 있고 브릿지·연장 기록 없음. "이태원역 인근 오피스"와 동일성 미확인. 스타로드이태원에스피씨(01754995, 2023 감사보고서 1건)는 열지 않음'),
    ('B11', '서대문구 주상복합 부실사업장', 'corpCode "서대문" 2건(방송·기업, 사업지 무관), "돈의문" 5건은 열지 않음. HL D&I 도급표의 "서대문역주상복합"(지엘돈의문디앤씨)은 부실 증거가 없어 결속하지 않음'),
    ('B13', '강원 주상복합 정상화 사례', 'R10-B 후보표에 사업지·차주·출처가 없고, 웹 검색 1회(금융위 PF 정상화 보도자료 실마리)에서도 사업장명을 찾지 못함'),
    ('B14', '대구 아파트 정상화 사례', 'R10-B 후보표에 사업지·차주·출처가 없고, 웹 검색 1회에서도 사업장명을 찾지 못함'),
    ('B15', '경기 아파트 정상화 사례', 'R10-B 후보표에 사업지·차주·출처가 없고, 웹 검색 1회에서도 사업장명을 찾지 못함'),
]:
    CASES.append({
        'case_id': f'B2-{_slot[1:]}', 'notion_slot': f'R10-B {_slot}', 'site_name': _name, 'filer': None, 'corp_code': None,
        'borrower': None, 'loan_type': None, 'verdict': 'unavailable', 'evidence_level': 'E0', 'counts_as_case': True,
        'caveat_flags': [], 'event_types_observed': [], 'event_types_derived': [], 'land_date': None, 'permit_date': None,
        'construction_start': None, 'bridge_maturity_latest': None, 'pf_expected_date': None, 'key_receipts': '',
        'reason': _why,
        'gaps': [('site_identification', 'unavailable', _why, TRIED_UNAVAILABLE + '. 다음: 시행사·PFV 이름 확보 후 DART 감사보고서')],
    })
