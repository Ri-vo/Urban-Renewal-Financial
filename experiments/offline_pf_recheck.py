"""Reconcile outstanding PF source conflicts without changing frozen observations."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from offline_pf_followup import DATA, Evidence, captures, integer  # noqa: E402


def source_identities(source):
    kind_daeu, = captures(source.line('r10b1_raw', 'kind_20260515004630.htm', 10),
                          r'^회 사 명 : \| (.+)$')
    dart_spc, = captures(source.line('r10b1_raw', '20250513000280.xml', 10),
                         r'^회 사 명 : \| (.+)$')
    kind = source.line('r10b2_raw', 'kind_20250513000280.htm', 16)
    dart = source.line('r10b2_raw', '20250514800354.xml', 16)
    kind_amount, dart_amount = (integer(captures(line, r'차입금액\(원\) \| ([\d,]+)$')[0])
                                for line in (kind, dart))
    captures(source.line('r10b2_raw', 'kind_20250513000280.htm', 11), r'동인동2가 12번지 일원 시니어레지던스')
    return {'kind_20260515004630_company': kind_daeu, 'dart_20250513000280_company': dart_spc,
            'dongin_kind_balance_krw': kind_amount, 'dongin_dart_balance_krw': dart_amount}


def yangji_followup(source):
    snapshots = []
    for folder, receipt, row in (
        ('r10b1_raw', '20240516000947', 3096),
        ('r10b1_raw', '20241114000924', 2973),
        ('r10b2_raw', '20251114001233', 6947),
        ('r10b1_raw', '20261113001569', 7286),
    ):
        line = source.line(folder, f'{receipt}.xml', row)
        amount, start, maturity = captures(line,
            r'브릿지론 \| 자금보충 .* 양지5지구2블럭 지역주택조합 \| 무 \| 은행 \| ([\d,]+)'
            r" \| [\d,]+ \| '?(\d\d\.\d\d\.\d\d)~\s*'?\d\d\.\d\d\.\d\d \| '?(\d\d\.\d\d\.\d\d) \| Loan")
        snapshots.append({'receipt': receipt, 'line': row, 'balance_krw_million': integer(amount),
                          'printed_start': start, 'printed_maturity': maturity})
    phase1_maturity = []
    for receipt, row in (('20241114000924', 2976), ('20250321001971', 3781)):
        maturity, = captures(source.line('r10b1_raw', f'{receipt}.xml', row),
                             r"브릿지론 .* 양지7지구1단지 지역주택조합 .* \| '?([\d.-]+) \| ABSTB")
        phase1_maturity.append(maturity)
    board_date, = captures(source.line('r10b1_raw', '20260814002224.xml', 7237),
                           r'(\d{4}\.\d\d\.\d\d) \| 양지7지구 1단지 .* 토지담보추가대출 연장')
    second_table = []
    for phase, receipt, row in ((1, '20261113001569', 7289), (3, '20250321001971', 3782)):
        amount, = captures(source.line('r10b1_raw', f'{receipt}.xml', row),
            rf'본PF .* 양지7지구{phase}단지 지역주택조합 \| 무 \| (?:증권회사|캐피탈) \| '
            r'([\d,]+ \| -|0 \| [\d,]+) \| .* \| Loan')
        second_table.append(integer(amount.split(' | ')[0 if phase == 1 else 1]))
    notice_amounts = []
    for phase, receipt in ((1, '20260521900678'), (3, '20241127900731')):
        member = f'{receipt}.xml'
        captures(source.line('r10b1_raw', member, 19), rf'양지7지구 {phase}단지 .* 중도금 유동화 대출')
        amount, = captures(source.line('r10b1_raw', member, 7), r'채무\(차입\)금액\(원\) \| ([\d,]+)$')
        notice_amounts.append(integer(amount))
    return {'yangji5_bridge': snapshots, 'yangji7_1_bridge_maturities': phase1_maturity,
            'yangji7_1_board_extension': board_date, 'yangji7_pf_balance_krw_million': second_table,
            'yangji7_midpayment_notice_krw': notice_amounts, 'yangji7_product_class': None,
            'conversion_cash': 'not_measured', 'yangji5_balance_change_reason': None}


def dongin_followup(source):
    folder = 'r10b2_raw'
    annual, h1, q3 = ('20260323000749.xml', '20260814000770.xml', '20261120000463.xml')
    notice_dates = []
    for receipt, row in (('20210528800398', 17), ('20260507800246', 7)):
        day, = captures(source.line(folder, f'{receipt}.xml', row), r'^차입기간 \| 차입일 \| ([\d-]+)$')
        notice_dates.append(day)
    reported_dates = [captures(source.line(folder, annual, 1427), r'(\d{4}\.\d\d\.\d\d)\. 대구시 동인동')[0],
                      captures(source.line(folder, q3, 1299), r'(2026\.\d\d\.\d\d)\.\) 연장')[0]]
    annual_rate, annual_balance = captures(source.line(folder, annual, 827),
        r'대구은행 \| ([\d.]+)% \| [\d-]+ \| ([\d,]+)')
    q3_rate1, q3_bal1 = captures(source.line(folder, q3, 805),
        r'대구은행\(\*\) \| ([\d.]+)% \| [\d-]+ \| ([\d,]+)')
    q3_rate2, q3_bal2 = captures(source.line(folder, q3, 806), r'^([\d.]+)% \| ([\d,]+) \|')
    cash_paid = []
    for member, month, line in ((h1, '06', 460), (q3, '09', 502)):
        captures(source.line(folder, member, line - 8), rf'2026\.01\.01 부터 2026\.{month}\.30 까지')
        captures(source.line(folder, member, line - 6), r'^\(단위 : 원\)$')
        amount, = captures(source.line(folder, member, line), r'^이자지급\(영업\) \| \(([\d,]+)\)')
        cash_paid.append(integer(amount))
    captures(source.line(folder, h1, 551), r'^\(단위:천원\)$')
    expense, other, total = map(integer, captures(source.line(folder, h1, 553),
        r'^금융비용 \| 이자비용 \| ([\d,]+) \| ([\d,]+) \| ([\d,]+)$'))
    return {'notice_dates': notice_dates, 'report_dates': [d.replace('.', '-') for d in reported_dates],
            'resolved_event_dates': None, 'dgb_annual_rate': annual_rate, 'dgb_q3_rates': [q3_rate1, q3_rate2],
            'dgb_balance_change_krw_thousand': integer(q3_bal1) + integer(q3_bal2) - integer(annual_balance),
            'h1_cash_paid_krw': cash_paid[0], 'nine_month_cash_paid_krw': cash_paid[1],
            'q3_only_cash_paid_krw': cash_paid[1] - cash_paid[0], 'h1_accrual_interest_krw_thousand': expense,
            'h1_other_interest_krw_thousand': other, 'h1_total_interest_krw_thousand': total,
            'h1_expense_minus_cash_krw': expense * 1000 - cash_paid[0], 'expense_cash_explanation': None}


def lender_scope(source):
    member = '20260408003071_00760.xml'
    captures(source.line('r10c_raw', member, 438), r'^\(단위 : 천원\)$')
    captures(source.line('r10c_raw', member, 439), r'과목 \| 구분 \| 금융기관명 \| 약정한도액 \| 실행금액')
    bubal = []
    for line in (440, 441):
        lender, commitment, executed = captures(source.line('r10c_raw', member, line),
            r'^장기차입금 \| 프로젝트 대출 \| (.+?) \| ([\d,]+) \| ([\d,]+)$')
        bubal.append({'lender': lender, 'commitment_limit': integer(commitment),
                      'executed_amount': integer(executed)})
    captures(source.line('r10b1_raw', '20250825800403.xml', 20), r'울산 우정동 지역주택조합 공동주택.*기존대출금 상환')
    printed_period, = captures(source.line('r10a_raw', '20260813001577.lines.txt', 26490),
                               r'^26490\t([\d.~]+)$')
    sales, = captures(source.line('r10c_raw', member, 352), r'^총분양가액 \| ([\d,]+) 백만원$')
    filing = '20250114000499.xml'
    captures(source.line('r10b1_raw', filing, 1838),
             r'진행률 \| 분양률\(24\.09\.30세대기준\) \| 분양률\( 신고서제출일 현재, 세대기준\)')
    historic_sales = {}
    for line, case in ((1853, '울산우정동 지역주택'), (1855, '이천 부발읍 공동주택')):
        prior, filing_rate = captures(source.line('r10b1_raw', filing, line),
            rf'^{case} \| [\d,]+ \| [\d,]+ \| [\d.]+% \| ([\d.]+)% \| ([\d.]+)%$')
        historic_sales[case] = [prior, filing_rate]
    return {'bubal_lender_rows_krw_thousand': bubal, 'bubal_lender_2026_balances': None,
            'bubal_disclosed_sale_value_krw_million': integer(sales), 'bubal_sale_value_vat_included': None,
            'ujeong_h1_printed_period': printed_period, 'ujeong_old_loan_extinguished': None,
            'historical_household_sales_percent': historic_sales, 'current_household_sales_percent': None}


def bubal_guarantee_and_security(source):
    folder = 'r10b1_raw'
    guarantor, = captures(source.line(folder, 'kind_20250317004677.htm', 3899),
        r'^본PF .* \| 1\.0000 \| ([\d,]+) \| [\d,]+ \| [\d,]+ \| [\d,]+ \| N ㈜빌더스개발원')
    borrower_doc = '20260408003071_00760.xml'
    captures(source.line('r10c_raw', borrower_doc, 313), r'이자율\(%\) \| 당기말 \| 전기말')
    borrower, = captures(source.line('r10c_raw', borrower_doc, 314),
                         r'^프로젝트대출\(\*\) .* \| 8\.50 \| [\d,]+ \| ([\d,]+) \|')
    bridge, = captures(source.line(folder, '20240516001454.xml', 1594),
                       r'N ㈜빌더스 개발원 \| ([\d,]+) \| [\d,]+ \| .* \| 유동화 증권')
    securities = []
    for receipt, row in (('20240516001454', 4198), ('20240814003883', 4839)):
        member = f'{receipt}.xml'
        captures(source.line(folder, member, row - 4), r'\(단위 : 백만원\)')
        day, issued, outstanding = captures(source.line(folder, member, row),
            r'^이천아미제일차㈜ \| ABSTB \| 아파트 \| ([\d.]+) \| ([\d,]+) \| ([\d,]+|-) \| 자금보충')
        securities.append({'date': day.replace('.', '-'), 'issued_krw_million': integer(issued),
                           'outstanding_krw_million': None if outstanding == '-' else integer(outstanding)})
    q1_outstanding = securities[0]['outstanding_krw_million']
    return {'guarantee_minus_borrower_krw_thousand': integer(guarantor) - integer(borrower),
            'guarantee_difference_explanation': None, 'legal_effect': 'needs_expert',
            'securities': securities, 'bridge_minus_q1_security_krw_thousand':
                None if q1_outstanding is None else integer(bridge) - q1_outstanding * 1000,
            'security_repayment_date': None}


def report(data=DATA):
    source = Evidence(data)
    return {'identities': source_identities(source), 'yangji': yangji_followup(source),
            'dongin': dongin_followup(source), 'lender_scope': lender_scope(source),
            'bubal_guarantee_and_security': bubal_guarantee_and_security(source),
            'evidence_sha256': source.used}


if __name__ == '__main__':
    print(json.dumps(report(), ensure_ascii=False, indent=2))
