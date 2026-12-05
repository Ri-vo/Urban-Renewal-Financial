"""Synthetic examples: independently specified values, no financial validation claim."""
from copy import deepcopy
from fractions import Fraction

from domain.finance.p35_policy import evaluate


RUN = dict(status='calculated', currency='KRW', period_unit='month',
           economics=dict(scope='partial', scoped_margin_after_finance=20),
           closing_cash=0, maximum_cash_deficit=50, closing_debt=100,
           periods=[{'month': '2026-01'}, {'month': '2026-02'}])


def condition(metric, lower=None, upper=None, **changes):
    item = dict(id=metric, metric=metric, scope='project', unit='month' if metric == 'duration' else 'KRW', required=True)
    if lower is not None:
        item['lower'] = dict(value=str(lower[0]), inclusive=lower[1])
    if upper is not None:
        item['upper'] = dict(value=str(upper[0]), inclusive=upper[1])
    item.update(changes)
    return item


def test_two_synthetic_profiles_same_run():
    conservative = [condition('scoped_margin_after_finance', lower=(25, True)),
                    condition('maximum_cash_deficit', upper=(50, True)),
                    condition('closing_debt', upper=(90, True))]
    flexible = [condition('scoped_margin_after_finance', lower=(20, True)),
                condition('maximum_cash_deficit', upper=(60, True)),
                condition('closing_debt', upper=(100, True))]
    a, b = evaluate(RUN, conservative), evaluate(RUN, flexible)
    assert [x['status'] for x in a] == ['not_met', 'met', 'not_met']
    assert [x['status'] for x in b] == ['met', 'met', 'met']
    assert [x['gaps'] for x in a] == [{'lower': '-5'}, {'upper': '0'}, {'upper': '-10'}]


def test_boundaries_and_zero():
    cases = [condition('closing_cash', lower=(0, True)), condition('closing_cash', lower=(0, False)),
             condition('closing_cash', upper=(0, True)), condition('closing_cash', upper=(0, False)),
             condition('duration', lower=(2, True), upper=(3, False))]
    results = evaluate(RUN, cases)
    assert [x['status'] for x in results] == ['met', 'not_met', 'met', 'not_met', 'met']
    assert results[0]['actual'] == '0'


def test_unknown_never_met_and_partial_scope():
    partial = deepcopy(RUN)
    partial['economics']['scoped_margin_after_finance'] = None
    cases = [condition('scoped_margin_after_finance', lower=(0, True)), condition('closing_cash', lower=(0, True), unit='USD'),
             condition('irr', lower=(0, True)), condition('closing_debt', upper=(5, True), scope='contractor'),
             condition('closing_cash', lower=(5, True), upper=(1, True))]
    results = evaluate(partial, cases)
    assert all(x['status'] == 'unknown' for x in results)
    assert [x['reason'] for x in results] == ['metric_unavailable', 'incompatible_scope_or_unit',
                                             'unsupported_metric', 'incompatible_scope_or_unit', 'invalid_bounds']
    missing = dict(RUN, closing_cash=None)
    assert evaluate(missing, [condition('closing_cash', lower=(0, True))])[0]['status'] == 'unknown'
    assert evaluate(RUN, [condition('closing_cash', lower=(0, True), applicable=False)])[0]['status'] == 'not_applicable'


def test_profit_margin_and_peak_debt_exact_with_independent_expected_values():
    run = deepcopy(RUN)
    run['economics'].update(scoped_margin_after_finance=562, revenue=1350, finance_cost=8,
                            construction_cost_coverage_ratio=dict(numerator=562, denominator=1350))
    run['periods'] = [dict(opening_debt=100, debt_draw=200), dict(opening_debt=220, debt_draw=130)]
    rules = [condition('construction_cost_coverage_ratio', lower=('2/5', True), upper=('5/12', True), unit='ratio'),
             condition('peak_debt_before_repayment', upper=(340, True)), condition('closing_debt', upper=(100, True)),
             condition('finance_cost', upper=(10, True))]
    results = evaluate(run, rules)
    assert results[0]['actual'] == '281/675'
    assert results[0]['gaps'] == {'lower': '11/675', 'upper': '1/2700'}
    assert results[0]['status'] == 'met'
    assert results[1]['actual'] == '350' and results[1]['gaps'] == {'upper': '-10'}
    assert results[2]['actual'] == '100' and results[2]['status'] == 'met'
    assert results[3]['actual'] == '8' and results[3]['gaps'] == {'upper': '2'}
    run['economics']['construction_cost_coverage_ratio'] = None
    assert evaluate(run, rules)[0]['status'] == 'unknown'
    run['periods'][0]['opening_debt'] = None
    assert evaluate(run, rules)[1]['status'] == 'unknown'


def test_range_margin_and_exclusive_equality():
    rule = condition('closing_debt', lower=(90, True), upper=(100, False))
    result = evaluate(RUN, [rule])[0]
    assert result['gaps'] == {'lower': '10', 'upper': '0'}
    assert result['status'] == 'not_met'


def test_margin_threshold_remains_compatible_with_p33_exact_ratio():
    from services.x1_consumer.p33 import target
    assert target(dict(metric='construction_cost_coverage_ratio', op='>=', value=dict(numerator='2', denominator='5'))) == (
        'construction_cost_coverage_ratio', '>=', Fraction(2, 5))
