import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from offline_pf_followup import DATA, report  # noqa: E402


@pytest.fixture(scope='module')
def measured():
    if not DATA.is_dir():
        pytest.skip('offline research corpus is supplied separately')
    return report()


def test_bridge_repayment_chain_uses_each_corrected_notice(measured):
    notices = measured['r10-b2']['dongin_chain']
    assert [r['repaid_krw'] for r in notices] == [
        None, None, 6_000_000_000, 3_500_000_000, 1_500_000_000, 440_000_000, 2_030_000_000,
    ]
    assert [r['residual_krw'] for r in notices] == [None, None, 0, 0, 0, 0, 0]
    assert notices[-1]['balance_krw'] == 26_530_000_000
    assert measured['r10-b2']['cash_conservation'] == 'not_measured'


def test_conversion_and_rollover_do_not_infer_cash_movements(measured):
    b1 = measured['r10-b1']
    assert [(x['converted_krw_thousand'], x['conversion_date'], x['conservation'])
            for x in b1['conversions'].values()] == [(40_000_000, '2024-04-15', 'not_measured'),
                                                     (76_800_000, '2024-07-15', 'not_measured')]
    assert [(x['latest_bridge_minus_converted_krw_thousand'], x['first_pf_minus_converted_krw_thousand'])
            for x in b1['conversions'].values()] == [(0, 100_000_000), (7_600_000, 113_200_000)]
    assert [(r['reported_krw_million'], r['reported_period']) for r in b1['cheonan_rollover_snapshots']] == [
        (134_500, '24.05~25.05'), (150_000, '25.05~25.10'), (0, '25.10~25.11'),
    ]
    assert b1['cheonan_repayment'] is None


def test_contract_terms_and_legal_determination_stay_separate(measured):
    assert [(r['tranche'], r['balance_krw']) for r in measured['c1']['hapjeong_lenders']] == [
        ('A', 180_000_000_000), ('B', 20_000_000_000),
    ]
    assert measured['c1']['borrower_waterfall'] is None
    assert measured['c2']['esc_a1_one_year_interest_krw'] == 6_500_000_000
    assert measured['c2']['yangji7_rate_in_sample'] is None
    assert measured['c3'] == {'jayang_daeu_claim_cap_krw_thousand': 200_850_000,
                              'rank_note': 2, 'rank_separate_table': 3, 'legal_effect': 'needs_expert'}
    assert measured['c4']['dunchon_long_term_refinancing'] is None


def test_taeyoung_facilities_do_not_imply_security_rounds_or_refinance(measured):
    results = measured['c4']['taeyoung']
    assert results['management_period_end'] == '2027-05-30'
    assert [(r['line'], r['facility_type'], r['current_balance_krw_million'], r['instrument'])
            for r in results['facility_snapshots']] == [
        (8003, '본PF', 175_000, 'Loan'),
        (8020, '브릿지론', 90_000, '전단채'),
        (8021, '본PF', 95_000, 'Loan'),
        (8022, '브릿지론', 60_000, 'Loan/전단채'),
    ]
    assert results['songjeong_guarantee_limit_residual_krw_million'] == 0
    assert results['gmpark_bridge_to_pf'] is None
    assert measured['c4']['seibro_rounds'] == 'not_measured'
    assert any(gap['status'] == 'unidentified' for gap in measured['open_gaps']['r10-c'])
    assert any(gap['status'] == 'needs_expert' for gap in measured['open_gaps']['r10-c3'])


def test_h1_snapshots_do_not_fill_q3_or_lender_ratios(measured):
    r15 = measured['r15']
    assert r15['bubal_2026_h1_outstanding_krw_thousand'] == 128_510_000
    assert r15['ujeong_2026_h1_outstanding_krw_thousand'] == 56_000_000
    assert r15['bubal_2026_q3_borrower_outstanding'] is None
    assert r15['ujeong_old_loan_extinguished'] is None
    assert (r15['ltv'], r15['ltc'], r15['dscr']) == (None, None, None)
