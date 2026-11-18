"""Offline C1 -> DEV1 replay, dataset reconciliation and sensitivity scenarios."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys

from c1_finance_bridge import MODEL, OTHER_FLOWS, run
from build_gocheok_scenarios import build

ROOT = Path(__file__).resolve().parents[1]
C1 = ROOT.parent / 'tools/c1_validation'
C1_ENGINE = ROOT.parent / 'domain/quantity/c1_engine.py'


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def assumed(value):
    return {'value': value, 'status': 'assumed', 'note': 'Synthetic replay only, not observed project finance'}


def controls(plan, scenario):
    expected = {k: plan[k] for k in ('site_id', 'plan_id', 'source_version')}
    expected.update(plan_version=plan['version'], scenario_id=scenario['scenario_id'],
                    scenario_version=scenario['version'])
    funding = {'opening_debt': assumed(0), 'schedule': [
        {'month': month, **{key: assumed(0) for key in OTHER_FLOWS}}
        for month in scenario.get('periods') or []]}
    config = dict(schema_version=MODEL, receipt_scope='general_sale_and_commercial',
                  construction_pricing='c1_selected_area_times_rate', construction_vat_basis='excluded',
                  assumption_note='Synthetic price/rate/timing and zero omitted finance flows; excludes VAT and other project flows')
    return funding, config, expected


def cases():
    a = load(C1 / 'fixtures/synthetic_a.json')
    b = deepcopy(a)
    b['plan']['version'] = b['scenario']['plan_version'] = 2
    b['plan']['products'][0]['units'] = b['scenario']['price_rows'][0]['units'] = 110
    b['plan']['areas']['below_grade_gfa_m2'] = '9000'
    result = {}
    for name, value in [('synthetic_a', a), ('synthetic_b', b)]:
        result[name] = run(value['plan'], value['scenario'], *controls(value['plan'], value['scenario']))
    real = load(C1 / 'fixtures/gocheok_notice.json')
    scenario = deepcopy(a['scenario'])
    scenario.update(site_id=real['plan']['site_id'], plan_id=real['plan']['plan_id'],
                    plan_version=real['plan']['version'], price_rows=real['price_rows'],
                    commercial_price_krw_m2=None, construction_rate_krw_m2=None,
                    periods=None, receipt_weights=None, payment_weights=None, opening_cash_krw=None)
    funding, config, expected = controls(real['plan'], scenario)
    config['receipt_scope'] = 'general_sale_only'
    config['assumption_note'] = 'Actual receipt dates, cash/debt, cost timing and finance terms remain unknown'
    result['gocheok_actual_unknown'] = run(real['plan'], scenario, funding, config, expected)
    dataset = load(ROOT / 'data/gocheok4_dataset.json')
    # Reconcile full rows below with a multiset: repeated floor prices may be legitimate.
    from collections import Counter
    left = Counter((p['type_id'], p['units'], p['price_krw']) for p in real['price_rows'])
    right = Counter((p['notice_type'], p['units'], p['unit_price_krw']) for p in dataset['prices'])
    if left != right:
        raise ValueError('C1_and_local_notice_price_rows_differ')
    total = sum(p['units'] * p['unit_price_krw'] for p in dataset['prices'])
    if total != result['gocheok_actual_unknown']['valuation']['sales_revenue_krw']:
        raise ValueError('C1_and_local_sales_total_differ')
    result['source_reconciliation'] = dict(price_rows=33, units=576, sales_total_krw=total,
        C1_and_local_price_multisets_match=True, actual_project_cashflow=False)
    assumptions = load(ROOT / 'scenarios/gocheok4_sensitivity_assumptions.json')
    guidelines = load(ROOT / 'data/refinancing_guidelines_202509.json')
    comparison_path = os.environ.get('DEV1_REPLAY_COMPARISON')
    if comparison_path:
        comparison = load(Path(comparison_path))
        sources = ('scenarios/gocheok4_sensitivity_assumptions.json',
                   'data/gocheok4_dataset.json', 'data/refinancing_guidelines_202509.json')
        hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sources}
        summaries = comparison['cases']
        if (comparison['input_sha256'] != hashes or
                [s['case_id'] for s in summaries] != [c['id'] for c in assumptions['cases']]):
            raise ValueError('scenario_replay_inputs_mismatch')
        result['gocheok_partial_sensitivities'] = summaries
    else:
        result['gocheok_partial_sensitivities'] = [
            build(assumptions, case, dataset, guidelines)[2] for case in assumptions['cases']]
    return result


def main():
    result = cases()
    out = ROOT / 'derived/integration'
    out.mkdir(parents=True, exist_ok=True)
    payload = dict(model_version=MODEL, python=sys.version.split()[0], cases=result,
        provenance={'C1_quantity_sha256': hashlib.sha256(C1_ENGINE.read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
                    'upstream_main_commit': '0442c66851233c1e8ffe16c9a95d77825525616d'},
        status='candidate_integration_not_full_PF_or_X1_adoption')
    (out/'results.json').write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str)+'\n', encoding='utf-8')
    for name in ('synthetic_a', 'synthetic_b'):
        item = result[name]
        print(json.dumps({'case': name, **item['valuation'], 'closing_cash_krw': item['cashflow']['closing_cash']}))
    print(json.dumps(result['source_reconciliation']))
    print('Actual project run remains blocked by missing cost, periods and opening balances.')


if __name__ == '__main__':
    main()
