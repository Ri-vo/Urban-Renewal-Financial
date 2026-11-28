"""Research runner. Run with python -m experiments.finance-combined-stress."""
from copy import deepcopy
from decimal import Decimal, localcontext
from hashlib import sha256
import json

from . import oracle
from .cases import ROOT
from domain.finance import dev1_model
from domain.quantity import c1_engine
from services.x1_consumer import comparison, finance_input, risk, session

ARMS = {'baseline': (False, False), 'cost': (True, False),
        'delay': (False, True), 'combined': (True, True)}
SALES = ('general_sale', 'commercial')
NOTE = 'Hypothetical stress; source_ref and as_of identify baseline evidence only.'
CHECKED_BASE = 'd08b64970b839e389cdadf1aef7d0f8faf2444de'


def encoded(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def hash_data(data):
    return sha256(encoded(data)).hexdigest()


class Rejected(ValueError):
    pass


def month_plus_three(label):
    year, month = map(int, label.split('-'))
    year, index = divmod(year * 12 + month + 2, 12)
    if year > 9999:
        raise Rejected('calendar_overflow')
    return f'{year:04d}-{index + 1:02d}'


def mark_assumed(evidence):
    evidence.update(status='assumed', note=f"{evidence.get('note') or ''} {NOTE}".strip())


def raise_rate(value):
    with localcontext() as ctx:
        ctx.prec = 80
        candidate = (Decimal(value) * Decimal('1.10')).normalize()
        if candidate.as_tuple().exponent > 8:
            candidate = candidate.quantize(Decimal('1e8'))
        value = str(candidate)
    try:
        c1_engine.number(value, 'construction_rate_krw_m2')
    except c1_engine.ContractError as error:
        raise Rejected('rate_precision_unrepresentable') from error
    return value


def transform(case, baseline, *, cost, delay, exact_probe=False):
    """Detached candidate using only existing representations."""
    request = deepcopy(case.request)
    s, b = request['scenario'], request['budget']
    kwargs = {'general_sale_schedule': deepcopy(case.exact)} if case.exact is not None else {}
    if cost:
        explicit = request.get('p33_construction_total')
        if explicit is None:
            s['construction_rate_krw_m2'] = raise_rate(s['construction_rate_krw_m2'])
        else:
            explicit['value'] = (11 * explicit['value'] + 5) // 10
            mark_assumed(explicit)
        mark_assumed(b['base_evidence']['construction'])
    if not delay:
        return request, kwargs

    if not case.start_known:
        raise Rejected('sale_start_or_link_unverified')
    if case.exact is not None:
        raise Rejected('preexisting_deferred_calendar_unavailable')
    active = {v['id']: v for v in baseline['lines'] if v['id'] in SALES and v['cash_total'] > 0}
    if not active:
        raise Rejected('no_eligible_sales_cash')
    linked = active.keys() & set(case.linked)
    if not linked:
        raise Rejected('no_linked_sales_cash')
    last_month = s['periods'][-1]
    for key in linked:
        for month, amount in zip(s['periods'], active[key]['allocations'], strict=True):
            if amount and month_plus_three(month) > last_month:
                raise Rejected('receipt_horizon_overflow')
        mark_assumed(b['base_evidence'][key])

    shared = s['receipt_weights']
    tail_positive = any(Decimal(weight) for weight in shared[-3:])
    selective = linked != active.keys()
    requires_exact = selective or tail_positive
    if requires_exact and not exact_probe:
        raise Rejected('shared_weights_cannot_isolate_stream' if selective else 'shared_weight_tail_not_zero')
    if 'commercial' in linked:
        if tail_positive:
            raise Rejected('commercial_has_no_exact_schedule')
        s['receipt_weights'] = ['0'] * 3 + shared[:-3]
    elif not requires_exact:
        s['receipt_weights'] = ['0'] * 3 + shared[:-3]

    if requires_exact and 'general_sale' in active:
        general = active['general_sale']
        allocation = general['allocations']
        if 'general_sale' in linked:
            allocation = [0] * 3 + allocation[:-3]
        kwargs['general_sale_schedule'] = (general['economic_total'], allocation)
    return request, kwargs


def execute(request, kwargs):
    if not kwargs:
        return session.calculate(request, session.binding(request))
    # Production X1 cannot bind these overrides. Apply its preflight independently here.
    assert finance_input.reason(request) is None
    raw = finance_input.model_request(request)
    exact = dict(**kwargs, construction_total=request.get('p33_construction_total'))
    return dev1_model.calculate(raw, dev1_model.binding(raw, **exact), **exact)


def actual(result):
    assert result['status'] == 'calculated', result
    assert not result['actual_project_verified'] and not result['product_contract_approved']
    request = result['input_snapshot']
    view = dict(result=result, request=request)
    summary = comparison.summary_values(view)
    summary.update(
        direct_construction=next(line['economic_total'] for line in result['lines'] if line['id'] == 'construction'),
        first_shortfall_month=risk.first_shortfall(view), closing_debt=result['closing_debt'],
        maturity_unpaid_months=[row['month'] for row in result['periods'] if row['maturity_unpaid']],
    )
    return dict(metrics=summary,
                rows=[{k: row[k] for k in oracle.MONTHLY} for row in result['periods']],
                lines={line['id']: {k: line[k] for k in ('side', 'economic_total', 'cash_total', 'allocations')}
                       for line in result['lines']})


def verify_case(case, detail):
    original = deepcopy(case.request)
    baseline = execute(original, {'general_sale_schedule': case.exact} if case.exact else {})
    base = actual(baseline)
    delay_rejection = {
        'no_sales': 'no_eligible_sales_cash',
        'mixed_residential_link_only': 'shared_weights_cannot_isolate_stream',
        'mixed_commercial_link_only': 'shared_weights_cannot_isolate_stream',
        'unknown_sale_start': 'sale_start_or_link_unverified',
        'overflow_mixed': 'receipt_horizon_overflow',
        'existing_deferred_exact': 'preexisting_deferred_calendar_unavailable',
        'positive_tail_weight_rounds_to_zero': 'shared_weight_tail_not_zero',
        'calendar_upper_limit': 'calendar_overflow',
        'gocheok_rv3_partial': 'receipt_horizon_overflow',
        'gocheok_p33_native': 'receipt_horizon_overflow',
        'sindang_p33_native': 'receipt_horizon_overflow',
    }.get(case.name)
    rate_rejection = case.name in ('rate_precision_digits', 'rate_precision_exponent')
    report = dict(source=case.source, input_hash=hash_data(original),
                  source_sha256=sha256((ROOT / case.source).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
                  basis='explicit_total' if original.get('p33_construction_total') else 'area_rate',
                  linked=case.linked, derived_horizon=case.derived_horizon, arms={})
    for name, (cost, delay) in ARMS.items():
        try:
            expected = oracle.expected(original, case.area, case.linked, cost, delay, case.exact)
        except (ValueError, OverflowError):
            assert case.name == 'calendar_upper_limit' and delay
            expected = None
        expected_rejection = ('rate_precision_unrepresentable' if cost and rate_rejection
                              else delay_rejection if delay else None)
        out = dict(expected_rejection=expected_rejection, expected=expected and expected['metrics'], actual=None, state=None)
        if expected:
            out['deferred'] = {key: value for key, value in expected['deferred'].items() if value}
        report['arms'][name] = out
        detail[f'{case.name}/{name}'] = dict(expected=expected, actual=None)
        try:
            updated, kwargs = transform(case, baseline, cost=cost, delay=delay)
            result = execute(updated, kwargs)
        except Rejected as error:
            assert str(error) == expected_rejection, (case.name, name, str(error))
            out.update(state='rejected', reason=str(error))
            if str(error) in ('shared_weights_cannot_isolate_stream', 'shared_weight_tail_not_zero'):
                updated, kwargs = transform(case, baseline, cost=cost, delay=delay, exact_probe=True)
                result = execute(updated, kwargs)
                observed = actual(result)
                assert observed == {k: expected[k] for k in observed}
                raw = finance_input.model_request(updated)
                raw_without_override = dev1_model.binding(raw, construction_total=updated.get('p33_construction_total'))
                assert raw_without_override['input_hash'] != result['binding']['input_hash']
                out['dev1_only_probe'] = dict(metrics=observed['metrics'], input_hash=result['binding']['input_hash'])
                detail[f'{case.name}/{name}']['dev1_only_probe'] = observed
            continue
        assert expected_rejection is None, (case.name, name)
        assert expected is not None and not any(expected['deferred'].values())
        observed = actual(result)
        assert observed == {k: expected[k] for k in observed}, (case.name, name, observed['metrics'], expected['metrics'])
        assert updated['plan'] == original['plan'] and updated['finance'] == original['finance']
        assert updated['semantic_scope'] == original['semantic_scope']
        assert updated['budget']['costs'] == original['budget']['costs']
        assert updated['budget']['revenues'] == original['budget']['revenues']
        assert updated['scenario']['price_rows'] == original['scenario']['price_rows']
        assert updated['scenario']['periods'] == original['scenario']['periods']
        assert updated['scenario']['payment_weights'] == original['scenario']['payment_weights']
        assert result['binding']['quantity_hash'] == baseline['binding']['quantity_hash']
        for key, evidence in updated['budget']['base_evidence'].items():
            for field in ('source_ref', 'as_of', 'vat_basis'):
                assert evidence[field] == original['budget']['base_evidence'][key][field]
            if evidence != original['budget']['base_evidence'][key]:
                assert evidence['status'] == 'assumed'
        if cost and updated.get('p33_construction_total'):
            source = original['p33_construction_total']
            stressed = updated['p33_construction_total']
            assert stressed['status'] == 'assumed'
            assert (stressed['source_ref'], stressed['as_of']) == (source['source_ref'], source['as_of'])
        if not kwargs and updated != original:
            stale = session.calculate(updated, baseline['binding'])
            assert stale['status'] == 'stale' and stale['economics'] is stale['periods'] is None
        assert observed['metrics']['finance_cost'] == base['metrics']['finance_cost']
        assert observed['metrics']['peak_debt_before_repayment'] == base['metrics']['peak_debt_before_repayment']
        out.update(state='dev1_exact_control' if kwargs else 'x1_calculated', actual=observed['metrics'],
                   monthly_sha256=hash_data(observed['rows']), lines_sha256=hash_data(observed['lines']),
                   binding=result['binding'])
        detail[f'{case.name}/{name}']['actual'] = observed
    assert original == case.request
    return report
