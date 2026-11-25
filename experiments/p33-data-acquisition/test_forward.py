import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys

import pytest
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from domain.finance.dev1_model import binding, calculate
from tests.rv3_oracle import ledger


def run(site, kind):
    name = f'{site}.{kind}.v1.json'
    raw = (HERE / 'fixtures' / name).read_bytes().replace(b'\r\n', b'\n')
    lock = json.loads((HERE / 'source_manifest.json').read_bytes())['fixtures_lf_sha256']
    assert hashlib.sha256(raw).hexdigest() == lock[name]
    request = json.loads(raw)
    schema = json.loads((ROOT / 'urban-renewal-data/contracts/dev1-v1.schema.json').read_bytes())
    Draft202012Validator(schema).validate(request)
    result = calculate(request, binding(request))
    assert result['actual_project_verified'] is False
    return result


@pytest.mark.parametrize('site', ['gocheok4', 'sindang10'])
def test_partial_fails_closed(site):
    result = run(site, 'partial')
    assert result['status'] == 'blocked_missing_inputs'
    assert result['economics'] is result['periods'] is None
    assert {'loan.limit', 'loan.annual_rate_bps', 'opening_debt'} <= set(result['missing_inputs'])


def test_gocheok_rv3_independent_ledger():
    result = run('gocheok4', 'scenario')
    expected = ledger(584_993_500_000, 300_000_000_000, 500)
    assert [{k: row[k] for k in expected[0]} for row in result['periods']] == expected
    assert (result['closing_cash'], result['closing_debt'], result['maximum_cash_deficit']) == (280_118_500_000, 0, 0)
    econ = result['economics']
    assert (econ['revenue'], econ['cost_before_finance'], econ['finance_cost']) == (584_993_500_000, 300_000_000_000, 4_875_000_000)
    assert econ['project_profit'] is None


def test_sindang_assumption_benchmark_against_literal_ledger():
    result = run('sindang10', 'scenario')
    with (ROOT / 'urban-renewal-data/fixtures/dev1/reference_monthly.csv').open(newline='') as csv_file:
        independent_rows = list(csv.DictReader(csv_file))
    assert len(result['periods']) == len(independent_rows) == 3
    for actual, expected in zip(result['periods'], independent_rows):
        assert {k: actual[k] for k in expected} == {
            k: v if k == 'month' else int(v) * 1_000_000 for k, v in expected.items()}
    assert (result['closing_cash'], result['closing_debt'], result['maximum_cash_deficit']) == (192_000_000, 0, 0)
    more = result['economics']
    assert (more['revenue'], more['cost_before_finance'], more['finance_cost'], more['project_profit']) == (
        1_350_000_000, 780_000_000, 8_000_000, 562_000_000)
    assert Decimal(more['project_profit']) / more['revenue'] == Decimal(281) / 675
