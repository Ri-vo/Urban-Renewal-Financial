import importlib.util
from pathlib import Path

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location('p33_search', HERE / 'search.py')
search = importlib.util.module_from_spec(spec)
spec.loader.exec_module(search)


def evaluator(fn):
    return lambda x, fresh=False: fn(x)


def test_exact_linear_boundary_and_forward_verification():
    result = search.bisect(evaluator(lambda x: 3*x - 10), 0, 10, 0)
    assert result == {'status': 'conditional_candidate', 'candidate': 4, 'verified_value': 2, 'bracket': [3, 4]}


def test_grid_multiple_islands_and_discontinuity():
    e = evaluator(lambda x: 1 if x in (2, 3, 7, 8) else -1)
    result = search.scan(e, 0, 10, 11, 0)
    assert not result['monotone_sampled']
    assert result['transitions'] == [(1, 2), (3, 4), (6, 7), (8, 9)]
    assert result['feasible_samples'] == [2, 3, 7, 8]


def test_unbracketed_not_claimed_infeasible_or_fully_feasible():
    for value in (-1, 1):
        assert search.bisect(evaluator(lambda x: value), 0, 10, 0)['status'] == 'unbracketed'


def test_failures_and_budget_are_not_candidates():
    assert search.bisect(evaluator(lambda x: None if x == 5 else x), 0, 10, 6)['status'] == 'failed'
    result = search.scan(evaluator(lambda x: None if x == 5 else x), 0, 10, 11, 6)
    assert result['failed'] and not result['monotone_sampled']
    assert search.bisect(evaluator(lambda x: x), 0, 100, 45, max_steps=1)['status'] == 'budget_exhausted'
    def unstable(x, fresh=False):
        return None if fresh else x
    assert search.bisect(unstable, 0, 10, 5)['status'] == 'verification_failed'


def test_deficit_direction_and_plateau():
    r = search.bisect(evaluator(lambda x: max(0, 10-x)), 0, 20, 3, relation='le')
    assert r['candidate'] == 7 and r['verified_value'] == 3
