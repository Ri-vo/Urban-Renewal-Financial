"""Targeted deterministic regression tests for services/ax/interpretation.py (Phase 5A)."""
from copy import deepcopy
from decimal import Decimal
import json

from services.ax import controller, interpretation as ax_interp, workflow
from services.x1_consumer.sessions import SessionError, SessionStore
from tests.test_p33_product import fixture


def _sample_valid_output(evidence_index):
    first = next(iter(evidence_index))
    return {
        'conclusion': {'text': '기준안 검토가 완료되었습니다.', 'evidence_refs': [first]},
        'insights': [{'text': '공사비 변동에 대한 민감도가 존재합니다.', 'evidence_refs': [first]}],
        'risks': [{'text': '토지비·간접비 등 범위 외 비용은 제외되었습니다.', 'evidence_refs': [first]}],
        'follow_up': [{'text': '도급계약 원문과 공사범위를 대조하세요.', 'evidence_refs': [first]}],
    }


def test_krw_formatting_prevents_digit_shift_errors():
    assert ax_interp._fmt_krw('616808000000') == '616,808,000,000원 (6,168.08억원)'
    assert ax_interp._fmt_krw('61680800000') == '61,680,800,000원 (616.81억원)'
    assert ax_interp._fmt_krw('0') == '0원'
    assert ax_interp._fmt_krw('-25000000000') == '-25,000,000,000원 (-250.00억원)'


def test_preserves_scalar_baseline_alternative_and_unknown_nested_fields():
    review = {
        'report': {
            'title': '통합 검토서',
            'sections': [{'id': 'economics', 'title': '경제성', 'table_ids': ['bilateral_economics']}],
            'tables': [{
                'id': 'bilateral_economics',
                'title': '대안 비교',
                'scope': 'unadopted_economic_alternative',
                'rows': [{
                    'metric': 'cost_before_finance',
                    'unit': 'KRW',
                    'baseline': '616808000000',
                    'alternative': '678488800000',
                    'delta': '61680800000',
                    'custom_domain_note': {'basis': 'special_contract_clause'},
                }],
            }],
        },
        'section_updates': {},
    }
    payload, refs, stale = ax_interp.build_compact_context('비교 검토', review=review)
    assert stale == []
    row = payload['review']['tables'][0]['rows'][0]
    assert row['baseline'] == '616,808,000,000원 (6,168.08억원)'
    assert row['alternative'] == '678,488,800,000원 (6,784.89억원)'
    assert row['delta'] == '61,680,800,000원 (616.81억원)'
    assert row['custom_domain_note'] == {'basis': 'special_contract_clause'}
    assert row['evidence_id'] in refs


def test_preserves_material_table_metadata_f6():
    review = {
        'report': {
            'title': '통합 검토서',
            'sections': [{'id': 'market', 'title': '분양시장', 'table_ids': ['market_transactions']}],
            'tables': [{
                'id': 'market_transactions',
                'title': '주변 실거래',
                'sample': {'transaction_count': 42, 'complex_count': 5},
                'sample_count': 42,
                'period': ['2025-01', '2026-10'],
                'filters': {'radius_km': 1},
                'scope': 'regional_reference_only',
                'area_basis': 'exclusive_m2',
                'vat_basis': 'excluded',
                'selection_basis': 'nearest_complexes',
                'reference_date': '2026-10-31',
                'limitations': ['참고 거래가이며 확정 분양가가 아님'],
                'rows': [{'complex_name': '인근단지A', 'price_krw': '900000000'}],
            }],
        },
        'section_updates': {},
    }
    payload, _, _ = ax_interp.build_compact_context('시장 검토', review=review)
    tbl = payload['review']['tables'][0]
    for key in ('sample', 'sample_count', 'period', 'filters', 'scope',
                'area_basis', 'vat_basis', 'selection_basis', 'reference_date', 'limitations'):
        assert key in tbl, f'Missing metadata key: {key}'


def test_sale_price_scope_separation_and_explicit_detail_preservation_f3():
    rows = [
        {'type_id': '84A', 'floor': str(i), 'units': 5, 'price_krw': 900_000_000 + i * 10_000_000,
         'scope': 'current_session', 'allocation': 'general_sale'}
        for i in range(1, 12)
    ] + [
        {'type_id': '84A', 'floor': str(i), 'units': 5, 'price_krw': 1_000_000_000 + i * 10_000_000,
         'scope': 'unadopted_preliminary_candidate', 'allocation': 'general_sale'}
        for i in range(1, 12)
    ]
    review = {
        'report': {
            'title': '검토서',
            'sections': [{'id': 'development', 'title': '개발', 'table_ids': ['development_sale_price']}],
            'tables': [{'id': 'development_sale_price', 'title': '일반분양가', 'rows': rows}],
        },
        'section_updates': {},
    }
    # Normal request groups separately by (scope, allocation, type_id) — never mixes current and candidate!
    payload, _, _ = ax_interp.build_compact_context('통합 사전검토', review=review)
    grouped = payload['review']['tables'][0]['rows']
    assert len(grouped) == 2
    assert {r['scope'] for r in grouped} == {'current_session', 'unadopted_preliminary_candidate'}

    # Explicit detailed request preserves floor-level rows
    detail_payload, _, _ = ax_interp.build_compact_context('주택형별 층별 분양가 세부 내역 해석해줘', review=review)
    assert len(detail_payload['review']['tables'][0]['rows']) == 22


def test_standalone_result_without_tables_preserves_analytical_fields():
    results = [{
        'query_id': 'q1',
        'query': '리스크 민감도 진단',
        'path': 'diagnose',
        'status': 'supported',
        'tables': [],
        'result': {
            'path': 'diagnose',
            'status': 'supported',
            'baseline_metrics': {'revenue': '584993500000', 'maximum_cash_deficit': '0'},
            'sensitivity_results': [{'scenario_label': '공사비 +10%', 'comparison': [
                {'metric': 'cost_before_finance', 'baseline': '300000000000', 'alternative': '330000000000', 'delta': '30000000000', 'unit': 'KRW'},
            ]}],
            'research_priorities': [{'priority': 'P1', 'field': 'pf_rate', 'reason': 'missing'}],
            'custom_metric_note': 'retained_unknown_field',
        },
    }]
    payload, refs, _ = ax_interp.build_compact_context('민감도 진단', results=results)
    details = payload['results'][0]['result_details']
    assert details['baseline_metrics']['maximum_cash_deficit'] == '0원'
    assert details['sensitivity_results'][0]['comparison'][0]['delta'] == '30,000,000,000원 (300.00억원)'
    assert details['custom_metric_note'] == 'retained_unknown_field'
    assert len(refs) >= 4


def test_stale_sections_are_marked_and_raw_stale_rows_withheld_f5():
    review = {
        'report': {
            'title': '통합 검토서',
            'sections': [
                {'id': 'economics', 'title': '경제성', 'table_ids': ['current_economics']},
                {'id': 'contracts', 'title': '공사비', 'table_ids': ['contract_benchmark']},
            ],
            'tables': [
                {'id': 'current_economics', 'title': '기준안 경제성', 'rows': [{'metric': 'revenue', 'value': '100000000', 'unit': 'KRW'}]},
                {'id': 'contract_benchmark', 'title': '공사비 벤치마크', 'rows': [{'field': 'unit_rate_p50_krw_m2', 'value': '2500000'}]},
            ],
        },
        'section_updates': {
            'economics': {'stale': True, 'status': 'retained', 'reason': 'review_economic_baseline_binding_mismatch'},
            'contracts': {'stale': False, 'status': 'unchanged', 'reason': None},
        },
    }
    payload, _, stale = ax_interp.build_compact_context('최신 보고서 해석', review=review)
    assert stale == ['economics']
    econ_tbl = next(t for t in payload['review']['tables'] if t['table_id'] == 'current_economics')
    assert econ_tbl.get('stale_requires_reconfirmation') is True
    assert 'rows' not in econ_tbl
    contract_tbl = next(t for t in payload['review']['tables'] if t['table_id'] == 'contract_benchmark')
    assert len(contract_tbl['rows']) == 1


def test_validation_rejects_invalid_refs_and_malformed_outputs():
    refs = {'E01': {'section_id': 'economics', 'table_id': 'current_economics', 'label': '수입'}}
    valid = _sample_valid_output(refs)
    assert ax_interp.validate_interpretation(valid, refs) is not None

    # Nonexistent ref
    bad_ref = deepcopy(valid)
    bad_ref['conclusion']['evidence_refs'] = ['E99']
    assert ax_interp.validate_interpretation(bad_ref, refs) is None

    # Empty refs
    empty_ref = deepcopy(valid)
    empty_ref['insights'][0]['evidence_refs'] = []
    assert ax_interp.validate_interpretation(empty_ref, refs) is None

    # Too many items (>3)
    too_many = deepcopy(valid)
    too_many['risks'] = [{'text': f'r{i}', 'evidence_refs': ['E01']} for i in range(4)]
    assert ax_interp.validate_interpretation(too_many, refs) is None

    # Empty text
    empty_text = deepcopy(valid)
    empty_text['conclusion']['text'] = '   '
    assert ax_interp.validate_interpretation(empty_text, refs) is None


def test_eligibility_policy_includes_and_excludes_expected_requests():
    rev = {'snapshot': {'snapshot_hash': 'a' * 64}, 'section_updates': {}}
    assert ax_interp.composite_scope([{'path': 'review', 'status': 'partial'}], rev) == 'integrated_review'
    assert ax_interp.composite_scope([{'path': 'diagnose', 'status': 'supported'}], None) == 'standalone_task'
    assert ax_interp.composite_scope([{'path': 'preliminary', 'status': 'partial'}], None) == 'standalone_task'
    assert ax_interp.composite_scope([{'path': 'comparables', 'status': 'partial'}], None) == 'standalone_task'

    # Excluded requests
    assert ax_interp.composite_scope([{'path': 'document', 'status': 'supported'}], rev) is None
    assert ax_interp.composite_scope([{'path': 'review', 'status': 'supported', 'presentation_only': True}], rev) is None
    assert ax_interp.composite_scope([{'path': 'comparables', 'status': 'supported', 'cohort_reselection': True}], rev) is None
    assert ax_interp.composite_scope([{'path': 'evidence', 'status': 'supported'}], rev) is None
    assert ax_interp.composite_scope([{'path': 'diagnose', 'status': 'needs_clarification'}], rev) is None
    assert ax_interp.composite_scope([{'path': None, 'status': 'out_of_scope'}], rev) is None
    assert ax_interp.composite_scope([{'path': 'review', 'status': 'blocked'}], None) is None


def test_composite_calls_gemini_at_most_once_and_falls_back_on_failure(monkeypatch):
    store = SessionStore(fixture)
    env = store.create('gocheok')
    base_rate = int(Decimal(env['view']['request']['scenario']['construction_rate_krw_m2']))

    calls = []

    def fake_generate(msg, prompt, schema, *, max_output_tokens=1024, temperature=None, deadline=None):
        calls.append((max_output_tokens, temperature))
        data = json.loads(msg)
        first_ref = data['results'][0]['evidence_id']
        return {
            'conclusion': {'text': '공사비 인상 시 부분 차액이 감소합니다.', 'evidence_refs': [first_ref]},
            'insights': [], 'risks': [], 'follow_up': [],
        }

    monkeypatch.setattr(ax_interp, 'generate_json', fake_generate)

    # Multi-task composite request -> at most 1 interpretation call
    res = workflow.execute(store, env['session_id'], {
        'operation_id': 'op-interp-1',
        'query_mode': 'composite',
        'tasks': [
            {'query': '유사사업 공사비 비교', 'depends_on': [], 'intent': {'path': 'comparables', 'purposes': ['construction_cost']}},
            {'query': '공사비 인상 분석', 'depends_on': [], 'intent': {'path': 'diagnose', 'construction_rate_krw_m2': str(base_rate + 100000)}},
        ],
    })
    assert len(calls) == 1
    assert calls[0] == (2048, 0.0)
    assert res['interpretation']['scope'] == 'standalone_task'
    assert res['interpretation']['conclusion']['text'] == '공사비 인상 시 부분 차액이 감소합니다.'

    # Model failure -> preserves original successful execution without error
    def failing_generate(*args, **kwargs):
        raise SessionError('ax_gemini_failed', 502)

    monkeypatch.setattr(ax_interp, 'generate_json', failing_generate)
    res_fb = workflow.execute(store, env['session_id'], {
        'operation_id': 'op-interp-fb',
        'query_mode': 'composite',
        'tasks': [{'query': '공사비 인상 분석', 'depends_on': [], 'intent': {'path': 'diagnose', 'construction_rate_krw_m2': str(base_rate + 100000)}}],
    })
    assert res_fb['status'] == 'supported'
    assert 'interpretation' not in res_fb


def test_global_compare_projects_eligible_while_discover_excluded(monkeypatch):
    store = SessionStore(fixture)
    g = store.create('gocheok')
    s = store.create('sindang')
    calls = []

    def fake_generate(msg, prompt, schema, *, max_output_tokens=1024, temperature=None, deadline=None):
        calls.append(1)
        data = json.loads(msg)
        eid = data['global_result']['tables'][0]['rows'][0]['evidence_id']
        return {
            'conclusion': {'text': '두 사업지의 부분 사업성 비교가 완료되었습니다.', 'evidence_refs': [eid]},
            'insights': [], 'risks': [], 'follow_up': [],
        }

    monkeypatch.setattr(ax_interp, 'generate_json', fake_generate)
    res = workflow.execute_global(store, {
        'operation_id': 'op-glob-cmp',
        'intent': {'path': 'compare_projects', 'projects': [
            {'session_id': g['session_id'], 'label': '고척4구역'},
            {'session_id': s['session_id'], 'label': '신당10구역'},
        ]},
    })
    assert len(calls) == 1
    assert res['interpretation']['scope'] == 'cross_project_comparison'
    assert ax_interp.interpret_global('탐색', {'path': 'discover', 'status': 'supported', 'tables': [{'id': 't', 'rows': [{}]}]}) is None
    assert ax_interp.interpret_global('재검토', {'path': 'reassess', 'status': 'supported', 'tables': [{'id': 't', 'rows': [{}]}]}) is None


def test_previous_section_updates_do_not_promote_standalone_search():
    rev = {'snapshot': {'snapshot_hash': 'a' * 64},
           'section_updates': {'economics': {'query_id': 'q1', 'stale': False}}}
    task = {'query_id': 'q1', 'path': 'diagnose', 'status': 'supported',
            'result': {'operation': 'economic_search'}}
    assert ax_interp.composite_scope([task], rev, review_updated=False) == 'standalone_task'
    assert ax_interp.composite_scope([task], rev, review_updated=True) == 'standalone_task'
    task['result'] = {}
    assert ax_interp.composite_scope([task], rev, review_updated=True) == 'integrated_review'


def test_stale_metadata_rows_and_task_results_not_sent():
    review = {
        'report': {'sections': [{'id': 'economics', 'table_ids': ['current_economics']},
                                {'id': 'risk', 'table_ids': ['risk_reverse']}],
                   'tables': [{'id': 'current_economics', 'sample': {'median': 123456789},
                               'p50_krw_m2': 987654321, 'rows': [{'value': 456789123}]},
                              {'id': 'risk_reverse', 'rows': [{'stale': True, 'comparison': [{'delta': 11223344}]},
                                                              {'comparison': [{'metric': 'revenue', 'delta': 42}]}]}]},
        'section_updates': {'economics': {'stale': True, 'query_id': 'q1'}},
    }
    payload, _, stale = ax_interp.build_compact_context('검토', review=review, results=[
        {'query_id': 'q1', 'path': 'diagnose', 'status': 'supported', 'result': {'value': 99887766}}])
    encoded = json.dumps(payload)
    assert all(str(value) not in encoded for value in (123456789, 987654321, 456789123, 11223344, 99887766))
    assert stale == ['economics', 'risk']
    assert 'stale_requires_reconfirmation' in encoded


def test_partial_refresh_reports_only_failed_section_and_allows_fresh_interpretation(monkeypatch):
    from services.ax.review import update_composite_review

    store = SessionStore(fixture)
    env = store.create('gocheok')
    initial = workflow.execute(store, env['session_id'], {
        'operation_id': 'initial-report', 'query_mode': 'composite',
        'tasks': [{'query': '수주 사전검토', 'depends_on': [], 'intent': {'path': 'review'}}],
    })['review']
    assert initial and not initial.get('section_updates')
    market = initial['snapshot']['sections']['comparisons']['market']
    task = dict(path='comparables', query_id='q1', status='partial',
                purposes=['market', 'construction_cost'],
                result=dict(outcomes=dict(market='reference_only', construction_cost='insufficient_data'),
                            purposes=dict(market=market, construction_cost={})))
    mixed = update_composite_review(env['view'], initial, [task], 'partial-refresh')
    assert mixed['section_updates']['market']['stale'] is False
    assert mixed['section_updates']['contracts']['stale'] is True
    assert 'summary' not in mixed['section_updates']

    def model(serialized, *args, **kwargs):
        payload = json.loads(serialized)
        tables = {table['table_id']: table for table in payload['review']['tables']}
        assert tables['contract_benchmark']['stale_requires_reconfirmation']
        assert 'rows' not in tables['contract_benchmark']
        ref = tables['current_economics']['rows'][0]['evidence_id']
        return _sample_valid_output({ref: None})

    monkeypatch.setattr(ax_interp, 'generate_json', model)
    interpreted = ax_interp.interpret_composite('일부 갱신', results=[task], review=mixed,
                                                operation_id='partial-refresh', review_updated=True)
    assert interpreted['scope'] == 'integrated_review'
    assert interpreted['stale'] is False
    assert 'contracts' in interpreted['stale_sections']
    assert ax_interp.composite_scope([task], mixed, review_updated=True, operation_id='other-turn') == 'standalone_task'

    retry = dict(task, status='supported', purposes=['construction_cost'],
                 result=dict(outcomes=dict(construction_cost='supported_benchmark'),
                             purposes=dict(construction_cost=initial['snapshot']['sections']['comparisons']['construction_cost'])))
    recovered = update_composite_review(env['view'], mixed, [retry], 'successful-retry')
    assert recovered['section_updates']['contracts']['stale'] is False
    assert recovered['section_updates']['contracts']['operation_id'] == 'successful-retry'
    assert recovered['section_updates']['market'] == mixed['section_updates']['market']
    failed = dict(path='review', query_id='q1', status='failed')
    retained = update_composite_review(env['view'], recovered, [failed], 'failed-report')
    assert all(update['stale'] and update['operation_id'] == 'failed-report'
               for update in retained['section_updates'].values())
    assert update_composite_review(env['view'], retained, [dict(failed, presentation_only=True)]) is retained


def test_optional_call_skipped_when_execution_budget_exhausted(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError('unexpected model call')
    monkeypatch.setattr(ax_interp, 'generate_json', unexpected)
    assert ax_interp.interpret_composite('검토', results=[{'path': 'diagnose', 'status': 'supported'}],
                                        review=None, operation_id='op', deadline=0) is None


def test_table_presence_does_not_drop_risk_or_legal_evidence():
    payload, _, _ = ax_interp.build_compact_context('검토', results=[
        {'path': 'diagnose', 'status': 'supported', 'tables': [{'id': 'legal_constraints',
          'candidate_application': [{'status': 'conditional'}], 'missing': ['site_identity'],
          'rows': [{'field': 'far'}]}], 'result': {'baseline_metrics': {'revenue': '0'},
          'assumption_findings': [{'reason': 'missing'}], 'reverse_results': [
              {'comparison': [{'metric': 'revenue', 'baseline': '100', 'alternative': '200', 'delta': '100'}]}]}}])
    task = payload['results'][0]
    assert task['tables'][0]['candidate_application'][0]['status'] == 'conditional'
    assert task['tables'][0]['missing'] == ['site_identity']
    assert task['result_details']['baseline_metrics']['revenue'] == '0원'
    assert task['result_details']['assumption_findings'][0]['reason'] == 'missing'
    assert task['result_details']['reverse_results'][0]['comparison'][0]['delta'] == '100원'


def test_reverse_grid_compaction_preserves_search_and_explicit_detail():
    row = {'search': {'lower': '100', 'upper': '200', 'step': '100'},
           'regions': [{'lower': '100', 'upper': '100'}], 'status': 'solved', 'best': '100',
           'evaluations': [{'value': '100', 'state': 'feasible'}, {'value': '200', 'state': 'infeasible'}]}
    compact = ax_interp._compact_risk_row(row, '역산 결과 해석')
    assert compact['search'] == row['search']
    assert compact['regions'] == row['regions']
    assert compact['evaluation_count'] == 2 and 'evaluations' not in compact
    assert ax_interp._compact_risk_row(row, '전체 격자 상세 분석')['evaluations'] == row['evaluations']


def test_row_stale_withholds_report_highlights():
    report = {'sections': [{'id': 'risk', 'table_ids': ['risk_reverse']},
                           {'id': 'summary', 'table_ids': ['review_highlights']}],
              'tables': [{'id': 'risk_reverse', 'rows': [{'stale': True, 'value': 123456789}]},
                         {'id': 'review_highlights', 'rows': [{'value': 123456789}]}]}
    payload, _, stale = ax_interp.build_compact_context('검토', review={'report': report})
    assert stale == ['risk']
    assert '123456789' not in json.dumps(payload)


def test_interpretation_transport_uses_remaining_budget(monkeypatch):
    from services.ax import gemini
    monkeypatch.setattr(gemini, 'monotonic', lambda: 100.0)
    timeout = gemini._remaining_timeout(108.0, 3, 15)
    assert timeout.total == 8.0
    assert timeout.connect_timeout == 3
    assert timeout.read_timeout == 8.0
    import pytest
    with pytest.raises(SessionError):
        gemini._remaining_timeout(100.0, 3, 15)


def test_legal_summary_delivery_is_bound_to_current_report_rows(monkeypatch):
    store = SessionStore(fixture)
    env = store.create('gocheok')
    original = '제1조\n해당 요건을 충족하는 경우 250% 이하로 한다.'
    legal_rows = [
        {'title': '서울특별시 조례', 'source_kind': 'municipal_ordinance_reference',
         'text': original, 'locator': '제1조', 'source_url': 'https://example.org/ordinance'},
        {'title': '서울특별시 계획', 'text': '다른 적용 조건', 'locator': 'PDF page 2'},
    ]
    build = controller.update_composite_review
    deterministic_tables = {}

    def sample_report(*args):
        result = build(*args)
        tables = {table['id']: table for table in result['report']['tables']}
        tables['legal_evidence']['rows'] = deepcopy(legal_rows)
        deterministic_tables.update(deepcopy(tables))
        return result

    monkeypatch.setattr(controller, 'update_composite_review', sample_report)
    calls = []

    def generate(msg, prompt, schema, **kwargs):
        calls.append(msg)
        if len(calls) == 2:
            raise SessionError('ax_gemini_failed', 502)
        payload = json.loads(msg)
        tables = {table['table_id']: table for table in payload['review']['tables']}
        rows = tables['legal_evidence']['rows']
        ref = rows[0]['evidence_id']
        assert rows[0]['text'] == original
        assert rows[0]['source_kind'] == legal_rows[0]['source_kind']
        assert 'legal_summaries' in schema['properties']
        output = _sample_valid_output({ref: None})
        output['legal_summaries'] = [
            {'text': '요건 충족 시 250% 이하', 'evidence_refs': [ref]},
            {'text': '잘못된 참조', 'evidence_refs': ['unknown']},
            {'text': '여러 행 참조', 'evidence_refs': [ref, rows[1]['evidence_id']]},
        ]
        return output

    monkeypatch.setattr(ax_interp, 'generate_json', generate)

    def run(operation_id):
        result = workflow.execute(store, env['session_id'], {
            'operation_id': operation_id, 'query_mode': 'composite',
            'tasks': [{'query': '사업지 통합 사전검토', 'depends_on': [], 'intent': {'path': 'review'}}],
        })
        return result, {t['id']: t for t in result['review']['report']['tables']}

    result, tables = run('op-legal-summary')
    row, omitted = tables['legal_evidence']['rows']
    assert result['interpretation']['scope'] == 'integrated_review'
    assert row == {**legal_rows[0], 'legal_summary': '요건 충족 시 250% 이하',
                   'legal_summary_evidence_id': result['interpretation']['conclusion']['evidence_refs'][0]}
    assert omitted == legal_rows[1]
    for key in ('current_economics', 'candidate_economics', 'legal_constraints'):
        assert tables[key] == deterministic_tables[key]

    result, tables = run('op-legal-fallback')
    assert result['status'] in ('supported', 'partial')
    assert tables['legal_evidence']['rows'] == legal_rows
    assert len(calls) == 2
