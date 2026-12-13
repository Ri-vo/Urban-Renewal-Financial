from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from services.data_adapter.service import DataService
from services.x1_consumer.session import Session, source_view

ROOT = Path(__file__).resolve().parents[2]


class X1Tests(unittest.TestCase):
    def setUp(self):
        self.response = DataService(now='2026-11-05T10:00:00+00:00').query('sites',mode='mock')
        from .finance_input import convert_legacy_request, fixture_scope
        self.request = convert_legacy_request(json.loads((ROOT/'services/x1_consumer/fixtures/synthetic_financed.json').read_text()))
        self.request['semantic_scope']=fixture_scope(self.request)
        site = self.response['records'][0]
        self.mapping = dict(site_id=site['site_id'],site_version=site['version'],
            snapshot_id=self.response['snapshot_id'],plan_site_id=self.request['plan']['site_id'],
            basis='Explicit synthetic integration mapping; not observed legal membership')
        self.session = Session(self.response,self.request,self.mapping)

    def test_finance_cost_input_modes_keep_monthly_and_economic_dependencies_separate(self):
        from .session import binding, calculate

        request = deepcopy(self.request)
        monthly = calculate(request, binding(request))
        schedule = deepcopy(request['finance']['schedule'])
        revenue = monthly['economics']['revenue']
        cost = monthly['economics']['cost_before_finance']

        def assumed(value):
            return dict(value=value, unit='KRW', status='assumed', note='가상 검증 금액', as_of='2026-12-10')

        old_binding = binding(request)
        for assumption in (
            dict(mode='unknown'), dict(mode='excluded'), dict(mode='total', total=assumed(0)),
            dict(mode='total', total=assumed(11)), dict(mode='range', lower=assumed(5), upper=assumed(17)),
        ):
            with self.subTest(mode=assumption['mode']):
                request['finance']['cost_assumption'] = assumption
                self.assertNotEqual(binding(request), old_binding)
                stale = calculate(request, old_binding)
                self.assertNotIn('finance_cost_scenarios', stale)
                out = calculate(request, binding(request))
                self.assertIsNone(out['periods'])
                self.assertNotIn('maximum_cash_deficit', out)
                self.assertEqual(out['input_snapshot']['finance']['schedule'], schedule)
                metrics = out['scoped_metrics']
                self.assertEqual(metrics['scoped_margin_before_finance'], revenue - cost)
                if assumption['mode'] == 'total':
                    amount = assumption['total']['value']
                    self.assertEqual(metrics['finance_cost'], amount)
                    self.assertEqual(metrics['scoped_margin_after_finance'], revenue - cost - amount)
                else:
                    self.assertNotIn('finance_cost', metrics)
                    self.assertNotIn('scoped_margin_after_finance', metrics)
                if assumption['mode'] == 'range':
                    lower, upper = out['finance_cost_scenarios'].values()
                    self.assertEqual(lower['scoped_margin_after_finance'], revenue - cost - 5)
                    self.assertEqual(upper['scoped_margin_after_finance'], revenue - cost - 17)
        request['finance']['cost_assumption'] = dict(mode='monthly')
        restored = calculate(request, binding(request))
        self.assertEqual(restored['economics'], monthly['economics'])
        for current, original in zip(restored['periods'], monthly['periods'], strict=True):
            self.assertEqual({k: v for k, v in current.items() if k != 'interest_provenance'},
                             {k: v for k, v in original.items() if k != 'interest_provenance'})

    def test_total_financing_cost_allocation_methods_and_invariants(self):
        from .session import binding, calculate

        def assumed(value):
            return dict(value=value, unit='KRW', status='assumed', note='사업성 분석 총액 가정', as_of='2026-12-14')

        base = deepcopy(self.request)
        # C1: Zero opening cash project-level simulation assumption with mirrored scenario field.
        base['finance']['opening_cash'] = dict(value=0, unit='KRW', status='assumed',
                                               note='사업단위 시뮬레이션 가정(기초 현금 0원).', as_of='2026-12-14')
        base['scenario']['opening_cash_krw'] = 0
        # Keep non-zero legacy schedule entries to verify zero double counting and preservation.
        original_schedule = deepcopy(base['finance']['schedule'])
        # Make construction outflows precede revenue receipts so deficit exists in months 1-2.
        base['scenario']['receipt_weights'] = ['0', '0', '1']
        base['scenario']['payment_weights'] = ['0.5', '0.5', '0']
        base['finance']['cost_assumption'] = dict(mode='total', total=assumed(100), allocation_method='cumulative_deficit')

        b1 = binding(base)
        out = calculate(base, b1)
        self.assertEqual(out['status'], 'calculated')
        self.assertEqual(out['economics']['finance_cost'], 100)
        # Stored monthly schedule is preserved without double counting.
        self.assertEqual(out['input_snapshot']['finance']['schedule'], original_schedule)
        rows = out['periods']
        # D_0 = 0 -> month 1 financing cost must be 0; total is conserved exactly in integer KRW.
        self.assertEqual(rows[0]['financing_cost'], 0)
        self.assertEqual(sum(r['financing_cost'] for r in rows), 100)
        # Aggregate financing cost is never arbitrarily classified as interest or fees.
        for r in rows:
            self.assertIsNone(r['interest_paid'])
            self.assertIsNone(r['fees_paid'])
            self.assertEqual(r['financing_cf'], -r['financing_cost'])
        # Verify CF_t = R_t - C_t - F_t and maximum_cash_deficit from zero opening cash.
        running = 0
        for r in rows:
            running += r['receipts'] - r['payments'] - r['financing_cost']
            self.assertEqual(r['closing_cash'], running)
            self.assertEqual(r['cash_deficit'], max(0, -running))
        self.assertEqual(out['maximum_cash_deficit'], max(r['cash_deficit'] for r in rows))

        # Earlier revenue receipt shifts deficit weights and invalidates prior binding.
        early_rev = deepcopy(base)
        early_rev['scenario']['receipt_weights'] = ['0.5', '0', '0.5']
        self.assertNotEqual(binding(early_rev), b1)
        self.assertEqual(calculate(early_rev, b1)['status'], 'stale')
        out_early = calculate(early_rev, binding(early_rev))
        self.assertEqual(out_early['status'], 'calculated')
        self.assertEqual(sum(r['financing_cost'] for r in out_early['periods']), 100)
        self.assertNotEqual([r['financing_cost'] for r in out_early['periods']],
                            [r['financing_cost'] for r in rows])

        # Construction payment concentration change shifts deficit-based allocation.
        front_loaded = deepcopy(base)
        front_loaded['scenario']['payment_weights'] = ['0.9', '0.1', '0']
        out_front = calculate(front_loaded, binding(front_loaded))
        self.assertEqual(out_front['status'], 'calculated')
        self.assertEqual(sum(r['financing_cost'] for r in out_front['periods']), 100)
        self.assertGreater(out_front['periods'][1]['financing_cost'], rows[1]['financing_cost'])

        # Uniform allocation conserves total exactly across months (100 across 3 months -> 34, 33, 33).
        uni = deepcopy(base)
        uni['finance']['cost_assumption'] = dict(mode='total', total=assumed(100), allocation_method='uniform')
        out_uni = calculate(uni, binding(uni))
        self.assertEqual(out_uni['status'], 'calculated')
        self.assertEqual([r['financing_cost'] for r in out_uni['periods']], [34, 33, 33])

        # Manual timing preserves the aggregate financing assumption and follows cost changes.
        manual = deepcopy(base)
        manual['finance']['cost_assumption'] = dict(mode='total', total=assumed(101), allocation_method='manual',
            allocation_weights=dict(zip(manual['scenario']['periods'], ['0.25', '0.25', '0.5'])))
        out_manual = calculate(manual, binding(manual))
        self.assertEqual(out_manual['status'], 'calculated')
        self.assertEqual(sum(r['financing_cost'] for r in out_manual['periods']), 101)
        self.assertEqual(out_manual['economics']['finance_cost'], 101)
        self.assertTrue(all(r['interest_paid'] is None and r['fees_paid'] is None for r in out_manual['periods']))
        manual['finance']['cost_assumption']['total'] = assumed(200)
        resized = calculate(manual, binding(manual))
        self.assertEqual([r['financing_cost'] for r in resized['periods']], [50, 50, 100])

        # Zero funding deficit with positive financing cost explicitly blocks deficit allocation.
        no_deficit = deepcopy(base)
        no_deficit['scenario']['receipt_weights'] = ['1', '0', '0']
        no_deficit['scenario']['payment_weights'] = ['0', '0.5', '0.5']
        out_nd = calculate(no_deficit, binding(no_deficit))
        self.assertEqual(out_nd['status'], 'blocked_missing_inputs')
        self.assertIn('finance.deficit_allocation_unavailable', out_nd['missing_inputs'])
        self.assertEqual(out_nd['unavailable_metrics']['periods']['reason'], 'finance_deficit_allocation_unavailable')
        self.assertEqual(out_nd['scoped_metrics']['finance_cost'], 100)
        self.assertIsNotNone(out_nd['project_cash_flow'])

        # Explicit zero financing cost generates a zero-cost schedule even with zero deficit.
        zero_cost = deepcopy(no_deficit)
        zero_cost['finance']['cost_assumption'] = dict(mode='total', total=assumed(0), allocation_method='cumulative_deficit')
        out_zero = calculate(zero_cost, binding(zero_cost))
        self.assertEqual(out_zero['status'], 'calculated')
        self.assertEqual([r['financing_cost'] for r in out_zero['periods']], [0, 0, 0])

        # Missing monetary inputs remain missing rather than being treated as zero.
        missing_rev = deepcopy(base)
        missing_rev['scenario']['price_rows'][0]['price_krw'] = None
        out_miss = calculate(missing_rev, binding(missing_rev))
        self.assertEqual(out_miss['status'], 'blocked_missing_inputs')
        self.assertIsNone(out_miss['periods'])

    def test_actual_B1_to_DEV1_consumer(self):
        ticket = self.session.begin()
        self.assertTrue(self.session.accept(Session.execute(ticket)))
        v = self.session.view()
        self.assertEqual(v['result']['closing_cash'],422)
        self.assertEqual(v['result']['economics']['scoped_margin_after_finance'],412)
        self.assertEqual(v['legal_status'],'needs_expert')
        self.assertEqual(v['mode'],'mock')

    def test_execute_reuses_the_model_binding(self):
        from domain.finance import dev1_model

        ticket = self.session.begin()
        with patch.object(dev1_model.c1, 'calculate', wraps=dev1_model.c1.calculate) as quantity:
            reply = Session.execute(ticket)
        self.assertEqual(quantity.call_count, 1)
        self.assertEqual(reply['result']['binding'], ticket['expected'])
        self.assertTrue(self.session.accept(reply))

    def test_finance_safety_discloses_limits_and_clears_old_warnings(self):
        self.assertTrue(self.session.accept(Session.execute(self.session.begin())))
        safety=self.session.view()['finance_safety']
        self.assertEqual(safety['semantic_validation'], 'not_assessed')
        self.assertEqual(safety['support'], 'limited')
        self.assertEqual(safety['actual_pf_eligibility'], 'not_assessed')
        self.assertIn('refundable_liability_schedule', safety['unsupported'])
        self.session.edit(1,deepcopy(self.request))
        self.assertEqual(self.session.view()['finance_safety']['warnings'], [])
        self.assertEqual(self.session.view()['finance_safety']['support'], 'not_calculable')

    def test_v2_corrective_guard_refundable_unknown_and_valid_rent(self):
        from .session import binding, calculate
        from .finance_input import convert_legacy_request, fixture_scope
        r=convert_legacy_request(json.loads((ROOT/'services/x1_consumer/fixtures/r9/S1.json').read_text(encoding='utf-8')))
        out=calculate(r,binding(r))
        self.assertEqual(out['semantic_reason'],'semantic_classification_required')
        self.assertIsNone(out['economics']);self.assertIsNone(out['periods'])
        r['semantic_scope']=fixture_scope(r)
        r['semantic_scope']['revenue_kinds']={'unexpected':'refundable'}
        self.assertEqual(calculate(r,binding(r))['semantic_reason'],'refundability_unresolved')
        r['semantic_scope']['revenue_kinds']={}
        blocked=calculate(r,binding(r))
        self.assertEqual(blocked['status'],'blocked_missing_inputs')
        self.assertEqual(blocked['reason'],'financing_cost_requires_debt_schedule')
        self.assertEqual(blocked['financing_cost_dependency'],'opening_balance_rate_requires_removed_debt_schedule')
        self.assertEqual(blocked['scoped_metrics']['revenue'],800_000_000)
        self.assertIsNotNone(blocked['pre_financing_summary'])
        r['finance']['loan']['interest_mode']='explicit_schedule'
        for row,amt in zip(r['finance']['schedule'],(0,1_000_000,1_000_000,750_000)):
            row['interest_paid']=dict(value=amt,status='assumed',unit='KRW',as_of='2026-11-06',note='explicit test interest')
        out=calculate(r,binding(r))
        self.assertEqual(out['economics']['revenue'],800_000_000)
        self.assertEqual(out['economics']['scoped_margin_after_finance'],295_250_000)
        old=binding(r);r['semantic_scope']['source_ref']='changed declaration'
        stale=calculate(r,old);self.assertEqual(stale['status'],'stale')
        self.assertIsNone(stale['economics']);self.assertNotIn('closing_cash',stale)

    def test_v2_fee_and_interest_inclusive_reject_equal_disjoint_cost_accept(self):
        from .session import binding, calculate
        from .finance_input import convert_legacy_request, fixture_scope
        r=convert_legacy_request(json.loads((ROOT/'services/x1_consumer/fixtures/r9/S1.json').read_text(encoding='utf-8')))
        r['finance']['loan']['interest_mode']='explicit_schedule'
        for row,amt in zip(r['finance']['schedule'],(0,1_000_000,1_000_000,750_000)):
            row['interest_paid']=dict(value=amt,status='assumed',unit='KRW',as_of='2026-11-06',note='explicit test interest')
        r['semantic_scope']=fixture_scope(r)
        item=r['semantic_scope']['cost_finance']['construction']
        item['includes_finance']=True
        out=calculate(r,binding(r));self.assertEqual(out['reason'],'finance_inclusive_cost_unsupported')
        self.assertIsNone(out['periods']);self.assertNotIn('closing_cash',out)
        item['includes_finance']=None
        self.assertEqual(calculate(r,binding(r))['reason'],'finance_cost_scope_unresolved')
        item['includes_finance']=False;item['evidence_ref']='separate-permit-cost-assumption'
        out=calculate(r,binding(r))
        self.assertEqual(out['economics']['scoped_margin_after_finance'],295_250_000)
        self.assertEqual(out['closing_cash'],300_250_000)
        item['vat_basis']='included'
        self.assertEqual(calculate(r,binding(r))['reason'],'finance_cost_scope_unresolved')

    def test_semantic_failure_removes_only_the_dependent_scoped_total(self):
        """#296: a semantic failure on one side must not delete the other side's total."""
        from .api import build_pipeline
        from .session import binding, calculate
        base = build_pipeline(calculate=False).request
        # Missing opening cash keeps the run partial; the debt path still runs.
        base['finance']['opening_cash'] = dict(value=None, status='unknown', unit='KRW', as_of='2026-11-05')
        # Revenue 100x10 = 1000.
        # Cost 0.02x29000 = 580.
        # Interest 0 + 3 + 2 and fees 3 = 8; peak before repayment max(0+300, 300+0, 200+0) = 300.
        cases = (
            ('revenue', 'refundability_unresolved', {'cost_before_finance': 580}),
            ('cost', 'finance_inclusive_cost_unsupported', {'revenue': 1000}),
            ('scope', 'semantic_classification_required', {'revenue': 1000}),
        )
        for side, code, kept in cases:
            with self.subTest(side=side):
                request = deepcopy(base)
                if side == 'revenue':
                    request['semantic_scope']['revenue_kinds']['member'] = 'refundable'
                elif side == 'cost':
                    request['semantic_scope']['cost_finance']['construction']['includes_finance'] = True
                else:
                    request.pop('semantic_scope')
                out = calculate(request, binding(request))
                self.assertEqual(out['status'], 'blocked_missing_inputs')
                self.assertEqual(out['missing_inputs'], ['opening_cash'])
                totals = {key: out['scoped_metrics'].get(key) for key in
                          ('revenue', 'cost_before_finance', 'scoped_margin_before_finance')}
                self.assertEqual(totals, {'revenue': None, 'cost_before_finance': None,
                                          'scoped_margin_before_finance': None, **kept})
                self.assertEqual(out['semantic_reason'], code)
                self.assertEqual(out['scoped_metrics']['finance_cost'], 8)
                self.assertNotIn('peak_debt_before_repayment', out['scoped_metrics'])

    def test_legacy_saved_session_with_opening_balance_rate_preserves_prefinancing(self):
        """Legacy saved payloads with removed fields remain readable and block opening_balance_rate cleanly."""
        from .finance_input import convert_legacy_request, fixture_scope
        legacy = convert_legacy_request(json.loads((ROOT/'urban-renewal-data/fixtures/dev1/synthetic_financed.json').read_text()))
        legacy['semantic_scope'] = fixture_scope(legacy)
        site = self.response['records'][0]
        mapping = dict(site_id=site['site_id'], site_version=site['version'],
                       snapshot_id=self.response['snapshot_id'], plan_site_id=legacy['plan']['site_id'],
                       basis='Legacy session compatibility verification')
        session = Session(self.response, legacy, mapping)
        self.assertTrue(session.accept(Session.execute(session.begin())))
        res = session.view()['result']
        self.assertEqual(res['status'], 'blocked_missing_inputs')
        self.assertEqual(res['reason'], 'financing_cost_requires_debt_schedule')
        self.assertEqual(res['financing_cost_dependency'], 'opening_balance_rate_requires_removed_debt_schedule')
        self.assertIsNone(res['economics'])
        self.assertEqual(res['scoped_metrics']['pre_financing_max_cash_shortfall'], 190)
        self.assertEqual(res['pre_financing_summary']['max_shortfall_month'], '2026-11')

    def test_invalid_loan_terms_keep_only_finance_independent_totals(self):
        """#296: an unsupported interest mode blocks finance results, not sale revenue or cost."""
        from .api import build_pipeline
        from .session import binding, calculate
        base = build_pipeline(calculate=False).request
        # Revenue 100 units x 10 = 1000. Cost 0.02 x 29000 = 580; margin 1000 - 580 = 420; 3 months; shortfall 190.
        independent = {
            'revenue': 1000, 'cost_before_finance': 580, 'scoped_margin_before_finance': 420,
            'construction_cost_coverage_ratio': {'numerator': 50, 'denominator': 29}, 'duration': 3,
            'pre_financing_max_cash_shortfall': 190,
        }
        request = deepcopy(base)
        request['finance']['loan']['interest_mode'] = 'bad'
        out = calculate(request, binding(request))
        self.assertEqual(out['status'], 'blocked_missing_inputs')
        self.assertEqual(out['reason'], 'unsupported_interest_mode')
        self.assertEqual(out['missing_inputs'], [])
        self.assertNotIn('semantic_reason', out)
        self.assertIsNone(out['economics']);self.assertIsNone(out['periods'])
        self.assertEqual(out['scoped_metrics'], independent)
        self.assertEqual(out['priced_sale_rows'], [dict(row_id='synthetic-S60', type_id='S60', units=100,
                                                        price_krw=10, amount_krw=1000)])
        for key in ('lines', 'closing_cash', 'closing_debt', 'maximum_cash_deficit', 'financing_sufficient', 'no_modeled_cash_shortfall'):
            self.assertNotIn(key, out)

    def test_unused_loan_metadata_optional_and_legacy_result_invalidated(self):
        from .api import build_pipeline
        from .client import valid_view
        from .session import binding, calculate
        pipeline = build_pipeline(calculate=False)
        template = pipeline.view()
        req = deepcopy(pipeline.request)
        for key in ('facility_id', 'borrower_id', 'purpose', 'terms_note', 'annual_rate_bps'):
            req['finance']['loan'].pop(key, None)
        out = calculate(req, binding(req))
        self.assertEqual(out['status'], 'calculated')
        self.assertEqual(out['no_modeled_cash_shortfall'], False)
        pipeline.edit(pipeline.revision, req)
        mapping = deepcopy(template['screening_mapping'])
        mapping['plan_version'] = pipeline.request['plan']['version']
        pipeline.attach_screening(pipeline.revision, template['screening_input'], template['rule_id'], mapping)
        self.assertTrue(pipeline.accept(pipeline.execute(pipeline.begin(), pipeline.screening_service)))
        view = pipeline.view()
        self.assertTrue(valid_view(view))
        stale = deepcopy(view)
        stale['result']['financing_sufficient'] = stale['result'].pop('no_modeled_cash_shortfall')
        stale['result']['closing_debt'] = 0
        self.assertFalse(valid_view(stale))
        stale_closing_cash = deepcopy(view)
        stale_closing_cash['result'].pop('no_modeled_cash_shortfall', None)
        stale_closing_cash['result']['closing_cash'] = 0
        self.assertFalse(valid_view(stale_closing_cash))

    def test_invalid_loan_terms_with_semantic_error_keep_no_totals(self):
        """#296: a loan-term error with a semantic error on top stays as before (no totals), so no gate newly opens."""
        from .api import build_pipeline
        from .session import binding, calculate
        base = build_pipeline(calculate=False).request
        base['finance']['loan']['interest_mode'] = 'bad'
        cases = (
            ('cost', 'finance_inclusive_cost_unsupported'),
            ('revenue', 'refundability_unresolved'),
            ('scope', 'semantic_scope_unverified'),
        )
        for side, code in cases:
            with self.subTest(side=side):
                request = deepcopy(base)
                if side == 'cost':
                    request['semantic_scope']['cost_finance']['construction']['includes_finance'] = True
                elif side == 'revenue':
                    request['semantic_scope']['revenue_kinds']['member'] = 'refundable'
                else:
                    request['semantic_scope']['source_ref'] = ' '
                out = calculate(request, binding(request))
                self.assertEqual(out['status'], 'blocked_missing_inputs')
                self.assertEqual(out['reason'], 'unsupported_interest_mode')
                self.assertEqual(out['semantic_reason'], code)
                self.assertNotIn('scoped_metrics', out)
                self.assertNotIn('priced_sale_rows', out)
                self.assertIsNone(out['economics'])

    def test_direct_dev1_callers_receive_unsupported_interest_mode(self):
        """Direct DEV1 callers still fail cleanly on unsupported interest modes while tolerating removed fields."""
        from domain.finance.dev1_model import ContractError, binding, calculate
        from .finance_input import convert_legacy_request
        request = convert_legacy_request(json.loads((ROOT/'services/x1_consumer/fixtures/synthetic_financed.json').read_text()))
        request['finance']['loan']['interest_mode'] = 'bad'
        with self.assertRaises(ContractError) as raised:
            calculate(request, binding(request))
        self.assertEqual(str(raised.exception), 'unsupported_interest_mode')

    def test_calculated_semantic_error_keeps_only_independent_display_totals(self):
        """#296 (가): a fully calculated Run with a semantic error shows the unaffected totals, display only."""
        from .api import build_pipeline
        from .claims import analytical_capabilities
        from .session import binding, calculate
        base = build_pipeline(calculate=False).request
        corrected = calculate(base, binding(base))
        # Hand values as in the partial test above: revenue 1000, cost 580; periods 2026-11..2027-01 = 3.
        self.assertEqual((corrected['status'], corrected['economics']['revenue'],
                          corrected['economics']['cost_before_finance']), ('calculated', 1000, 580))
        cases = (
            ('revenue', 'refundability_unresolved', {'cost_before_finance': 580, 'duration': 3}),
            ('cost', 'finance_inclusive_cost_unsupported', {'revenue': 1000, 'duration': 3}),
            ('scope', 'semantic_classification_required', {'revenue': 1000, 'duration': 3}),
        )
        for side, code, kept in cases:
            with self.subTest(side=side):
                request = deepcopy(base)
                if side == 'revenue':
                    request['semantic_scope']['revenue_kinds']['member'] = 'refundable'
                elif side == 'cost':
                    request['semantic_scope']['cost_finance']['construction']['includes_finance'] = True
                else:
                    request.pop('semantic_scope')
                out = calculate(request, binding(request))
                self.assertEqual((out['status'], out['semantic_reason'], out['missing_inputs']),
                                 ('blocked_missing_inputs', code, ['semantic_scope']))
                # The margin needs both declarations, so it never survives a semantic error.
                self.assertEqual(out['display_only_metrics'], kept)
                # The unaffected side equals the corrected declaration's value (DEV1 never reads semantic_scope).
                for key in ('revenue', 'cost_before_finance'):
                    if key in kept:
                        self.assertEqual(kept[key], corrected['economics'][key])
                # None of the keys any gate reads is produced.
                for key in ('scoped_metrics', 'lines', 'priced_sale_rows', 'financing_constraints'):
                    self.assertNotIn(key, out)
                self.assertIsNone(out['economics'])
                self.assertIsNone(out['periods'])
                self.assertFalse(analytical_capabilities(out)['partial_financial_analysis'])

    def test_display_only_totals_open_no_decision_gate(self):
        """#296 (가): comparison, Risk, P33, P35 and the claim boundary stay closed."""
        from domain.finance.p33_underwriting import search
        from domain.finance.p35_policy import evaluate
        from .api import build_pipeline
        from .claims import claim_boundary
        from .comparison import compare
        from .risk import baseline_reference
        baseline = build_pipeline()
        alternative = build_pipeline()
        request = deepcopy(alternative.request)
        request['semantic_scope']['revenue_kinds']['member'] = 'refundable'
        alternative.edit(alternative.revision, request)
        template = baseline.view()
        mapping = deepcopy(template['screening_mapping'])
        mapping['plan_version'] = alternative.request['plan']['version']
        alternative.attach_screening(alternative.revision, template['screening_input'], template['rule_id'], mapping)
        ticket = alternative.begin()
        self.assertTrue(alternative.accept(alternative.execute(ticket, alternative.screening_service)))
        view = alternative.view()
        result = view['result']
        self.assertEqual(result['display_only_metrics'], {'cost_before_finance': 580, 'duration': 3})
        self.assertEqual(compare(baseline.view(), view)['state'], 'not_comparable')
        with self.assertRaisesRegex(ValueError, 'missing_financial_inputs'):
            baseline_reference(dict(view=view, session_id='s', event_version=1))
        model = dict(request=request, construction_total=None)
        self.assertEqual(search(model, 'construction_rate_krw_m2', 0, 100, 50,
                                [('maximum_cash_deficit', '<=', 0)], evaluator=lambda _: result)['status'],
                         'incomplete')
        p35 = evaluate(result, [dict(id='c', metric='cost_before_finance', scope='project', unit='KRW',
                                     required=True, upper=dict(value='1000', inclusive=True))])
        self.assertEqual(p35[0]['status'], 'unknown')
        # The safety label is not relaxed to 'limited' as it is for scoped metrics.
        axes = claim_boundary(view)['axes']
        self.assertEqual((axes['finance_input']['state'], axes['finance_input']['reason']), ('unknown', 'not_calculable'))
        self.assertEqual((axes['scenario']['state'], axes['scenario']['reason']), ('blocked', 'not_calculable'))

    def test_semantic_blocked_pipeline_never_produces_comparison_delta(self):
        from .api import build_pipeline
        from .comparison import compare
        baseline=build_pipeline();alternative=build_pipeline()
        request=deepcopy(alternative.request);request.pop('semantic_scope')
        alternative.edit(alternative.revision,request)
        # Use the existing pipeline test's explicit attachment contract.
        template=baseline.view();mapping=deepcopy(template['screening_mapping'])
        mapping['plan_version']=alternative.request['plan']['version']
        alternative.attach_screening(alternative.revision,template['screening_input'],template['rule_id'],mapping)
        ticket=alternative.begin();alternative.accept(alternative.execute(ticket,alternative.screening_service))
        self.assertEqual(alternative.view()['result']['reason'],'semantic_classification_required')
        self.assertEqual(compare(baseline.view(),alternative.view())['state'],'not_comparable')

    def test_r9_current_raw_gaps_and_ledger_warnings_without_policy_invention(self):
        from domain.finance.dev1_model import binding, calculate
        from services.x1_consumer.finance_safety import finance_safety
        from .finance_input import convert_legacy_request
        requests={name:convert_legacy_request(json.loads((ROOT/'services/x1_consumer/fixtures/r9'/f'{name}.json').read_text(encoding='utf-8'))) for name in ('S1','S2')}
        original=deepcopy(requests['S1'])
        blocked=calculate(original,binding(original))
        self.assertEqual(blocked['status'],'blocked_missing_inputs')
        self.assertEqual(blocked['reason'],'financing_cost_requires_debt_schedule')
        self.assertEqual(blocked['financing_cost_dependency'],'opening_balance_rate_requires_removed_debt_schedule')
        self.assertIsNotNone(blocked['pre_financing_summary'])
        request=deepcopy(requests['S2'])
        result=calculate(request,binding(request))
        self.assertEqual(result['status'],'calculated')
        s=finance_safety(dict(calculation_state='current',result=result))
        self.assertEqual(s['warnings'],['cash_deficit'])
        self.assertEqual(s['distribution_eligibility'],'not_assessed')
        for row in result['periods']:
            self.assertEqual(row['closing_cash'],row['opening_cash']+row['project_cf']+row['financing_cf'])
            for removed_key in ('opening_debt','debt_draw','principal_repayment','closing_debt','equity_injection','equity_cf'):
                self.assertNotIn(removed_key,row)
        for section,key,value in [('loan','tranches',[{}]),('loan','covenants',{}),('finance','waterfall',[])]:
            unsupported=deepcopy(requests['S2'])
            target=unsupported['finance']['loan'] if section=='loan' else unsupported['finance']
            target[key]=value
            with self.assertRaises(ValueError):calculate(unsupported,binding(unsupported))

    def test_unknown_geometry_and_zero_are_preserved(self):
        fields = self.session.view()['source']['records'][0]['fields']
        self.assertIsNone(fields['geometry']['value'])
        self.assertEqual(fields['geometry']['evidence']['status'],'unknown')
        self.assertEqual(fields['housing_total']['value'],0)
        self.assertEqual(fields['housing_total']['evidence']['status'],'assumed')

    def test_out_of_order_and_duplicate(self):
        a,b = self.session.begin(),self.session.begin()
        self.assertFalse(self.session.accept(Session.execute(a)))
        reply = Session.execute(b)
        self.assertTrue(self.session.accept(reply))
        self.assertFalse(self.session.accept(reply))

    def test_edit_undo_invalidate_and_monotonic_versions(self):
        old = self.session.begin()
        candidate = deepcopy(self.request)
        candidate['budget']['scope_note'] += ' changed'
        self.session.edit(1,candidate)
        self.assertFalse(self.session.accept(Session.execute(old)))
        changed = self.session.begin()
        self.session.undo(2)
        self.assertFalse(self.session.accept(Session.execute(changed)))
        v = self.session.view()
        self.assertEqual(v['revision'],3)
        self.assertEqual(v['request']['plan']['version'],self.request['plan']['version']+2)
        self.assertEqual(v['request']['budget'],self.request['budget'])

    def test_revision_conflict_and_cross_site_mapping(self):
        with self.assertRaisesRegex(ValueError,'revision_conflict'):
            self.session.edit(True,self.request)
        bad = dict(self.mapping,site_id='other')
        with self.assertRaisesRegex(ValueError,'mapping'):
            Session(self.response,self.request,bad)

    def test_returned_snapshot_is_detached(self):
        v = self.session.view()
        v['source']['records'][0]['fields']['geometry']['value'] = 'bad'
        self.assertIsNone(self.session.view()['source']['records'][0]['fields']['geometry']['value'])

    def test_unknown_cost_is_not_zero(self):
        from .finance_input import convert_legacy_request
        self.request = convert_legacy_request(json.loads((ROOT/'urban-renewal-data/fixtures/dev1/unknown_cost.json').read_text()))
        self.request['finance']['opening_cash'].update(value=None, status='unknown')
        s = Session(self.response,self.request,self.mapping)
        self.assertTrue(s.accept(Session.execute(s.begin())))
        self.assertEqual(s.view()['result']['status'],'blocked_missing_inputs')
        self.assertIsNone(s.view()['result']['economics'])

    def test_stale_source_blocked(self):
        self.response['state'] = 'stale'
        s = Session(self.response,self.request,self.mapping)
        with self.assertRaisesRegex(ValueError,'source_state'):
            s.begin()

    def test_recorded_source_evidence_not_promoted_to_plan_values(self):
        r = DataService(now='2026-11-05T10:00:00+00:00').query('sites',mode='recorded')
        site = r['records'][0]
        m = dict(self.mapping, site_id=site['site_id'], site_version=site['version'], snapshot_id=r['snapshot_id'],
                 basis='Recorded site identity attached to synthetic scenario; no observed plan enrichment')
        s = Session(r,self.request,m)
        self.assertTrue(s.accept(Session.execute(s.begin())))
        v = s.view()
        self.assertEqual(v['mode'],'recorded')
        self.assertEqual(v['source'],r)
        self.assertEqual(v['request']['plan'],self.request['plan'])
        self.assertFalse(v['result']['actual_project_verified'])

    def test_all_source_error_states_preserved_without_implicit_fallback(self):
        for state in ('auth_error','timeout','source_failure','malformed_response','empty','version_changed'):
            r = deepcopy(self.response)
            r.update(state=state,records=[] if state=='empty' else None, mode='live')
            r['fallback'] = deepcopy(self.response)
            v = source_view(r)
            self.assertEqual(v['state'],state)
            self.assertEqual(v['mode'],'live')
            self.assertFalse(v['can_select'])
            self.assertEqual(v['fallback'],r['fallback'])
            self.assertEqual(v['sites'],r['records'])

    def test_boolean_and_cross_snapshot_response_rejected(self):
        reply = Session.execute(self.session.begin())
        for key, value in [('sequence',True),('revision',True),('source_snapshot','other')]:
            bad = deepcopy(reply)
            bad[key] = value
            self.assertFalse(self.session.accept(bad))
        self.assertTrue(self.session.accept(reply))

    def test_invalid_edit_is_atomic(self):
        before = self.session.view()
        bad = deepcopy(self.request)
        bad['plan']['area_unit'] = 'pyeong'
        with self.assertRaises(ValueError):
            self.session.edit(1,bad)
        self.assertEqual(self.session.view(),before)

    def test_pr_a_partial_independence_unknown_definitions_and_state_transitions(self):
        from .api import build_pipeline
        from .finance_safety import finance_safety
        from services.review_ui.project_review import catalog_only_request

        # 1. Catalog-only / unknown construction starts in explicit_schedule & not_yet_calculated
        cat_req = catalog_only_request('catalog:synthetic:1', '2026-11-05', 'synthetic:1')
        self.assertEqual(cat_req['finance']['loan']['interest_mode'], 'explicit_schedule')
        manual_pipe = build_pipeline('manual', calculate=False)
        self.assertEqual(manual_pipe.view()['calculation_status'], 'not_yet_calculated')

        # 2. Revenue-only without schedule or semantic_scope computes R without bogus semantic error
        base = build_pipeline(calculate=False).request
        rev_only = deepcopy(base)
        rev_only['scenario']['construction_rate_krw_m2'] = None
        rev_only['budget']['base_evidence']['construction'].update(
            status='unknown', source_ref='user-input-construction', note='Unavailable')
        rev_only.pop('semantic_scope', None)
        rev_only['scenario']['periods'] = None
        rev_only['finance']['schedule'] = []
        s_rev = Session(self.response, rev_only, self.mapping)
        self.assertTrue(s_rev.accept(Session.execute(s_rev.begin())))
        v_rev = s_rev.view()
        self.assertEqual(v_rev['calculation_status'], 'partially_calculated')
        self.assertEqual(v_rev['finance_safety']['support'], 'partial')
        self.assertIsNone(v_rev['result'].get('semantic_reason'))
        self.assertEqual(v_rev['result']['scoped_metrics']['revenue'], 1000)
        self.assertIn('cost_before_finance', v_rev['result']['unavailable_metrics'])

        # 3. Active construction with unknown VAT or unresolved finance inclusion keeps R independent
        vat_unknown = deepcopy(base)
        vat_unknown['budget']['base_evidence']['construction']['vat_basis'] = 'unknown'
        vat_unknown['semantic_scope']['cost_finance']['construction']['vat_basis'] = 'unknown'
        s_vat = Session(self.response, vat_unknown, self.mapping)
        self.assertTrue(s_vat.accept(Session.execute(s_vat.begin())))
        r_vat = s_vat.view()['result']
        self.assertEqual(r_vat['scoped_metrics']['revenue'], 1000)
        self.assertNotIn('cost_before_finance', r_vat['scoped_metrics'])
        self.assertIn('construction.vat_basis', r_vat['unavailable_metrics']['cost_before_finance']['missing_inputs'])
        # #371: 의미 선언 때문에 빠진 합계는 모두 사유와 함께 남는다(추가 조달 필요액·잔여 자금 포함).
        for key in ('additional_funding_required', 'remaining_funds', 'construction_and_financing_cost_coverage_ratio'):
            self.assertNotIn(key, r_vat['scoped_metrics'])
            self.assertEqual(r_vat['unavailable_metrics'][key]['reason'], r_vat['semantic_reason'])

        # 4. R & C calculate R-C and R/C without schedules/financing; explicit 0 != unknown; edit/Undo -> recalculation_required
        rc_only = deepcopy(base)
        rc_only['scenario']['periods'] = None
        rc_only['finance']['schedule'] = []
        rc_only['semantic_scope']['cost_finance']['construction']['periods'] = []
        s_rc = Session(self.response, rc_only, self.mapping)
        self.assertTrue(s_rc.accept(Session.execute(s_rc.begin())))
        sm = s_rc.view()['result']['scoped_metrics']
        self.assertEqual((sm['revenue'], sm['cost_before_finance'], sm['scoped_margin_before_finance']), (1000, 580, 420))
        self.assertEqual(sm['construction_cost_coverage_ratio'], {'numerator': 50, 'denominator': 29})

        zero_c = deepcopy(rc_only)
        zero_c['scenario']['construction_rate_krw_m2'] = None
        zero_c['p33_construction_total'] = {
            'value': 0, 'unit': 'KRW', 'status': 'assumed',
            'source_ref': 'user-confirmed-construction', 'as_of': '2026-11-05', 'note': 'explicit_zero',
        }
        s_zero = Session(self.response, zero_c, self.mapping)
        self.assertTrue(s_zero.accept(Session.execute(s_zero.begin())))
        self.assertEqual(s_zero.view()['result']['scoped_metrics']['cost_before_finance'], 0)

        edited = deepcopy(self.request)
        edited['scenario']['construction_rate_krw_m2'] = '35000'
        s_rc.edit(s_rc.revision, edited)
        self.assertEqual(s_rc.view()['calculation_status'], 'recalculation_required')
        self.assertIsNone(s_rc.view()['result'])
        s_rc.undo(s_rc.revision)
        self.assertEqual(s_rc.view()['calculation_status'], 'recalculation_required')
        self.assertNotEqual(finance_safety({'calculation_state': 'stale', 'request_sequence': 1})['calculation_status'], 'stale')

    def test_pipeline_pf_invalidation_sets_recalculation_required(self):
        from .api import build_pipeline
        from .sessions import SessionError
        p = build_pipeline(calculate=True)
        with patch('services.review_ui.pf_adoption.validate_calculation_bound', side_effect=SessionError('pf_evidence_changed', 409)):
            v = p.view()
        self.assertIsNone(v['result'])
        self.assertEqual(v['calculation_state'], 'stale')
        self.assertEqual(v['calculation_status'], 'recalculation_required')
        self.assertEqual(v['finance_safety']['calculation_status'], 'recalculation_required')

    def test_pr_b_gocheok4_step_by_step_partial_downstream_and_full_flow(self):
        """PR B §9.1: Gocheok 4 recorded session init (with observed site_id/sources) + synthetic financial assumptions step-by-step partial downstream and full flow."""
        from copy import deepcopy
        from services.review_ui.sources import inspect as inspect_source
        from services.review_ui.selection import build_selected, select_source
        from services.review_ui.construction_benchmarks import build_duration_adoption_request, recommend_for_session
        from .sessions import SessionStore
        from .p33 import ReverseOperations
        from .comparison import compare

        recorded = inspect_source('recorded')['response']
        selected_source, _ = select_source(dict(
            source_case='recorded', source_snapshot=recorded['snapshot_id'],
            site_id=recorded['records'][0]['site_id'], use_fallback=False, confirm_assumptions=True,
        ))
        store = SessionStore(lambda _: build_selected(selected_source))
        p33 = ReverseOperations(store)
        created = store.create('recorded')
        sid = created['session_id']
        v0 = created['view']
        self.assertEqual(v0['calculation_status'], 'not_yet_calculated')
        self.assertNotIn('no_modeled_cash_shortfall', v0['result'] or {})
        self.assertEqual(v0['source']['mode'], 'recorded')
        self.assertEqual(v0['request']['plan']['site_id'], recorded['records'][0]['site_id'])

        # Step 1-2: Supply development plan + general-sale price row and calculate partial revenue
        req = deepcopy(v0['request'])
        req['plan'].update(
            evidence_status='assumed', area_partition='synthetic_assumed', construction_basis='total_gfa_m2',
            total_units=100, allocations={'general_sale': 100, 'member_including_reserved': 0, 'rental': 0},
        )
        req['plan']['areas'].update(
            legal_site_area_m2='10000', assumed_bcr_percent='25', other_residential_far_m2='0',
            commercial_far_m2='0', above_grade_excluded_m2='0', below_grade_gfa_m2='0',
        )
        req['plan']['products'] = [dict(
            type_id='59A', permit_type_id='59A', units=100,
            private_m2='59', common_m2='25', supply_m2='84',
            other_common_m2='0', contract_m2='84', allocation='general_sale',
        )]
        req['budget']['base_evidence']['general_sale'].update(
            status='assumed', vat_basis='excluded', source_ref='user-input-gs', note='test gs'
        )
        req['scenario']['price_rows'] = [
            dict(row_id='S-59', type_id='59A', units=100, price_krw=900_000_000)
        ]
        def run_calc(view_after_edit, idx):
            m = deepcopy(v0['screening_mapping'])
            m['plan_version'] = view_after_edit['request']['plan']['version']
            attached = store.command(sid, {
                'operation': 'attach_screening', 'operation_id': f'a{idx}',
                'revision': view_after_edit['revision'],
                'input': v0['screening_input'], 'rule_id': v0['rule_id'], 'mapping': m,
            })
            return store.command(sid, {
                'operation': 'calculate', 'operation_id': f'c{idx}',
                'revision': attached['view']['revision'],
            })

        e1 = store.command(sid, {'operation': 'edit', 'operation_id': 'e1', 'revision': created['view']['revision'], 'request': req})
        calc1 = run_calc(e1['view'], 1)
        self.assertEqual(calc1['view']['calculation_status'], 'partially_calculated')
        self.assertEqual(calc1['view']['result']['scoped_metrics']['revenue'], 90_000_000_000)
        self.assertNotIn('cost_before_finance', calc1['view']['result']['scoped_metrics'])

        # Step 3-4: Adopt construction unit rate with unknown VAT -> excluded from cost; then declare VAT + finance
        req2 = deepcopy(calc1['view']['request'])
        req2['scenario']['construction_rate_krw_m2'] = '2500000'
        req2['plan']['evidence_status'] = 'assumed'
        req2['plan']['construction_basis'] = 'explicit'
        req2['plan']['construction_basis_area_m2'] = '10000'
        req2['budget']['base_evidence']['construction'] = {
            'status': 'assumed', 'vat_basis': 'unknown', 'source_ref': 'https://example.com/g4-rate.pdf',
            'as_of': '2024-10-30', 'note': 'unit rate source',
        }
        e2 = store.command(sid, {'operation': 'edit', 'operation_id': 'e2', 'revision': calc1['view']['revision'], 'request': req2})
        calc2 = run_calc(e2['view'], 2)
        self.assertEqual(calc2['view']['result']['semantic_reason'], 'semantic_classification_required')
        self.assertNotIn('cost_before_finance', calc2['view']['result'].get('scoped_metrics', {}))

        # Declare VAT excluded & finance excluded while preserving source provenance
        req3 = deepcopy(calc2['view']['request'])
        observation = deepcopy(req3['budget']['base_evidence']['construction'])
        observation['status'] = 'observed'
        req3['construction_observed_evidence'] = observation
        req3['budget']['base_evidence']['construction']['vat_basis'] = 'excluded'
        req3['semantic_scope'] = {
            'version': 'x1-finance-input-1', 'source_ref': 'https://example.com/g4-rate.pdf',
            'revenue_kinds': {},
            'cost_finance': {'construction': {
                'includes_finance': False, 'evidence_ref': 'https://example.com/g4-rate.pdf',
                'periods': list(req3['scenario']['periods'] or []), 'vat_basis': 'excluded',
            }},
        }
        e3 = store.command(sid, {'operation': 'edit', 'operation_id': 'e3', 'revision': calc2['view']['revision'], 'request': req3})
        self.assertEqual(e3['view']['request']['budget']['base_evidence']['construction']['source_ref'], 'https://example.com/g4-rate.pdf')
        calc3 = run_calc(e3['view'], 3)
        self.assertEqual(calc3['view']['request']['construction_observed_evidence'], observation)
        self.assertEqual(calc3['view']['result']['input_snapshot']['construction_observed_evidence'], observation)
        self.assertEqual(calc3['view']['calculation_status'], 'partially_calculated')
        self.assertIsNone(calc3['view']['result'].get('semantic_reason'))
        self.assertEqual(calc3['view']['result']['scoped_metrics']['cost_before_finance'], 25_000_000_000)
        self.assertEqual(calc3['view']['result']['scoped_metrics']['scoped_margin_before_finance'], 65_000_000_000)

        # Step 5: Fixed stress (cost_only), Sensitivity (construction_cost), and Reverse (scoped_margin_before_finance) work on partial Gocheok 4
        b_ref = store.risk_baseline(sid)
        stress_cost = store.run_fixed_stress(b_ref, 'stress-cost-1', {
            'version': 'fixed-stress-1', 'mode': 'cost_only', 'construction_increase_percent': 10,
            'receipt_delay_months': 0, 'streams': [], 'sales_start': {}, 'other_revenues_unaffected': True, 'financing_fixed': False,
        })
        self.assertEqual(stress_cost['result']['state'], 'calculated')
        self.assertEqual(stress_cost['result']['delta']['cost_before_finance'], 2_500_000_000)

        risk_reply = store.run_risk(b_ref, 'risk-cost-1', 'construction_cost', ['2500000', '3000000'])
        self.assertEqual(risk_reply['state'], 'finished')
        self.assertEqual(risk_reply['points'][1]['state'], 'calculated')
        self.assertLess(risk_reply['points'][1]['metrics']['scoped_margin_before_finance']['delta'], 0)

        p33_base = p33.baseline(sid)
        self.assertIsNone(p33_base['current']['metrics']['closing_cash'])
        self.assertEqual(p33_base['current']['metrics']['scoped_margin_before_finance'], '65000000000')
        p33_run = p33.dispatch(sid, 'run', {
            'baseline': b_ref, 'operation_id': 'p33-partial-1', 'variable': 'construction_rate_krw_m2',
            'lower': '2000000', 'upper': '3000000', 'step': '500000', 'price_row': 0,
            'targets': [{'metric': 'scoped_margin_before_finance', 'op': '>=', 'value': '1'}],
        })
        self.assertIn(p33_run['status'], ('solved', 'all_feasible'))

        # Step 6: Partial baseline vs manual unit-rate edit (changed as_of & source_ref, same VAT/finance) is comparable
        baseline_view = deepcopy(calc3['view'])
        req4 = deepcopy(calc3['view']['request'])
        req4['scenario']['construction_rate_krw_m2'] = '2800000'
        req4['budget']['base_evidence']['construction'].update(as_of='2026-12-06', source_ref='user-input-construction')
        req4['semantic_scope']['source_ref'] = 'user-input-construction'
        req4['semantic_scope']['cost_finance']['construction']['evidence_ref'] = 'user-input-construction'
        e4 = store.command(sid, {'operation': 'edit', 'operation_id': 'e4', 'revision': calc3['view']['revision'], 'request': req4})
        calc4 = run_calc(e4['view'], 4)
        comp_partial = compare(baseline_view, calc4['view'])
        self.assertEqual(comp_partial['state'], 'comparable')
        self.assertEqual(comp_partial['metrics']['cost_before_finance']['delta'], 3_000_000_000)

        # Step 7: Duration benchmark + receipt/cost schedule -> pre-financing monthly cash flow (even before financing schedule)
        bench = recommend_for_session(calc4['view'], contract_regime='new_2024_2026')
        if bench['duration']['classification'] in ('supported_benchmark', 'reference_only'):
            req5 = build_duration_adoption_request(calc4['view']['request'], bench, construction_start='2026-01', duration_source='p50')
        else:
            req5 = deepcopy(calc4['view']['request'])
        if not req5['scenario']['periods']:
            req5['scenario']['periods'] = ['2026-01', '2026-02']
        req5['finance']['opening_balance_date'] = req5['scenario']['periods'][0] + '-01'
        req5['finance']['loan']['available_from'] = req5['scenario']['periods'][0]
        req5['finance']['loan']['maturity'] = req5['scenario']['periods'][-1]
        n = len(req5['scenario']['periods'])
        req5['scenario']['receipt_weights'] = ['1'] + ['0'] * (n - 1)
        req5['scenario']['payment_weights'] = ['1'] + ['0'] * (n - 1)
        req5['semantic_scope']['cost_finance']['construction']['periods'] = list(req5['scenario']['periods'])
        e5 = store.command(sid, {'operation': 'edit', 'operation_id': 'e5', 'revision': calc4['view']['revision'], 'request': req5})
        calc5 = run_calc(e5['view'], 5)
        self.assertEqual(calc5['view']['calculation_status'], 'partially_calculated')
        self.assertEqual(len(calc5['view']['result']['project_cash_flow']), n)

        # Step 8: Explicit financing schedule -> full calculated + combined fixed stress
        req6 = deepcopy(calc5['view']['request'])
        req6['finance']['loan']['interest_mode'] = 'explicit_schedule'
        req6['scenario']['opening_cash_krw'] = 0
        req6['finance']['opening_cash'] = {'value': 0, 'status': 'assumed', 'unit': 'KRW', 'as_of': '2026-01-01', 'note': 'test'}
        req6['finance']['schedule'] = [
            {'month': m,
             'interest_paid': {'value': 0, 'status': 'assumed', 'unit': 'KRW', 'as_of': '2026-01-01', 'note': 'zero'},
             'fees_paid': {'value': 0, 'status': 'assumed', 'unit': 'KRW', 'as_of': '2026-01-01', 'note': 'zero'}}
            for m in req6['scenario']['periods']
        ]
        e6 = store.command(sid, {'operation': 'edit', 'operation_id': 'e6', 'revision': calc5['view']['revision'], 'request': req6})
        calc6 = run_calc(e6['view'], 6)
        self.assertEqual(
            calc6['view']['calculation_status'],
            'calculated',
            msg=f"result={calc6['view']['result']}",
        )
        self.assertEqual(len(calc6['view']['result']['periods']), n)
        b_full = store.risk_baseline(sid)
        stress_comb = store.run_fixed_stress(b_full, 'stress-comb-1', {
            'version': 'fixed-stress-1', 'mode': 'combined', 'construction_increase_percent': 10,
            'receipt_delay_months': 1, 'streams': ['general_sale'], 'sales_start': {'general_sale': req6['scenario']['periods'][0]},
            'other_revenues_unaffected': True, 'financing_fixed': True,
        })
        self.assertEqual(stress_comb['result']['state'], 'calculated')

        # Step 9 (§9.2): Clearing construction_basis_area_m2 invalidates cost_before_finance on recalculation, and Undo reverts cleanly
        req7 = deepcopy(calc6['view']['request'])
        req7['plan']['construction_basis'] = 'explicit'
        req7['plan']['construction_basis_area_m2'] = None
        e7 = store.command(sid, {'operation': 'edit', 'operation_id': 'e7', 'revision': calc6['view']['revision'], 'request': req7})
        calc7 = run_calc(e7['view'], 7)
        self.assertEqual(calc7['view']['calculation_status'], 'partially_calculated')
        self.assertNotIn('cost_before_finance', calc7['view']['result']['scoped_metrics'])
        undone = store.command(sid, {'operation': 'undo', 'operation_id': 'u1', 'revision': calc7['view']['revision']})
        self.assertEqual(undone['view']['calculation_status'], 'recalculation_required')
        self.assertEqual(undone['view']['request']['plan']['construction_basis_area_m2'], '10000')

        # Site-bound edit → calculate → Risk/Reverse consumers with illustrative financing amounts.
        lower = dict(value=1_000_000_000, unit='KRW', status='assumed',
                     note='고척4 오프라인 재현용 가상 범위', as_of='2026-12-10')
        upper = dict(lower, value=3_000_000_000)
        for idx, assumption in (
            (8, dict(mode='total', total=lower)),
            (9, dict(mode='range', lower=lower, upper=upper)),
        ):
            edited_request = deepcopy(undone['view']['request'])
            edited_request['finance']['cost_assumption'] = assumption
            edited = store.command(sid, {'operation': 'edit', 'operation_id': f'e{idx}',
                                        'revision': undone['view']['revision'], 'request': edited_request})
            self.assertEqual(edited['view']['calculation_status'], 'recalculation_required')
            undone = run_calc(edited['view'], idx)
            result = undone['view']['result']
            self.assertIsNone(result['periods'])
            self.assertEqual(result['input_snapshot']['finance']['schedule'], req6['finance']['schedule'])
            reverse = p33.baseline(sid)['current']['metrics']
            self.assertIsNone(reverse['closing_cash'])
            if assumption['mode'] == 'total':
                self.assertEqual(result['scoped_metrics']['scoped_margin_after_finance'], 61_000_000_000)
                self.assertEqual(reverse['scoped_margin_after_finance'], '61000000000')
            else:
                self.assertNotIn('scoped_margin_after_finance', result['scoped_metrics'])
                self.assertIsNone(reverse['scoped_margin_after_finance'])
                self.assertEqual(result['finance_cost_scenarios']['lower']['scoped_margin_after_finance'], 61_000_000_000)
                self.assertEqual(result['finance_cost_scenarios']['upper']['scoped_margin_after_finance'], 59_000_000_000)


if __name__ == '__main__': unittest.main()
