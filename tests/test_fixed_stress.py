from copy import deepcopy
import importlib

import pytest
from tests.test_bf1_rebinding import server

from services.x1_consumer.fixed_stress import run
from services.x1_consumer.finance_input import convert_legacy_request, fixture_scope
from services.x1_consumer.session import binding, calculate

cases = importlib.import_module('experiments.finance-combined-stress.cases')
oracle = importlib.import_module('experiments.finance-combined-stress.oracle')


def explicit_case(raw, interests=(0, 3, 2, 0, 0, 0)):
    req = convert_legacy_request(raw)
    req['finance']['loan']['interest_mode'] = 'explicit_schedule'
    for row, amt in zip(req['finance']['schedule'], interests):
        row['interest_paid'] = dict(
            value=int(amt), status='assumed', unit='KRW',
            as_of=req['finance']['opening_balance_date'], note='Explicit synthetic interest')
    return req


def view():
    request = explicit_case(cases.synthetic())
    request['semantic_scope'] = fixture_scope(request)
    result = calculate(request, binding(request))
    return dict(request=request, result=result)


def terms():
    return dict(version='fixed-stress-1', sales_start={'general_sale': '2026-11'},
                streams=['general_sale'], other_revenues_unaffected=True, financing_fixed=True)


def oracle_request(req):
    copy = deepcopy(req)
    copy['scenario']['commercial_price_krw_m2'] = '0'
    for row in copy['finance']['schedule']:
        row.setdefault('equity_distribution', {'value': 0})
    return copy


def expected_explicit(req, area, linked, cost, delay):
    out = oracle.expected(oracle_request(req), area, linked, cost, delay)
    opening_cash = req['finance']['opening_cash']['value']
    cash = opening_cash
    cumulative = 0
    rows = []
    for row in out['rows']:
        project_cf = row['receipts'] - row['payments']
        cumulative += project_cf
        financing_cf = -row['interest_paid'] - row['fees_paid']
        closing = cash + project_cf + financing_cf
        rows.append({
            'month': row['month'],
            'opening_cash': cash,
            'receipts': row['receipts'],
            'payments': row['payments'],
            'project_cf': project_cf,
            'cumulative_project_cf': cumulative,
            'financing_cf': financing_cf,
            'closing_cash': closing,
            'cash_deficit': max(0, -closing),
            'interest_paid': row['interest_paid'],
            'fees_paid': row['fees_paid'],
        })
        cash = closing
    shortfalls = [(i, -r['cumulative_project_cf'], r['month']) for i, r in enumerate(rows) if r['cumulative_project_cf'] < 0]
    first_short = next((r['month'] for r in rows if r['cash_deficit'] > 0), None)
    metrics = dict(out['metrics'])
    for dropped in ('project_profit', 'peak_debt_before_repayment', 'closing_debt', 'maturity_unpaid_months'):
        metrics.pop(dropped, None)
    metrics.update(
        closing_cash=cash,
        maximum_cash_deficit=max(r['cash_deficit'] for r in rows),
        first_shortfall_month=first_short,
        pre_financing_max_cash_shortfall=max((amt for _, amt, _ in shortfalls), default=0),
        pre_financing_first_shortfall_month=shortfalls[0][2] if shortfalls else None,
        pre_financing_max_shortfall_month=max(shortfalls, key=lambda item: (item[1], -item[0]))[2] if shortfalls else None,
    )
    return dict(metrics=metrics, rows=rows, lines=out['lines'])


@pytest.mark.parametrize('cost,delay', [(False, False), (True, False), (False, True), (True, True)])
def test_four_scenarios_against_independent_oracle(cost, delay):
    baseline = view()
    original = deepcopy(baseline)
    reply = run(baseline, terms(), cost, delay)
    expected = expected_explicit(baseline['request'], '29000', ('general_sale',), cost, delay)
    assert reply['state'] == 'calculated'
    for key, value in expected['metrics'].items():
        assert reply['stress'][key] == value
    assert reply['stress']['scoped_margin_after_finance'] == reply['stress']['revenue'] - reply['stress']['cost_before_finance'] - reply['stress']['finance_cost']
    assert reply['monthly']['stress'] == expected['rows']
    assert reply['streams']['stress'] == {k: v for k, v in expected['lines'].items() if k != 'commercial'}
    assert baseline == original


def test_overflow_reports_amounts_and_months():
    baseline = view()
    baseline['request'] = explicit_case(cases.synthetic(tail=False), (0, 3, 2))
    baseline['request']['semantic_scope'] = fixture_scope(baseline['request'])
    baseline['result'] = calculate(baseline['request'], binding(baseline['request']))
    response = run(baseline, terms())
    assert response['reason'] == 'receipt_horizon_overflow'
    assert {'stream': 'general_sale', 'month': '2027-04', 'amount': '600'} in response['overflow']


def test_independent_stream_and_unconfirmed_finance_rejected():
    with pytest.raises(ValueError, match='stress_confirmation_required'):
        run(view(), dict(terms(), streams=['commercial'], sales_start={'commercial': '2026-11'}))
    with pytest.raises(ValueError, match='stress_confirmation_required'):
        run(view(), dict(terms(), other_revenues_unaffected=False))
    with pytest.raises(ValueError, match='stress_dependencies_unconfirmed'):
        run(view(), dict(terms(), financing_fixed=False))
    omitted = dict(terms())
    omitted.pop('other_revenues_unaffected')
    assert run(view(), omitted)['state'] == 'calculated'

def test_http_binding_and_stale_run(server):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionStore
    from tests.test_bf1_rebinding import call
    from tests.test_bf1_rebinding import call, command, session_path

    def factory(_):
        template = build_pipeline()
        request = explicit_case(cases.synthetic())
        request['scenario']['price_rows'][0]['price_krw'] = 100000000000001
        request['semantic_scope'] = fixture_scope(request)
        instance = Pipeline(template.response, request, template.mapping, template.screening_service)
        instance.attach_screening(instance.revision, template.screening_input,
                                  template.rule_id, template.screening_mapping)
        assert instance.accept(Pipeline.execute(instance.begin(), instance.screening_service))
        return instance

    server.sessions = SessionStore(factory)
    session = server.sessions.create()
    path = f"/api/x1/sessions/{session['session_id']}"
    baseline = call(server, path + '/risk/baseline')
    reply = call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': terms(), 'operation_id': 'stress-1'})
    assert reply['result']['state'] == 'calculated'
    assert reply['result']['stress']['revenue'] == '10000000000000100'
    assert isinstance(reply['result']['monthly']['stress'][0]['receipts'], str)
    assert isinstance(reply['result']['streams']['stress']['general_sale']['economic_total'], str)
    assert call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': terms(), 'operation_id': 'stress-1'}) == reply
    assert call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': dict(terms(), financing_fixed=False), 'operation_id': 'stress-1'}, status=409) == 'operation_id_conflict'
    assert server.sessions.get(session['session_id']) == session
    command(server, session, 'edit', request=session['view']['request'])
    assert call(server, path + '/fixed-stress', {'baseline': baseline, 'terms': terms(), 'operation_id': 'stress-1'}, status=409) == 'risk_baseline_changed'

def test_operation_retry_conflict_and_baseline_change():
    from threading import Event, Thread
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionError, SessionStore
    import services.x1_consumer.fixed_stress as stress

    store = SessionStore(build_pipeline)
    session = store.create()
    ref = store.risk_baseline(session['session_id'])
    entered, release = Event(), Event()
    original_run = stress.run

    def delayed(*args):
        entered.set()
        assert release.wait(5)
        return original_run(*args)

    stress.run = delayed
    errors = []
    def worker():
        try:
            store.run_fixed_stress(ref, 'operation', terms())
        except SessionError as error:
            errors.append(error.code)
    try:
        thread = Thread(target=worker)
        thread.start()
        assert entered.wait(5)
        assert store.run_fixed_stress(ref, 'operation', terms())['result']['state'] == 'calculating'
        with pytest.raises(SessionError, match='operation_id_conflict'):
            store.run_fixed_stress(ref, 'operation', dict(terms(), financing_fixed=False))
        store.command(session['session_id'], dict(operation='edit', operation_id='edit',
                      revision=session['view']['revision'], request=session['view']['request']))
        release.set()
        thread.join(5)
        assert not thread.is_alive()
        assert errors == ['risk_baseline_changed']
        with pytest.raises(SessionError, match='risk_baseline_changed'):
            store.run_fixed_stress(ref, 'operation', terms())
    finally:
        release.set()
        stress.run = original_run


def test_complete_baseline_ledger_and_partial_coverage():
    baseline = view()
    reply = run(baseline, terms())
    expected = expected_explicit(baseline['request'], '29000', ('general_sale',), False, False)
    assert reply['monthly']['baseline'] == expected['rows']
    assert reply['streams']['baseline'] == {k: v for k, v in expected['lines'].items() if k != 'commercial'}
    assert 'project_profit' not in reply['stress']
    assert reply['stress']['scoped_margin_after_finance'] == reply['stress']['revenue'] - reply['stress']['cost_before_finance'] - reply['stress']['finance_cost']


def test_precision_rejection_and_zero_sales():
    precision = view()
    precision['request']['scenario']['construction_rate_krw_m2'] = '0.12345678'
    precision['result'] = calculate(precision['request'], binding(precision['request']))
    with pytest.raises(ValueError, match='rate_precision_unrepresentable'):
        run(precision, terms())
    empty = view()
    empty['request'] = explicit_case(cases.synthetic(res=False, com=False))
    empty['request']['semantic_scope'] = fixture_scope(empty['request'])
    empty['result'] = calculate(empty['request'], binding(empty['request']))
    assert empty['result']['status'] == 'calculated'
    assert run(empty, {
        'version': 'fixed-stress-1', 'mode': 'cost_only',
        'construction_increase_percent': 10, 'receipt_delay_months': 0,
        'sales_start': {}, 'streams': [], 'financing_fixed': True,
    })['state'] == 'calculated'
    with pytest.raises(ValueError, match='no_eligible_sales_cash'):
        run(empty, terms())
    with pytest.raises(ValueError, match='no_eligible_sales_cash'):
        run(empty, dict(terms(), mode='delay_only', construction_increase_percent=0, receipt_delay_months=3))

def test_http_isolation_and_undo(server):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionStore
    from tests.test_bf1_rebinding import call, command, session_path

    server.sessions = SessionStore(build_pipeline)
    first, second = server.sessions.create(), server.sessions.create()
    ref = call(server, session_path(first) + '/risk/baseline')
    body = {'baseline': ref, 'terms': terms(), 'operation_id': 'one'}
    assert call(server, session_path(second) + '/fixed-stress', body, status=400) == 'invalid_stress_request'
    edited = command(server, first, 'edit', request=first['view']['request'])
    command(server, edited, 'undo')
    assert call(server, session_path(first) + '/fixed-stress', body, status=409) == 'risk_baseline_changed'


def test_failure_is_retryable_with_new_operation(monkeypatch):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionStore
    import services.x1_consumer.fixed_stress as stress

    store = SessionStore(build_pipeline)
    session = store.create()
    baseline = store.risk_baseline(session['session_id'])
    def fail(*args):
        raise RuntimeError('private details')
    monkeypatch.setattr(stress, 'run', fail)
    failed = store.run_fixed_stress(baseline, 'failed', terms())
    assert failed['result']['state'] == 'error'
    assert failed['result']['reason'] == 'calculation_failed'
    assert failed['result']['recovery']
    assert store.run_fixed_stress(baseline, 'failed', terms()) == failed
    monkeypatch.undo()
    retried = store.run_fixed_stress(baseline, 'retry', terms())
    assert retried['result']['state'] == 'not_calculable'
    assert retried['result']['reason'] == 'receipt_horizon_overflow'

def test_http_concurrent_retry_and_edit(server, monkeypatch):
    from threading import Event, Thread
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionStore
    from tests.test_bf1_rebinding import call, command, session_path
    import services.x1_consumer.fixed_stress as stress

    server.sessions = SessionStore(build_pipeline)
    session = server.sessions.create()
    path = session_path(session)
    baseline = call(server, path + '/risk/baseline')
    body = {'baseline': baseline, 'terms': terms(), 'operation_id': 'race'}
    entered, release = Event(), Event()
    original = stress.run
    def delayed(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)
    monkeypatch.setattr(stress, 'run', delayed)
    responses = []
    thread = Thread(target=lambda: responses.append(call(server, path + '/fixed-stress', body, status=409)))
    thread.start()
    try:
        assert entered.wait(5)
        assert call(server, path + '/fixed-stress', body)['result']['state'] == 'calculating'
        assert call(server, path + '/fixed-stress', dict(body, terms=dict(terms(), financing_fixed=False)),
                    status=409) == 'operation_id_conflict'
        command(server, session, 'edit', request=session['view']['request'])
    finally:
        release.set()
        thread.join(5)
    assert not thread.is_alive()
    assert responses == ['risk_baseline_changed']

@pytest.mark.parametrize('name', ['gocheok_p33_aligned_tail', 'sindang_p33_aligned_tail'])
def test_site_scenarios_match_independent_full_ledger(name):
    case = next(item for item in cases.all_cases() if item.name == name)
    base_oracle = oracle.expected(oracle_request(convert_legacy_request(case.request)), case.area, case.linked, False, False)
    interests = [row['interest_paid'] for row in base_oracle['rows']]
    req = explicit_case(case.request, interests)
    base = dict(request=req, result=calculate(req, binding(req)))
    assumptions = dict(version='fixed-stress-1', sales_start={'general_sale': req['scenario']['periods'][0]},
                       streams=['general_sale'], other_revenues_unaffected=True, financing_fixed=True)
    result = run(base, assumptions)
    expected = expected_explicit(req, case.area, case.linked, True, True)
    assert result['state'] == 'calculated'
    assert result['monthly']['stress'] == expected['rows']
    assert result['streams']['stress'] == {k: v for k, v in expected['lines'].items() if k != 'commercial'}
    for key, value in expected['metrics'].items():
        assert result['stress'][key] == value

def test_unknown_cash_cost_blocks_cost_stress_only_and_allows_delay():
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionStore

    def factory(_):
        template = build_pipeline()
        request = explicit_case(cases.synthetic())
        request['scenario']['construction_rate_krw_m2'] = None
        request['semantic_scope'] = fixture_scope(request)
        pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
        pipeline.attach_screening(pipeline.revision, template.screening_input, template.rule_id, template.screening_mapping)
        assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline
    store = SessionStore(factory)
    session = store.create()
    assert session['view']['result']['status'] == 'blocked_missing_inputs'
    baseline = store.risk_baseline(session['session_id'])
    combined = store.run_fixed_stress(baseline, 'missing-cost-combined', terms())['result']
    assert combined['state'] == 'not_calculable'
    assert combined['reason'] == 'combined_cost_shock_unavailable'
    delay_only = store.run_fixed_stress(baseline, 'missing-cost-delay', dict(
        terms(), mode='delay_only', construction_increase_percent=0, receipt_delay_months=3,
    ))['result']
    assert delay_only['state'] == 'calculated'
    assert delay_only['stress']['revenue'] is not None
    assert delay_only['stress']['direct_construction'] is None
    assert delay_only['metric_reasons']['direct_construction'] == 'missing_construction_cost'

def test_zero_direct_cost_and_calendar_year_boundary():
    baseline = view()
    baseline['request']['scenario']['construction_rate_krw_m2'] = '0'
    baseline['result'] = calculate(baseline['request'], binding(baseline['request']))
    result = run(baseline, terms())
    assert result['stress']['direct_construction'] == 0
    assert result['delta']['direct_construction'] == 0
    assert result['assumption_provenance']['shifted_sales_start']['general_sale'] == '2027-02'

def test_http_confirmed_failure_replay_and_success(server, monkeypatch):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionStore
    from tests.test_bf1_rebinding import call
    from tests.test_bf1_rebinding import call, session_path
    import services.x1_consumer.fixed_stress as stress

    def factory(_):
        template = build_pipeline()
        request = explicit_case(cases.synthetic())
        request['semantic_scope'] = fixture_scope(request)
        pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
        pipeline.attach_screening(pipeline.revision, template.screening_input, template.rule_id, template.screening_mapping)
        assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline

    server.sessions = SessionStore(factory)
    session = server.sessions.create()
    path = f"/api/x1/sessions/{session['session_id']}"
    baseline = call(server, path + '/risk/baseline')
    body = {'baseline': baseline, 'terms': terms(), 'operation_id': 'failed'}
    original = stress.run
    def fail(*args):
        raise RuntimeError('internal')
    monkeypatch.setattr(stress, 'run', fail)
    failed = call(server, path + '/fixed-stress', body)
    assert failed['result']['state'] == 'error'
    assert failed['result']['reason'] == 'calculation_failed'
    monkeypatch.setattr(stress, 'run', original)
    assert call(server, path + '/fixed-stress', body) == failed
    recovered = call(server, path + '/fixed-stress', dict(body, operation_id='recovered'))
    assert recovered['result']['state'] == 'calculated'
    assert recovered['result']['stress']['maximum_cash_deficit'] == '636'
    assert server.sessions.get(session['session_id']) == session


def test_generalized_stress_modes_and_gocheok_source_preservation(server):
    from services.source_geo.gocheok_notice import NOMINAL, UNITS, notice
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.fixed_stress import run as run_stress
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionStore
    from tests.test_bf1_rebinding import call

    sale = notice()
    assert sale['eligible_units'] == UNITS
    assert sale['nominal_krw'] == NOMINAL

    def factory(_):
        template = build_pipeline()
        request = explicit_case(cases.synthetic())
        request['semantic_scope'] = fixture_scope(request)
        pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
        pipeline.attach_screening(pipeline.revision, template.screening_input, template.rule_id, template.screening_mapping)
        assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline

    server.sessions = SessionStore(factory)
    session = server.sessions.create()
    path = f"/api/x1/sessions/{session['session_id']}"
    # Dedicated /sales-timing endpoint is removed (returns 404).
    call(server, path + '/sales-timing', {'event_version': 0, 'inputs': {}}, status=404)

    baseline = call(server, path + '/risk/baseline')
    view = server.sessions.get(session['session_id'])['view']
    legacy = run_stress(view, terms())

    # Generalized combined mode with default 10% and 3 months matches legacy output.
    combined_default = call(server, path + '/fixed-stress', {
        'baseline': baseline, 'operation_id': 'gen-default',
        'terms': dict(terms(), mode='combined', construction_increase_percent=10, receipt_delay_months=3),
    })['result']
    assert combined_default['state'] == 'calculated'
    assert combined_default['stress']['direct_construction'] == str(legacy['stress']['direct_construction'])
    assert combined_default['stress']['maximum_cash_deficit'] == str(legacy['stress']['maximum_cash_deficit'])

    # Cost-only mode: increases construction cost without shifting sales receipts.
    cost_only = call(server, path + '/fixed-stress', {
        'baseline': baseline, 'operation_id': 'gen-cost-only',
        'terms': {
            'version': 'fixed-stress-1', 'mode': 'cost_only',
            'construction_increase_percent': 20, 'receipt_delay_months': 0,
            'sales_start': {}, 'streams': [],
            'other_revenues_unaffected': True, 'financing_fixed': True,
        },
    })['result']
    assert cost_only['state'] == 'calculated'
    assert cost_only['stress']['revenue'] == cost_only['baseline']['revenue']
    assert cost_only['streams']['stress']['general_sale']['allocations'] == cost_only['streams']['baseline']['general_sale']['allocations']
    assert int(cost_only['stress']['direct_construction']) > int(cost_only['baseline']['direct_construction'])

    # Delay-only mode: shifts receipts while preserving total sales revenue and direct construction.
    delay_only = call(server, path + '/fixed-stress', {
        'baseline': baseline, 'operation_id': 'gen-delay-only',
        'terms': dict(terms(), mode='delay_only', construction_increase_percent=0, receipt_delay_months=2),
    })['result']
    assert delay_only['state'] == 'calculated'
    assert delay_only['stress']['direct_construction'] == delay_only['baseline']['direct_construction']
    assert delay_only['stress']['revenue'] == delay_only['baseline']['revenue']

    # Custom combined mode (e.g. 15% and 2 months) and overflow rejection.
    custom = call(server, path + '/fixed-stress', {
        'baseline': baseline, 'operation_id': 'gen-custom',
        'terms': dict(terms(), mode='combined', construction_increase_percent=15, receipt_delay_months=2),
    })['result']
    assert custom['state'] == 'calculated'
    assert int(custom['stress']['direct_construction']) > int(combined_default['stress']['direct_construction'])

    overflow = call(server, path + '/fixed-stress', {
        'baseline': baseline, 'operation_id': 'gen-overflow',
        'terms': dict(terms(), mode='delay_only', construction_increase_percent=0, receipt_delay_months=12),
    })['result']
    assert overflow['state'] == 'not_calculable'
    assert overflow['reason'] == 'receipt_horizon_overflow'

    # Invalid mode/parameter combinations are rejected explicitly.
    bad = call(server, path + '/fixed-stress', {
        'baseline': baseline, 'operation_id': 'gen-bad',
        'terms': dict(terms(), mode='cost_only', construction_increase_percent=10, receipt_delay_months=3),
    })['result']
    assert bad['state'] == 'not_calculable'
    assert bad['reason'] == 'stress_confirmation_required'


def _partial_store(mutator):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionStore

    def factory(_):
        template = build_pipeline()
        request = explicit_case(cases.synthetic())
        request['semantic_scope'] = fixture_scope(request)
        mutator(request)
        pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
        pipeline.attach_screening(pipeline.revision, template.screening_input, template.rule_id, template.screening_mapping)
        assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline

    return SessionStore(factory)


def test_partial_direct_construction_only_supports_cost_stress():
    def only_cost(req):
        req['scenario']['price_rows'][0]['price_krw'] = None
        req['scenario']['receipt_weights'] = None
        req['scenario']['payment_weights'] = None
        req['finance']['opening_cash'].update(value=None, status='unknown')
        req['finance']['loan']['annual_rate_bps'].update(value=None, status='unknown')
        req['finance']['schedule'] = None

    store = _partial_store(only_cost)
    session = store.create()
    assert session['view']['result']['status'] == 'blocked_missing_inputs'
    baseline = store.risk_baseline(session['session_id'])

    cost_only = store.run_fixed_stress(baseline, 'cost-only-no-finance', {
        'version': 'fixed-stress-1', 'mode': 'cost_only',
        'construction_increase_percent': 10, 'receipt_delay_months': 0,
        'sales_start': {}, 'streams': [], 'financing_fixed': False,
    })['result']
    assert cost_only['state'] == 'calculated'
    assert cost_only['baseline']['direct_construction'] == 580
    assert cost_only['stress']['direct_construction'] == 638
    assert cost_only['delta']['direct_construction'] == 58
    assert cost_only['stress']['cost_before_finance'] == 638
    assert cost_only['stress']['revenue'] is None
    assert cost_only['stress']['scoped_margin_before_finance'] is None
    assert cost_only['stress']['maximum_cash_deficit'] is None
    assert cost_only['stress']['pre_financing_max_cash_shortfall'] is None
    assert cost_only['metric_reasons']['revenue'] == 'missing_general_sale_revenue'
    assert cost_only['metric_reasons']['maximum_cash_deficit'] == 'missing_cash_flow_ledger_inputs'
    assert cost_only['metric_reasons']['first_shortfall_month'] == 'missing_cash_flow_ledger_inputs'
    assert 'direct_construction' not in cost_only['metric_reasons']

    # Complete baseline with shortfall preserves first_shortfall_month without missing reason.
    full = run(view(), {
        'version': 'fixed-stress-1', 'mode': 'cost_only',
        'construction_increase_percent': 10, 'receipt_delay_months': 0,
        'sales_start': {}, 'streams': [], 'financing_fixed': True,
    })
    assert full['stress']['first_shortfall_month'] == '2026-11'
    assert full['metric_reasons'] == {}

    combined = store.run_fixed_stress(baseline, 'combined-blocked', {
        'version': 'fixed-stress-1', 'mode': 'combined',
        'construction_increase_percent': 10, 'receipt_delay_months': 3,
        'sales_start': {'general_sale': '2026-11'}, 'streams': ['general_sale'],
        'financing_fixed': False,
    })['result']
    assert combined['state'] == 'not_calculable'
    assert combined['reason'] == 'combined_delay_shock_unavailable'


def test_partial_sales_and_schedules_support_delay_and_project_cf_without_financing():
    def missing_financing(req):
        req['finance']['opening_cash'].update(value=None, status='unknown')
        req['finance']['loan']['annual_rate_bps'].update(value=None, status='unknown')
        req['finance']['schedule'] = None

    store = _partial_store(missing_financing)
    session = store.create()
    assert session['view']['result']['status'] == 'blocked_missing_inputs'
    baseline = store.risk_baseline(session['session_id'])

    delay_only = store.run_fixed_stress(baseline, 'delay-no-finance', {
        'version': 'fixed-stress-1', 'mode': 'delay_only',
        'construction_increase_percent': 0, 'receipt_delay_months': 3,
        'sales_start': {'general_sale': '2026-11'}, 'streams': ['general_sale'],
        'financing_fixed': False,
    })['result']
    assert delay_only['state'] == 'calculated'
    assert delay_only['stress']['revenue'] == 1000
    assert delay_only['stress']['direct_construction'] == 580
    assert delay_only['stress']['scoped_margin_before_finance'] == 420
    assert delay_only['delta']['scoped_margin_before_finance'] == 0
    assert delay_only['stress']['pre_financing_max_cash_shortfall'] == 580
    assert delay_only['stress']['pre_financing_max_shortfall_month'] == '2027-01'
    assert delay_only['stress']['finance_cost'] is None
    assert delay_only['stress']['maximum_cash_deficit'] is None
    assert delay_only['monthly']['stress'][4]['receipts'] == delay_only['monthly']['baseline'][1]['receipts']
    assert delay_only['monthly']['stress'][4]['project_cf'] is not None
    assert delay_only['monthly']['stress'][4]['cumulative_project_cf'] is not None
    assert delay_only['monthly']['stress'][4]['closing_cash'] is None

    combined = store.run_fixed_stress(baseline, 'combined-no-finance', {
        'version': 'fixed-stress-1', 'mode': 'combined',
        'construction_increase_percent': 10, 'receipt_delay_months': 3,
        'sales_start': {'general_sale': '2026-11'}, 'streams': ['general_sale'],
        'financing_fixed': False,
    })['result']
    assert combined['state'] == 'calculated'
    assert combined['delta']['direct_construction'] == 58
    assert combined['delta']['scoped_margin_before_finance'] == -58
    assert combined['stress']['pre_financing_max_cash_shortfall'] == 638
    assert combined['stress']['maximum_cash_deficit'] is None
    assert combined['metric_reasons']['finance_cost'] == 'missing_financing_terms_or_schedule'


def test_opening_balance_rate_stress_reports_dependency_with_prefinancing():
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionStore

    def with_rate_dependency(_):
        template = build_pipeline()
        request = convert_legacy_request(cases.synthetic())
        request['semantic_scope'] = fixture_scope(request)
        pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
        pipeline.attach_screening(pipeline.revision, template.screening_input, template.rule_id, template.screening_mapping)
        assert pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
        return pipeline

    store = SessionStore(with_rate_dependency)
    session = store.create()
    res = session['view']['result']
    assert res['status'] == 'blocked_missing_inputs'
    assert res['reason'] == 'financing_cost_requires_debt_schedule'
    baseline = store.risk_baseline(session['session_id'])
    reply = store.run_fixed_stress(baseline, 'rate-dependency-stress', terms())['result']
    assert reply['state'] == 'calculated'
    assert reply['stress']['revenue'] == 1000
    assert reply['stress']['direct_construction'] == 638
    assert reply['stress']['pre_financing_max_cash_shortfall'] == 638
    assert reply['stress']['finance_cost'] is None
    assert reply['stress']['closing_cash'] is None
    assert reply['metric_reasons']['finance_cost'] == 'financing_cost_requires_debt_schedule'


def test_partial_invalid_semantic_violated_or_stale_baselines_remain_blocked():
    from services.x1_consumer.sessions import SessionError

    # Violated financing contract remains rejected even when scoped_metrics exist.
    violated_store = _partial_store(lambda req: req['finance']['loan'].update(interest_mode='bad'))
    violated_session = violated_store.create()
    violated_ref = violated_store.risk_baseline(violated_session['session_id'])
    assert violated_store.run_fixed_stress(violated_ref, 'violated', terms())['result']['reason'] == 'risk_baseline_not_calculable'

    # Semantic validation failure on construction blocks cost/combined stress,
    # while delay_only remains runnable when general_sale revenue and receipt schedules are valid.
    def semantic_err(req):
        req['finance']['opening_cash'].update(value=None, status='unknown')
        req['semantic_scope']['cost_finance']['construction']['includes_finance'] = True

    semantic_store = _partial_store(semantic_err)
    semantic_session = semantic_store.create()
    semantic_ref = semantic_store.risk_baseline(semantic_session['session_id'])
    assert semantic_store.run_fixed_stress(semantic_ref, 'semantic-err', terms())['result']['reason'] == 'risk_baseline_not_calculable'
    delay_reply = semantic_store.run_fixed_stress(
        semantic_ref,
        'semantic-delay-ok',
        {**terms(), 'mode': 'delay_only', 'construction_increase_percent': 0, 'receipt_delay_months': 1},
    )['result']
    assert delay_reply['state'] == 'calculated'
    assert delay_reply['stress']['revenue'] == 1000
    assert delay_reply['stress']['direct_construction'] is None
    assert 'construction' not in delay_reply['streams']['baseline']
    assert 'construction' not in delay_reply['streams']['stress']

    # Semantic validation failure on revenue blocks delay/combined stress,
    # while cost_only remains runnable when construction cost is valid.
    def rev_semantic_err(req):
        req['finance']['opening_cash'].update(value=None, status='unknown')
        req['semantic_scope']['revenue_kinds'] = {'unclassified_receipt': 'unknown'}

    rev_store = _partial_store(rev_semantic_err)
    rev_session = rev_store.create()
    assert rev_session['view']['result']['semantic_reason'] == 'refundability_unresolved'
    rev_ref = rev_store.risk_baseline(rev_session['session_id'])
    assert rev_store.run_fixed_stress(rev_ref, 'rev-combined-blocked', terms())['result']['reason'] == 'risk_baseline_not_calculable'
    assert rev_store.run_fixed_stress(
        rev_ref,
        'rev-delay-blocked',
        {**terms(), 'mode': 'delay_only', 'construction_increase_percent': 0, 'receipt_delay_months': 1},
    )['result']['reason'] == 'risk_baseline_not_calculable'
    cost_reply = rev_store.run_fixed_stress(
        rev_ref,
        'rev-cost-ok',
        {**terms(), 'mode': 'cost_only', 'construction_increase_percent': 10, 'receipt_delay_months': 0,
         'sales_start': {}, 'streams': []},
    )['result']
    assert cost_reply['state'] == 'calculated'
    assert cost_reply['stress']['direct_construction'] == 638
    assert cost_reply['stress']['revenue'] is None
    assert 'general_sale' not in cost_reply['streams']['baseline']
    assert 'general_sale' not in cost_reply['streams']['stress']

    # Stale baseline (after edit) remains rejected.
    stale_store = _partial_store(lambda req: req['finance']['opening_cash'].update(value=None, status='unknown'))
    stale_session = stale_store.create()
    stale_ref = stale_store.risk_baseline(stale_session['session_id'])
    stale_store.command(stale_session['session_id'], dict(
        operation='edit', operation_id='edit-1', revision=stale_session['view']['revision'],
        request=stale_session['view']['request'],
    ))
    with pytest.raises(SessionError, match='risk_baseline_changed'):
        stale_store.run_fixed_stress(stale_ref, 'stale-run', terms())
