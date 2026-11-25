import hashlib
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from domain.finance.dev1_model import binding, calculate
from tests.rv3_oracle import ledger


def test_gocheok_closed_assumption_account():
    raw = (HERE / 'fixtures/gocheok4.scenario.v2.json').read_bytes().replace(b'\r\n', b'\n')
    manifest = json.loads((HERE / 'fixture_manifest_v2.json').read_bytes())
    assert hashlib.sha256(raw).hexdigest() == manifest['fixtures_lf_sha256']['gocheok4.scenario.v2.json']
    request = json.loads(raw)
    schema = json.loads((ROOT / 'urban-renewal-data/contracts/dev1-v1.schema.json').read_bytes())
    Draft202012Validator(schema).validate(request)
    result = calculate(request, binding(request))
    expected = ledger(584_993_500_000, 300_000_000_000, 500)
    assert result['status'] == 'calculated'
    assert [{k: row[k] for k in expected[0]} for row in result['periods']] == expected
    economics = result['economics']
    assert (economics['revenue'], economics['cost_before_finance'], economics['finance_cost']) == (
        584_993_500_000, 300_000_000_000, 4_875_000_000)
    assert economics['project_profit'] == 280_118_500_000
    assert (result['closing_cash'], result['closing_debt'], result['maximum_cash_deficit']) == (
        280_118_500_000, 0, 0)
    assert sum(row['fees_paid'] for row in result['periods']) == 0
    assert result['actual_project_verified'] is False
