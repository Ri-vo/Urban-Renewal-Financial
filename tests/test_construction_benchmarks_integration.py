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
    build_construction_payment_weights,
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
from services.x1_consumer.finance_input import fixture_scope
from services.x1_consumer.session import binding as session_binding, calculate as session_calculate
from services.x1_consumer.sessions import SessionError


FIXTURE_PATH = Path(__file__).resolve().parents[1] / 'services' / 'x1_consumer' / 'presets' / 'illustrative_development.json'


def _base_request():
    req = json.loads(FIXTURE_PATH.read_text(encoding='utf-8'))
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
            'mode': 'recorded',
            'state': 'partial',
            'source_version': 'test-v1',
            'snapshot_id': 'snap-1',
            'records': [{
                'site_id': site_id,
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

    def test_direct_contract_precedence_and_verification_gates(self):
        req = _base_request()
        req['plan']['project_scope_type'] = 'redevelopment'
        req['plan']['max_above_ground_floors'] = 36
        req['plan']['max_underground_floors'] = 4

        # Valid consortium-derived total contract + contract duration takes precedence over benchmarks.
        contracts = [{
            'record_id': 'c-1',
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
        rec = recommend_for_session(_make_view(req, contracts=contracts))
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

        # Unverified VAT basis ('unknown') or ambiguous relationship must NOT count as direct contract evidence.
        bad_contracts = deepcopy(contracts)
        bad_contracts[0]['observation']['vat_basis'] = 'unknown'
        bad_contracts[0]['observation']['construction_duration_months'] = None
        rec_fallback = recommend_for_session(_make_view(req, contracts=bad_contracts))
        self.assertEqual(rec_fallback['cost']['classification'], 'supported_benchmark')
        self.assertEqual(rec_fallback['duration']['classification'], 'supported_benchmark')

    def test_scope_validation_and_missing_or_invalid_inputs_fail_closed(self):
        # Non-residential and residential_improvement must be blocked without fabricated fallback.
        for bad_scope in ('비주거', '주거환경개선', 'non_residential', 'residential_improvement', '도시정비형'):
            res = resolve_cost_assumption(province='서울특별시', project_type=bad_scope, households=None, total_gfa_m2=50000)
            self.assertEqual(res['classification'], 'insufficient_data')
            self.assertEqual(res['evidence_status'], 'unknown')
            self.assertIsNone(res['unit_rate_p50_krw_m2'])
            self.assertIsNone(res['total_construction_cost_krw'])

        # Urban_env with >= 30 households is allowed.
        ok_urban = resolve_cost_assumption(province='서울특별시', project_type='도시정비형', households=120, total_gfa_m2=20000)
        self.assertEqual(ok_urban['classification'], 'supported_benchmark')
        self.assertEqual(ok_urban['unit_rate_p50_krw_m2'], 2667401)

        # Invalid negative/zero inputs are rejected cleanly.
        invalid = resolve_cost_assumption(province='서울특별시', project_type='redevelopment', total_gfa_m2=-100)
        self.assertEqual(invalid['classification'], 'insufficient_data')
        self.assertIn('invalid_input:total_gfa_m2', invalid['reason'])

        invalid_dur = resolve_duration_assumption(province='서울특별시', above_floors=0)
        self.assertEqual(invalid_dur['classification'], 'insufficient_data')

        # Missing total_gfa_m2 keeps total_construction_cost_krw = None (never substitutes far_counted_gfa_m2).
        req = _base_request()
        req['plan']['areas'] = {k: None for k in req['plan']['areas']}
        req['plan']['areas']['legal_site_area_m2'] = '10000'
        req['plan']['areas']['assumed_far_percent'] = '250'
        rec = recommend_for_session(_make_view(req))
        self.assertEqual(rec['cost']['classification'], 'supported_benchmark')
        self.assertIsNone(rec['cost']['total_construction_cost_krw'])
        self.assertIn('total_gfa_m2_required_for_direct_construction_cost_krw', rec['cost']['warnings'])

    def test_reference_only_benchmarks_and_highrise_stress_warnings(self):
        # Non-Seoul cost + outside Seoul/Gyeonggi duration -> reference_only with explicit warnings.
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

    def test_payment_weights_exact_sum_and_end_to_end_finance_calculation_and_export(self):
        for template in ('uniform', 's_curve'):
            weights = build_construction_payment_weights(37, template=template)
            self.assertEqual(len(weights), 37)
            self.assertEqual(sum(Decimal(w) for w in weights), Decimal('1'))

        req = _base_request()
        # Simulate prior p33_construction_total to verify adoption removes it without double-counting.
        req['p33_construction_total'] = {
            'unit': 'KRW', 'status': 'assumed', 'value': 999999999,
            'as_of': '2026-01-01', 'note': 'old total',
        }
        req['plan']['project_scope_type'] = 'redevelopment'
        req['plan']['max_above_ground_floors'] = 28
        req['plan']['max_underground_floors'] = 3

        view = _make_view(req, province='서울특별시 송파구', project_type='재개발')
        rec = recommend_for_session(view)
        self.assertEqual(rec['cost']['classification'], 'supported_benchmark')
        self.assertEqual(rec['duration']['classification'], 'supported_benchmark')

        req_cost = build_cost_adoption_request(req, rec, percentile='p50')
        self.assertNotIn('p33_construction_total', req_cost)
        self.assertEqual(req_cost['scenario']['construction_rate_krw_m2'], '2667401')
        self.assertEqual(req_cost['plan']['construction_basis'], 'total_gfa_m2')
        self.assertEqual(req_cost['budget']['base_evidence']['construction']['vat_basis'], 'excluded')

        req_both = build_duration_adoption_request(
            req_cost,
            rec,
            construction_start=req_cost['scenario']['periods'][0],
            duration_source='p50',
            payment_template='s_curve',
            fill_new_months_zero=True,
        )
        # Ensure receipt_weights and budget weights stay valid (sum == 1) after period expansion.
        new_len = len(req_both['scenario']['periods'])
        self.assertEqual(sum(Decimal(w) for w in req_both['scenario']['payment_weights']), Decimal('1'))
        self.assertEqual(len(req_both['scenario']['receipt_weights']), new_len)

        token = session_binding(req_both)
        calc_result = session_calculate(req_both, token)
        self.assertEqual(calc_result['status'], 'calculated')
        construction_line = next(line for line in calc_result['lines'] if line['id'] == 'construction')
        gfa = Decimal(str(calc_result['quantity']['values']['total_gfa_m2']))
        expected_cost = int((gfa * Decimal('2667401')).quantize(Decimal('1')))
        self.assertEqual(construction_line['economic_total'], expected_cost)
        self.assertEqual(sum(construction_line['allocations']), expected_cost)
        self.assertTrue(any(BENCHMARK_VERSION in str(construction_line['provenance'].get('note')) for _ in [1]))

        # Verify investment projection & XLSX export preserve provenance and limitations.
        export_view = _make_view(req_both)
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
            'sections': ['summary', 'assumptions', 'economics', 'cashflow', 'debt', 'risk', 'sources'],
            'target': {
                'session_id': 's-1',
                'event_version': 2,
                'revision': 2,
                'request_sequence': 1,
                'site_id': req_both['plan']['site_id'],
                'site_version': '1',
                'catalog_version': 'test-v1',
                'source_snapshot': 'snap-1',
                'binding': token,
            },
        }
        tables = project_export_tables(export_view, export_meta, None, None, None, calc_result['limitations'])
        assumption_rows = tables['sheets']['assumptions'][0]['rows']
        self.assertTrue(any('공사비 벤치마크' in str(r[0]) and BENCHMARK_VERSION in str(r[2]) for r in assumption_rows))
        self.assertTrue(any('공사기간 벤치마크' in str(r[0]) for r in assumption_rows))
        xlsx_bytes = render_xlsx(tables, export_meta, threading.Event())
        self.assertGreater(len(xlsx_bytes), 5000)


if __name__ == '__main__':
    unittest.main()
