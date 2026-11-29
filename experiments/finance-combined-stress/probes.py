"""Bounded counterexamples and controls for proposed representations."""
from copy import deepcopy
from fractions import Fraction

from .cases import (NOTICE, P33_S10, RESIDENTIAL, Case, cover_tail, gocheok, read, sindang, synthetic)
from .oracle import expected, won
from .run import Rejected, actual, execute, transform
from domain.finance import dev1_model
from services.x1_consumer import comparison, finance_input, session
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionError, SessionStore
from tests.rv3_oracle import ledger
from tests.test_rv3_r5_risk import with_semantics
from reference import reference as p33_reference


def rejected(call, exception):
    try:
        call()
    except exception as error:
        return str(error)
    raise AssertionError('Expected rejection')


def source_and_funding():
    native = read(NOTICE)
    r5 = with_semantics(native)
    result = execute(r5, {})
    reference = ledger(584_993_500_000, 300_000_000_000, 500)
    assert all(all(row[k] == value for k, value in control.items())
               for row, control in zip(result['periods'], reference, strict=True))
    assert result['economics']['project_profit'] is None

    p33_months = {}
    for name, package in (('gocheok', gocheok()), ('sindang', sindang())):
        request = package['request']
        request['semantic_scope'] = finance_input.fixture_scope(request)
        if package['construction_total'] is not None:
            request['p33_construction_total'] = package['construction_total']
        observed = execute(request, {})
        control = p33_reference(name)
        assert observed['economics']['project_profit'] == control['project_profit']
        assert all(all(row[k] == value for k, value in fixed.items())
                   for row, fixed in zip(observed['periods'], control['rows'], strict=True))
        p33_months[name] = len(control['rows'])

    partial = read(P33_S10)
    missing = dev1_model.calculate(partial, dev1_model.binding(partial))
    assert missing['status'] == 'blocked_missing_inputs' and missing['periods'] is None

    for key, update, reason in (
        ('unknown_amount', lambda r: r['budget']['costs']['tax']['cash_total'].update(
            status='unknown', value=None), None),
        ('finance_inclusive', lambda r: r['semantic_scope']['cost_finance']['construction'].update(
            includes_finance=True), 'finance_inclusive_cost_unsupported'),
        ('refundable', lambda r: r['semantic_scope']['revenue_kinds'].update(
            member='refundable'), 'refundable_amount_unsupported'),
    ):
        request = deepcopy(r5) if key != 'refundable' else synthetic()
        if key == 'refundable':
            request['semantic_scope'] = finance_input.fixture_scope(request)
        update(request)
        blocked = execute(request, {})
        assert blocked['status'] == 'blocked_missing_inputs'
        assert blocked['periods'] is blocked['economics'] is None and blocked.get('reason') == reason

    invalid = synthetic()
    invalid['semantic_scope'] = finance_input.fixture_scope(invalid)
    invalid['finance']['schedule'][3]['debt_draw']['value'] = 1
    code = rejected(lambda: execute(invalid, {}), dev1_model.ContractError)
    assert code == 'draw_outside_loan_window'
    return dict(rv3_reference_months=len(reference), p33_reference_months=p33_months, sindang_raw_missing=missing['missing_inputs'],
                guards=['unknown_amount', 'finance_inclusive_cost_unsupported',
                        'refundable_amount_unsupported', code])


def scope_and_calendar():
    r = synthetic(com=False, tail=False)
    r['semantic_scope'] = finance_input.fixture_scope(r)
    before = execute(r, {})
    # A naive three-month pad changes the declared accounting horizon and leaves mismatched semantics.
    premature = cover_tail(deepcopy(r))
    blocked = execute(premature, {})
    assert blocked['reason'] == 'finance_cost_scope_unresolved'
    # Exact DEV1 schedules accept short in-horizon cash against the contracted total.
    deferred_probe = execute(r, {'general_sale_schedule': (1000, [0, 0, 0])})
    before_metrics, deferred_metrics = actual(before)['metrics'], actual(deferred_probe)['metrics']
    assert before_metrics['project_profit'] == deferred_metrics['project_profit']
    assert deferred_metrics['closing_cash'] == before_metrics['closing_cash'] - 1000

    # Clamping preserves total receipts while falsifying the due month.
    wrong = deepcopy(r)
    wrong['scenario']['receipt_weights'] = ['0', '0', '1']
    wrong_result = execute(wrong, {})
    assert [line['allocations'] for line in wrong_result['lines'] if line['id'] == 'general_sale'] == [[0, 0, 1000]]
    assert wrong_result['periods'][-1]['month'] < '2027-02'
    # Existing accrued/contracted versus in-horizon collected principal is already split.
    base_exact = (850, [100, 300, 380])
    split = actual(execute(r, {'general_sale_schedule': base_exact}))
    ordinary = actual(before)
    assert split['lines']['general_sale']['cash_total'] == 780
    assert ordinary['lines']['general_sale']['economic_total'] - split['lines']['general_sale']['economic_total'] == 150

    # DEV1 carries the same rate after maturity if debt is left outstanding.
    debt = deepcopy(r)
    debt['finance']['schedule'][-1]['principal_repayment']['value'] = 0
    baseline = actual(execute(debt, {}))['metrics']
    tail = cover_tail(deepcopy(debt))
    tail['semantic_scope'] = finance_input.fixture_scope(tail)
    extended = actual(execute(tail, {}))
    assert extended == {k: expected(tail, '29000', RESIDENTIAL, False, False)[k] for k in extended}
    assert extended['metrics']['finance_cost'] - baseline['finance_cost'] == 6
    assert len(extended['metrics']['maturity_unpaid_months']) == 4
    return dict(padding_without_new_scope=blocked['reason'],
                zero_in_horizon=dict(profit=deferred_metrics['project_profit'], cash_delta=-1000,
                                     actual_collected=0, amount_due_outside_window=1000),
                clamp_last_month={'2027-01': 1000},
                exact_existing=dict(potential_gross=1000, contracted=850, in_horizon=780, outside=70),
                assumed_tail_unpaid=dict(native_interest_and_fees=baseline['finance_cost'],
                                         extended_interest_and_fees=extended['metrics']['finance_cost']))


def commencement_control():
    request = synthetic(com=False)
    request['scenario']['receipt_weights'] = ['0', '0.3', '0.7', '0', '0', '0']
    request['semantic_scope'] = finance_input.fixture_scope(request)
    original = execute(request, {})
    case = Case('collection_in_arrears', request, '29000', RESIDENTIAL)
    transformed, kwargs = transform(case, original, cost=True, delay=True)
    result = actual(execute(transformed, kwargs))
    assert result == {k: expected(request, '29000', RESIDENTIAL, True, True)[k] for k in result}

    def first_receipt(result):
        months = request['scenario']['periods']
        amounts = actual(result)['lines']['general_sale']['allocations']
        return next(month for month, amount in zip(months, amounts, strict=True) if amount > 0)

    declared_start = '2026-11'
    assert first_receipt(original) == '2026-12'
    assert first_receipt(execute(transformed, kwargs)) == '2027-03'
    return dict(declared_start=declared_start, stressed_start='2027-02',
                first_collection='2026-12', stressed_first_collection='2027-03')


def precision_alternative():
    raw = synthetic(com=False)
    raw['plan'].update(construction_basis='explicit', construction_basis_area_m2='100000000')
    raw['scenario']['construction_rate_krw_m2'] = '0.12345678'
    raw['semantic_scope'] = finance_input.fixture_scope(raw)
    outcome = execute(raw, {})
    case = Case('precision', raw, '100000000', RESIDENTIAL)
    assert rejected(lambda: transform(case, outcome, cost=True, delay=False), Rejected) == 'rate_precision_unrepresentable'
    total = won(Fraction('0.12345678') * 100000000 * Fraction(11, 10))
    recoded = deepcopy(raw)
    recoded['scenario']['construction_rate_krw_m2'] = None
    recoded['p33_construction_total'] = dict(value=total, unit='KRW', status='assumed',
        note='Exact arithmetic representation probe only', as_of='2026-11-28')
    result = execute(recoded, {})
    fact = actual(result)
    assert fact == {k: expected(raw, '100000000', RESIDENTIAL, True, False)[k] for k in fact}
    construction = next(v for v in result['lines'] if v['id'] == 'construction')
    assert construction['provenance']['pricing_basis'] == 'explicit_document_total'
    assert comparison._pair_blocker(
        {'mapping': {'site_id': 'a', 'site_version': 1}, 'request': raw,
         'snapshot_id': 's', 'mode': 'mock', 'source': {'source_version': 'v'}},
        {'mapping': {'site_id': 'a', 'site_version': 1}, 'request': recoded,
         'snapshot_id': 's', 'mode': 'mock', 'source': {'source_version': 'v'}},
    ) == 'incompatible_definition_unit_or_horizon'
    test_zero = won(Fraction('0.49'))
    assert test_zero == 0 and won(Fraction('0.49') * Fraction(11, 10)) == 1
    conflict = deepcopy(recoded)
    conflict['scenario']['construction_rate_krw_m2'] = '1'
    assert rejected(lambda: session.binding(conflict), dev1_model.ContractError) == 'conflicting_construction_pricing_bases'
    return dict(fallback_amount=total, recoded_pricing_basis=construction['provenance']['pricing_basis'],
                comparison='incompatible_definition_unit_or_horizon', rate_rounding=[0, 1])


def exact_construction_schedule():
    request = synthetic(com=False)
    request['scenario']['construction_rate_krw_m2'] = None
    request['p33_construction_total'] = dict(
        value=5, unit='KRW', status='assumed', note='Exact construction schedule control',
        as_of='2026-11-28')
    request['semantic_scope'] = finance_input.fixture_scope(request)
    before = execute(request, {'construction_schedule': [3, 1, 1, 0, 0, 0]})
    case = Case('exact_construction', request, '29000', RESIDENTIAL)
    stressed, kwargs = transform(case, before, cost=True, delay=True)
    assert not kwargs
    weighted = execute(stressed, {})
    actual_exact = execute(stressed, {'construction_schedule': [3, 1, 2, 0, 0, 0]})
    # Explicit milestone scaling by cumulative amount keeps every won and date.
    payments = lambda result: actual(result)['lines']['construction']['allocations']
    assert payments(weighted) == [3, 2, 1, 0, 0, 0]
    assert payments(actual_exact) == [3, 1, 2, 0, 0, 0]
    assert sum(payments(weighted)) == sum(payments(actual_exact)) == 6
    assert weighted['periods'][1]['closing_cash'] + 1 == actual_exact['periods'][1]['closing_cash']
    too_short = rejected(lambda: execute(stressed, {'construction_schedule': [3, 1, 1, 0, 0, 0]}),
                         dev1_model.ContractError)
    assert too_short == 'invalid_construction_schedule'
    return dict(baseline_exact=payments(before), weighted_stress=payments(weighted),
                explicit_milestone_stress=payments(actual_exact), invalid_explicit_total=too_short)


def lifecycle():
    store = SessionStore(build_pipeline)
    origin = store.create('synthetic')
    pipeline = build_pipeline()
    base = pipeline.view()
    selected = synthetic()
    selected['semantic_scope'] = finance_input.fixture_scope(selected)

    def calculate(request, template=base):
        run = Pipeline(template['source'], request, template['mapping'], pipeline.screening_service)
        run.attach_screening(run.revision, template['screening_input'], pipeline.rule_id, template['screening_mapping'])
        assert run.accept(Pipeline.execute(run.begin(), run.screening_service))
        return run

    fixed = calculate(selected)
    case = Case('pipeline', selected, '29000', ('general_sale', 'commercial'))
    request, kwargs = transform(case, fixed.current, cost=True, delay=True)
    assert not kwargs
    alternative = calculate(request)
    valid = comparison.compare(fixed.view(), alternative.view())
    assert valid['state'] == 'comparable'
    assert valid['metrics']['project_profit']['delta'] == -58
    assert valid['identities'][0]['binding']['input_hash'] != valid['identities'][1]['binding']['input_hash']
    assert comparison.compare(base, fixed.view())['reason'] == 'incompatible_definition_unit_or_horizon'
    cross = deepcopy(alternative.view())
    cross['mapping']['site_id'] = 'another-site'
    assert comparison.compare(fixed.view(), cross)['state'] == 'not_comparable'
    ticket = alternative.begin()
    late = Pipeline.execute(ticket, alternative.screening_service)
    alternative.edit(alternative.revision, alternative.request)
    assert not alternative.accept(late)
    alternative.undo(alternative.revision)
    assert not alternative.accept(late)

    ref = store.risk_baseline(origin['session_id'])
    store.command(origin['session_id'], dict(operation='edit', operation_id='expire',
        revision=origin['view']['revision'], request=origin['view']['request']))
    assert rejected(lambda: store.run_risk(ref, 'stale', 'construction_cost', ['0.022']), SessionError) == 'risk_baseline_changed'
    return dict(same_scope=valid['state'], changed_profit=valid['metrics']['project_profit']['delta'],
                cross_site='not_comparable', horizon_mismatch='incompatible_definition_unit_or_horizon',
                late_after_edit_and_undo='rejected', rs1_obsolete_run='risk_baseline_changed')


def counterexamples():
    return dict(source_and_funding=source_and_funding(), scope_and_calendar=scope_and_calendar(),
                commencement_control=commencement_control(), precision_alternative=precision_alternative(),
                exact_construction_schedule=exact_construction_schedule(),
                lifecycle=lifecycle())
