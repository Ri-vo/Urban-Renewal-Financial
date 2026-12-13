"""C5 policy: verify cost changes, proportional prices and read-only reference boundaries."""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction

import pytest

from services.ax.standard_economics import (
    COVERAGE, FINANCE_COVERAGE, cost_boundaries, finance_cost_request, finance_shock_terms,
    scale_prices, standard_produce,
)
from services.x1_consumer.sessions import SessionStore
from services.ax.review import display_row
from tests.test_p33_product import fixture
from tests.test_ax_economics import request, evidence


def test_proportional_price_change_keeps_units_and_rejects_incomplete_basis():
    original = dict(scenario=dict(price_rows=[
        dict(units=2, price_krw=101), dict(units=3, price_krw=200)]),
        budget=dict(base_evidence=dict(general_sale=dict(status='observed', source_ref='fixture'))),
        p32_price_adoption={'row_id': 'old'})
    changed = deepcopy(original)
    scale_prices(changed, Fraction(11, 10), 802)
    assert changed['scenario']['price_rows'] == [
        dict(units=2, price_krw=112), dict(units=3, price_krw=220)]
    assert changed['budget']['base_evidence']['general_sale']['status'] == 'assumed'
    assert 'p32_price_adoption' not in changed
    assert original['scenario']['price_rows'][0]['price_krw'] == 101
    with pytest.raises(ValueError, match='complete_general_sale_prices_required'):
        scale_prices(deepcopy(original), Fraction(11, 10), 801)


def test_finance_amount_scenario_does_not_infer_rate_or_change_fees():
    original = request()
    before = deepcopy(original)
    changed, basis = finance_cost_request(original)
    assert basis == 'explicit_interest_amounts_fees_fixed'
    assert [r['interest_paid']['value'] for r in changed['finance']['schedule']] == [165] * 3
    assert [r['fees_paid'] for r in changed['finance']['schedule']] == [
        r['fees_paid'] for r in original['finance']['schedule']]
    assert changed['finance']['loan'] == original['finance']['loan']
    assert original == before
    f0, f1 = (Decimal(sum(r[k]['value'] for r in value['finance']['schedule']
                          for k in ('interest_paid', 'fees_paid'))) for value in (original, changed))
    terms = finance_shock_terms(basis, f0, f1)
    assert terms['shock_target'] == 'interest_paid'
    assert terms['fees_fixed'] is True
    assert terms['increase_percent'] == 10
    assert Decimal(terms['actual_finance_cost_change_percent']).quantize(Decimal('0.01')) == Decimal('8.82')
    assert terms['finance_cost_change_krw'] == '45'
    row = display_row(dict(kind='finance_cost', terms=terms))
    assert '이자비용 +10%' in row['scenario_label']
    assert '총금융비용 재계산 결과 +8.82%' in row['scenario_label']
    reverse = display_row(dict(kind='sale_price_level', terms=dict(source_finance_shock=terms)))
    assert reverse['finance_shock_label'] == row['finance_shock_label']
    original['finance']['cost_assumption'] = dict(mode='total', total=evidence(500))
    changed, basis = finance_cost_request(original)
    assert basis == 'total_finance_cost'
    assert changed['finance']['cost_assumption']['total']['value'] == 550
    terms = finance_shock_terms(basis, Decimal(500), Decimal(550))
    assert terms['shock_target'] == 'finance_cost'
    assert terms['fees_fixed'] is None
    assert Decimal(terms['actual_finance_cost_change_percent']) == 10
    assert '수수료 고정' not in display_row(dict(kind='finance_cost', terms=terms))['scenario_label']
    original['finance']['cost_assumption'] = dict(mode='range', lower=evidence(400), upper=evidence(600))
    with pytest.raises(ValueError, match='finance_cost_shock_basis_unavailable'):
        finance_cost_request(original)


def test_standard_uses_cost_and_proportional_compensation_not_single_price_row():
    store = SessionStore(fixture)
    original = store.create('gocheok')
    context = store.reverse.baseline(original['session_id'])
    result = standard_produce(store.reverse, original, context)
    sensitivity = result['sensitivity']
    assert not any(row.get('kind') == 'sale_price' for row in sensitivity)
    assert any(row.get('kind') == 'construction_cost' for row in sensitivity)
    compensated = next(row for row in result['reversals']
                       if row.get('source_scenario') == 'construction_cost')
    assert compensated['status'] in ('supported', 'partial'), compensated.get('reason')
    assert Decimal(compensated['price_adjustment_percent']) > 0
    assert compensated['goal_checks'][0]['status'] == 'met'
    assert compensated['terms']['fixed_cost_basis'] == 'shocked_scenario'
    assert store.get(original['session_id']) == original
    assert not store.reverse.operations
    assert all(not row.get('approval') for row in sensitivity + result['reversals'])


def test_cost_boundaries_reuse_p33_without_approval_registry():
    store = SessionStore(fixture)
    original = store.create('sindang')
    context = store.reverse.baseline(original['session_id'])
    result = cost_boundaries(store.reverse, original['view'], context)
    direct, finance = (next(row for row in result if row['reference_goal'] == goal)
                       for goal in (COVERAGE, FINANCE_COVERAGE))
    values = context['current']['metrics']
    assert direct['best'] == values['revenue']
    assert int(finance['best']) == int(values['revenue']) - int(values['finance_cost'])
    assert direct['boundary_status'] == finance['boundary_status'] == 'feasible_grid_boundary'
    assert not store.reverse.operations
    assert store.get(original['session_id']) == original
