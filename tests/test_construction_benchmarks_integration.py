"""End-to-end integration tests for R1-R3 construction cost and duration benchmarks."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import threading
import unittest

from domain.finance.construction_benchmarks import (
    BENCHMARK_VERSION,
    resolve_combined_assumptions,
    resolve_cost_assumption,
    resolve_duration_assumption,
)
from domain.quantity import c1_engine as c1
from services.review_ui.construction_benchmarks import (
    build_cost_adoption_request,
    build_duration_adoption_request,
    recommend_for_session,
)
from services.review_ui.investment_projection import AXES as EXPORT_AXES, project as project_export_tables
from services.review_ui.investment_xlsx import render as render_xlsx
from services.x1_consumer.finance_input import convert_legacy_request, fixture_scope
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.session import binding as session_binding, calculate as session_calculate
from services.x1_consumer.sessions import SessionError


FIXTURE_PATH = Path(__file__).resolve().parents[1] / 'services' / 'x1_consumer' / 'presets' / 'illustrative_development.json'


def _base_request():
    req = convert_legacy_request(json.loads(FIXTURE_PATH.read_text(encoding='utf-8')))
    req['finance']['loan']['interest_mode'] = 'explicit_schedule'
    for row in req['finance']['schedule']:
        row['interest_paid'] = {'value': 0, 'status': 'assumed', 'unit': 'KRW', 'as_of': '2026-11-05', 'note': '사용자 명시 입력'}
    req['semantic_scope'] = fixture_scope(req)
    return req


def _make_view(request, *, province='서울특별시 강남구', project_type='재개발', contracts=None, observations=None):
    site_id = request['plan']['site_id']
    return {
        'revision': 1,
        'request': request,
        'result': None,
        'mapping': {'site_id': site_id},
        'finance_safety': {'warnings': [], 'unsupported': []},
        'claim_boundary': {
            'axes': {
                key: {'state': 'unverified', 'reason': 'catalogued_snapshot'}
                for key in EXPORT_AXES
            }
        },
        'source': {
            'contract_version': 'b1-data-v1',
            'source': 'sites',
            'mode': 'recorded',
            'state': 'partial',
            'freshness': {'retrieval': 'recorded', 'reference': 'unverified'},
            'source_version': 'test-v1',
            'snapshot_id': 'snap-1',
            'records': [{
                'site_id': site_id,
                'version': '1',
                'fields': {
                    'site_name': {'value': '테스트 구역', 'evidence': {'status': 'unverified', 'reference_date': '2026-10-31', 'source_url': 'https://example.com'}},
                    'district': {'value': province, 'evidence': {'status': 'unverified', 'reference_date': '2026-10-31', 'source_url': 'https://example.com'}},
                    'project_type': {'value': project_type, 'evidence': {'status': 'unverified', 'reference_date': '2026-10-31', 'source_url': 'https://example.com'}},
                },
            }],
            'project_review': {
                'catalog_context': {'project_type': project_type},
                'basic_information': {'fields': {'시도': province, '계획세대수': request['plan']['total_units']}},
                'observations': observations or [],
                'external_evidence': {'contracts': contracts or []},
            },
        },
    }


class TestConstructionBenchmarksIntegration(unittest.TestCase):
    def test_c1_plan_optional_extensions_backward_compatible_and_validated(self):
        req = _base_request()
        base_q = c1.calculate(req['plan'])
        extended_plan = deepcopy(req['plan'])
        extended_plan.update({
            'project_scope_type': 'redevelopment',
            'max_above_ground_floors': 36,
            'max_underground_floors': 4,
        })
        ext_q = c1.calculate(extended_plan)
        self.assertEqual(ext_q['values']['total_gfa_m2'], base_q['values']['total_gfa_m2'])

        bad_scope = deepcopy(req['plan'])
        bad_scope['project_scope_type'] = 'fabricated_type'
        with self.assertRaises(c1.ContractError):
            c1.calculate(bad_scope)

        bad_floors = deepcopy(req['plan'])
        bad_floors['max_above_ground_floors'] = 0
        with self.assertRaises(c1.ContractError):
            c1.calculate(bad_floors)

    def test_direct_contract_precedence_distinguishes_verified_from_candidate_and_missing_validity(self):
        req = _base_request()
        req['plan']['project_scope_type'] = 'redevelopment'
        req['plan']['max_above_ground_floors'] = 36
        req['plan']['max_underground_floors'] = 4

        # Unconfirmed 'candidate' must NOT receive verified direct-contract precedence.
        candidate_contracts = [{
            'record_id': 'c-cand',
            'receipt_no': '20260101000123',
            'relationship': 'candidate',
            'status': 'disclosure_available',
            'publication_date': '2026-01-15',
            'observation': {
                'is_latest_valid': True,
                'classification': 'initial',
                'total_amount_krw': None,
                'derived_total_amount_krw': 320_000_000_000,
                'participation_ratio': 0.55,
                'contractor_share_evidence': '당사 지분 55%',
                'vat_basis': 'excluded',
                'contract_date': '2026-01-15',
                'public_disclosure_url': 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260101000123',
                'construction_duration_months': 42,
            },
        }]
        rec_cand = recommend_for_session(_make_view(req, contracts=candidate_contracts))
        self.assertEqual(rec_cand['cost']['classification'], 'supported_benchmark')
        self.assertEqual(rec_cand['duration']['classification'], 'supported_benchmark')
        self.assertEqual(len(rec_cand['unconfirmed_contract_candidates']), 1)

        # Missing is_latest_valid (None) must NOT be accepted even when relationship == 'verified'.
        missing_validity = deepcopy(candidate_contracts)
        missing_validity[0]['relationship'] = 'verified'
        del missing_validity[0]['observation']['is_latest_valid']
        rec_missing_val = recommend_for_session(_make_view(req, contracts=missing_validity))
        self.assertEqual(rec_missing_val['cost']['classification'], 'supported_benchmark')

        # Verified contract with explicit is_latest_valid=True takes precedence and blocks override.
        verified_contracts = deepcopy(candidate_contracts)
        verified_contracts[0]['relationship'] = 'verified'
        rec = recommend_for_session(_make_view(req, contracts=verified_contracts))
        self.assertEqual(rec['combined_classification'], 'direct_contract_evidence')
        self.assertEqual(rec['cost']['classification'], 'direct_contract_evidence')
        self.assertEqual(rec['cost']['total_construction_cost_krw'], 320_000_000_000)
        self.assertEqual(rec['cost']['pricing_mode'], 'initial_consortium_total')
        self.assertEqual(rec['duration']['classification'], 'direct_contract_evidence')
        self.assertEqual(rec['duration']['base_months_rounded'], 42)

        with self.assertRaises(SessionError) as ctx_cost:
            build_cost_adoption_request(req, rec)
        self.assertEqual(ctx_cost.exception.code, 'direct_contract_evidence_takes_precedence')

        with self.assertRaises(SessionError) as ctx_dur:
            build_duration_adoption_request(req, rec, construction_start='2026-06')
        self.assertEqual(ctx_dur.exception.code, 'direct_contract_evidence_takes_precedence')

        # Unverified VAT basis ('unknown') must NOT count as direct contract evidence.
        bad_vat = deepcopy(verified_contracts)
        bad_vat[0]['observation']['vat_basis'] = 'unknown'
        bad_vat[0]['observation']['construction_duration_months'] = None
        rec_fallback = recommend_for_session(_make_view(req, contracts=bad_vat))
        self.assertEqual(rec_fallback['cost']['classification'], 'supported_benchmark')
        self.assertEqual(rec_fallback['duration']['classification'], 'supported_benchmark')

    def test_scope_validation_and_missing_or_invalid_inputs_fail_closed(self):
        for bad_scope in ('비주거', '주거환경개선', 'non_residential', 'residential_improvement', '도시정비형'):
            res = resolve_cost_assumption(province='서울특별시', project_type=bad_scope, households=None, total_gfa_m2=50000)
            self.assertEqual(res['classification'], 'insufficient_data')
            self.assertEqual(res['evidence_status'], 'unknown')
            self.assertIsNone(res['unit_rate_p50_krw_m2'])
            self.assertIsNone(res['total_construction_cost_krw'])

        ok_urban = resolve_cost_assumption(province='서울특별시', project_type='도시정비형', households=120, total_gfa_m2=20000)
        self.assertEqual(ok_urban['classification'], 'supported_benchmark')
        self.assertEqual(ok_urban['unit_rate_p50_krw_m2'], 2667401)

        invalid = resolve_cost_assumption(province='서울특별시', project_type='redevelopment', total_gfa_m2=-100)
        self.assertEqual(invalid['classification'], 'insufficient_data')
        self.assertIn('invalid_input:total_gfa_m2', invalid['reason'])

        invalid_dur = resolve_duration_assumption(province='서울특별시', above_floors=0)
        self.assertEqual(invalid_dur['classification'], 'insufficient_data')

        req = _base_request()
        req['plan']['areas'] = {k: None for k in req['plan']['areas']}
        req['plan']['areas']['legal_site_area_m2'] = '10000'
        req['plan']['areas']['assumed_far_percent'] = '250'
        rec = recommend_for_session(_make_view(req))
        self.assertEqual(rec['cost']['classification'], 'supported_benchmark')
        self.assertIsNone(rec['cost']['total_construction_cost_krw'])
        self.assertIn('total_gfa_m2_required_for_direct_construction_cost_krw', rec['cost']['warnings'])

    def test_spatial_reuse_and_latest_committed_plan_over_stale_result(self):
        req = _base_request()
        req['plan']['project_scope_type'] = 'redevelopment'
        # Update committed DevelopmentPlan GFA while leaving stale result with an old GFA.
        req['plan']['areas']['below_grade_gfa_m2'] = '5000'
        view = _make_view(req, province='서울특별시 송파구', project_type='재개발')
        view['source']['project_review']['regional_evidence'] = {
            'assumptions': {'total_units': {'value': 450}},
        }
        view['source']['project_review']['basic_information']['fields'].update({
            '지상층수': '38',
            '지하층수': '5',
        })
        view['result'] = {
            'quantity': {'values': {'total_gfa_m2': '1.0', 'total_units': 10}},
        }

        rec = recommend_for_session(view)
        # Must use committed DevelopmentPlan total_gfa_m2 (not stale result '1.0'),
        # and reuse catalog/basic_information floor counts -> Rule 0 (36F+).
        expected_gfa = c1.calculate(req['plan'])['values']['total_gfa_m2']
        self.assertEqual(Decimal(rec['inputs_used']['total_gfa_m2']), expected_gfa)
        self.assertEqual(rec['inputs_used']['above_floors'], 38)
        self.assertEqual(rec['inputs_used']['below_floors'], 5)
        self.assertEqual(rec['duration']['rule_id'], 'rule_0_highrise_override')
        self.assertIn('high_rise_ge_35f_consider_p75_stress', rec['cost']['warnings'])
        self.assertIn('deep_basement_ge_5f_consider_p75_stress', rec['cost']['warnings'])

    def test_reference_only_benchmarks_and_highrise_stress_warnings(self):
        combined = resolve_combined_assumptions(
            province='부산광역시 해운대구',
            project_type='재개발',
            households=450,
            total_gfa_m2=65000,
            above_floors=38,
            below_floors=5,
        )
        self.assertEqual(combined['combined_classification'], 'reference_only')
        self.assertEqual(combined['cost']['classification'], 'reference_only')
        self.assertEqual(combined['cost']['selected_key'], 'non_seoul')
        self.assertIn('high_rise_ge_35f_consider_p75_stress', combined['cost']['warnings'])
        self.assertIn('deep_basement_ge_5f_consider_p75_stress', combined['cost']['warnings'])
        self.assertIn('limited_non_seoul_sample_n7_mostly_gyeonggi_incheon', combined['cost']['warnings'])
        self.assertEqual(combined['duration']['classification'], 'reference_only')
        self.assertEqual(combined['duration']['rule_id'], 'rule_0_highrise_override')
        self.assertIn('outside_seoul_gyeonggi_unvalidated_region', combined['duration']['warnings'])

    def test_spatial_recommend_adopt_recalculate_undo_and_export_flow(self):
        req = _base_request()
        req['scenario']['construction_rate_krw_m2'] = None
        req['p33_construction_total'] = {
            'unit': 'KRW', 'status': 'assumed', 'value': 999999999,
            'as_of': '2026-01-01', 'note': 'old total',
        }
        view = _make_view(req, province='서울특별시 송파구', project_type='재개발')
        source = view['source']
        mapping = {
            'site_id': req['plan']['site_id'],
            'site_version': '1',
            'snapshot_id': source['snapshot_id'],
            'plan_site_id': req['plan']['site_id'],
            'basis': 'test-mapping',
        }
        pipeline = Pipeline(source, req, mapping, None)

        # 1. Spatial edit on DevelopmentPlan
        spatial_req = deepcopy(pipeline.view()['request'])
        spatial_req['plan']['project_scope_type'] = 'redevelopment'
        spatial_req['plan']['max_above_ground_floors'] = 28
        spatial_req['plan']['max_underground_floors'] = 3
        pipeline.edit(pipeline.revision, spatial_req)

        # 2. Recommend from latest committed DevelopmentPlan
        rec = recommend_for_session(pipeline.view())
        self.assertEqual(rec['cost']['classification'], 'supported_benchmark')
        self.assertEqual(rec['duration']['classification'], 'supported_benchmark')

        # 3. Adopt cost benchmark via server-owned command (clears p33_construction_total, sets total_gfa_m2 & vat excluded)
        pre_cost_plan_ver = pipeline.view()['request']['plan']['version']
        pre_cost_scen_ver = pipeline.view()['request']['scenario']['version']
        cost_req = build_cost_adoption_request(pipeline.view()['request'], rec, percentile='p50')
        self.assertNotIn('p33_construction_total', cost_req)
        self.assertEqual(cost_req['scenario']['construction_rate_krw_m2'], '2667401')
        self.assertEqual(cost_req['plan']['construction_basis'], 'total_gfa_m2')
        self.assertEqual(cost_req['budget']['base_evidence']['construction']['vat_basis'], 'excluded')
        pipeline.adopt_construction_benchmark(pipeline.revision, cost_req)
        after_cost = pipeline.view()['request']
        self.assertEqual(after_cost['scenario']['version'], pre_cost_scen_ver + 1)
        self.assertEqual(after_cost['scenario']['plan_version'], after_cost['plan']['version'])
        # If construction_basis changed, plan.version increments; if already total_gfa_m2, plan.version stays unchanged.
        expected_plan_ver = pre_cost_plan_ver + (1 if cost_req['plan'] != pipeline.history[-1][0]['plan'] else 0)
        self.assertEqual(after_cost['plan']['version'], expected_plan_ver)

        # 4. Adopt duration benchmark via server-owned command -> preserves existing weights & keeps new months unknown
        old_periods = list(after_cost['scenario']['periods'])
        old_payment_weights = list(after_cost['scenario']['payment_weights'])
        dur_req = build_duration_adoption_request(
            pipeline.view()['request'],
            rec,
            construction_start=old_periods[6],
            duration_source='p75',
        )
        new_periods = dur_req['scenario']['periods']
        self.assertGreater(len(new_periods), len(old_periods))
        self.assertEqual(dur_req['scenario']['payment_weights'][:len(old_periods)], old_payment_weights)
        self.assertTrue(all(w is None for w in dur_req['scenario']['payment_weights'][len(old_periods):]))
        added_row = dur_req['finance']['schedule'][-1]
        self.assertEqual(added_row['fees_paid']['status'], 'unknown')
        self.assertIsNone(added_row['fees_paid']['value'])
        pipeline.adopt_construction_benchmark(pipeline.revision, dur_req)
        after_dur = pipeline.view()['request']
        self.assertEqual(after_dur['plan']['version'], after_cost['plan']['version'])
        self.assertEqual(after_dur['scenario']['version'], after_cost['scenario']['version'] + 1)
        self.assertEqual(after_dur['scenario']['plan_version'], after_dur['plan']['version'])

        # 5. Explicitly complete unknown monthly inputs (without undoing duration adoption) & recalculate
        completed_req = deepcopy(pipeline.view()['request'])
        extra_months = len(new_periods) - len(old_periods)
        for m_idx in range(len(old_periods), len(new_periods)):
            row = completed_req['finance']['schedule'][m_idx]
            for flow_key in ('fees_paid', 'interest_paid'):
                row[flow_key] = {'value': 0, 'status': 'assumed', 'unit': 'KRW', 'as_of': '2026-12-05', 'note': '사용자 명시 입력'}
            completed_req['scenario']['payment_weights'][m_idx] = '0'
            completed_req['scenario']['receipt_weights'][m_idx] = '0'
            for side in ('revenues', 'costs'):
                for item in completed_req['budget'][side].values():
                    item['weights'][m_idx] = '0'
        pipeline.edit(pipeline.revision, completed_req)

        # Both cost and duration benchmark provenance remain intact after completing unknown months
        after_complete = pipeline.view()['request']
        self.assertIn('cost', after_complete['construction_benchmark'])
        self.assertIn('duration', after_complete['construction_benchmark'])

        token = session_binding(after_complete)
        calc_result = session_calculate(after_complete, token)
        self.assertEqual(calc_result['status'], 'calculated')
        self.assertEqual(len(calc_result['periods']), len(new_periods))
        construction_line = next(line for line in calc_result['lines'] if line['id'] == 'construction')
        gfa = Decimal(str(calc_result['quantity']['values']['total_gfa_m2']))
        expected_cost = int((gfa * Decimal('2667401')).quantize(Decimal('1')))
        self.assertEqual(construction_line['economic_total'], expected_cost)
        self.assertEqual(sum(construction_line['allocations']), expected_cost)
        self.assertEqual(len(construction_line['allocations']), len(new_periods))
        self.assertTrue(BENCHMARK_VERSION in str(construction_line['provenance'].get('note')))

        # 6. Export with BOTH cost & duration benchmarks adopted preserves provenance & limitations
        export_view = _make_view(after_complete)
        export_view['result'] = calc_result
        export_meta = {
            'export_id': 'exp-1',
            'contract_version': 'investment-export-1',
            'template_version': 'v1',
            'scope': 'finance',
            'snapshot_kind': 'current',
            'run_id': 'run-1',
            'snapshot_hash': 'hash-1',
            'analysis_reference_date': '2026-10-31',
            'generated_at': '2026-12-05T18:00:00Z',
            'decision': {'value': 'continue', 'note': '테스트 검토'},
            'comparison': None,
            'sections': ['summary', 'assumptions', 'economics', 'cashflow', 'risk', 'sources'],
            'target': {
                'session_id': 's-1',
                'event_version': 2,
                'revision': pipeline.revision,
                'request_sequence': 1,
                'site_id': after_complete['plan']['site_id'],
                'site_version': '1',
                'catalog_version': 'test-v1',
                'source_snapshot': 'snap-1',
                'binding': token,
            },
        }
        tables = project_export_tables(export_view, export_meta, None, None, None, calc_result['limitations'])
        assumption_rows = tables['sheets']['assumptions'][0]['rows']
        self.assertTrue(any('공사비 벤치마크' in str(r[0]) and BENCHMARK_VERSION in str(r[2]) for r in assumption_rows))
        self.assertTrue(any('공사기간 벤치마크' in str(r[0]) and f'{len(new_periods)}개월' not in str(r[0]) and BENCHMARK_VERSION in str(r[6]) for r in assumption_rows))
        xlsx_bytes = render_xlsx(tables, export_meta, threading.Event())
        self.assertGreater(len(xlsx_bytes), 5000)

        # 7. Provenance invalidation on manual edits & Undo restoration
        # 7a. Manual construction_rate edit invalidates cost provenance while preserving duration provenance
        manual_cost = deepcopy(pipeline.view()['request'])
        manual_cost['scenario']['construction_rate_krw_m2'] = '2500000'
        pipeline.edit(pipeline.revision, manual_cost)
        after_manual_cost = pipeline.view()['request']
        self.assertNotIn('cost', after_manual_cost.get('construction_benchmark') or {})
        self.assertIn('duration', after_manual_cost.get('construction_benchmark') or {})
        self.assertEqual(after_manual_cost['budget']['base_evidence']['construction']['source_ref'], 'user-input-construction')

        # Undo restores cost provenance & rate
        pipeline.undo(pipeline.revision)
        undone_cost = pipeline.view()['request']
        self.assertEqual(undone_cost['scenario']['construction_rate_krw_m2'], '2667401')
        self.assertIn('cost', undone_cost['construction_benchmark'])
        self.assertTrue(undone_cost['budget']['base_evidence']['construction']['source_ref'].startswith(BENCHMARK_VERSION))

        # 7b. Manual construction_end edit invalidates duration provenance while preserving cost provenance
        manual_dur = deepcopy(pipeline.view()['request'])
        manual_dur['project_schedule']['construction_end'] = new_periods[-2]
        pipeline.edit(pipeline.revision, manual_dur)
        after_manual_dur = pipeline.view()['request']
        self.assertIn('cost', after_manual_dur.get('construction_benchmark') or {})
        self.assertNotIn('duration', after_manual_dur.get('construction_benchmark') or {})

        # Undo restores duration provenance & construction_end with consistent versions
        pipeline.undo(pipeline.revision)
        undone_dur = pipeline.view()['request']
        self.assertIn('duration', undone_dur['construction_benchmark'])
        self.assertEqual(undone_dur['project_schedule']['construction_end'], dur_req['project_schedule']['construction_end'])
        self.assertEqual(undone_dur['scenario']['plan_version'], undone_dur['plan']['version'])

        # 8. Cost adoption when plan.construction_basis changes increments plan.version & scenario.version, and Undo restores
        basis_req = deepcopy(pipeline.view()['request'])
        basis_req['plan']['construction_basis'] = 'explicit'
        basis_req['plan']['construction_basis_area_m2'] = '10000'
        pipeline.edit(pipeline.revision, basis_req)
        pre_p_ver = pipeline.view()['request']['plan']['version']
        pre_s_ver = pipeline.view()['request']['scenario']['version']
        re_cost_req = build_cost_adoption_request(pipeline.view()['request'], rec, percentile='p50')
        pipeline.adopt_construction_benchmark(pipeline.revision, re_cost_req)
        adopted_with_plan_change = pipeline.view()['request']
        self.assertEqual(adopted_with_plan_change['plan']['version'], pre_p_ver + 1)
        self.assertEqual(adopted_with_plan_change['scenario']['plan_version'], pre_p_ver + 1)
        self.assertEqual(adopted_with_plan_change['scenario']['version'], pre_s_ver + 1)
        pipeline.undo(pipeline.revision)
        undone_plan_change = pipeline.view()['request']
        self.assertEqual(undone_plan_change['plan']['construction_basis'], 'explicit')
        self.assertEqual(undone_plan_change['plan']['version'], pre_p_ver + 2)
        self.assertEqual(undone_plan_change['scenario']['plan_version'], undone_plan_change['plan']['version'])

    def test_benchmark_adoption_without_prior_semantic_scope_and_rebind_preservation(self):
        from services.review_ui.selection import build_rebound
        from services.review_ui.sources import inspect as inspect_sources
        req = _base_request()
        req.pop('semantic_scope', None)
        rec = recommend_for_session(_make_view(req))
        self.assertEqual(rec['cost']['classification'], 'supported_benchmark')
        adopted = build_cost_adoption_request(req, rec, percentile='p50')
        self.assertEqual(adopted['semantic_scope']['cost_finance']['construction']['includes_finance'], False)
        out = session_calculate(adopted, session_binding(adopted))
        self.assertIsNone(out.get('semantic_reason'))
        self.assertIsNotNone(out['economics']['cost_before_finance'])

        # Rebinding construction_rate preserves origin includes_finance without fabricating False when unset
        source = inspect_sources('recorded')['response']
        source['records'] = source['records'][:1]
        origin_unresolved = deepcopy(adopted)
        origin_unresolved['plan']['site_id'] = source['records'][0]['site_id']
        origin_unresolved['scenario']['site_id'] = source['records'][0]['site_id']
        origin_unresolved.pop('semantic_scope', None)
        dest = deepcopy(origin_unresolved)
        dest['scenario']['construction_rate_krw_m2'] = None
        dest['budget']['base_evidence']['construction']['status'] = 'unknown'
        dest['semantic_scope'] = fixture_scope(adopted)
        rebound = build_rebound(source, origin_unresolved, ['construction_rate'], destination=dest)
        self.assertIsNone(rebound.request['semantic_scope']['cost_finance']['construction']['includes_finance'])


if __name__ == '__main__':
    unittest.main()
