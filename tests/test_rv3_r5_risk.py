"""RV3 fixed Gocheok 4 validation through real DEV1, X1, RS1 and Review HTTP."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import csv
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pytest

from domain.finance.dev1_model import ContractError, binding, calculate
from services.review_ui.sources import inspect
from services.screening_adapter import ScreeningService
from services.x1_consumer.api import decimal_json
from services.x1_consumer.finance_input import convert_legacy_request
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionError, SessionStore
from tests.rv3_oracle import ledger, totals
from tests.test_bf1_rebinding import call, command as http_command, server, session_path

ROOT = Path(__file__).resolve().parents[1]
R5 = ROOT / 'tests/fixtures/rv3_r5'
R5_SERVICE = ROOT / 'services/review_ui/data/r5'
PDF = '69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6'
SALE = 584_993_500_000
COST = 300_000_000_000


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def report(name):
    return read((R5_SERVICE if name in ('baseline_input', 'baseline_binding') else R5 / 'reports') / f'{name}.json')


def save(name, value):
    if output := os.getenv('RV3_EVIDENCE'):
        path = Path(output)
        path.mkdir(parents=True, exist_ok=True)
        (path / f'{name}.json').write_text(
            json.dumps(value, default=decimal_json, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def with_semantics(raw):
    request = convert_legacy_request(raw)
    budget = request['budget']
    definitions = dict(construction=budget['base_evidence']['construction'])
    # Scenario-only declaration: construction is direct and finance is modeled separately.
    request['semantic_scope'] = dict(
        version='x1-finance-input-1', source_ref='R5 assumptions.json and R5 README (RV3 test declaration)',
        revenue_kinds={},
        cost_finance={name: dict(includes_finance=False, evidence_ref='R5 explicit scenario: ' + name,
                                 periods=request['scenario']['periods'][:], vat_basis=value['vat_basis'])
                      for name, value in definitions.items()})
    return request


def pipeline(request):
    source = inspect('recorded')['response']
    site, = source['records']
    assert site['fields']['site_name']['value'] == '고척4'
    plan = request['plan']
    mapping = dict(site_id=site['site_id'], site_version=site['version'], snapshot_id=source['snapshot_id'],
                   plan_site_id=plan['site_id'], basis='RV3 offline context only; official identity unverified')
    service = ScreeningService()
    payload = read(ROOT / 'services/screening_adapter/fixtures/gocheok4.json')[0]['input']
    instance = Pipeline(source, request, mapping, service)
    instance.attach_screening(instance.revision, payload, 'SC-03', dict(
        source_site_id=site['site_id'], source_site_version=site['version'],
        source_snapshot=source['snapshot_id'], plan_site_id=plan['site_id'], plan_version=plan['version'],
        screening_site_id=payload['site_id'], screening_site_version=payload['site_version'],
        screening_plan_version=payload['plan_version'], basis=mapping['basis']))
    assert instance.accept(Pipeline.execute(instance.begin(), service))
    return instance


def store_for(request=None):
    store = SessionStore(lambda _: pipeline(with_semantics(report('baseline_input')) if request is None else request))
    return store, store.create()


def command(store, session, operation, **fields):
    return store.command(session['session_id'], dict(
        operation=operation, operation_id=f"{operation}-{session['event_version']}",
        revision=session['view']['revision'], **fields))


def assert_ledger(result, expected):
    assert result['status'] == 'calculated'
    cash_keys = ('month', 'opening_cash', 'receipts', 'payments', 'interest_paid', 'fees_paid', 'closing_cash', 'cash_deficit')
    assert [{key: row[key] for key in cash_keys} for row in result['periods']] == [
        {key: row[key] for key in cash_keys} for row in expected]
    for row in result['periods']:
        assert row['closing_cash'] == (
            row['opening_cash'] + row['receipts'] - row['payments'] - row['interest_paid'] - row['fees_paid'])
        for removed in ('opening_debt', 'debt_draw', 'principal_repayment', 'closing_debt', 'equity_injection', 'equity_cf'):
            assert removed not in row
    assert result['closing_cash'] == expected[-1]['closing_cash']
    assert result['maximum_cash_deficit'] == max(r['cash_deficit'] for r in expected)
    assert result['economics']['scope'] == 'partial'
    assert result['economics'].get('project_profit') is None
    assert result['actual_project_verified'] is False
    assert result['quantity']['legal_status'] == 'needs_expert'


def _explicit_ledger_rows(sale, cost, bps):
    base_rows = ledger(sale, cost, bps)
    rows = []
    cash = base_rows[0]['opening_cash']
    for r in base_rows:
        closing = cash + r['receipts'] - r['payments'] - r['interest_paid'] - r['fees_paid']
        rows.append({
            **r,
            'opening_cash': cash,
            'project_cf': r['receipts'] - r['payments'],
            'financing_cf': -(r['interest_paid'] + r['fees_paid']),
            'closing_cash': closing,
            'cash_deficit': max(0, -closing),
        })
        cash = closing
    return rows


def _to_explicit(request, bps=500):
    updated = deepcopy(request)
    updated['finance']['loan']['interest_mode'] = 'explicit_schedule'
    base_rows = ledger(SALE, COST, bps)
    for row, ref in zip(updated['finance']['schedule'], base_rows):
        row['interest_paid'] = dict(
            value=int(ref['interest_paid']), status='assumed', unit='KRW',
            as_of=updated['finance']['opening_balance_date'], note='Explicit scenario schedule')
    return updated


def test_real_01_recognize_source():
    raw = report('baseline_input')
    crosswalk = report('crosswalk')
    rows = [r for r in crosswalk['rows'] if r['decision'] == 'verified_observed']
    dataset = ROOT / 'urban-renewal-data/data/gocheok4_dataset.json'
    source_data = read(dataset)
    observed = source_data['prices']
    snapshot = sha256(dataset.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
    model = raw['scenario']['price_rows']
    assert len({row['row_id'] for row in model}) == len(model) == len(rows) == len(observed) == 33
    assert len({(row['type_id'], row['floor']) for row in model}) == 33
    assert len({row['price_row_id'] for row in observed}) == 33
    for index, (source, entry, row) in enumerate(zip(observed, rows, model)):
        assert entry['value'] == source
        assert entry['source_path'] == f'$.prices[{index}]'
        assert entry['model_path'] == f'$.scenario.price_rows[{index}]'
        assert entry['snapshot_sha256'] == snapshot
        assert entry['raw_pdf_sha256'] == PDF
        assert entry['as_of'] == raw['plan']['reference_date'] == '2025-05-08'
        assert entry['site_id'] == raw['plan']['site_id'] == 'gocheok4'
        assert entry['confidence_class'] == source['status'] == 'observed'
        assert entry['unit'] == 'units; KRW/unit'
        assert (row['units'], row['price_krw'], row['type_id'], row['floor']) == (
            source['units'], source['unit_price_krw'], source['notice_type'], source['floor_group'])
    assert sum(row['units'] for row in model) == 576
    assert sum(row['units'] * row['price_krw'] for row in model) == SALE
    assert raw['scenario']['currency'] == 'KRW' and raw['plan']['area_unit'] == 'm2'
    assert raw['plan']['evidence_status'] == 'assumed'
    assert raw['budget']['base_evidence']['general_sale']['status'] == 'derived'
    assert PDF in raw['budget']['base_evidence']['general_sale']['source_ref']
    assert raw['budget']['base_evidence']['construction']['status'] == 'assumed'
    assert crosswalk['scenario_interpretation'] == 'scenario_only'
    assert crosswalk['actual_project'] == 'not_calculable'
    payment, = [r for r in crosswalk['rows'] if r.get('source_path') == '$.payment_rules']
    terms = source_data['payment_rules']
    assert payment['value'] == terms and payment['confidence_class'] == 'observed'
    assert payment['raw_pdf_sha256'] == PDF and payment['snapshot_sha256'] == snapshot
    assert terms['deposit_second']['rate_of_unit_price'] == '0.10'
    assert len(terms['installments']) == 6
    assert {item['rate_of_unit_price'] for item in terms['installments']} == {'0.10'}
    assert terms['balance']['rate_of_unit_price'] == '0.30'
    assert terms['actual_receipts'] is None and terms['balance']['scheduled_date'] is None
    assert report('official_pdf_check')['sha256'] == PDF


def test_real_01_invalid_joins_and_binding():
    spec = importlib.util.spec_from_file_location('rv3_r5_validator', R5 / 'validate.py')
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)
    validator.check_sources()
    for source, target in [('R3.market_median', 'scenario.price_rows'),
                           ('S04.tender_limit', 'finance.loan.limit'),
                           ('R3.parcel_sample', 'plan.areas.legal_site_area_m2')]:
        with pytest.raises(ValueError, match='invalid_source_to_model_join'):
            validator.eligible(source, target)
    raw = convert_legacy_request(report('baseline_input'))
    expected_binding = binding(raw)
    wrong = deepcopy(raw)
    wrong['scenario']['price_rows'].append(deepcopy(wrong['scenario']['price_rows'][0]))
    with pytest.raises((ValueError, ContractError), match='duplicate'):
        calculate(wrong, expected_binding)
    wrong = deepcopy(raw)
    wrong['plan']['area_unit'] = 'ft2'
    with pytest.raises(ValueError, match='area unit'):
        calculate(wrong, expected_binding)
    wrong = deepcopy(raw)
    wrong['scenario']['price_rows'][0]['units'] = 2
    with pytest.raises(ValueError, match='units mismatch'):
        calculate(wrong, expected_binding)
    wrong = deepcopy(raw)
    wrong['plan']['source_version'] = 'superseded'
    assert calculate(wrong, expected_binding)['status'] == 'stale'


def _flat(value, path=''):
    if isinstance(value, dict):
        return {k: v for key, item in value.items() for k, v in _flat(item, f'{path}.{key}').items()}
    if isinstance(value, list):
        return {k: v for index, item in enumerate(value) for k, v in _flat(item, f'{path}[{index}]').items()}
    return {path: value}


def test_real_01_active_c1_preserves_historical_quantities(tmp_path):
    """The active C1 runtime (pinned in active_runtime_sha256) keeps every 0442c66 output value (#354)."""
    import subprocess
    from domain.quantity import c1_engine
    blob = subprocess.run(['git', '-C', str(ROOT), 'show',
                           '0442c66851233c1e8ffe16c9a95d77825525616d:experiments/c1-quantity-validation/quantity.py'],
                          stdout=subprocess.PIPE, check=True).stdout
    (tmp_path / 'historical_c1.py').write_bytes(blob)
    spec = importlib.util.spec_from_file_location('historical_c1', tmp_path / 'historical_c1.py')
    historical = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(historical)
    fixtures = ROOT / 'tools/c1_validation/fixtures'
    r5 = report('baseline_input')
    plans = [('gocheok_notice', read(fixtures / 'gocheok_notice.json')['plan']), ('r5_baseline', r5['plan']),
             ('gocheok_permit', read(fixtures / 'gocheok_permit.json')['plan']),
             ('synthetic_a', read(fixtures / 'synthetic_a.json')['plan'])]
    for name, plan in plans:
        before, after = _flat(historical.calculate(deepcopy(plan))), _flat(c1_engine.calculate(deepcopy(plan)))
        assert {key: after.get(key, 'missing') for key in before} == before, name
        assert set(after) - set(before) <= {'.values.member_units', '.values.rental_units'}, name
    synthetic = read(fixtures / 'synthetic_a.json')
    for plan, scenario in ((r5['plan'], r5['scenario']), (synthetic['plan'], synthetic['scenario'])):
        assert historical.mock_finance(historical.calculate(deepcopy(plan)), deepcopy(scenario)) == \
            c1_engine.mock_finance(c1_engine.calculate(deepcopy(plan)), deepcopy(scenario))


@pytest.mark.parametrize('name,bps,interest,cash', [
    ('baseline', 500, 4_875_000_000, 280_118_500_000),
    ('rate_700bps', 700, 6_825_000_000, 278_168_500_000),
])
def test_real_02_03_archived_and_current_dev1(name, bps, interest, cash):
    expected = _explicit_ledger_rows(SALE, COST, bps)
    raw = report(name + '_input')
    if bps == 700:
        changed = report('baseline_input')
        changed['scenario']['scenario_id'] = 'R5-hybrid-700'
        changed['finance']['loan']['annual_rate_bps']['value'] = 700
        assert raw == changed
    # Unmodified legacy fixture in opening_balance_rate blocks post-financing cleanly with dependency reported.
    legacy = convert_legacy_request(raw)
    legacy_binding = binding(legacy)
    blocked = calculate(legacy, legacy_binding)
    assert blocked['status'] == 'blocked_missing_inputs'
    assert blocked['reason'] == 'financing_cost_requires_debt_schedule'
    assert blocked['financing_cost_dependency'] == 'opening_balance_rate_requires_removed_debt_schedule'
    assert blocked['pre_financing_summary']['maximum_cash_shortfall'] == 7_500_000_000

    # With explicit_schedule supplied, closing_cash matches opening_cash + operating_margin - finance_cost.
    converted = _to_explicit(legacy, bps=bps)
    expected_binding = binding(converted)
    actual = calculate(converted, expected_binding)
    assert_ledger(actual, expected)
    assert actual['binding'] == expected_binding
    assert actual['closing_cash'] == cash


def test_real_02_raw_r5_requires_structured_scope():
    store, session = store_for(_to_explicit(convert_legacy_request(report('baseline_input'))))
    result = session['view']['result']
    assert result['reason'] == 'semantic_classification_required'
    assert result['economics'] is result['periods'] is None
    with pytest.raises(SessionError, match='risk_baseline_not_calculable'):
        store.risk_baseline(session['session_id'])
    save('raw_r5_blocked', result)


@pytest.mark.parametrize('axis,values,expected_inputs,terms', [
    ('construction_cost', ['3300000'], [('scenario', 'construction_rate_krw_m2')],
     [(SALE, COST + 30_000_000_000, 500)]),
    ('sale_price', [1_053_470_000], [('scenario', 'price_rows', 0, 'price_krw')],
     [(SALE + 95_770_000, COST, 500)]),
])
def test_real_02_to_05_risk_ledgers(axis, values, expected_inputs, terms, monkeypatch):
    expected = [_explicit_ledger_rows(*term) for term in terms]
    base_expected = _explicit_ledger_rows(SALE, COST, 500)
    raw = report('baseline_input')
    request = _to_explicit(with_semantics(raw), bps=500)
    store, session = store_for(request)
    sid = session['session_id']
    assert session['view']['mapping_verified'] is False
    assert session['view']['legal_status'] == 'needs_expert'
    assert session['view']['claim_boundary']['legal_rule_active'] is False
    assert_ledger(session['view']['result'], base_expected)
    baseline = store.risk_baseline(sid)
    replies = []
    execute = Pipeline.execute

    def capture(ticket, service):
        reply = execute(ticket, service)
        replies.append(deepcopy(reply))
        return reply

    monkeypatch.setattr(Pipeline, 'execute', staticmethod(capture))
    group = store.run_risk(baseline, axis, axis, values)
    assert group['scope'] == 'scenario_only' and group['state'] == 'finished'
    assert len(replies) == len(group['points']) == len(expected)
    ids = {baseline['run_id'], *(p['run_id'] for p in group['points'])}
    assert len(ids) == len(values) + 1 and all(len(value) == 64 for value in ids)
    save(axis, dict(group=group, calculations=[
        {k: r['finance']['result'][k] for k in ('binding', 'status', 'economics', 'periods',
                                              'closing_cash', 'maximum_cash_deficit',
                                              'actual_project_verified')}
        | {'base_evidence': r['finance']['result']['input_snapshot']['budget']['base_evidence']}
        for r in replies]))
    base_deficit = max(r['cash_deficit'] for r in base_expected)
    base_shortfall = next((r['month'] for r in base_expected if r['cash_deficit'] > 0), None)
    for value, point, reply, rows in zip(values, group['points'], replies, expected):
        result = reply['finance']['result']
        assert point['state'] == 'calculated', point['reason']
        assert_ledger(result, rows)
        assert point['run']['binding'] == result['binding']
        for field in ('comparison_basis', 'mapping', 'source_snapshot', 'source_mode'):
            assert point['run'][field] == baseline['run'][field]
        original = baseline['run']['binding']
        changed = {key for key in original if original[key] != result['binding'][key]}
        assert changed == {'input_hash', 'scenario_hash'}
        updated = deepcopy(request)
        path, = expected_inputs
        target = updated
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        if axis == 'sale_price':
            actual_evidence = result['input_snapshot']['budget']['base_evidence']['general_sale']
            expected_evidence = updated['budget']['base_evidence']['general_sale']
            assert actual_evidence['status'] == 'assumed'
            assert 'baseline evidence only' in actual_evidence['note']
            expected_evidence.update(status='assumed', note=actual_evidence['note'])
        assert result['input_snapshot'] == updated
        assert point['monthly_deficits'] == [{k: r[k] for k in ('month', 'cash_deficit')} for r in rows]
        alt_deficit = max(r['cash_deficit'] for r in rows)
        alt_shortfall = next((r['month'] for r in rows if r['cash_deficit'] > 0), None)
        assert point['metrics']['maximum_cash_deficit'] == dict(
            baseline=base_deficit, alternative=alt_deficit,
            delta=alt_deficit - base_deficit, reason=None)
        assert point['metrics']['first_shortfall_month'] == dict(baseline=base_shortfall, alternative=alt_shortfall)
        assert point['metrics']['first_shortfall_status'] == dict(
            baseline='no_shortfall' if base_shortfall is None else 'shortfall',
            alternative='no_shortfall' if alt_shortfall is None else 'shortfall')
        assert 'project_profit' not in point['metrics']
        base_margin = SALE - COST - 4_875_000_000
        alt_margin = sum(r['receipts'] - r['payments'] - r['interest_paid'] - r['fees_paid'] for r in rows)
        assert point['metrics']['scoped_margin_after_finance'] == dict(
            baseline=base_margin, alternative=alt_margin, delta=alt_margin - base_margin, reason=None)
    assert store.get(sid) == session


def test_real_05_hypothetical_price_retains_only_baseline_notice_provenance(monkeypatch):
    store, session = store_for(_to_explicit(with_semantics(report('baseline_input'))))
    baseline = store.risk_baseline(session['session_id'])
    execute = Pipeline.execute
    captured = []

    def capture(ticket, service):
        reply = execute(ticket, service)
        captured.append(reply['finance']['result'])
        return reply

    monkeypatch.setattr(Pipeline, 'execute', staticmethod(capture))
    point, = store.run_risk(baseline, 'provenance', 'sale_price', [1_053_470_000])['points']
    if point['state'] != 'calculated':
        pytest.fail(f"Price point must calculate before checking provenance: {point['reason']}")
    result, = captured
    sale, = [line for line in result['lines'] if line['id'] == 'general_sale']
    original_evidence = session['view']['request']['budget']['base_evidence']['general_sale']
    assert original_evidence['status'] == 'derived'
    assert PDF in original_evidence['source_ref']
    assert sale['economic_total'] == SALE + 95_770_000
    provenance = sale['provenance']
    assert provenance['status'] == 'assumed'
    assert provenance['source_ref'] == original_evidence['source_ref']
    assert provenance['as_of'] == original_evidence['as_of']
    assert 'baseline evidence only' in provenance['note']
    assert 'first price row' in provenance['note']
    assert '957700000 to 1053470000 KRW/unit' in provenance['note']
    assert store.get(session['session_id']) == session


def test_real_05_whole_schedule_is_a_different_unsupported_operation():
    raw = report('baseline_input')
    rows = raw['scenario']['price_rows']
    assert rows[0]['units'] == 1
    assert sum(r['units'] * (r['price_krw'] // 10) for r in rows) == 58_499_350_000
    store, session = store_for()
    baseline = store.risk_baseline(session['session_id'])
    with pytest.raises(SessionError, match='invalid_risk_request'):
        store.run_risk(baseline, 'all-prices', 'sale_price_schedule', [10])
    with pytest.raises(SessionError, match='invalid_risk_request'):
        store.run_risk(baseline, 'vector', 'sale_price', [[r['price_krw'] * 11 // 10 for r in rows]])


def test_real_06_bindings_and_edit_undo():
    store, session = store_for()
    sid = session['session_id']
    baseline = store.risk_baseline(sid)
    group = store.run_risk(baseline, 'replay', 'sale_price', [957_700_000, 957_700_000])
    assert store.run_risk(baseline, 'replay', 'sale_price', [957_700_000, 957_700_000]) == group
    assert group['points'][1]['reason'] == 'duplicate_point'
    assert group['points'][1]['metrics'] is None
    with pytest.raises(SessionError, match='operation_id_conflict'):
        store.run_risk(baseline, 'replay', 'sale_price', [900_000_000])
    for path in [('session_id',), ('run_id',), ('run', 'source_snapshot'),
                 *(('run', 'binding', key) for key in
                   ('site_id', 'plan_id', 'scenario_id', 'source_version', 'model_version')),
                 *(('run', 'comparison_basis', key) for key in ('scope_note', 'periods', 'coverage')),
                 ('run', 'comparison_basis', 'base_definitions', 'construction')]:
        wrong = deepcopy(baseline)
        target = wrong
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = store.create()['session_id'] if path == ('session_id',) else 'different'
        with pytest.raises(SessionError, match='risk_baseline_changed'):
            store.get_risk(wrong, 'replay')
    changed = deepcopy(session['view']['request'])
    changed['finance']['loan']['annual_rate_bps']['value'] = 700
    edited = command(store, session, 'edit', request=changed)
    assert edited['view']['result'] is None
    with pytest.raises(SessionError, match='risk_baseline_changed'):
        store.get_risk(baseline, 'replay')
    undone = command(store, edited, 'undo')
    assert undone['view']['result'] is None
    assert undone['view']['request']['finance']['loan']['annual_rate_bps']['value'] == 500
    with pytest.raises(SessionError, match='risk_baseline_changed'):
        store.get_risk(baseline, 'replay')


def test_real_06_late_run_cannot_replace_newer_event():
    store, session = store_for()
    sid = session['session_id']
    baseline = store.risk_baseline(sid)
    started, release = Event(), Event()
    execute = Pipeline.execute

    def delayed(ticket, service):
        if ticket['finance']['request']['scenario']['price_rows'][0]['price_krw'] == 900_000_000:
            started.set()
            assert release.wait(10)
        return execute(ticket, service)

    with patch.object(Pipeline, 'execute', side_effect=delayed), ThreadPoolExecutor() as worker:
        pending = worker.submit(store.run_risk, baseline, 'late', 'sale_price', [900_000_000])
        try:
            assert started.wait(10)
            assert store.get_risk(baseline, 'late')['points'] is None
            command(store, session, 'calculate')
            new = store.risk_baseline(sid)
            current = store.run_risk(new, 'late', 'sale_price', [957_700_000])
        finally:
            release.set()
        with pytest.raises(SessionError, match='risk_baseline_changed'):
            pending.result(timeout=10)
    assert store.get_risk(new, 'late') == current


@pytest.mark.parametrize('mode,reason', [
    ('opening_cash', None), ('rate_dependency', 'financing_cost_requires_debt_schedule'), ('cost', None),
    ('unsupported', 'finance_inclusive_cost_unsupported'),
])
def test_real_07_missing_is_not_zero(mode, reason):
    raw = _to_explicit(with_semantics(report('baseline_input')))
    if mode == 'opening_cash':
        raw['finance']['opening_cash'].update(value=None, status='unknown')
    elif mode == 'rate_dependency':
        raw = with_semantics(report('baseline_input'))
    elif mode == 'cost':
        raw['scenario']['construction_rate_krw_m2'] = None
        raw['p33_construction_total'] = dict(value=None, unit='KRW', status='unknown', as_of='2025-05-08',
                                             note='Unknown construction cost fixture.')
    elif mode == 'unsupported':
        raw['semantic_scope']['cost_finance']['construction']['includes_finance'] = True
    store, session = store_for(raw)
    result = session['view']['result']
    assert result['status'] == 'blocked_missing_inputs'
    assert result['economics'] is result['periods'] is None
    assert result.get('reason') == reason
    assert result['missing_inputs']
    assert session['view']['legal_status'] == 'needs_expert'
    assert result['actual_project_verified'] is False
    if mode == 'unsupported':
        with pytest.raises(SessionError, match='risk_baseline_not_calculable'):
            store.risk_baseline(session['session_id'])
    else:
        absent = dict(baseline=None, alternative=None, delta=None, reason='missing_or_invalid_numeric_value')
        baseline = store.risk_baseline(session['session_id'])
        cost, = (store.run_risk(baseline, 'price', 'sale_price', [957_700_000])['points'] if mode == 'cost'
                 else store.run_risk(baseline, 'cost', 'construction_cost', ['3300000'])['points'])
        assert cost['state'] == 'calculated', cost['reason']
        assert cost['monthly_deficits'] == []
        assert cost['metrics']['maximum_cash_deficit'] == absent
        assert 'project_profit' not in cost['metrics']
        assert cost['metrics']['first_shortfall_month'] == dict(baseline=None, alternative=None)
        assert cost['metrics']['first_shortfall_status'] == dict(
            baseline='not_calculated', alternative='not_calculated')
        assert cost['metrics']['revenue'] == dict(baseline=SALE, alternative=SALE, delta=0, reason=None)
        if mode == 'cost':
            assert cost['metrics']['cost_before_finance'] == absent
        else:
            assert cost['metrics']['cost_before_finance'] == dict(
                baseline=COST, alternative=COST + 30_000_000_000, delta=30_000_000_000, reason=None)
            if mode == 'rate_dependency':
                assert cost['metrics']['finance_cost'] == absent
            else:
                assert cost['metrics']['finance_cost']['delta'] == 0
    save('missing_' + mode, {k: result[k] for k in (
        'status', 'missing_inputs', 'economics', 'periods', 'actual_project_verified')} | {'reason': reason})


def test_real_07_explicit_zero_interest():
    request = _to_explicit(with_semantics(report('baseline_input')), bps=0)
    store, session = store_for(request)
    baseline = store.risk_baseline(session['session_id'])
    group = store.run_risk(baseline, 'zero-cost', 'construction_cost', [None, '0'])
    missing, zero = group['points']
    assert missing['reason'] == 'invalid_or_missing_point_input' and missing['metrics'] is None
    assert zero['state'] == 'calculated'
    assert 'project_profit' not in zero['metrics']
    assert zero['metrics']['scoped_margin_after_finance']['alternative'] == 584_993_500_000 - 0 - 0


def test_real_08_http(server, monkeypatch):
    explicit = _to_explicit(with_semantics(report('baseline_input')))
    server.sessions, session = store_for(explicit)
    path = session_path(session)
    route = path + '/risk/'
    baseline = call(server, route + 'baseline')
    execute = Pipeline.execute

    def timed_out(ticket, service):
        if str(ticket['finance']['request']['scenario']['construction_rate_krw_m2']) == '3500000':
            raise TimeoutError('RV3 injected point timeout')
        return execute(ticket, service)

    monkeypatch.setattr(Pipeline, 'execute', staticmethod(timed_out))
    ref = dict(baseline=baseline, operation_id='rv3-http')
    group = call(server, route + 'run', dict(ref, variable='construction_cost', values=['3000000', '3300000', '3500000'], goal=None))
    assert group == call(server, route + 'result', ref)
    assert group['baseline'] == baseline and group['scope'] == 'scenario_only'
    assert baseline['run']['source_mode'] == 'recorded'
    assert baseline['run']['binding']['site_id'] == 'gocheok4'
    assert baseline['run']['comparison_basis']['coverage'] == 'partial'
    assert [p['state'] for p in group['points']] == ['calculated', 'calculated', 'error']
    assert all('project_profit' not in p['metrics'] for p in group['points'][:2])
    assert group['points'][2]['reason'] == 'calculation_timeout'
    assert group['points'][2]['metrics'] is group['points'][2]['monthly_deficits'] is None
    view = call(server, path)
    assert view['view']['request']['budget']['base_evidence']['general_sale']['status'] == 'derived'
    edited = http_command(server, view, 'edit', request=view['view']['request'])
    assert edited['view']['result'] is None
    stale = call(server, route + 'result', ref, status=409)
    assert stale == 'risk_baseline_changed'
    save('http', dict(group=group, stale_error=stale))



def test_real_08_standard_selection_has_no_r5_import(server):
    source = call(server, '/api/review/source?case=recorded')['response']
    site, = source['records']
    session = call(server, '/api/review/sessions', dict(
        source_case='recorded', source_snapshot=source['snapshot_id'], site_id=site['site_id'],
        use_fallback=False, confirm_assumptions=True), status=201)
    view = session['view']
    assert view['mode'] == 'recorded' and view['mapping_verified'] is False
    price_rows = view['request']['scenario']['price_rows']
    evidence = view['request']['budget']['base_evidence']['general_sale']
    # Since a145f6c a standard selection starts from unknown inputs instead of a synthetic
    # single-row assumption: no R5 rows and no assumed price are imported (#354).
    assert price_rows is None
    assert (evidence['status'], evidence['source_ref'], evidence['note']) == (
        'unknown', 'catalog-only', 'No model input supplied.')
    save('standard_selection', dict(price_rows=price_rows, general_sale_evidence=evidence,
                                    source_snapshot=view['snapshot_id'], source_mode=view['mode']))
