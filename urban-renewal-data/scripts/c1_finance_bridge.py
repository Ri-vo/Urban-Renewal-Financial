"""DEV1 candidate integration of the actual C1 calculator and explicit cash ledger.

No shared X1 schema adoption, automatic borrowing, VAT inference or full PF model.
"""
from copy import deepcopy
from decimal import localcontext
import importlib.util
from pathlib import Path

from cashflow_model import FLOW_FIELDS, evaluate
from quantity_finance_adapter import allocate

ROOT = Path(__file__).resolve().parents[2]
C1_PATH = ROOT / 'experiments/c1-quantity-validation/quantity.py'
spec = importlib.util.spec_from_file_location('dev1_c1_quantity', C1_PATH)
c1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c1)
MODEL = 'dev1-c1-bridge-1'
OTHER_FLOWS = tuple(k for k in FLOW_FIELDS if k not in ('sale_receipts', 'project_payments'))


def derived(value, reference):
    return {'value': value, 'status': 'derived' if value is not None else 'unknown',
            'source_ref': reference}


def explicit_amount(item, field):
    # Use the ledger validator, including evidence requirements, without defaulting null to zero.
    if not isinstance(item, dict) or item.get('value') is None or item.get('status') == 'unknown':
        return None
    if type(item['value']) is not int or item['value'] < 0:
        raise ValueError('nonnegative_integer_krw_required:' + field)
    status = item.get('status')
    if status not in ('observed', 'derived', 'assumed'):
        raise ValueError('invalid_evidence_status:' + field)
    if not item.get('note' if status == 'assumed' else 'source_ref'):
        raise ValueError('missing_evidence:' + field)
    return item['value']


def run(plan, scenario, funding, config, expected):
    """Recompute C1 quantities, bind snapshots, then evaluate an explicit monthly ledger.

    expected includes site_id, plan_id, plan_version, source_version, scenario_id,
    scenario_version. Caller must submit the current UI/session identities. Both inputs
    and expected tokens remain immutable; this is not a database concurrency solution.
    """
    plan, scenario, funding, config, expected = deepcopy((plan, scenario, funding, config, expected))
    if config.get('schema_version') != MODEL or not config.get('assumption_note'):
        raise ValueError('bridge_version_and_assumption_note_required')
    quantity = c1.calculate(plan)
    mock = c1.mock_finance(quantity, scenario)  # validates the actual C1 candidate contract
    identity = {k: quantity[k] for k in ('site_id', 'plan_id', 'plan_version', 'source_version')}
    identity.update(scenario_id=scenario['scenario_id'], scenario_version=scenario['version'])
    if set(expected) != set(identity):
        raise ValueError('complete_expected_identity_required')
    common = dict(model_version=MODEL, **identity, currency='KRW',
                  quantity_snapshot_hash=quantity['input_snapshot_hash'],
                  scenario_snapshot_hash=c1.digest(scenario),
                  run_input_hash=c1.digest([plan, scenario, funding, config]),
                  actual_c1_code_integration_verified=True,
                  product_contract_approved=False, actual_project_cashflow=False,
                  legal_status='needs_expert')
    if any(type(identity[k]) is not type(expected[k]) or identity[k] != expected[k] for k in identity):
        return dict(**common, status='stale', reason='current_identity_mismatch', cashflow=None)
    scope = config.get('receipt_scope')
    if scope not in ('general_sale_only', 'general_sale_and_commercial'):
        raise ValueError('explicit_receipt_scope_required')
    revenue = mock['general_sale_revenue_krw'] if scope == 'general_sale_only' else mock['gross_sales_krw']
    basis = config.get('construction_pricing')
    if basis == 'c1_selected_area_times_rate':
        cost = mock['direct_construction_cost_krw']
        cost_ref = 'C1:' + quantity['input_snapshot_hash'] + ':' + c1.digest(scenario)
    elif basis == 'explicit_document_total':
        cost = explicit_amount(config.get('construction_total'), 'construction_total')
        cost_ref = 'explicit_document_total:' + c1.digest(config.get('construction_total'))
    else:
        raise ValueError('explicit_construction_pricing_required')
    if config.get('construction_vat_basis') not in ('excluded', 'included'):
        raise ValueError('explicit_vat_basis_required')
    dependencies = []
    if revenue is None:
        dependencies.append('sales_revenue')
    if cost is None:
        dependencies.append('construction_cost')
    periods = scenario.get('periods')
    if not periods:
        dependencies.append('periods')
    for key in ('receipt_weights', 'payment_weights'):
        if scenario.get(key) is None or any(v is None for v in scenario[key]):
            dependencies.append(key)
    detail = dict(receipt_scope=scope, sales_revenue_krw=revenue, construction_cost_krw=cost,
                  construction_pricing=basis, construction_vat_basis=config['construction_vat_basis'])
    if dependencies:
        return dict(**common, status='blocked_missing_inputs', missing_inputs=dependencies,
                    quantity=quantity, valuation=detail, cashflow=None)
    rows = funding.get('schedule')
    if not isinstance(rows, list) or [r.get('month') for r in rows] != periods:
        raise ValueError('funding_schedule_must_match_C1_periods_exactly')
    for row in rows:
        if set(row) - {'month', *OTHER_FLOWS}:
            raise ValueError('funding_must_not_override_derived_sales_or_construction')
    with localcontext() as ctx:
        ctx.prec = 80
        receipts = allocate(revenue, scenario['receipt_weights'])
        payments = allocate(cost, scenario['payment_weights'])
    schedule = []
    for index, row in enumerate(rows):
        schedule.append(dict(row, sale_receipts=derived(receipts[index], 'C1:' + c1.digest(scenario)),
                             project_payments=derived(payments[index], cost_ref)))
    ledger = dict(scenario_id=scenario['scenario_id'], currency='KRW', period_unit='month',
                  input_kind='C1_derived_with_explicit_financing_assumptions',
                  opening_cash=derived(scenario.get('opening_cash_krw'), 'C1:' + c1.digest(scenario)),
                  opening_debt=funding.get('opening_debt'), schedule=schedule)
    cashflow = evaluate(ledger)
    return dict(**common, status=cashflow['status'], quantity=quantity, valuation=detail,
                ledger_input=ledger, cashflow=cashflow,
                limitations=['General sales and selected construction scope only; not project profit or IRR',
                             'No automatic funding; explicit finance flows can leave a cash shortfall',
                             'Month-end ledger only; no actual agreement or intramonth liquidity verification',
                             config['assumption_note']])
