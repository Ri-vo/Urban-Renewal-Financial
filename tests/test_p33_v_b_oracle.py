"""Frozen finite-grid reference: exact arithmetic, no inverse implementation imports."""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / 'experiments' / 'p33-v-b-independent-oracle'
spec = importlib.util.spec_from_file_location('p33_v_b_oracle', DIR / 'oracle.py')
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)


def fixture():
    # LF-normalized bytes permit Windows checkouts without weakening content lock.
    raw = (DIR / 'frozen.json').read_bytes().replace(b'\r\n', b'\n')
    assert hashlib.sha256(raw).hexdigest() == 'a460683f5ebbd01ae60861cbb891180854ab047381f7a4096cf323e97c3e70b7'
    return json.loads(raw)


def test_frozen_r5_grid_and_independent_closed_form():
    data = fixture()
    for case in data['r5_cases']:
        points = [(x, oracle.evaluate(case['axis'], x)) for x in case['values']]
        assert [y for _, y in points] == case['cash']
        for x, cash in points:
            sale, cost, bps = oracle.SALE, oracle.COST, 500
            if case['axis'] == 'sale_price_krw_per_unit':
                sale += x - oracle.PRICE
            elif case['axis'] == 'direct_cost_krw':
                cost = x
            else:
                bps = x
            assert oracle.closed_cash(sale, cost, bps) == cash
        assert oracle.classify(points, data['target_krw'], case['direction']) == {
            'status': 'feasible', 'best': case['best'], 'runs': case['runs']}


def test_frozen_adversarial_grids():
    for case in fixture()['synthetic_cases']:
        points = [(x, oracle.synthetic(case['kind'], x))
                  for x in range(case['grid'][0], case['grid'][1] + 1)]
        assert [y for _, y in points] == case['values']
        assert oracle.classify(points, case['target'], case['direction']) == {
            'status': 'feasible' if case['best'] is not None else 'impossible',
            'best': case['best'], 'runs': case['runs']}


def test_missing_zero_negative_units_and_partial_failure():
    axis = 'annual_rate_bps'
    assert oracle.evaluate(axis, 0) == oracle.SALE - oracle.COST
    for invalid in (None, -1, True, 1.5, '0'):
        assert oracle.evaluate(axis, invalid) is None
    assert oracle.evaluate('annual_rate_percent', 5) is None
    assert oracle.evaluate('project_profit', 0) is None
    assert oracle.classify([(0, 2), (1, None), (2, 3)], 1, 'max')['status'] == 'unknown'
    assert oracle.classify([(0, 2), (1, 3)], 1, 'max') == {
        'status': 'feasible', 'best': 1, 'runs': [[0, 1]]}
    assert oracle.classify([(0, 2), (1, 3)], 4, 'max')['status'] == 'impossible'
    assert oracle.classify([], 0, 'max')['status'] == 'invalid'
    assert oracle.classify([(1, 1), (1, 2)], 0, 'max')['status'] == 'invalid'
