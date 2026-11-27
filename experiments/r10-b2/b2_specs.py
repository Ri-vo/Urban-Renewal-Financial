"""추출 대상 정의: (case_id, facility_id, field, as_of_date, source_file, spec, split).

값은 적지 않는다(정답표와 독립). 행은 사업지·차주·라벨 문자열로 찾는다.
split: dev(규칙 작성에 쓴 공시) / holdout(규칙 해시 고정 뒤 처음 받은 공시, holdout_registry.json).
"""

# 수시공시(부동산투자회사 자금차입) 본문: 정정공시는 정정표 뒤 본문이 현행이라 last=True
AMOUNT = {'row': r'^1\. 차입내역 \| 차입금액\(원\) \| [\d,]+$', 'method': 'cell_amount', 'last': True}
START = {'row': r'^차입기간 \| 차입일 \| ', 'method': 'cell_date', 'last': True}
MATURITY = {'row': r'^상환일 \| ', 'method': 'cell_date', 'last': True}
BOARD = {'row': r'^3\. 이사회결의일\(결정일\) \| \d{4}-\d{2}-\d{2}$', 'method': 'regex_date',
         'pattern': r'\| (\d{4}-\d{2}-\d{2})$', 'last': True}
OTHER = r'^4\. 기타 투자판단과 관련한 중요사항 \| '
REPAID = {'row': OTHER, 'method': 'regex_money', 'pattern': r'일부\(([\d,.]+)\s*(억원|억|백만원)\)\s*상환', 'last': True}
OTHER_GUAR = r'^7\. 기타 투자판단에 참고할 사항 \| '  # 타인에 대한 채무보증 결정 본문
EXT_MONTHS = {'row': OTHER, 'method': 'regex_int', 'pattern': r'연장\((\d+)개월\)', 'last': True}

# 에이리츠 차입금 주석의 차입처 행(동인동 사업부지 담보 브릿지: 10개 신협 + 플랜업동인)
DI_LENDERS = r'신용협동조합|플랜업동인'
# 서희건설 연결 PF 보증 세부표(주석형 행). R10-B1 규칙(current_first, 대출기간 칸 기준) 재사용
YJ5 = r'^경기도남양주시 \| 공동주택 \| 브릿지론 \| 자금보충 \| [\d,]+ \| [\d.]+% \| [\d,]+ \| 양지5지구\s?2블럭'
YJ5_FLOW = r'^양지5지구 2블럭 지역주택조합 \| 엠에스상호저축 \| 브릿지대출 \| '
# 상지건설 PF 보증 세부표(서울강남구 업무시설 브릿지, 차주 ㈜카일룸도산)
ESC = r'^서울강남구 \| 업무시설 \| 브릿지론 \| 연대보증 \| .*㈜카일룸도산'

SPECS = [
    # B2-05 대구 동인동2가 (에이리츠, 원)
    ('B2-05', 'DI-PLAN', 'planned_limit', '2020-09-28', '20200928800355.xml', AMOUNT, 'dev'),
    ('B2-05', 'DI-PLAN', 'borrowing_start_date', '2020-09-28', '20200928800355.xml', START, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_amount', '2021-05-28', '20210528800398.xml', AMOUNT, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_start_date', '2021-05-28', '20210528800398.xml', START, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'maturity_date', '2021-05-28', '20210528800398.xml', MATURITY, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'board_resolution_date', '2021-05-28', '20210528800398.xml', BOARD, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_amount', '2022-05-16', '20220516800527.xml', AMOUNT, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_start_date', '2022-05-16', '20220516800527.xml', START, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'maturity_date', '2022-05-16', '20220516800527.xml', MATURITY, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'extension_months_stated', '2022-05-16', '20220516800527.xml', EXT_MONTHS, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_amount', '2023-05-22', '20230522800223.xml', AMOUNT, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_start_date', '2023-05-22', '20230522800223.xml', START, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'maturity_date', '2023-05-22', '20230522800223.xml', MATURITY, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'repayment_stated_amount', '2023-05-22', '20230522800223.xml', REPAID, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'extension_months_stated', '2023-05-22', '20230522800223.xml', EXT_MONTHS, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_amount', '2024-05-17', '20240517800213.xml', AMOUNT, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_start_date', '2024-05-17', '20240517800213.xml', START, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'maturity_date', '2024-05-17', '20240517800213.xml', MATURITY, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'repayment_stated_amount', '2024-05-17', '20240517800213.xml', REPAID, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_amount', '2024-06-04', '20240604800238.xml', AMOUNT, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'repayment_stated_amount', '2024-06-04', '20240604800238.xml',
     {'row': OTHER, 'method': 'regex_money', 'pattern': r'\d{4}\.\d{2}\.\d{2}\. ([\d.]+)(억)원을 추가 상환', 'last': True}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_amount', '2025-05-14', '20250514800354.xml', AMOUNT, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_start_date', '2025-05-14', '20250514800354.xml', START, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'maturity_date', '2025-05-14', '20250514800354.xml', MATURITY, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'repayment_stated_amount', '2025-05-14', '20250514800354.xml', REPAID, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_amount', '2026-05-07', '20260507800246.xml', AMOUNT, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'borrowing_start_date', '2026-05-07', '20260507800246.xml', START, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'maturity_date', '2026-05-07', '20260507800246.xml', MATURITY, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'repayment_stated_amount', '2026-05-07', '20260507800246.xml', REPAID, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'extension_months_stated', '2026-05-07', '20260507800246.xml', EXT_MONTHS, 'dev'),
    ('B2-05', 'DI-DGB', 'borrowing_amount', '2024-05-17', '20240517800215.xml', AMOUNT, 'dev'),
    ('B2-05', 'DI-DGB', 'borrowing_start_date', '2024-05-17', '20240517800215.xml', START, 'dev'),
    ('B2-05', 'DI-DGB', 'maturity_date', '2024-05-17', '20240517800215.xml', MATURITY, 'dev'),
    ('B2-05', 'DI-DGB', 'maturity_date', '2026-06-04', '20260604800251.xml', MATURITY, 'dev'),
    # 에이리츠 정기보고서 차입금 주석(천원)
    ('B2-05', 'DI-BRIDGE', 'lender_table_sum', '2025-12-31', '20260323000749.xml',
     {'method': 'lender_sum', 'names': DI_LENDERS, 'which': 'current'}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'lender_table_sum', '2024-12-31', '20260323000749.xml',
     {'method': 'lender_sum', 'names': DI_LENDERS, 'which': 'prior'}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'maturity_date', '2025-12-31', '20260323000749.xml',
     {'method': 'lender_row', 'names': DI_LENDERS, 'row_name': '청운신용협동조합', 'field': 'maturity'}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'interest_rate', '2025-12-31', '20260323000749.xml',
     {'method': 'lender_row', 'names': DI_LENDERS, 'row_name': '청운신용협동조합', 'field': 'rate'}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'extension_count_stated', '2025-12-31', '20260323000749.xml',
     {'row': r'브릿지론을 \d+회\(', 'method': 'regex_int', 'pattern': r'브릿지론을 (\d+)회\('}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'bridge_start_date_stated', '2025-12-31', '20260323000749.xml',
     {'row': r'브릿지론을 \d+회\(', 'method': 'regex_date', 'pattern': r'(\d{4}\.\d{2}\.\d{2})\. 대구시 동인동 사업부지를 담보로 브릿지론'}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'lender_table_sum', '2026-09-30', '20261120000463.xml',
     {'method': 'lender_sum', 'names': DI_LENDERS, 'which': 'current'}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'maturity_date', '2026-09-30', '20261120000463.xml',
     {'method': 'lender_row', 'names': DI_LENDERS, 'row_name': '청운신용협동조합', 'field': 'maturity'}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'interest_rate', '2026-09-30', '20261120000463.xml',
     {'method': 'lender_row', 'names': DI_LENDERS, 'row_name': '청운신용협동조합', 'field': 'rate'}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'repayment_flow_amount', '2026-09-30', '20261120000463.xml',
     {'row': r'^단기차입금 \| [\d,]+ \| - \| \([\d,]+\) \|', 'method': 'regex_int', 'pattern': r'\| \(([\d,]+)\) \|'}, 'dev'),
    ('B2-05', 'DI-BRIDGE', 'extension_count_stated', '2026-09-30', '20261120000463.xml',
     {'row': r'브릿지론을 \d+회\(', 'method': 'regex_int', 'pattern': r'브릿지론을 (\d+)회\('}, 'dev'),
    ('B2-05', 'DI-SITE', 'delay_stated', '2026-09-30', '20261120000463.xml',
     {'row': r'착공 지연으로', 'method': 'text_if_match', 'pattern': r'착공 지연으로 .*자본화를 중단', 'value': '착공 지연'}, 'dev'),

    # B2-06 남양주 양지5 2블록 (서희건설, 백만원)
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2023-12-31', '20240516000947.xml', {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2022-12-31', '20240516000947.xml', {'row': YJ5, 'method': 'balance', 'which': 'prior'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'maturity_date', '2023-12-31', '20240516000947.xml', {'row': YJ5, 'method': 'maturity'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'guarantee_limit', '2023-12-31', '20240516000947.xml', {'row': YJ5, 'method': 'limit'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2024-09-30', '20241114000924.xml', {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'maturity_date', '2024-09-30', '20241114000924.xml', {'row': YJ5, 'method': 'maturity'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2024-12-31', '20250321001971.xml', {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'maturity_date', '2024-12-31', '20250321001971.xml', {'row': YJ5, 'method': 'maturity'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'flow_change', '2024-12-31', '20250321001971.xml', {'row': YJ5_FLOW, 'method': 'flow_change'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2025-06-30', '20250814003824.xml', {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'maturity_date', '2025-06-30', '20250814003824.xml', {'row': YJ5, 'method': 'maturity'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'flow_change', '2025-06-30', '20250814003824.xml', {'row': YJ5_FLOW, 'method': 'flow_change'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2025-09-30', '20251114001233.xml', {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'maturity_date', '2025-09-30', '20251114001233.xml', {'row': YJ5, 'method': 'maturity'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2025-12-31', '20260324000013.xml', {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'maturity_date', '2025-12-31', '20260324000013.xml', {'row': YJ5, 'method': 'maturity'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2026-03-31', '20260515001955.xml', {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'maturity_date', '2026-03-31', '20260515001955.xml', {'row': YJ5, 'method': 'maturity'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2026-06-30', '20260814002224.xml', {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'maturity_date', '2026-06-30', '20260814002224.xml', {'row': YJ5, 'method': 'maturity'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'outstanding_amount', '2026-09-30', '20261113001569.xml', {'row': YJ5, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-06', 'YJ5-BRIDGE', 'maturity_date', '2026-09-30', '20261113001569.xml', {'row': YJ5, 'method': 'maturity'}, 'dev'),

    # B2-08 상지카일룸 에스칼라 (상지건설)
    ('B2-08', 'ESC-BRIDGE1', 'initial_amount', '2025-09-11', '20250911900381.xml',
     {'row': OTHER_GUAR, 'method': 'regex_money', 'pattern': r'최초\(\d{4}-\d{2}-\d{2}\) : 금 ([\d,]+)\s*(억) 원'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE1', 'initial_maturity_date', '2025-09-11', '20250911900381.xml',
     {'row': OTHER_GUAR, 'method': 'regex_date', 'pattern': r'차입기간 - 최초 : \d{4}-\d{2}-\d{2} ~ (\d{4}-\d{2}-\d{2})'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE1', 'repayment_stated_amount', '2025-09-11', '20250911900381.xml',
     {'row': OTHER_GUAR, 'method': 'regex_money', 'pattern': r'변경일에 ([\d,]+)\s*(억) 원 상환'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE1', 'borrowing_amount', '2025-09-11', '20250911900381.xml',
     {'row': r'^3\. 채무\(차입\)금액\(원\) \| [\d,]+$', 'method': 'cell_amount'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE1', 'maturity_date', '2025-09-11', '20250911900381.xml',
     {'row': OTHER_GUAR, 'method': 'regex_date', 'pattern': r'- 변경 : \d{4}-\d{2}-\d{2} ~ (\d{4}-\d{2}-\d{2})'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE1', 'guarantee_limit', '2025-09-11', '20250911900381.xml',
     {'row': r'^4\. 채무보증내역 \| 채무보증금액\(원\) \| [\d,]+$', 'method': 'cell_amount'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE1', 'repayment_date', '2025-11-19', '20251119900562.xml',
     {'row': r'실제 상환일 :', 'method': 'regex_date', 'pattern': r'실제 상환일 : (\d{4}-\d{2}-\d{2})\(리파이낸싱'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'agreement_date', '2026-06-30', '20261029000433.xml',
     {'row': r'^대출약정 체결일 / 최초 인출일 \| ', 'method': 'regex_date', 'pattern': r'\| (\d{4}\.\d{2}\.\d{2}) /'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'drawdown_date', '2026-06-30', '20261029000433.xml',
     {'row': r'^대출약정 체결일 / 최초 인출일 \| ', 'method': 'regex_date', 'pattern': r'/ (\d{4}\.\d{2}\.\d{2})$'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'maturity_date', '2026-06-30', '20261029000433.xml',
     {'row': r'^대출기간 \| \d{4}\.\d{2}\.\d{2} ~ ', 'method': 'regex_date', 'pattern': r'~ (\d{4}\.\d{2}\.\d{2})'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'commitment_amount', '2026-06-30', '20261029000433.xml',
     {'row': r'^대출약정금 \| [\d,]+백만원', 'method': 'regex_int', 'pattern': r'\| ([\d,]+)백만원'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'outstanding_amount', '2026-06-30', '20261029000433.xml',
     {'row': r'^2026년 반기말 기준 대출잔액 \| ', 'method': 'regex_int', 'pattern': r'\| ([\d,]+)백만원'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'guarantee_limit', '2026-06-30', '20261029000433.xml',
     {'row': r'^보증한도 / 채권최고액 \| ', 'method': 'regex_int', 'pattern': r'\| ([\d,]+)백만원'}, 'dev'),
    ('B2-08', 'ESC-PF', 'planned_pf_drawdown_date', '2026-10-29', '20261029000433.xml',
     {'row': r'BL대출 상환 및 PF 기표 \| \d{4}\.\d{2}\.\d{2} 목표', 'method': 'regex_date', 'pattern': r'\| (\d{4}\.\d{2}\.\d{2}) 목표'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'outstanding_amount', '2026-09-30', '20261116001914.xml', {'row': ESC, 'method': 'balance', 'which': 'current'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'outstanding_amount', '2025-12-31', '20261116001914.xml', {'row': ESC, 'method': 'balance', 'which': 'prior'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'loan_period', '2026-09-30', '20261116001914.xml', {'row': ESC, 'method': 'period_range'}, 'dev'),
    ('B2-08', 'ESC-BRIDGE2', 'guarantee_limit', '2026-09-30', '20261116001914.xml', {'row': ESC, 'method': 'number_after', 'keyword': '연대보증'}, 'dev'),

    # B2-12 둔촌주공 (대우건설 보증분, 원). 조합 사업비 PF — 브릿지 아님
    ('B2-12', 'DC-PF-DAEWOO', 'subrogation_amount_decided', '2022-08-11', '20220811800671.xml',
     {'row': r'^2\. 채무인수내역 \| 채무인수금액\(원\) \| [\d,]+$', 'method': 'cell_amount'}, 'dev'),
    ('B2-12', 'DC-PF-DAEWOO', 'subrogation_planned_date', '2022-08-11', '20220811800671.xml',
     {'row': r'^4\. 채무인수일자 \| ', 'method': 'cell_date'}, 'dev'),
    ('B2-12', 'DC-PF-DAEWOO', 'extension_refused', '2022-08-11', '20220811800671.xml',
     {'row': r'만기연장 불가', 'method': 'flag_if_match', 'pattern': r'대주단의 PF 만기연장 불가'}, 'dev'),
    ('B2-12', 'DC-PF-DAEWOO', 'subrogation_cancelled', '2022-08-22', '20220822800531.xml',
     {'row': r'^3\. 정정사유 \| ', 'method': 'flag_if_match', 'pattern': r'대위변제 결정 취소'}, 'dev'),
    ('B2-12', 'DC-REFI1-DAEWOO', 'guaranteed_debt_amount', '2022-08-22', '20220822800529.xml',
     {'row': r'^3\. 채무\(차입\)금액\(원\) \| [\d,]+$', 'method': 'cell_amount'}, 'dev'),
    ('B2-12', 'DC-REFI1-DAEWOO', 'guarantee_end_date', '2022-08-22', '20220822800529.xml',
     {'row': r'^종료일 \| ', 'method': 'cell_date'}, 'dev'),
    ('B2-12', 'DC-REFI2-DAEWOO', 'guaranteed_debt_amount', '2022-10-27', '20221027800811.xml',
     {'row': r'^3\. 채무\(차입\)금액\(원\) \| [\d,]+$', 'method': 'cell_amount'}, 'dev'),
    ('B2-12', 'DC-REFI2-DAEWOO', 'guarantee_end_date', '2022-10-27', '20221027800811.xml',
     {'row': r'^종료일 \| ', 'method': 'cell_date'}, 'dev'),

    # B2-TY 태영건설 기업개선 MOU (서울 송정역 지역주택조합, 원)
    ('B2-TY', 'TY-SONGJEONG', 'guaranteed_debt_amount', '2024-05-30', '20240530800642.xml',
     {'row': r'^3\. 채무\(차입\)금액\(원\) \| [\d,]+$', 'method': 'cell_amount'}, 'dev'),
    ('B2-TY', 'TY-SONGJEONG', 'guarantee_end_date_before', '2024-05-30', '20240530800642.xml',
     {'row': r'^4\. 채무보증기간 - 시작일 - 종료일 \| ', 'method': 'regex_date', 'pattern': r'\| \d{4}-\d{2}-\d{2} (\d{4}-\d{2}-\d{2}) \|'}, 'dev'),
    ('B2-TY', 'TY-SONGJEONG', 'guarantee_end_date', '2024-05-30', '20240530800642.xml',
     {'row': r'^4\. 채무보증기간 - 시작일 - 종료일 \| ', 'method': 'regex_date', 'pattern': r'\| \d{4}-\d{2}-\d{2} (\d{4}-\d{2}-\d{2})$'}, 'dev'),
]
