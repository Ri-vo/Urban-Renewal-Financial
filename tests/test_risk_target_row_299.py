"""#299: Risk 분양가 민감도의 대상 가격 행을 명시적으로 고른다(없으면 첫 행)."""
from copy import deepcopy
from unittest.mock import patch

import pytest

from services.x1_consumer.api import build_pipeline
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionError, SessionStore
from tests.test_bf1_rebinding import call, server, session_path  # noqa: F401  (server is a fixture)

# 손계산 기준: S60 100세대를 같은 유형의 두 층으로 나눈다.
# 1층 40세대 × 1,000원, 2층 60세대 × 1,100원 → 일반분양 40,000 + 66,000 = 106,000원.
ROWS = [
    dict(row_id='S60-1F', type_id='S60', floor='1층', units=40, price_krw=1000),
    dict(row_id='S60-2F', type_id='S60', floor='2층', units=60, price_krw=1100),
]


def command(store, sid, operation, **fields):
    current = store.get(sid)
    return store.command(sid, dict(operation=operation, operation_id=str(current['event_version']),
                                  revision=current['view']['revision'], **fields))


def two_row_store():
    store = SessionStore(build_pipeline)
    original = store.create()
    sid = original['session_id']
    request = deepcopy(original['view']['request'])
    request['scenario']['price_rows'] = deepcopy(ROWS)
    edited = command(store, sid, 'edit', request=request)
    mapping = dict(original['view']['screening_mapping'], plan_version=edited['view']['request']['plan']['version'])
    command(store, sid, 'attach_screening', input=original['view']['screening_input'],
            rule_id=original['view']['rule_id'], mapping=mapping)
    finished = command(store, sid, 'calculate')
    assert finished['view']['result']['status'] == 'calculated'
    return store, sid


def captured_rows(store, baseline, operation, values, **options):
    seen = []
    execute = Pipeline.execute

    def capture(ticket, service):
        seen.append(deepcopy(ticket['finance']['request']['scenario']['price_rows']))
        return execute(ticket, service)

    with patch.object(Pipeline, 'execute', side_effect=capture):
        group = store.run_risk(baseline, operation, 'sale_price', values, **options)
    return group, seen


def test_selected_second_floor_row_changes_only_that_row():
    store, sid = two_row_store()
    before = store.get(sid)
    baseline = store.risk_baseline(sid)
    # 2층 −10%: 1,100 → 990. 일반분양 40×1,000 + 60×990 = 99,400(기준 106,000) → Δ −6,600.
    group, seen = captured_rows(store, baseline, 'floor-2', [990, 1100], row_id='S60-2F')
    changed, control = group['points']
    assert group['target_row'] == dict(row_id='S60-2F', type_id='S60', floor='2층', units=60)
    assert changed['state'] == control['state'] == 'calculated', (changed['reason'], control['reason'])
    assert changed['baseline_value'] == 1100
    assert seen[0] == [ROWS[0], dict(ROWS[1], price_krw=990)]
    assert seen[1] == ROWS
    assert 40 * 1000 + 60 * 990 == 99_400
    assert changed['metrics']['scoped_margin_after_finance']['delta'] == 99_400 - 106_000 == -6_600
    assert control['metrics']['scoped_margin_after_finance']['delta'] == 0
    assert changed['run']['comparison_basis'] == baseline['run']['comparison_basis']
    assert store.get(sid) == before


def test_without_row_id_the_first_row_stays_the_target():
    store, sid = two_row_store()
    baseline = store.risk_baseline(sid)
    # 1층 −10%: 1,000 → 900. 40×900 + 60×1,100 = 102,000 → Δ −4,000.
    group, seen = captured_rows(store, baseline, 'default', [900])
    point, = group['points']
    assert group['target_row'] == dict(row_id='S60-1F', type_id='S60', floor='1층', units=40)
    assert point['state'] == 'calculated' and point['baseline_value'] == 1000
    assert seen[0] == [dict(ROWS[0], price_krw=900), ROWS[1]]
    assert point['metrics']['scoped_margin_after_finance']['delta'] == 40 * 900 + 60 * 1100 - 106_000 == -4_000


def test_note_names_the_selected_row_type_and_floor():
    store, sid = two_row_store()
    baseline = store.risk_baseline(sid)
    notes = []
    execute = Pipeline.execute

    def capture(ticket, service):
        notes.append(ticket['finance']['request']['budget']['base_evidence']['general_sale']['note'])
        return execute(ticket, service)

    with patch.object(Pipeline, 'execute', side_effect=capture):
        store.run_risk(baseline, 'note', 'sale_price', [990], row_id='S60-2F')
    assert 'selected price row S60-2F changed from 1100 to 990 KRW/unit (type S60, floor 2층)' in notes[0]
    assert 'other rows are unchanged' in notes[0]


@pytest.mark.parametrize('rows,row_id', [
    (ROWS, 'missing-row'),
    ([dict(ROWS[0], units=None), ROWS[1]], 'S60-1F'),
    ([dict(ROWS[0], price_krw=None), ROWS[1]], 'S60-1F'),
])
def test_invalid_target_rows_are_refused_without_new_numbers(rows, row_id):
    store, sid = two_row_store()
    baseline = store.risk_baseline(sid)
    view = store.get(sid)['view']
    view['request']['scenario']['price_rows'] = deepcopy(rows)
    from services.x1_consumer.risk import prepare_baseline, run_point
    with patch.object(Pipeline, 'execute', side_effect=AssertionError('no fork may run')):
        point = run_point(view, None, 'sale_price', 900, 'r', baseline_context=prepare_baseline(store.get(sid)['view']),
                          row_id=row_id)
    assert point['state'] == 'not_calculable' and point['metrics'] is None and point['run'] is None
    assert point['reason'] in ('risk_target_row_unavailable', 'invalid_or_missing_point_input')
    group = store.run_risk(baseline, 'missing', 'sale_price', [900], row_id='missing-row')
    assert group['target_row'] is None
    assert [(p['state'], p['reason'], p['metrics']) for p in group['points']] == [
        ('not_calculable', 'risk_target_row_unavailable', None)]


def test_row_id_is_part_of_the_operation_and_limited_to_sale_price():
    store, sid = two_row_store()
    baseline = store.risk_baseline(sid)
    store.run_risk(baseline, 'op', 'sale_price', [990], row_id='S60-2F')
    with pytest.raises(SessionError) as conflict:
        store.run_risk(baseline, 'op', 'sale_price', [990], row_id='S60-1F')
    assert conflict.value.code == 'operation_id_conflict'
    for variable, row_id in (('construction_cost', 'S60-1F'), ('sale_price', ''), ('sale_price', 3)):
        with pytest.raises(SessionError) as invalid:
            store.run_risk(baseline, 'bad-' + variable, variable, [990], row_id=row_id)
        assert invalid.value.code == 'invalid_risk_request'
    other = store.run_risk(baseline, 'rate', 'interest_rate', [1200])
    assert other['target_row'] is None



def test_http_row_id_is_optional_on_run_and_refused_elsewhere(server):
    session = call(server, '/api/x1/sessions', {'case': 'synthetic'}, status=201)
    path = session_path(session) + '/risk/'
    from tests.test_bf1_rebinding import command as http_command
    http_command(server, session, 'calculate')
    baseline = call(server, path + 'baseline')
    request = dict(baseline=baseline, operation_id='row', variable='sale_price', values=[9], goal=None)
    legacy = call(server, path + 'run', request)
    assert legacy['row_id'] is None and legacy['target_row']['row_id'] == 'synthetic-S60'
    named = call(server, path + 'run', dict(request, operation_id='named', row_id='synthetic-S60'))
    assert named['row_id'] == 'synthetic-S60'
    assert named['points'][0]['metrics']['scoped_margin_after_finance'] == legacy['points'][0]['metrics']['scoped_margin_after_finance']
    assert call(server, path + 'run', dict(request, operation_id='rate', variable='interest_rate', values=[1200],
                                           row_id='synthetic-S60'), status=400) == 'invalid_risk_request'
    assert call(server, path + 'result', dict(baseline=baseline, operation_id='row', row_id='x'),
                status=400) == 'invalid_risk_request'


def test_default_note_is_byte_identical_to_the_earlier_first_row_note():
    store, sid = two_row_store()
    baseline = store.risk_baseline(sid)
    notes = []
    execute = Pipeline.execute

    def capture(ticket, service):
        notes.append(ticket['finance']['request']['budget']['base_evidence']['general_sale']['note'])
        return execute(ticket, service)

    with patch.object(Pipeline, 'execute', side_effect=capture):
        store.run_risk(baseline, 'legacy-note', 'sale_price', [900])
    assert notes[0] == (
        'scenario_only Risk assumption: first price row S60-1F changed from 1000 to 900 KRW/unit; '
        'the source_ref and as_of identify baseline evidence only, '
        'not an observed price for this alternative; other rows are unchanged.')
