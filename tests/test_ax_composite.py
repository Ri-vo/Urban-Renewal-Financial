"""Focused C+ regressions for the simplified query module; model calls are mocked."""
import pytest

from tests.test_bf1_rebinding import call, server

from services.ax import query, controller
from services.x1_consumer.sessions import SessionError


def plan(message):
    return dict(tasks=[
        dict(id='q1', task='공사비 비교', source_quotes=['공사비 비교'], conditions=[], depends_on=[]),
        dict(id='q2', task='레시피', source_quotes=['레시피'], conditions=[], depends_on=[]),
        dict(id='q3', task='위험', source_quotes=['위험'], conditions=[], depends_on=['q1']),
    ])


def route_resp(disposition, intent=None, clarification=''):
    return dict(disposition=disposition, intent=intent, clarification=clarification)


def test_individual_task_routing_and_direct_json(monkeypatch):
    message = '공사비 비교 레시피 위험'
    calls = []
    responses = [
        dict(disposition='routable', path='comparables', result_scope=None, clarification=''),
        dict(purposes=['construction_cost']),
        dict(disposition='out_of_scope', path=None, result_scope=None, clarification=''),
        dict(disposition='routable', path='diagnose', result_scope=None, clarification=''),
    ]

    def generate(*args, **kwargs):
        calls.append(args)
        return responses[len(calls) - 1]

    monkeypatch.setattr(query, 'generate_json', generate)
    routes = query.route_queries(message, query.validate_decomposition(plan(message), message),
                                 set(), float('inf'))
    assert len(calls) == 4
    assert routes['q1']['intent'] == {'path': 'comparables', 'purposes': ['construction_cost']}
    assert routes['q2']['disposition'] == 'out_of_scope'
    assert routes['q3']['intent'] == {'path': 'diagnose'}


def test_cycle_and_unquoted_source_rejected():
    message = '공사비 비교 레시피 위험'
    p = plan(message)
    p['tasks'][0]['depends_on'] = ['q3']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)
    p = plan(message)
    p['tasks'][0]['source_quotes'] = ['not in original']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)
    p = plan(message)
    p['tasks'][0]['conditions'] = ['not in original']
    with pytest.raises(SessionError):
        query.validate_decomposition(p, message)


def test_fixed_condition_missing_rejected():
    q = dict(id='q1', conditions=['일반분양가는 현재 그대로 두고'])
    with pytest.raises(SessionError):
        query._validate_route(route_resp('routable', {'path': 'diagnose'}), q, q['conditions'], '', set())


def test_fixed_value_binding_verified():
    q = dict(id='q1', conditions=['일반분양 576세대를 고정'])
    ok = query._validate_route(
        route_resp('routable', {'path': 'diagnose', 'fixed_values': {'general_sale_units': 576}}),
        q, q['conditions'], '', set(),
    )
    assert ok['disposition'] == 'routable'
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'diagnose', 'fixed_values': {'general_sale_units': 500}}),
            q, q['conditions'], '', set(),
        )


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
    q = dict(id='q1', conditions=['공사비 100억'])
    with pytest.raises(SessionError):
        query._validate_route(route_resp('routable', {'path': 'diagnose'}), q, q['conditions'], '', set())


def test_unsupported_explicit_condition_blocks_default_execution():
    q = dict(id='q1', conditions=['법인세율 25% 조건'])
    res = query._validate_route(route_resp('routable', {'path': 'diagnose'}), q, q['conditions'], '', set())
    assert res == dict(disposition='unsupported', reason='explicit_condition_binding_not_supported')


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


def test_explicit_sqm_price_verifies_exact_amount():
    quote = '㎡당 공사비를 260만원으로 바꿨을 때'
    task = dict(id='q1', query=quote, source_quotes=[quote], conditions=[quote], depends_on=[])
    for rate, expected in [('2600000', 'routable'), ('260000', 'failed')]:
        route = query.structured_route(dict(path='diagnose', construction_rate_krw_m2=rate), task,
                                       task['conditions'], quote, set())
        assert route['disposition'] == expected


def test_preliminary_binds_total_units_and_stated_area_to_the_existing_fields():
    conditions = ['총세대수를 그대로 두고', '연면적 145000㎡']
    for area, expected in [('145000', 'routable'), ('140000', 'failed')]:
        route = query.structured_route(dict(path='preliminary', fixed=['total_units'],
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
                    decomposition=dict(queries=[]), alternatives=[])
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
                    decomposition=dict(queries=[]), alternatives=[])
    baseline = deepcopy(original)
    class Store:
        def ax_review_context(self, binding, token):
            return original
        def check_review_binding(self, binding):
            assert binding == envelope
        def save_ax_review_context(self, *args):
            pytest.fail('failed fresh request must not overwrite the eligible review')
    monkeypatch.setattr(controller, 'decompose', lambda *_: dict(
        queries=[dict(id='q1', query='면담 준비', source_quotes=['면담 준비'], conditions=[], depends_on=[])]))
    monkeypatch.setattr(controller, 'route_queries', lambda *a, **kw: {
        'q1': dict(disposition='failed', reason='ax_invalid_or_missing_route')})
    result = controller.execute_composite(Store(), envelope, 'op', '면담 준비',
        lambda *a, **kw: pytest.fail('invalid route cannot execute'))
    assert result['context_ref'] == original['token']
    assert result['review'] == review
    assert original == baseline


def test_clarification_extracts_only_selector_and_preserves_confirmed_intent(monkeypatch):
    old_intent = {'path': 'diagnose', 'sale_price_krw': '950000000', 'fixed_values': {'general_sale_units': 576}}
    task = dict(id='q1', query='59A 가격 변경', source_quotes=['가격 9.5억'],
                conditions=['일반분양 576세대 고정'], depends_on=[])
    pending = dict(query_id='q1', path='diagnose', status='needs_clarification',
                   reason='ax_price_row_ambiguous', clarification='검토할 주택형과 층을 지정해 주세요.')

    monkeypatch.setattr(query, 'generate_json', lambda *a, **kw: dict(
        disposition='resolved', housing_type='59A', floor='2', price_row_id=None, clarification='',
    ))
    resolved = query.resolve_clarification('59A 2층으로 해 줘', pending, old_intent, task,
                                           '가격 9.5억\nClarification answer: 59A 2층으로 해 줘', set())
    assert resolved['disposition'] == 'routable'
    assert resolved['intent'] == {
        'path': 'diagnose',
        'sale_price_krw': '950000000',
        'fixed_values': {'general_sale_units': 576},
        'housing_type': '59A',
        'floor': '2',
    }


def test_c1_fixed_condition_omitted_from_decomposition_is_caught_via_source_quotes():
    q = dict(
        id='q1',
        source_quotes=['일반분양가는 현재 그대로 두고 ㎡당 공사비를 260만원으로 바꿔 줘'],
        conditions=['㎡당 공사비를 260만원으로'],
    )
    # Missing fixed=['sale_price'] must be rejected even though decomposition omitted it from conditions.
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'diagnose', 'construction_rate_krw_m2': '2600000'}),
            q, q['conditions'], '', set(),
        )
    ok = query._validate_route(
        route_resp('routable', {'path': 'diagnose', 'construction_rate_krw_m2': '2600000', 'fixed': ['sale_price']}),
        q, q['conditions'], '', set(),
    )
    assert ok['disposition'] == 'routable'


def test_c2_unverified_condition_blocked_even_with_other_valid_param():
    q = dict(id='q1', conditions=['㎡당 공사비를 260만원으로', '법인세율 25% 적용'])
    res = query._validate_route(
        route_resp('routable', {'path': 'diagnose', 'construction_rate_krw_m2': '2600000'}),
        q, q['conditions'], '', set(),
    )
    assert res == dict(disposition='unsupported', reason='explicit_condition_binding_not_supported')

    # Legitimate goal condition alongside a valid parameter still passes.
    q_goal = dict(id='q1', conditions=['㎡당 공사비를 260만원으로', '공사비 충당률 100% 이상'])
    ok = query._validate_route(
        route_resp('routable', {
            'path': 'diagnose',
            'construction_rate_krw_m2': '2600000',
            'goal': {'metric': 'construction_cost_coverage_ratio', 'op': '>=',
                     'value': {'numerator': '1', 'denominator': '1'}},
        }),
        q_goal, q_goal['conditions'], '', set(),
    )
    assert ok['disposition'] == 'routable'


def test_c3_numerical_value_verification_for_units_ratios_and_krw():
    # Dwelling count mismatch rejected; exact match accepted.
    q_units = dict(id='q1', conditions=['총세대수를 1,000세대로'])
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'preliminary', 'conditions': {'total_units': 900}}),
            q_units, q_units['conditions'], '', set(),
        )
    assert query._validate_route(
        route_resp('routable', {'path': 'preliminary', 'conditions': {'total_units': 1000}}),
        q_units, q_units['conditions'], '', set(),
    )['disposition'] == 'routable'

    # FAR percent mismatch rejected; exact match accepted.
    q_far = dict(id='q1', conditions=['용적률 280%로 변경'])
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'preliminary', 'conditions': {'assumed_far_percent': '250'}}),
            q_far, q_far['conditions'], '', set(),
        )
    assert query._validate_route(
        route_resp('routable', {'path': 'preliminary', 'conditions': {'assumed_far_percent': '280'}}),
        q_far, q_far['conditions'], '', set(),
    )['disposition'] == 'routable'

    # Total construction cost and sale price mismatch rejected; exact match accepted.
    q_cost = dict(id='q1', conditions=['총 공사비 4,000억원'])
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'diagnose', 'construction_total_krw': '350000000000'}),
            q_cost, q_cost['conditions'], '', set(),
        )
    assert query._validate_route(
        route_resp('routable', {'path': 'diagnose', 'construction_total_krw': '400000000000'}),
        q_cost, q_cost['conditions'], '', set(),
    )['disposition'] == 'routable'

    q_price = dict(id='q1', conditions=['일반분양가를 9억 5천만원으로 변경'])
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'diagnose', 'housing_type': 'S60', 'sale_price_krw': '900000000'}),
            q_price, q_price['conditions'], '', set(),
        )
    assert query._validate_route(
        route_resp('routable', {'path': 'diagnose', 'housing_type': 'S60', 'sale_price_krw': '950000000'}),
        q_price, q_price['conditions'], '', set(),
    )['disposition'] == 'routable'


def test_c4_implicit_active_alternative_skips_index_extraction(monkeypatch):
    calls = []

    def generate(*args, **kwargs):
        calls.append(args)
        return dict(disposition='routable', path='diagnose', result_scope='alternative', clarification='')

    monkeypatch.setattr(query, 'generate_json', generate)
    task = dict(id='q1', query='방금 검토한 대안의 위험과 조합 부담 조회',
                source_quotes=['방금 검토한 대안의 위험과 조합 부담을 다시 보여 줘'],
                conditions=[], depends_on=[])
    routed = query.route_task(task['source_quotes'][0], task, set())
    assert len(calls) == 1
    assert routed == dict(disposition='routable', intent={'path': 'diagnose', 'result_scope': 'alternative'})

    # Invalid explicit alternative_index=0 is still rejected (never normalized).
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'diagnose', 'result_scope': 'alternative', 'alternative_index': 0}),
            task, [], '', set(),
        )


def test_c5_deterministic_binding_of_simple_fixed_condition_without_overriding_conflicts(monkeypatch):
    responses = [
        dict(disposition='routable', path='diagnose', result_scope=None, clarification=''),
        dict(sale_price_krw='950000000'),
    ]
    idx = {'i': 0}

    def generate(*args, **kwargs):
        out = responses[idx['i']]
        idx['i'] += 1
        return out

    monkeypatch.setattr(query, 'generate_json', generate)
    task = dict(
        id='q1',
        query='일반분양가 변경 및 공사비 유지 검토',
        source_quotes=['일반분양가를 9억 5천만원으로 변경하고 공사비는 그대로 두고 경제성 검토해 줘'],
        conditions=['일반분양가를 9억 5천만원으로 변경', '공사비는 그대로 두고'],
        depends_on=[],
    )
    routed = query.route_task(task['source_quotes'][0], task, set())
    # Bound fixed=['construction_cost'] deterministically, then asks for missing housing_type.
    assert routed['disposition'] == 'ambiguous'
    assert routed['reason'] == 'ax_housing_type_required'
    assert routed['intent'] == {'path': 'diagnose', 'sale_price_krw': '950000000', 'fixed': ['construction_cost']}

    # Compound condition string combining explicit sale price change + fixed construction cost.
    compound_task = dict(
        id='q1',
        query='일반분양가 변경 검토',
        source_quotes=['일반분양가를 9억 5천만원으로 변경하고 공사비는 그대로 두고 경제성 검토해 줘'],
        conditions=['일반분양가를 9억 5천만원으로 변경하고 공사비는 그대로 두고'],
        depends_on=[],
    )
    bound = query._bind_simple_fixed(
        {'path': 'diagnose', 'sale_price_krw': '950000000'},
        compound_task['conditions'],
        compound_task['source_quotes'],
    )
    assert bound == {'path': 'diagnose', 'sale_price_krw': '950000000', 'fixed': ['construction_cost']}
    validated = query._validate_route(
        route_resp('routable', bound), compound_task, compound_task['conditions'], '', set(),
    )
    assert validated['disposition'] == 'ambiguous'
    assert validated['reason'] == 'ax_housing_type_required'

    # Conflicting explicit construction cost must NOT be silently fixed.
    conflicting = query._bind_simple_fixed(
        {'path': 'diagnose', 'construction_rate_krw_m2': '2600000'},
        ['공사비는 그대로 두고'],
        ['공사비는 그대로 두고 ㎡당 260만원으로 바꿔 줘'],
    )
    assert 'fixed' not in conflicting


def test_f1_precedent_catches_inventory_unavailable_without_crashing(monkeypatch):
    from services.ax import precedents
    from services.review_ui.atlas_parcels import InventoryUnavailable

    monkeypatch.setattr(precedents, 'inspect_project', lambda cid: (_ for _ in ()).throw(InventoryUnavailable('source_geo_unconfigured')))
    out = precedents._load_catalog_precedent(
        'molit:15160169:' + '0' * 64 + ':1',
        [],
    )
    assert out['status'] == 'unavailable'
    assert out['reason'] == 'source_geo_unconfigured'
    assert out['precedent_kind'] == 'catalog_project_lookup_failed'


def test_global_extension_http_delivers_display_tables_without_session(monkeypatch, server):
    from services.ax import discovery
    from services.ax import project_comparison

    catalog_id = 'molit:15160169:' + '0' * 64 + ':1'
    monkeypatch.setattr(discovery, 'interpret_discovery_message', lambda _: dict(province='서울특별시'))
    monkeypatch.setattr(discovery, 'database_mode', lambda: True)
    monkeypatch.setattr(discovery, 'pg_catalog', lambda _: dict(
        records=[dict(catalog_id=catalog_id, project_name='테스트 구역', households=340)], total=1))
    profiles = [dict(project=dict(project_name=name), status='supported', binding=dict(catalog_id=cid),
                     development_rows=[dict(field='total_units', label='총세대', unit='units', value=value,
                                            status='available', evidence_status='observed')])
                for name, cid, value in [('테스트 구역', catalog_id, 340), ('비교 구역', catalog_id[:-1] + '2', 510)]]
    monkeypatch.setattr(project_comparison, 'load_project_profile', lambda target, **_: next(
        p for p in profiles if p['binding']['catalog_id'] == target['catalog_id']))
    reply = call(server, '/api/ax/execute', dict(operation_id='discover-test', message='서울 사업지 찾아 줘'))
    tables = {table['id']: table for table in reply['tables']}
    assert 'context_ref' not in reply
    assert tables['discovery_candidates']['rows'][0]['catalog_id'] == catalog_id
    assert tables['discovery_candidates']['rows'][0]['households'] == 340
    assert 'households' in [c['key'] for c in tables['discovery_candidates']['display_columns']]
    comparison = call(server, '/api/ax/execute', dict(operation_id='compare-test', intent=dict(
        path='compare_projects', projects=[p['binding'] for p in profiles])))
    overview, indicators = comparison['tables']
    assert overview['display_columns'][0]['key'] == 'project_name'
    assert [row['project_name'] for row in overview['rows']] == ['테스트 구역', '비교 구역']
    assert [row['value'] for row in indicators['rows']] == [340, 510]
    reassess = call(server, '/api/ax/execute', dict(operation_id='reassess-test', intent=dict(
        path='reassess', project_id='a' * 32)))
    assert reassess['status'] == 'blocked'
    assert '저장소' in reassess['tables'][0]['note']


def test_extension_composite_tables_preserve_boundaries_and_before_after_values():
    from services.ax.review import task_tables

    law = dict(status='partial', evidence=[dict(title='서울특별시 도시계획 조례', locator='제45조',
                                               source_url='https://www.law.go.kr/', version_id='1')])
    regulatory = dict(ratios={'FAR': dict(status='observed', observations=[
        dict(published_percent=245, evidence=dict(reference_date='2025-01-01'))
    ], registry_observations=[])})
    precedent = dict(path='precedents', precedent_count=0, precedents=[],
                     target_project=dict(regulatory_evaluation=regulatory),
                     general_legal_evidence=law)
    rows = task_tables(dict(result=precedent))
    assert rows[1]['rows'][0]['published_percent'] == 245
    assert rows[-1]['rows'][0]['locator'] == '제45조'
    assert 'title' in [c['key'] for c in rows[-1]['display_columns']]
    alternative = dict(path='exception_alternative', legal_evidence=law,
                       requested_assumptions=dict(conditions={'assumed_far_percent': '300'}, exception_basis='가정',
                                                  fixed=['total_units', 'general_sale_units'], fixed_values={'total_units': 500}),
                       quantity_comparison=[dict(label='용적률 산입 연면적', baseline='2000', hypothetical='3000')],
                       economic_comparison=[], ordinary_limit_conflicts=[], missing_inputs=[],
                       saleable_inference_guard='일반분양 세대수 미산정',
                       uncalculated_obligations=[dict(label='공공기여', status='uncalculated')])
    tables = {table['id']: table for table in task_tables(dict(result=alternative))}
    assert tables['exception_quantity']['rows'][0]['hypothetical'] == '3000'
    assert 'OFF/HOLD' in tables['exception_assumptions']['note']
    fixed_rows = {row['label']: row['value'] for row in tables['exception_assumptions']['rows']}
    assert fixed_rows['고정 조건: total_units'] == 500
    assert fixed_rows['고정 조건: general_sale_units'] == '기준안 유지'
    assert not any(table.get('approval') for table in tables.values())
    comparison = dict(path='reassess', field_changes=[
        dict(field='price_rows', previous=[dict(value=10)], current=[dict(value=15)], change_state='VALUE_CHANGED')
    ], indicator_comparisons=[
        dict(field='net_profit', previous='100', current='90', absolute_change='-10', change_state='VALUE_CHANGED')
    ])
    tables = {table['id']: table for table in task_tables(dict(result=comparison))}
    assert tables['reassessment_inputs']['rows'][0]['previous'] == '[{"value": 10}]'
    assert tables['reassessment_indicators']['rows'][0]['absolute_change'] == '-10'


def test_f2_f3_discovery_type_groups_and_contractor_particles():
    from services.ax import discovery
    from services.review_ui import atlas_catalog

    seoul_recon = discovery.discover(
        {'path': 'discover', 'province': '서울특별시', 'project_type': '재건축'},
        operation_id='t-f2-1',
        catalog_fn=atlas_catalog.search,
    )
    assert seoul_recon['status'] == 'supported'
    assert seoul_recon['pagination']['total'] > 0
    assert seoul_recon['validated_conditions']['type_groups'] == ['reconstruction']
    assert all(c['province'] == '서울특별시' and '재건축' in (c['project_type'] or '') for c in seoul_recon['candidates'])

    gg_redev = discovery.discover(
        {'path': 'discover', 'province': '경기도', 'project_type': '재개발', 'min_households': 1000},
        operation_id='t-f2-2',
        catalog_fn=atlas_catalog.search,
    )
    assert gg_redev['status'] == 'supported'
    assert gg_redev['pagination']['total'] > 0
    assert all((c['households'] or 0) >= 1000 for c in gg_redev['candidates'])

    # Exact raw subtype remains exact.
    exact = discovery.discover(
        {'path': 'discover', 'province': '서울특별시', 'project_type': '4)재건축(단독주택)'},
        operation_id='t-f2-3',
        catalog_fn=atlas_catalog.search,
    )
    assert exact['validated_conditions']['type'] == '4)재건축(단독주택)'
    assert exact['validated_conditions']['type_groups'] == []
    assert all(c['project_type'] == '4)재건축(단독주택)' for c in exact['candidates'])

    # F3: Korean particles in contractor non-selection phrase.
    msg = '서울에서 아직 시공사를 선정하지 않은 사업을 찾아줘.'
    assert discovery.CONTRACTOR_RE.search(msg)
    cond = discovery.validate_discovery_intent({'path': 'discover', 'province': '서울특별시', 'raw_message': msg})
    assert cond['unsupported_conditions']
    routed = query._validate_route(
        route_resp('routable', {'path': 'discover', 'province': '서울특별시'}),
        {'id': 'q1', 'source_quotes': [msg]},
        ['아직 시공사를 선정하지 않은'],
        msg,
        set(),
    )
    assert routed['disposition'] == 'ambiguous'
    assert routed['reason'] == 'discovery_unsupported_condition_not_captured'


def test_f4_thousands_separator_normalization_and_rejection():
    q = {'id': 'q1', 'source_quotes': ['총연면적 195,000㎡로 늘린 조건부 개발 대안']}
    ok = query._validate_route(
        route_resp('routable', {'path': 'exception_alternative', 'conditions': {'assumed_total_gfa_m2': '195,000'}}),
        q, ['총연면적 195,000㎡로 늘린'], '총연면적 195,000㎡로 늘린', set(),
    )
    assert ok['disposition'] == 'routable'
    assert ok['intent']['conditions']['assumed_total_gfa_m2'] == '195000'

    # Malformed grouping must still be rejected.
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'exception_alternative', 'conditions': {'assumed_total_gfa_m2': '19,50'}}),
            q, ['총연면적 195,000㎡로 늘린'], '총연면적 195,000㎡로 늘린', set(),
        )
    # Altered value must still be rejected.
    with pytest.raises(SessionError):
        query._validate_route(
            route_resp('routable', {'path': 'exception_alternative', 'conditions': {'assumed_total_gfa_m2': '196,000'}}),
            q, ['총연면적 195,000㎡로 늘린'], '총연면적 195,000㎡로 늘린', set(),
        )


def test_f5_economic_search_step_coverage_and_unit_ambiguity():
    explicit_intent = {
        'path': 'diagnose',
        'economic_search': {
            'variables': {
                'construction_rate_krw_m2': {'lower': '3000000', 'upper': '3200000', 'step': '100000'},
                'sale_price_change_bps': {'lower': '0', 'upper': '500', 'step': '500'},
            },
            'constraints': [
                {'metric': 'construction_cost_coverage_ratio', 'op': '>=',
                 'value': {'numerator': '1', 'denominator': '1'}},
            ],
            'objective': {'field': 'construction_cost', 'direction': 'max'},
        },
    }
    conds = [
        '공사비 단가를 ㎡당 300만원에서 320만원까지 10만원 간격으로',
        '일반분양가를 0%에서 5%까지 5% 간격으로',
        '공사비 충당률이 100% 이상인 조건',
    ]
    q = {'id': 'q1', 'source_quotes': [' '.join(conds)]}
    ok = query._validate_route(route_resp('routable', explicit_intent), q, conds, ' '.join(conds), set())
    assert ok['disposition'] == 'routable'

    # Omitted coverage constraint must be rejected (not bypassed by construction_cost field).
    missing_cov = {
        'path': 'diagnose',
        'economic_search': {
            'variables': explicit_intent['economic_search']['variables'],
            'objective': explicit_intent['economic_search']['objective'],
        },
    }
    missing_res = query._validate_route(route_resp('routable', missing_cov), q, conds, ' '.join(conds), set())
    assert missing_res['disposition'] == 'unsupported'
    assert missing_res['reason'] == 'explicit_condition_binding_not_supported'

    # Unspecified construction-rate unit (no ㎡당/평당) must request clarification rather than guess.
    ambig_conds = [
        '공사비 단가를 300만원에서 320만원까지 10만원 간격으로',
        '일반분양가를 0%에서 5%까지 5% 간격으로',
        '공사비 충당률이 100% 이상인 조건',
    ]
    ambig_q = {'id': 'q1', 'source_quotes': [' '.join(ambig_conds)]}
    ambig = query._validate_route(route_resp('routable', explicit_intent), ambig_q, ambig_conds, ' '.join(ambig_conds), set())
    assert ambig['disposition'] == 'ambiguous'
    assert ambig['reason'] == 'construction_rate_unit_ambiguous'


def test_e2_single_rate_without_unit_requires_new_complete_request():
    intent = {
        'path': 'diagnose',
        'construction_rate_krw_m2': '3000000',
        'economic_search': {'variables': {'sale_price_change_bps': {'values': ['0', '500']}}},
    }
    quote = '공사비 단가는 300만원으로 설정해줘.'
    out = query._verify_conditions(intent, [quote], [quote])
    assert out['disposition'] == 'ambiguous'
    assert out['reason'] == 'construction_rate_unit_ambiguous'
    assert '원래 요청 전체를 새 요청' in out['clarification']
    explicit = '공사비 단가는 ㎡당 300만원으로 설정해줘.'
    assert query._verify_conditions(intent, [explicit], [explicit]) is None
    total_intent = {'path': 'diagnose', 'construction_total_krw': '3000000'}
    total = '총공사비는 300만원으로 설정해줘.'
    assert query._verify_conditions(total_intent, [total], [total]) is None


def test_e2_compound_coverage_requires_exact_constraint():
    quote = '공사비 충당률이 100% 이상인 조건 중 공사비가 최대인 대안을 찾아줘.'
    search = {
        'variables': {'construction_rate_krw_m2': {'lower': '3000000', 'upper': '3200000', 'step': '100000'}},
        'objective': {'field': 'construction_cost', 'direction': 'max'},
    }
    intent = {'path': 'diagnose', 'economic_search': search}
    assert query._verify_conditions(intent, [quote], [quote])['disposition'] == 'unsupported'
    # Source quotation still binds the threshold if decomposition omits the condition.
    assert query._verify_conditions(intent, [], [quote])['disposition'] == 'unsupported'
    for metric, op, numerator in (
        ('construction_and_financing_cost_coverage_ratio', '>=', '1'),
        ('construction_cost_coverage_ratio', '<=', '1'),
        ('construction_cost_coverage_ratio', '>=', '2'),
    ):
        search['constraints'] = [{'metric': metric, 'op': op, 'value': {'numerator': numerator, 'denominator': '1'}}]
        assert query._verify_conditions(intent, [quote], [quote])['disposition'] == 'unsupported'
    search['constraints'] = [{'metric': 'construction_cost_coverage_ratio', 'op': '>=',
                              'value': {'numerator': '1', 'denominator': '1'}}]
    assert query._verify_conditions(intent, [quote], [quote]) is None


def test_discovery_specific_subtypes_are_not_broadened():
    from services.ax.discovery import validate_discovery_intent
    for label in ('소규모재건축', '소규모재개발', '가로주택정비', '가로주택정비사업', '주거환경관리'):
        result = validate_discovery_intent({'path': 'discover', 'project_type': label})
        assert result['type'] == label
        assert result['type_groups'] == []
    broad = validate_discovery_intent({'path': 'discover', 'project_type': '소규모정비'})
    assert broad['type'] is None
    assert broad['type_groups'] == ['small_scale']


def test_extraction_context_is_selective_per_executor():
    full_ctx = {
        'retained_evidence': {'contract_benchmark_population': [{'row_number': 1, 'label': '고척4구역'}]},
        'economic_alternatives': [{'alternative_index': 1, 'terms': {'construction_rate_krw_m2': '2600000'}}],
        'alternative_failure': {'query_id': 'q1', 'status': 'blocked'},
        'previous_conditions': ['분양가는 그대로 유지하고'],
        'previous_tasks': [{'query_id': 'q1', 'path': 'review', 'status': 'supported'}],
        'sections': [{'id': 'contracts', 'table_ids': ['contract_benchmark']}],
        'candidate_conditions': {'total_units': 1000},
        'snapshot_hash': 'abc',
    }
    assert query._extraction_context('diagnose', None, {}, full_ctx) is None
    assert query._extraction_context('diagnose', 'candidate', {}, full_ctx) == {'candidate_conditions': {'total_units': 1000}}
    alt_ctx = query._extraction_context('diagnose_alternative', 'alternative', {}, full_ctx)
    assert set(alt_ctx) == {'economic_alternatives', 'alternative_failure'}
    rep_ctx = query._extraction_context('review_previous_report', 'previous_report', {}, full_ctx)
    assert set(rep_ctx) == {'sections', 'retained_evidence'}
    assert query._extraction_context('review_previous_task', 'previous_task', {}, full_ctx) == {
        'previous_tasks': full_ctx['previous_tasks'],
    }
    assert query._extraction_context('comparables_cohort', None, {'conditions': ['고척4구역 제외']}, full_ctx) == {
        'retained_benchmark_samples': ['고척4구역'],
    }


def test_strip_empty_preserves_economic_search_default_policy_variables():
    raw = {
        'construction_rate_krw_m2': None,
        'fixed': [],
        'economic_search': {
            'variables': {
                'construction_rate_krw_m2': {},
                'sale_price_change_bps': {'lower': '0', 'upper': '500', 'step': '100'},
            },
            'objective': None,
            'constraints': [],
        },
    }
    cleaned = query._strip_empty(raw)
    assert cleaned == {
        'economic_search': {
            'variables': {
                'construction_rate_krw_m2': {},
                'sale_price_change_bps': {'lower': '0', 'upper': '500', 'step': '100'},
            },
        },
    }


def test_bind_simple_fixed_deduplicates_keys_covered_by_fixed_values():
    intent = {
        'path': 'diagnose',
        'construction_total_krw': '420000000000',
        'fixed': ['construction_duration', 'sale_price'],
        'fixed_values': {'construction_duration': 42},
    }
    bound = query._bind_simple_fixed(intent, ['공사기간은 42개월로 고정'], ['공사기간은 42개월로 고정'])
    assert bound['fixed'] == ['sale_price']
    assert bound['fixed_values'] == {'construction_duration': 42}


@pytest.mark.parametrize('quote, lower, upper', [
    ('분양 시기를 3개월 앞당기거나 최대 3개월 지연하는 범위', '-3', '3'),
    ('분양 시기를 2개월 앞당기거나 5개월 지연하는 범위', '-2', '5'),
    ('분양 시기를 5개월 지연하거나 2개월 앞당기는 범위', '-2', '5'),
    ('sale schedule: delay 5 months or advance 2 months', '-2', '5'),
])
def test_verify_conditions_accepts_two_sided_schedule_shift_range(quote, lower, upper):
    intent = {
        'path': 'diagnose',
        'economic_search': {
            'variables': {'sale_shift_months': {'lower': lower, 'upper': upper, 'step': '1'}},
            'objective': {'field': 'maximum_cash_deficit', 'direction': 'min'},
        },
    }
    assert query._verify_conditions(intent, [quote], [quote]) is None
    if lower != '-' + upper:
        spec = intent['economic_search']['variables']['sale_shift_months']
        spec.update(lower='-' + upper, upper=lower[1:])
        with pytest.raises(SessionError):
            query._verify_conditions(intent, [quote], [quote])


def test_cohort_project_type_requires_filter_not_excluded_name():
    selector = '성남산성구역 재개발'
    exclusion = selector + '은 제외'
    intent = {
        'path': 'comparables', 'purposes': ['construction_cost'],
        'cohort_filters': {'exclude_samples': [selector], 'project_type': 'redevelopment'},
    }
    raw = route_resp('routable', intent)
    with pytest.raises(SessionError):
        query._validate_route(raw, {'source_quotes': [exclusion]}, [exclusion], exclusion, set())
    for project_type, label in [('redevelopment', '재개발'), ('reconstruction', '재건축')]:
        valid = dict(intent, cohort_filters=dict(intent['cohort_filters'], project_type=project_type))
        conditions = [label + ' 사업만', exclusion]
        message = ' '.join(conditions)
        result = query._validate_route(route_resp('routable', valid), {'source_quotes': [message]},
                                       conditions, message, set())
        assert result['disposition'] == 'routable'
        assert result['intent']['cohort_filters']['project_type'] == project_type
    # Explicit structured input does not require natural-language filter quotes.
    assert query.structured_route(intent, {}, [], '', set())['disposition'] == 'routable'


@pytest.mark.parametrize('floor, expected', [('8층', '8'), (' 8 층 ', '8'), ('8', '8')])
def test_route_normalizes_numeric_floor_suffix(floor, expected):
    intent = {'path': 'diagnose', 'housing_type': '74A', 'floor': floor, 'sale_price_krw': '950000000'}
    result = query._validate_route(route_resp('routable', intent), {}, [], '', set())
    assert result['disposition'] == 'routable'
    assert result['intent']['floor'] == expected


def test_route_task_retries_once_on_recoverable_validation_error_but_not_unsupported(monkeypatch):
    task = {
        'id': 'q1',
        'query': '이전 보고서 2번째 행 조회',
        'source_quotes': ['이전 보고서 표에서 2번째 행만 보여줘'],
        'conditions': [],
        'depends_on': [],
    }
    monkeypatch.setattr(query, '_classify_task', lambda *a, **kw: {
        'disposition': 'routable', 'path': 'review', 'result_scope': 'previous_report', 'clarification': '',
    })
    calls = []

    def fake_extract(*a, **kw):
        calls.append(kw.get('validation_feedback'))
        if len(calls) == 1:
            return {'section_ids': ['contracts'], 'table_ids': ['contract_benchmark_population'], 'row_number': 2}
        return {'table_ids': ['contract_benchmark_population'], 'row_number': 2}

    monkeypatch.setattr(query, '_extract_inputs', fake_extract)
    res = query.route_task('이전 보고서 표에서 2번째 행만 보여줘', task, set())
    assert res['disposition'] == 'routable'
    assert res['intent']['table_ids'] == ['contract_benchmark_population']
    assert res['intent']['row_number'] == 2
    assert len(calls) == 2 and calls[0] is None and calls[1] is not None

    # Never retry genuinely unsupported explicit conditions.
    calls.clear()
    unsup_task = {
        'id': 'q1',
        'query': '법인세율 25% 적용',
        'source_quotes': ['공사비 ㎡당 260만원, 법인세율 25% 적용'],
        'conditions': ['공사비 ㎡당 260만원', '법인세율 25% 적용'],
        'depends_on': [],
    }
    monkeypatch.setattr(query, '_classify_task', lambda *a, **kw: {
        'disposition': 'routable', 'path': 'diagnose', 'result_scope': None, 'clarification': '',
    })
    monkeypatch.setattr(query, '_extract_inputs', lambda *a, **kw: (calls.append(kw.get('validation_feedback')) or {'construction_rate_krw_m2': '2600000'}))
    res2 = query.route_task('공사비 ㎡당 260만원, 법인세율 25% 적용', unsup_task, set())
    assert res2['disposition'] == 'unsupported'
    assert len(calls) == 1


def test_blocked_economic_search_omits_diagnostic_tables_and_translates_assumption_origin():
    from services.ax.review import display_row, task_tables

    blocked_task = {
        'query_id': 'q1', 'query': '개발·경제조건 검토', 'path': 'diagnose', 'status': 'blocked',
        'reason': 'risk_baseline_not_calculable',
        'result': {
            'path': 'diagnose', 'operation': 'economic_search', 'status': 'blocked',
            'search_method': 'bounded_exhaustive_grid', 'search_completeness': 'not_executed',
            'search_outcome': 'missing_baseline_inputs', 'termination_reason': 'risk_baseline_not_calculable',
            'counts': {'requested': 0, 'evaluated': 0, 'feasible': 0, 'infeasible': 0, 'unavailable': 0, 'failed': 0},
        },
    }
    assert task_tables(blocked_task) == []

    row = display_row({'assumption_origin': 'ax_default_scenario', 'status': 'partial'})
    assert row['display_assumption_origin'] == '기본 민감도 시나리오'
    row2 = display_row({'assumption_origin': 'standard-economic-reference-1', 'status': 'blocked'})
    assert row2['display_assumption_origin'] == '표준 경제성 검토 기준'

    comp_task = {
        'query_id': 'q2', 'query': '유사 도급 사례 비교', 'path': 'comparables', 'status': 'supported',
        'result': {
            'path': 'comparables',
            'purposes': {
                'construction_cost': {
                    'evidence': {'classification': 'supported_benchmark', 'unit_rate_p50_krw_m2': '2667401', 'sample_n': 17},
                    'benchmark_cohort': {'observations': [
                        {'project_name': '사례A', 'district': '구로구', 'total_gfa_m2': '120000', 'adj_2026_10_krw_m2': '2600000', 'price_reference_date': '2026-01-01'},
                    ]},
                },
            },
        },
    }
    comp_tables = task_tables(comp_task)
    assert [t['id'] for t in comp_tables] == ['contract_benchmarks', 'contract_benchmark_cohort']


def test_economic_search_incomplete_is_not_displayed_as_complete():
    from services.ax.review import task_tables
    task = {'path': 'diagnose', 'status': 'partial', 'result': {
        'path': 'diagnose', 'operation': 'economic_search', 'search_completeness': 'incomplete',
        'search_outcome': 'incomplete_unavailable', 'counts': {'evaluated': 3, 'unavailable': 2, 'failed': 1}}}
    rows = task_tables(task)[0]['rows']
    values = {r['label']: r['value'] for r in rows}
    assert values['탐색 상태'] == '탐색 미완료'
    assert values['산정 불가 후보 수'] == 2
    assert values['계산 실패 후보 수'] == 1
