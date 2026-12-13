"""Focused C+ regressions; model and executor calls are mocked."""
import pytest

from tests.test_bf1_rebinding import call, server

from services.ax import query, controller
from services.x1_consumer.sessions import SessionError


def plan(message):
    return dict(objective='review', conditions=[], queries=[
        dict(id='q1', query='공사비 비교', source_quotes=['공사비 비교'], condition_refs=[], depends_on=[]),
        dict(id='q2', query='레시피', source_quotes=['레시피'], condition_refs=[], depends_on=[]),
        dict(id='q3', query='위험', source_quotes=['위험'], condition_refs=[], depends_on=['q1']),
    ])


def route(qid, disposition, intent=''):
    return dict(query_id=qid, disposition=disposition, intent_json=intent, clarification='')


def test_repair_only_missing_route(monkeypatch):
    message = '공사비 비교 레시피 위험'
    calls = []
    def generate(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            return dict(routes=[route('q1', 'routable', '{"path":"comparables","purposes":["construction_cost"]}'),
                                route('q2', 'out_of_scope')])
        return dict(routes=[route('q3', 'routable', '{"path":"diagnose"}')])
    monkeypatch.setattr(query, 'generate_json', generate)
    routes = query.route_queries(message, query.validate_decomposition(plan(message), message),
                                 set(), float('inf'))
    assert len(calls) == 2
    assert routes['q2']['disposition'] == 'out_of_scope'
    assert routes['q3']['intent'] == {'path': 'diagnose'}


def test_cycle_and_unquoted_source_rejected():
    message = '공사비 비교 레시피 위험'
    p = plan(message)
    p['queries'][0]['depends_on'] = ['q3']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)
    p = plan(message)
    p['queries'][0]['source_quotes'] = ['not in original']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)


def test_fixed_condition_missing_rejected():
    q = dict(id='q1')
    c = dict(kind='fixed', field='sale_price')
    with pytest.raises(SessionError):
        query._validate_route(route('q1', 'routable', '{"path":"diagnose"}'), q, [c], '', set())


def test_independent_result_and_dependency_block(monkeypatch):
    message = '공사비 비교 레시피 위험'
    p = query.validate_decomposition(plan(message), message)
    monkeypatch.setattr(controller, 'decompose', lambda *_: p)
    monkeypatch.setattr(controller, 'route_queries', lambda *a, **kw: {
        'q1': dict(disposition='routable', intent={'path': 'comparables', 'purposes': ['construction_cost']}),
        'q2': dict(disposition='out_of_scope'),
        'q3': dict(disposition='routable', intent={'path': 'diagnose'}),
    })
    envelope = dict(session_id='s', event_version=1, view={})
    class Store:
        def ax_review_context(self, original, token):
            assert original == envelope and token is None

        def save_ax_review_context(self, original, previous, result):
            assert original == envelope and previous is None and result['token']

        def check_review_binding(self, original):
            assert original == envelope
    calls = []
    def execute(*args, **kwargs):
        calls.append(args[3])
        assert kwargs['from_message'] is True
        return dict(status='supported')
    result = controller.execute_composite(Store(), envelope, 'op', message, execute)
    assert calls == [{'path': 'comparables', 'purposes': ['construction_cost']}]
    assert [item['status'] for item in result['results']] == ['supported', 'out_of_scope', 'blocked']
    assert result['results'][2]['reason'] == 'dependency_binding_not_supported'


def test_explicit_cost_omission_rejected():
    q = dict(id='q1')
    c = dict(kind='explicit', field='construction_cost', quote='공사비 100억')
    with pytest.raises(SessionError):
        query._validate_route(route('q1', 'routable', '{"path":"diagnose"}'), q, [c], '', set())



def test_bound_structured_review_over_http(server):
    session = call(server, '/api/x1/sessions', {'case': 'synthetic'}, status=201)
    path = '/api/ax/sessions/' + session['session_id'] + '/execute'
    binding = dict(event_version=session['event_version'], revision=session['view']['revision'],
                   request_sequence=session['view']['request_sequence'])
    body = dict(operation_id='review-smoke', query_mode='composite', expected_review=binding,
                tasks=[dict(query='사업지 통합 사전검토', depends_on=[], intent=dict(path='review'))])
    result = call(server, path, body)
    assert result['binding']['session_id'] == session['session_id']
    assert result['context_ref']
    assert len(result['review']['report']['sections']) == 8
    assert call(server, path, dict(body, expected_review=dict(binding, event_version=99)), status=409) == 'risk_baseline_changed'


def test_explicit_sqm_price_is_not_a_fixed_value_and_rejects_another_amount():
    from services.ax.query import structured_route, validate_decomposition

    quote = '㎡당 공사비를 260만원으로 바꿨을 때'
    task = dict(id='q1', query=quote, source_quotes=[quote], condition_refs=['c1'], depends_on=[])
    condition = dict(id='c1', kind='fixed_value', field='construction_cost', quote=quote)
    data = validate_decomposition(dict(objective=quote, conditions=[condition], queries=[task]), quote)
    assert data['conditions'][0]['kind'] == 'explicit'
    for rate, expected in [('2600000', 'routable'), ('260000', 'failed')]:
        route = structured_route(dict(path='diagnose', construction_rate_krw_m2=rate), task,
                                 data['conditions'], quote, set())
        assert route['disposition'] == expected


def test_preliminary_binds_total_units_and_stated_area_to_the_existing_fields():
    from services.ax.query import structured_route

    conditions = [
        dict(kind='fixed', field='housing_units', quote='총세대수를 그대로 두고'),
        dict(kind='explicit', field='development_scale', quote='연면적 145000㎡'),
    ]
    for area, expected in [('145000', 'routable'), ('140000', 'failed')]:
        route = structured_route(dict(path='preliminary', fixed=['total_units'],
                                     conditions=dict(assumed_total_gfa_m2=area)),
                                 dict(id='q1'), conditions, '', set())
        assert route['disposition'] == expected


# E4-E6 use a small Snapshot fixture and mocked reference selection, without
# calling any source/Finance producer or real Gemini.
def document_fixture(rich=True):
    from services.data_adapter.service import digest
    view = dict(revision=2, request_sequence=3, snapshot_id='source', request={})
    envelope = dict(session_id='s', event_version=1, view=view)
    binding = dict(session_id='s', event_version=1, revision=2, request_sequence=3,
                   source_snapshot='source', input_hash=digest({}))
    sections = dict(
        development=dict(current_quantity=dict(values={'total_units': 870} if rich else {})),
        comparisons=dict(construction_cost=dict(evidence=dict(
            classification='supported_benchmark', unit_rate_p50_krw_m2='2600000',
            sample_n=15))) if rich else {},
        economics=dict(rows=[dict(metric='revenue', status='supported', value='123456789', unit='KRW')]
                       if rich else [dict(metric='revenue', status='unavailable', value=None, unit='KRW')]),
        legal=dict(current_advisory=dict(evidence=[dict(law_name='참고 법령', article_number='제10조')]))
              if rich else {},
        next_checks=[dict(field='construction_contract', reason='evidence_missing')],
        limitations=[])
    snapshot = dict(schema_version='ax-review-standard-1', scope='live_read_only_review',
                    binding=binding, sections=sections)
    snapshot['snapshot_hash'] = digest(snapshot)
    return envelope, dict(status='partial', snapshot=snapshot)


def mock_document_selection(message, *_args, **_kwargs):
    import json
    data = json.loads(message)['evidence']
    return dict(sections=[dict(group=group, items=[
        dict(ref=row['ref'], topic='산정 범위를 확인할 수 있습니까?',
             rationale='실제 적용 범위와 구분하여 설명하는 것이 적절한지 검토',
             follow_up='원천 자료의 적용 조건 대조', materials='사업계획 자료')
        for row in rows[:5]]) for group, rows in data.items()])


@pytest.mark.parametrize('kind', ['association_meeting', 'department_review', 'management_bid'])
@pytest.mark.parametrize('rich', [True, False])
def test_working_document_bound_draft(monkeypatch, kind, rich):
    from copy import deepcopy
    from services.ax import documents
    from services.ax.review import task_tables
    envelope, review = document_fixture(rich)
    original = deepcopy(review)
    monkeypatch.setattr(documents, 'generate_json', mock_document_selection)
    result = documents.document(envelope, review, 'op', dict(path='document', document_type=kind))
    assert result['status'] in ('supported', 'partial')
    draft = result['document']
    assert draft['draft'] and draft['snapshot_hash'] == review['snapshot']['snapshot_hash']
    assert len(task_tables(dict(result=result))) == 4
    rows = [row for table in draft['tables'] for row in table['rows']]
    assert any(row['kind'] == 'missing' and row['value'] is None for row in rows)
    assert any(row['value'] == 870 for row in rows) == rich
    assert any(row['value'] == '123456789' for row in rows) == rich
    assert review == original
    for row in rows:
        value = review['snapshot']
        for part in row['source_path'].strip('/').split('/'):
            value = value[int(part)] if isinstance(value, list) else value[part]


def test_document_invalid_reference_failure_and_missing_snapshot(monkeypatch):
    from copy import deepcopy
    from services.ax import documents
    envelope, review = document_fixture()
    intent = dict(path='document', document_type='department_review', departments=['design'])
    original = deepcopy(review)
    monkeypatch.setattr(documents, 'generate_json', lambda *a, **kw: dict(
        sections=[dict(group='design', items=[dict(ref='unverified', topic='확인', rationale='검토',
                                                      follow_up='대조', materials='계획서')])]))
    assert documents.document(envelope, review, 'op', intent)['reason'] == 'ax_invalid_document_reference'
    def fail(*a, **kw):
        raise SessionError('ax_gemini_failed', 502)
    monkeypatch.setattr(documents, 'generate_json', fail)
    assert documents.document(envelope, review, 'op', intent)['reason'] == 'ax_gemini_failed'
    assert documents.document(envelope, None, 'op', intent)['reason'] == 'eligible_review_snapshot_required'
    assert documents.document(dict(envelope, event_version=2), review, 'op', intent)['status'] == 'blocked'
    assert review == original


def test_document_structured_route_and_read_only_continuation(monkeypatch):
    from copy import deepcopy
    from services.ax import documents
    envelope, review = document_fixture()
    original = dict(token='a' * 32, review=review, candidate=None, results={}, routes={},
                    decomposition=dict(conditions=[]), alternatives=[])
    baseline = deepcopy(original)
    monkeypatch.setattr(documents, 'generate_json', mock_document_selection)
    class Store:
        def ax_review_context(self, binding, token):
            assert binding == envelope
            return original
        def check_review_binding(self, binding):
            assert binding == envelope
        def save_ax_review_context(self, *args):
            pytest.fail('document-only request must not replace review context')
    intent = dict(path='document', document_type='department_review', departments=['design', 'cost'])
    def unexpected(*a, **kw):
        pytest.fail('document cannot execute an analysis producer')
    result = controller.execute_composite(Store(), envelope, 'op', '', unexpected, structured=True,
        tasks=[dict(query='설계팀과 견적팀 요청서', depends_on=[], intent=intent)])
    assert result['context_ref'] == original['token']
    assert len(result['results'][0]['tables']) == 2
    assert original == baseline
    invalid = query.structured_route(dict(intent, unsupported=1), dict(id='q1'), [], '', set())
    assert invalid['disposition'] == 'failed'


def test_document_qualitative_and_priority_boundaries(monkeypatch):
    import json
    from services.ax import documents
    from services.data_adapter.service import digest
    envelope, review = document_fixture()
    snapshot = review['snapshot']
    snapshot['sections']['next_checks'] = [
        dict(field='construction_cost', priority='P1', reason='evidence_missing')
        for _ in range(7)]
    snapshot['snapshot_hash'] = digest({k: v for k, v in snapshot.items() if k != 'snapshot_hash'})
    intent = dict(path='document', document_type='department_review', departments=['cost'])

    def select_nonpriority(message, *_args, **_kwargs):
        rows = json.loads(message)['evidence']['cost']
        row = next(row for row in rows if row.get('priority') != 'P1')
        return dict(sections=[dict(group='cost', items=[
            dict(ref=row['ref'], topic='계약 범위 검토 요청', rationale='보정 조건을 별도 검토',
                 follow_up='계약 원문 대조', materials='공사 범위 명세서')])])

    monkeypatch.setattr(documents, 'generate_json', select_nonpriority)
    result = documents.document(envelope, review, 'op', intent)
    assert sum(row.get('priority') == 'P1' for row in result['document']['tables'][0]['rows']) == 7
    assert any(row['value'] == '2600000' for row in result['document']['tables'][0]['rows'])

    def invented_number(message, *args, **kwargs):
        raw = select_nonpriority(message, *args, **kwargs)
        raw['sections'][0]['items'][0]['rationale'] = '공사비 999억원'
        return raw
    monkeypatch.setattr(documents, 'generate_json', invented_number)
    assert documents.document(envelope, review, 'op', intent)['reason'] == 'ax_invalid_document_output'


def test_document_uses_existing_comparison_and_market_references():
    from services.ax import documents
    envelope, review = document_fixture()
    snapshot = review['snapshot']
    cost = snapshot['sections']['comparisons']['construction_cost']
    cost['benchmark_cohort'] = dict(status='reference_only', sample_count=3,
        closest=[dict(sample_id='A')], observations=[dict(sample_id='A', adj_2026_10_krw_m2='2700000')])
    cost['contract_history'] = dict(histories=[dict(state='reference_only',
        observations=[dict(project_name='참고 사업')], amount_change=dict(amount_krw='12000000'))])
    snapshot['sections']['comparisons']['market'] = dict(reviewed_supply=dict(prototypes=[
        dict(public_sale_units=120, models=[dict(max_advertised_price_krw='890000000')])]))
    snapshot['sections']['macro'] = dict(observations=[
        dict(label='기준금리', status='reference_only', rate_percent='2.5', unit='annual_percent')])
    catalog = documents.evidence_catalog(snapshot, {})
    assert {'2700000', '12000000'} <= {row['value'] for row in catalog['cost']}
    assert {'890000000', '2.5', 120} <= {row['value'] for row in catalog['finance']}
    assert any(row['label'] == '공사비 중앙값 집계 표본 수' and row['value'] == 3
               for row in catalog['cost'])


def test_document_assertion_screen():
    from services.ax import documents
    entry = dict(topic='조합은 공사비 인상을 수용할 의사가 있습니다.',
                 rationale='해당 개발계획은 법적으로 문제가 없습니다.',
                 follow_up='원천 자료 대조', materials='계약서')
    assert not documents.safe_suggestion(entry)
    assert documents.safe_suggestion(dict(entry, topic='계약 범위 검토', rationale='적용 조건 확인'))


def test_document_failed_routing_keeps_original_context(monkeypatch):
    from copy import deepcopy
    envelope, review = document_fixture()
    original = dict(token='a' * 32, review=review, candidate=None, results={}, routes={},
                    decomposition=dict(conditions=[]), alternatives=[])
    baseline = deepcopy(original)
    class Store:
        def ax_review_context(self, binding, token):
            return original
        def check_review_binding(self, binding):
            assert binding == envelope
        def save_ax_review_context(self, *args):
            pytest.fail('failed fresh request must not overwrite the eligible review')
    monkeypatch.setattr(controller, 'decompose', lambda *_: dict(objective='면담 준비', conditions=[],
        queries=[dict(id='q1', query='면담 준비', source_quotes=['면담 준비'], condition_refs=[], depends_on=[])]))
    monkeypatch.setattr(controller, 'route_queries', lambda *a, **kw: {
        'q1': dict(disposition='failed', reason='ax_invalid_or_missing_route')})
    result = controller.execute_composite(Store(), envelope, 'op', '면담 준비',
        lambda *a, **kw: pytest.fail('invalid route cannot execute'))
    assert result['context_ref'] == original['token']
    assert result['review'] == review
    assert original == baseline
