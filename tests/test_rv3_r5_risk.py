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
    assert [{key: row.get(key, 0) if key == 'equity_distribution' else row[key] for key in expected[0]} for row in result['periods']] == expected
    assert totals(result['periods']) == totals(expected)
    for row in result['periods']:
        assert row['closing_cash'] == (
            row['opening_cash'] + row['receipts'] - row['payments'] + row['debt_draw']
            - row['principal_repayment'] - row['interest_paid'] - row['fees_paid']
            + row['equity_injection'] - row.get('equity_distribution', 0))
        assert row['closing_debt'] == row['opening_debt'] + row['debt_draw'] - row['principal_repayment']
    assert result['closing_cash'] == expected[-1]['closing_cash']
    assert result['closing_debt'] == expected[-1]['closing_debt']
    assert result['maximum_cash_deficit'] == totals(expected)['maximum_cash_deficit']
    assert result['economics']['scope'] == 'partial'
    assert result['economics'].get('project_profit') is None
    assert result['actual_project_verified'] is False
    assert result['quantity']['legal_status'] == 'needs_expert'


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
    expected = ledger(SALE, COST, bps)
    assert totals(expected) == dict(receipts=SALE, payments=COST, interest=interest,
                                    peak_principal=30_000_000_000, closing_debt=0, closing_cash=cash,
                                    maximum_cash_deficit=0, first_shortfall=None)
    raw = report(name + '_input')
    assert_ledger(report(name + '_result'), expected)
    with (R5 / 'reports' / f'{name}_monthly.csv').open(newline='', encoding='utf-8') as stream:
        assert [{key: row[key] for key in expected[0]} for row in csv.DictReader(stream)] == [
            {key: str(value) for key, value in row.items()} for row in expected]
    if bps == 700:
        changed = report('baseline_input')
        changed['scenario']['scenario_id'] = 'R5-hybrid-700'
        changed['finance']['loan']['annual_rate_bps']['value'] = 700
        assert raw == changed
    converted = convert_legacy_request(raw)
    expected_binding = binding(converted)
    actual = calculate(converted, expected_binding)
    assert_ledger(actual, expected)
    assert actual['binding'] == expected_binding


def test_real_02_raw_r5_requires_structured_scope():
    store, session = store_for(convert_legacy_request(report('baseline_input')))
    result = session['view']['result']
    assert result['reason'] == 'semantic_classification_required'
    assert result['economics'] is result['periods'] is None
    with pytest.raises(SessionError, match='risk_baseline_not_calculable'):
        store.risk_baseline(session['session_id'])
    save('raw_r5_blocked', result)


@pytest.mark.parametrize('axis,values,expected_inputs,terms', [
    ('interest_rate', [500, 700], [('finance', 'loan', 'annual_rate_bps', 'value')],
     [(SALE, COST, 500), (SALE, COST, 700)]),
    ('construction_cost', ['3300000'], [('scenario', 'construction_rate_krw_m2')],
     [(SALE, COST + 30_000_000_000, 500)]),
    ('sale_price', [1_053_470_000], [('scenario', 'price_rows', 0, 'price_krw')],
     [(SALE + 95_770_000, COST, 500)]),
])
def test_real_02_to_05_risk_ledgers(axis, values, expected_inputs, terms, monkeypatch):
    expected = [ledger(*term) for term in terms]
    raw = report('baseline_input')
    request = with_semantics(raw)
    assert {k: v for k, v in request.items() if k != 'semantic_scope'} == convert_legacy_request(raw)
    store, session = store_for(request)
    sid = session['session_id']
    assert session['view']['mapping_verified'] is False
    assert session['view']['legal_status'] == 'needs_expert'
    assert session['view']['claim_boundary']['legal_rule_active'] is False
    assert_ledger(session['view']['result'], ledger(SALE, COST, 500))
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
                                              'closing_cash', 'closing_debt', 'maximum_cash_deficit',
                                              'actual_project_verified')}
        | {'base_evidence': r['finance']['result']['input_snapshot']['budget']['base_evidence']}
        for r in replies]))
    for value, point, reply, rows in zip(values, group['points'], replies, expected):
        result = reply['finance']['result']
        assert point['state'] == 'calculated', point['reason']
        assert_ledger(result, rows)
        assert point['run']['binding'] == result['binding']
        for field in ('comparison_basis', 'mapping', 'source_snapshot', 'source_mode'):
            assert point['run'][field] == baseline['run'][field]
        original = baseline['run']['binding']
        changed = {key for key in original if original[key] != result['binding'][key]}
        assert changed == (set() if value == 500 else
                           {'input_hash'} if axis == 'interest_rate' else {'input_hash', 'scenario_hash'})
        updated = deepcopy(request)
        path, = expected_inputs
        target = updated
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        if axis == 'sale_price':
            # The changed price is the sole numerical edit. Its evidence must
            # explicitly describe the assumption while retaining the baseline source.
            actual_evidence = result['input_snapshot']['budget']['base_evidence']['general_sale']
            expected_evidence = updated['budget']['base_evidence']['general_sale']
            assert actual_evidence['status'] == 'assumed'
            assert 'baseline evidence only' in actual_evidence['note']
            expected_evidence.update(status='assumed', note=actual_evidence['note'])
        if axis == 'interest_rate' and value != 500:
            # Since ecdb3da a changed rate is labelled as the Risk scenario value; the
            # baseline evidence reference is dropped from that field (#354). The 500 control stays byte-identical.
            rate = updated['finance']['loan']['annual_rate_bps']
            rate.pop('source_ref', None)
            rate.update(status='assumed', note='Risk scenario value; baseline evidence remains unchanged.')
        assert result['input_snapshot'] == updated
        assert point['monthly_deficits'] == [{k: r[k] for k in ('month', 'cash_deficit')} for r in rows]
        assert point['metrics']['maximum_cash_deficit'] == dict(
            baseline=0, alternative=totals(rows)['maximum_cash_deficit'],
            delta=totals(rows)['maximum_cash_deficit'], reason=None)
        assert point['metrics']['first_shortfall_month'] == dict(baseline=None, alternative=totals(rows)['first_shortfall'])
        assert point['metrics']['first_shortfall_status'] == dict(
            baseline='no_shortfall',
            alternative='no_shortfall' if totals(rows)['first_shortfall'] is None else 'shortfall')
        assert 'project_profit' not in point['metrics']
        base_margin = SALE - COST - 4_875_000_000
        alt_margin = totals(rows)['receipts'] - totals(rows)['payments'] - totals(rows)['interest']
        assert point['metrics']['scoped_margin_after_finance'] == dict(
            baseline=base_margin, alternative=alt_margin, delta=alt_margin - base_margin, reason=None)
    assert store.get(sid) == session
    assert request == with_semantics(raw) and raw == report('baseline_input')
    if axis == 'interest_rate':
        base, high = map(totals, expected)
        assert high['interest'] - base['interest'] == 1_950_000_000
        assert high['closing_cash'] - base['closing_cash'] == -1_950_000_000


def test_real_05_hypothetical_price_retains_only_baseline_notice_provenance(monkeypatch):
    store, session = store_for()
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
    group = store.run_risk(baseline, 'replay', 'interest_rate', [500, 500])
    assert store.run_risk(baseline, 'replay', 'interest_rate', [500, 500]) == group
    assert group['points'][1]['reason'] == 'duplicate_point'
    assert group['points'][1]['metrics'] is None
    with pytest.raises(SessionError, match='operation_id_conflict'):
        store.run_risk(baseline, 'replay', 'interest_rate', [700])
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
        if ticket['finance']['request']['finance']['loan']['annual_rate_bps']['value'] == 700:
            started.set()
            assert release.wait(10)
        return execute(ticket, service)

    with patch.object(Pipeline, 'execute', side_effect=delayed), ThreadPoolExecutor() as worker:
        pending = worker.submit(store.run_risk, baseline, 'late', 'interest_rate', [700])
        try:
            assert started.wait(10)
            assert store.get_risk(baseline, 'late')['points'] is None
            command(store, session, 'calculate')
            new = store.risk_baseline(sid)
            current = store.run_risk(new, 'late', 'interest_rate', [500])
        finally:
            release.set()
        with pytest.raises(SessionError, match='risk_baseline_changed'):
            pending.result(timeout=10)
    assert store.get_risk(new, 'late') == current


@pytest.mark.parametrize('mode,reason', [
    ('opening_debt', None), ('loan_rate', None), ('cost', None),
    ('unsupported', 'finance_inclusive_cost_unsupported'),
])
def test_real_07_missing_is_not_zero(mode, reason):
    raw = with_semantics(report('unknown_input' if mode == 'opening_debt' else 'baseline_input'))
    if mode == 'loan_rate':
        raw['finance']['loan']['annual_rate_bps'] = None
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
    if mode == 'opening_debt':
        assert result['missing_inputs'] == report('unknown_result')['missing_inputs'] == ['opening_debt']
    assert session['view']['legal_status'] == 'needs_expert'
    assert result['actual_project_verified'] is False
    if mode == 'unsupported':
        with pytest.raises(SessionError, match='risk_baseline_not_calculable'):
            store.risk_baseline(session['session_id'])
    else:
        # Since aa2821f a missing-input Run with scoped metrics is a Risk baseline (as in
        # test_rs1_risk 'unknown' and test_fixed_stress). Missing values must still never
        # become zero: every metric that depends on them stays null with a reason (#354).
        absent = dict(baseline=None, alternative=None, delta=None, reason='missing_or_invalid_numeric_value')
        base, high = totals(ledger(SALE, COST, 500)), totals(ledger(SALE, COST, 700))
        baseline = store.risk_baseline(session['session_id'])
        cost, = (store.run_risk(baseline, 'price', 'sale_price', [957_700_000])['points'] if mode == 'cost'
                 else store.run_risk(baseline, 'cost', 'construction_cost', ['3300000'])['points'])
        rate, = store.run_risk(baseline, 'rate', 'interest_rate', [700])['points']
        for point in (cost, rate) if mode != 'loan_rate' else (cost,):
            assert point['state'] == 'calculated', point['reason']
            assert point['monthly_deficits'] == []
            assert point['metrics']['maximum_cash_deficit'] == absent
            assert 'project_profit' not in point['metrics']
            assert point['metrics']['first_shortfall_month'] == dict(baseline=None, alternative=None)
            # #354: the same nulls mean "not calculated", which the status field states explicitly.
            assert point['metrics']['first_shortfall_status'] == dict(
                baseline='not_calculated', alternative='not_calculated')
            assert point['metrics']['revenue'] == dict(baseline=SALE, alternative=SALE, delta=0, reason=None)
        if mode == 'cost':
            assert cost['metrics']['cost_before_finance'] == rate['metrics']['cost_before_finance'] == absent
            assert rate['metrics']['finance_cost'] == dict(baseline=base['interest'], alternative=high['interest'],
                                                            delta=high['interest'] - base['interest'], reason=None)
        else:
            assert cost['metrics']['cost_before_finance'] == dict(
                baseline=COST, alternative=COST + 30_000_000_000, delta=30_000_000_000, reason=None)
            assert cost['metrics']['finance_cost'] == absent
        if mode == 'opening_debt':
            assert cost['metrics']['peak_debt_before_repayment'] == rate['metrics']['peak_debt_before_repayment'] == absent
            assert rate['metrics']['finance_cost'] == absent
        if mode == 'loan_rate':
            assert cost['metrics']['peak_debt_before_repayment']['baseline'] == base['peak_principal']
            assert rate['state'] == 'not_calculable' and rate['reason'] == 'invalid_or_missing_point_input'
            assert rate['metrics'] is rate['monthly_deficits'] is None
    save('missing_' + mode, {k: result[k] for k in (
        'status', 'missing_inputs', 'economics', 'periods', 'actual_project_verified')} | {'reason': reason})


def test_real_07_explicit_zero_interest():
    expected = ledger(SALE, COST, 0)
    store, session = store_for()
    baseline = store.risk_baseline(session['session_id'])
    group = store.run_risk(baseline, 'zero', 'interest_rate', [None, 0])
    missing, zero = group['points']
    assert missing['reason'] == 'invalid_or_missing_point_input' and missing['metrics'] is None
    assert zero['state'] == 'calculated'
    assert 'project_profit' not in zero['metrics']
    assert zero['monthly_deficits'] == [{k: row[k] for k in ('month', 'cash_deficit')} for row in expected]


def test_real_08_http(server, monkeypatch):
    server.sessions, session = store_for()
    path = session_path(session)
    route = path + '/risk/'
    baseline = call(server, route + 'baseline')
    execute = Pipeline.execute

    def timed_out(ticket, service):
        if ticket['finance']['request']['finance']['loan']['annual_rate_bps']['value'] == 701:
            raise TimeoutError('RV3 injected point timeout')
        return execute(ticket, service)

    monkeypatch.setattr(Pipeline, 'execute', staticmethod(timed_out))
    ref = dict(baseline=baseline, operation_id='rv3-http')
    group = call(server, route + 'run', dict(ref, variable='interest_rate', values=[500, 700, 701], goal=None))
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
