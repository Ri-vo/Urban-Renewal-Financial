
"""Freeze the V2 observations on the audited main for reproducible handoff."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


folder = Path(__file__).resolve().parent
spec = spec_from_file_location('v2_replay', folder / 'replay.py')
replay = module_from_spec(spec)
spec.loader.exec_module(replay)


@pytest.fixture(scope='module')
def report():
    return replay.collect()


def test_exact_fixtures_and_evidence_replay(report):
    for case, request in replay.requests().items():
        data = (folder / 'evidence' / f'{case}.json').read_bytes()
        assert replay.encode(request) == data
        assert sha256(data).hexdigest() == report['cases'][case]['fixture_sha256']
    assert replay.encode(report) == (folder / 'evidence/results.json').read_bytes()


def test_refundable_label_leaks_into_revenue_but_typed_input_is_rejected(report):
    case = report['cases']['V2-01']
    assert case['delta_from_frozen_control'] == {}
    assert case['expected_actual_differences']['economics.revenue']['actual_minus_expected'] == 20_000_000
    assert case['expected_actual_differences']['economics.project_profit']['actual_minus_expected'] == 20_000_000
    assert case['actual']['closing_cash'] == case['expected']['closing_cash'] == 280_250_000
    assert case['expected']['closing_refundable_liability'] == 20_000_000
    assert 'closing_refundable_liability' not in case['actual']
    assert report['controls']['typed_refundable'] == 'exact_fields_required:revenue.rental'
    assert case['x1_comparison']['reason'] == 'incompatible_definition_unit_or_horizon'


def test_overlapping_fee_is_counted_twice_while_equal_amount_can_be_disjoint(report):
    case = report['cases']['V2-02']
    diffs = case['expected_actual_differences']
    assert diffs['economics.cost_before_finance']['actual_minus_expected'] == 2_000_000
    assert diffs['periods[0].payments']['actual_minus_expected'] == 2_000_000
    assert diffs['economics.project_profit']['actual_minus_expected'] == -2_000_000
    assert diffs['closing_cash']['actual_minus_expected'] == -2_000_000
    assert 'economics.finance_cost' not in diffs
    assert report['controls']['equal_amount_disjoint'] == case['actual']['economics']
    assert report['controls']['shared_source_ref'] == case['actual']['economics']
    pair = report['controls']['x1_same_basis_overlap_delta']
    assert pair['state'] == 'comparable'
    assert pair['metrics']['project_profit']['delta'] == -2_000_000


def test_distribution_outflow_changes_liquidity_without_generating_eligibility(report):
    case = report['cases']['V2-03']
    actual, pair = case['actual'], case['x1_comparison']
    assert case['expected_actual_differences'] == {}
    assert actual['maximum_cash_deficit'] == 13_200_000 and not actual['financing_sufficient']
    assert actual['periods'][3]['closing_debt'] == 150_000_000
    assert actual['periods'][3]['maturity_unpaid'] and actual['terminal_debt_unpaid']
    assert actual['closing_cash'] == 306_700_000 and actual['closing_debt'] == 60_000_000
    assert actual['economics']['project_profit'] is None
    assert pair['state'] == 'comparable' and pair['scope'] == 'scenario_only'
    assert pair['metrics']['project_profit']['reason'] == 'partial_coverage'
    assert pair['metrics']['maximum_cash_deficit']['delta'] == 1_000_000
    assert set(pair['metrics']) == {
        'revenue', 'cost_before_finance', 'finance_cost', 'project_profit', 'closing_cash',
        'maximum_cash_deficit', 'peak_debt_before_repayment',
    }


def test_zero_unknown_and_invalidated_results_are_distinct(report):
    controls = report['controls']
    assert controls['explicit_assumed_zero']['finance_cost'] == 2_750_000
    assert controls['unknown_fee']['missing_inputs'] == ['2026-11.fees_paid']
    assert controls['stale']['reason'] == 'binding_mismatch'
    assert controls['x1_after_edit_undo']['reason'] == 'run_not_current'
    assert controls['x1_after_edit_undo']['metrics'] is None
