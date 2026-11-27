"""Synthetic examples: independently specified values, no financial validation claim."""
from copy import deepcopy

from domain.finance.p35_policy import evaluate


RUN = dict(status='calculated', currency='KRW', period_unit='month',
           economics=dict(scope='declared_complete', project_profit=20),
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
    conservative = [condition('project_profit', lower=(25, True)),
                    condition('maximum_cash_deficit', upper=(50, True)),
                    condition('closing_debt', upper=(90, True))]
    flexible = [condition('project_profit', lower=(20, True)),
                condition('maximum_cash_deficit', upper=(60, True)),
                condition('closing_debt', upper=(100, True))]
    a, b = evaluate(RUN, conservative), evaluate(RUN, flexible)
    assert [x['status'] for x in a] == ['not_met', 'met', 'not_met']
    assert [x['status'] for x in b] == ['met', 'met', 'met']
    assert [x['gaps'] for x in a] == [{'lower': '-5'}, {'upper': '0'}, {'upper': '10'}]


def test_boundaries_and_zero():
    cases = [condition('closing_cash', lower=(0, True)), condition('closing_cash', lower=(0, False)),
             condition('closing_cash', upper=(0, True)), condition('closing_cash', upper=(0, False)),
             condition('duration', lower=(2, True), upper=(3, False))]
    results = evaluate(RUN, cases)
    assert [x['status'] for x in results] == ['met', 'not_met', 'met', 'not_met', 'met']
    assert results[0]['actual'] == '0'


def test_unknown_never_met_and_partial_scope():
    partial = deepcopy(RUN)
    partial['economics']['scope'] = 'partial'
    cases = [condition('project_profit', lower=(0, True)), condition('closing_cash', lower=(0, True), unit='USD'),
             condition('irr', lower=(0, True)), condition('closing_debt', upper=(5, True), scope='contractor'),
             condition('closing_cash', lower=(5, True), upper=(1, True))]
    results = evaluate(partial, cases)
    assert all(x['status'] == 'unknown' for x in results)
    assert [x['reason'] for x in results] == ['metric_unavailable', 'incompatible_scope_or_unit',
                                             'unsupported_metric', 'incompatible_scope_or_unit', 'invalid_bounds']
    missing = dict(RUN, closing_cash=None)
    assert evaluate(missing, [condition('closing_cash', lower=(0, True))])[0]['status'] == 'unknown'
    assert evaluate(RUN, [condition('closing_cash', lower=(0, True), applicable=False)])[0]['status'] == 'not_applicable'
