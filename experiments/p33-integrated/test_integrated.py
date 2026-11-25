import json
from hashlib import sha256
import sys
from fractions import Fraction
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from domain.finance import dev1_model as dev1
from domain.finance import p33_underwriting as p33
from reference import GRIDS, reference, targets
from scenarios import gocheok, sindang


@pytest.mark.parametrize('site,factory', [('gocheok',gocheok),('sindang',sindang)])
def test_integrated_forward_and_lattice(site,factory):
    model=factory()
    frozen=json.loads(Path(__file__).with_name('results.json').read_bytes())[site]
    canonical=json.dumps(model,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
    assert sha256(canonical).hexdigest()==frozen['canonical_fixture_sha256']
    schemas=ROOT/'urban-renewal-data/contracts'
    legacy=json.loads((schemas/'dev1-v1.schema.json').read_bytes())
    schema=json.loads((schemas/'p33-financial-v1.schema.json').read_bytes())
    registry=Registry().with_resource(legacy['$id'],Resource.from_contents(legacy))
    Draft202012Validator(schema,registry=registry).validate(model)
    result=p33.forward(model)
    assert result['binding']['input_hash']==frozen['input_hash']
    ref=reference(site)
    assert result['status']=='calculated'
    for field in ('revenue','cost_before_finance','finance_cost','project_profit'):
        assert result['economics'][field]==ref[field]
    for a,b in zip(result['periods'],ref['rows'],strict=True):
        assert {key:a[key] for key in b}==b
    assert p33.metric(result,'profit_margin')==ref['profit_margin']
    for variable,lower,upper,step in GRIDS[site]:
        rules=targets(site)
        search=p33.search(model,variable,lower,upper,step,rules)
        feasible=[]
        for point,value in zip(search['evaluations'],range(lower,upper+1,step),strict=True):
            expected=reference(site,variable,value)
            assert point['value']==value
            assert point['metrics']=={key:expected[key] for key,_,_ in rules}
            passes=all(expected[key]>=limit if op=='>=' else expected[key]<=limit for key,op,limit in rules)
            assert (point['state']=='feasible') is passes
            if passes:
                feasible.append(value)
        assert search['best']==(min(feasible) if variable=='sale_price_krw' else max(feasible))
        assert search['regions']==[[min(feasible),max(feasible)]]


def test_contract_amount_binding_and_fail_closed():
    model=sindang()
    r=model['request']
    amount=model['construction_total']
    expected=dev1.binding(r,construction_total=amount)
    altered=dict(amount,value=amount['value']+1)
    assert dev1.calculate(r,expected,construction_total=altered)['status']=='stale'
    assert dev1.calculate(r,expected)['status']=='stale'
    model['construction_total']=dict(amount,status='unknown',value=None)
    assert p33.forward(model)['status']=='blocked_missing_inputs'
    assert p33.search(model,'construction_total_krw',0,1,1,[('closing_cash','>=',0)])['status']=='incomplete'
    model['construction_total']=dict(amount,status='assumed',value=0,note='Explicit zero')
    assert p33.forward(model)['status']=='calculated'
    assert p33.forward(model)['economics']['cost_before_finance']==285_000_000_000
    with pytest.raises(dev1.ContractError,match='unit_mismatch'):
        dev1.binding(r,construction_total=dict(amount,unit='m2'))
    with pytest.raises(dev1.ContractError,match='nonnegative_integer'):
        dev1.binding(r,construction_total=dict(amount,value=-1))
    r['scenario']['construction_rate_krw_m2']='1'
    with pytest.raises(dev1.ContractError,match='conflicting'):
        dev1.binding(r,construction_total=amount)


def test_financing_and_boundaries():
    model=sindang()
    constraints=[('maximum_cash_deficit','<=',0)]
    assert p33.search(model,'annual_rate_bps',500,600,50,constraints)['status']=='all_feasible'
    assert p33.search(model,'annual_rate_bps',500,600,50,[('project_profit','>=',10**15)])['status']=='infeasible'
    with pytest.raises(dev1.ContractError,match='unsupported_construction_variable'):
        p33.search(model,'construction_rate_krw_m2',1,2,1,constraints)
    model['request']['budget']['coverage']='partial'
    assert p33.search(model,'annual_rate_bps',500,600,50,[('profit_margin','>=',Fraction(1,10))])['status']=='unsupported_metric'
    finance=model['request']['finance']
    finance['loan']['maturity']='2030-05'
    assert p33.metric(p33.forward(model),'maturity_unpaid') is True
    assert p33.metric(p33.forward(model),'terminal_debt_unpaid') is False
    finance['loan']['limit']['value']=149_999_999_999
    with pytest.raises(dev1.ContractError,match='loan_limit_exceeded'):
        p33.forward(model)


def test_disjoint_and_unknown_are_not_interpolated(monkeypatch):
    model=sindang()
    def synthetic(point):
        rate=point['request']['finance']['loan']['annual_rate_bps']['value']
        return dict(status='calculated',closing_cash={0:9,1:0,2:5,3:0,4:9}.get(rate,0))
    monkeypatch.setattr(p33,'forward',synthetic)
    found=p33.search(model,'annual_rate_bps',0,4,1,[('closing_cash','>=',5)])
    assert found['regions']==[[0,0],[2,2],[4,4]]
    assert found['best']==4
    def with_unknown(point):
        result=synthetic(point)
        if point['request']['finance']['loan']['annual_rate_bps']['value']==3:
            result['closing_cash']=None
        return result
    monkeypatch.setattr(p33,'forward',with_unknown)
    found=p33.search(model,'annual_rate_bps',0,4,1,[('closing_cash','>=',5)])
    assert found['status']=='incomplete' and found['best'] is None
