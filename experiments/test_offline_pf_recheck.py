import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from offline_pf_recheck import (  # noqa: E402
    DATA,
    Evidence,
    bubal_guarantee_and_security,
    dongin_followup,
    lender_scope,
    source_identities,
    yangji_followup,
)


@pytest.fixture(scope='module')
def source():
    if not DATA.is_dir():
        pytest.skip('offline research corpus is supplied separately')
    return Evidence(DATA)


def test_same_receipt_across_platforms_does_not_identify_same_document(source):
    identity = source_identities(source)
    assert identity['kind_20260515004630_company'] == '(주)대우건설'
    assert identity['dart_20250513000280_company'] == '베스트제십차유동화전문 유한회사'
    assert identity['dongin_kind_balance_krw'] == identity['dongin_dart_balance_krw'] == 28_560_000_000


def test_yangji_printed_rollovers_do_not_resolve_conflicting_loan_classes(source):
    yangji = yangji_followup(source)
    assert [(row['printed_start'], row['printed_maturity'], row['balance_krw_million'])
            for row in yangji['yangji5_bridge']] == [
        ('23.07.19', '24.07.19', 4_943), ('23.07.19', '25.07.19', 4_921),
        ('23.04.19', '26.07.19', 4_939), ('26.07.19', '27.07.19', 4_939),
    ]
    assert yangji['yangji7_1_bridge_maturities'] == ['24.12.05', '2025-06-05']
    assert yangji['yangji7_1_board_extension'] == '2026.04.29'
    assert yangji['yangji7_pf_balance_krw_million'] == [90_000, 50_000]
    assert yangji['yangji7_midpayment_notice_krw'] == [90_000_000_000, 50_000_000_000]
    assert yangji['yangji7_product_class'] is None
    assert yangji['conversion_cash'] == 'not_measured'


def test_dongin_statement_conflicts_and_cashflow_reconcile_separately(source):
    dongin = dongin_followup(source)
    assert dongin['notice_dates'] == ['2021-05-28', '2026-05-17']
    assert dongin['report_dates'] == ['2021-05-26', '2026-05-15']
    assert dongin['resolved_event_dates'] is None
    assert (dongin['dgb_annual_rate'], dongin['dgb_q3_rates'], dongin['dgb_balance_change_krw_thousand']) == (
        '5.28', ['5.69', '5.84'], 0,
    )
    assert dongin['h1_cash_paid_krw'] == 991_841_418
    assert dongin['q3_only_cash_paid_krw'] == 537_885_502
    assert dongin['h1_expense_minus_cash_krw'] == 446_814_582
    assert dongin['h1_total_interest_krw_thousand'] == 1_440_470
    assert dongin['expense_cash_explanation'] is None


def test_lender_rows_and_guarantee_wording_do_not_confirm_refinancing(source):
    scope = lender_scope(source)
    assert [(row['lender'], row['commitment_limit'], row['executed_amount'])
            for row in scope['bubal_lender_rows_krw_thousand']] == [
        ('키스아미리제일차(주)', 28_000_000, 24_840_000), ('아이엠아미리(주)', 10_000_000, 9_080_000),
    ]
    assert scope['bubal_disclosed_sale_value_krw_million'] == 502_588
    assert scope['ujeong_h1_printed_period'] == '23.05~26.12'
    assert scope['bubal_lender_2026_balances'] is None
    assert scope['bubal_sale_value_vat_included'] is None
    assert scope['ujeong_old_loan_extinguished'] is None
    assert scope['historical_household_sales_percent'] == {
        '울산우정동 지역주택': ['85.0', '87.2'], '이천 부발읍 공동주택': ['38.8', '56.2'],
    }
    assert scope['current_household_sales_percent'] is None


def test_bubal_security_and_bridge_are_not_added_or_assumed_repaid(source):
    evidence = bubal_guarantee_and_security(source)
    assert evidence['guarantee_minus_borrower_krw_thousand'] == 130_000
    assert evidence['guarantee_difference_explanation'] is None
    assert evidence['legal_effect'] == 'needs_expert'
    assert [row['date'] for row in evidence['securities']] == ['2023-09-15', '2023-09-15']
    assert [row['outstanding_krw_million'] for row in evidence['securities']] == [40_000, None]
    assert evidence['bridge_minus_q1_security_krw_thousand'] == 0
    assert evidence['security_repayment_date'] is None
