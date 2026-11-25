from fractions import Fraction

from test_forward import HERE, ROOT
from domain.finance.dev1_model import binding, calculate
from tests.rv3_oracle import ledger, won
from jsonschema import Draft202012Validator
import hashlib
import json
import pytest


def check(name):
    raw=(HERE/'fixtures'/name).read_bytes().replace(b'\r\n',b'\n')
    manifest=json.loads((HERE/'source_manifest_p0.json').read_bytes())
    assert hashlib.sha256(raw).hexdigest()==manifest['fixtures_lf_sha256'][name]
    request=json.loads(raw)
    schema=json.loads((ROOT/'urban-renewal-data/contracts/dev1-v1.schema.json').read_bytes())
    Draft202012Validator(schema).validate(request)
    return request,calculate(request,binding(request))


@pytest.mark.parametrize('name', ['gocheok4.partial.v3.json','sindang10.partial.v2.json'])
def test_evidence_only(name):
    request,result=check(name)
    assert result['status']=='blocked_missing_inputs'
    assert result['economics'] is result['periods'] is None
    if name.startswith('sindang'):
        assert request['plan']['total_units']==1426
        assert request['plan']['allocations']==dict(general_sale=None,member_including_reserved=None,rental=261)


def test_gocheok_reconciles_to_independent_monthly_account():
    _,result=check('gocheok4.scenario.v3.json')
    assert result['status']=='calculated'
    ref=ledger(584_993_500_000,300_000_000_000,0)
    cash=debt=0
    deficits=[]
    total_interest=0
    for row,base in zip(result['periods'],ref,strict=True):
        draw=170_200_000_000 if base['month']=='2025-09' else 0
        repay=170_200_000_000 if base['month']=='2028-08' else 0
        interest=won(Fraction(debt,240))
        closing=cash+base['receipts']-base['payments']+draw-repay-interest
        ending_debt=debt+draw-repay
        expected=dict(month=base['month'],opening_cash=cash,opening_debt=debt,receipts=base['receipts'],
             payments=base['payments'],closing_cash=closing,closing_debt=ending_debt,
             debt_draw=draw,principal_repayment=repay,interest_paid=interest,fees_paid=0,cash_deficit=max(0,-closing))
        assert {k:row[k] for k in expected}==expected
        cash,debt=closing,ending_debt
        deficits.append(expected['cash_deficit'])
        total_interest+=interest
    assert result['maximum_cash_deficit']==max(deficits)
    assert result['closing_cash']==260_172_666_655
    assert result['closing_debt']==0
    assert result['economics']['revenue']==584_993_500_000
    assert result['economics']['cost_before_finance']==300_000_000_000
    assert result['economics']['finance_cost']==total_interest==24_820_833_345
    assert result['economics']['project_profit'] is None
    assert result['actual_project_verified'] is False
