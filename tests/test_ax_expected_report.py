"""AX expected reports carry one detached plan through C1 and DEV1."""
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP

from domain.quantity import c1_engine
from services.ax.expected_development import complete_expected_plan, expected_ratio_references
from services.ax.expected_finance import expected_finance, financing_rate
from services.x1_consumer import session
from services.x1_consumer.finance_input import sync_construction_semantic_scope
from tests.test_ax_economics import evidence
from tests.test_p33_product import fixture


def untimed():
    request = deepcopy(fixture('gocheok').request)
    request.pop('project_schedule', None)
    request['scenario'].update(periods=None, receipt_weights=None, payment_weights=None, opening_cash_krw=None)
    request['finance'].update(opening_cash=None, opening_balance_date=None, schedule=[])
    request['finance']['loan'].pop('annual_rate_bps', None)
    request['finance'].pop('cost_assumption', None)
    request['budget']['base_evidence']['construction']['source_ref'] = 'offline-construction-fixture'
    sync_construction_semantic_scope(request)
    return request


def test_expected_cash_flow_uses_same_quantities_and_charges_interest_once():
    original = untimed()
    before = deepcopy(original)
    request, meta, result = expected_finance(original, {}, {}, None)
    assert original == before
    assert request['plan'] == before['plan']
    assert request['scenario']['price_rows'] == before['scenario']['price_rows']
    assert result['status'] == 'calculated'
    assert result['binding'] == session.binding(request)
    assert result['input_snapshot'] == request
    exposures = meta['financing']['exposures']
    assert meta['project_schedule']['construction_months'] == 36
    assert len(exposures) == len(result['periods']) == 48
    previous = accrued = cash = 0
    for row, exposure in zip(result['periods'], exposures, strict=True):
        balance = exposure['closing_krw']
        assert balance - previous == exposure['draw_krw'] - exposure['repayment_krw']
        interest = int((Decimal(previous + balance) * Decimal('0.065') / 24)
                       .quantize(Decimal(1), rounding=ROUND_HALF_UP))
        cash += row['receipts'] - row['payments'] - interest
        accrued += interest
        assert row['interest_paid'] == interest
        assert row['closing_cash'] == cash
        previous = balance
    assert accrued > 0
    metrics = result['economics']
    assert metrics['finance_cost'] == accrued
    assert metrics['scoped_margin_after_finance'] == metrics['revenue'] - metrics['cost_before_finance'] - accrued
    assert result['maximum_cash_deficit'] == max(max(0, -row['closing_cash']) for row in result['periods'])


def test_preserves_user_total_range_and_finance_inclusive_scope():
    base = untimed()
    base['finance']['cost_assumption'] = dict(mode='total', total=evidence(1200))
    request, _, result = expected_finance(base, {}, {}, None)
    assert request['finance']['cost_assumption'] == dict(mode='total', total=evidence(1200), allocation_method='uniform')
    assert request['finance']['schedule'] == []
    assert result['economics']['finance_cost'] == 1200

    base['finance']['cost_assumption'] = dict(mode='range', lower=evidence(900), upper=evidence(1500))
    request, _, result = expected_finance(base, {}, {}, None)
    assert request['finance']['cost_assumption'] == base['finance']['cost_assumption']
    assert request['finance']['schedule'] == []
    assert result['finance_cost_scenarios']['upper']['finance_cost'] == 1500

    base['finance'].pop('cost_assumption')
    sync_construction_semantic_scope(base, includes_finance=True, preserve_includes_finance=False)
    request, meta, result = expected_finance(base, {}, {}, None)
    assert 'financing' not in meta
    assert request['finance']['schedule'] == []
    assert result['semantic_reason'] == 'finance_inclusive_cost_unsupported'


def test_rate_respects_as_of_and_separates_cd_from_spread():
    request = untimed()
    request['plan']['reference_date'] = '2026-12-10'
    macro = dict(series=[dict(indicator_id='cd_91_day', observations=[
        dict(observation_date='2026-12-09', rate_percent='2.72'),
        dict(observation_date='2026-12-11', rate_percent='3.00')])])
    value, source = financing_rate(request, macro)
    assert value == 622
    assert source['source']['observation_date'] == '2026-12-09'
    assert source['spread_bps'] == 350
    assert financing_rate(request, {})[1]['basis'] == 'standard_scenario'
    request['finance']['loan']['annual_rate_bps'] = dict(value=0)
    assert financing_rate(request, macro)[0] == 0


def test_unknown_finance_mode_reuses_monthly_estimate_and_preserves_input():
    source = research_placeholder_request()
    source['finance']['cost_assumption'] = {'mode': 'unknown'}
    before = deepcopy(source)
    request, evidence, finance = expected_finance(source, {}, {}, None)
    assert source == before
    assert request['finance']['cost_assumption'] == {'mode': 'monthly'}
    assert evidence['financing']['status'] == 'assumed'
    assert finance['economics']['finance_cost'] > 0
    assert finance['maximum_cash_deficit'] is not None
    assert finance['input_snapshot'] == request


def test_expected_mix_keeps_existing_compatible_prices():
    from services.market_intelligence.housing_mix import fill_expected_supply

    request = untimed()
    request['plan'].update(products=None, allocations=dict(general_sale=100, member_including_reserved=None, rental=None))
    known = dict(row_id='user-59', type_id='59', floor='5층', units=60, price_krw=780_000_000)
    request['scenario']['price_rows'] = [known]
    conflicting = deepcopy(request)
    conflicting['scenario']['price_rows'][0]['units'] = 61
    before = deepcopy(conflicting)
    assert fill_expected_supply(conflicting, {}, preserve_price_rows=True) is None
    assert conflicting == before
    assert fill_expected_supply(request, {}, preserve_price_rows=True)['basis'] == 'standard_housing_mix_59_84'
    assert c1_engine.calculate(request['plan'])['values']['general_sale_units'] == 100
    assert request['scenario']['price_rows'] == [
        known, dict(row_id='ax-notice-84', type_id='84', floor=None, units=40, price_krw=None)]


def test_gfa_without_site_and_residual_preserve_explicit_zero():
    request = untimed()
    plan = request['plan']
    plan['areas'] = {}
    plan.update(total_units=1000, products=None, allocations=dict(general_sale=None,
                member_including_reserved=620, rental=0), construction_basis_area_m2=None)
    details = complete_expected_plan({}, request, Decimal(130), {'sample_count': 3})
    values = c1_engine.calculate(request['plan'])['values']
    assert values['legal_site_area_m2'] is None
    assert values['total_gfa_m2'] == 130_000
    assert values['general_sale_units'] == 380
    assert values['member_units'] == 620
    assert values['rental_units'] == 0
    assert details['total_gfa']['sample_count'] == 3


def test_expected_zoning_ceiling_without_site_area_is_reference_only():
    request = untimed()
    request['plan']['areas'] = {}
    request['plan']['construction_basis_area_m2'] = None
    request['plan']['reference_date'] = '2026-12-01'
    source = dict(project_review=dict(catalog_id='catalog:edition:1',
                  basic_information=dict(fields={'시도': '경기도'})))
    spatial = dict(catalog_id='catalog:edition:1', catalog_edition='catalog:edition',
                   zoning=dict(state='ok', coverage='full', scope='reference_point',
                               dataset_edition='fixture', observed_at='2026-12-01T00:00:00+00:00',
                               classifications=['제2종일반주거지역']))
    rows = [dict(law_id='L02', article_id=article, method='direct', topic='development_scale',
                 version_id='288857', effective_date='2026-09-18', retained_sha256='a' * 64,
                 text='4. 제2종일반주거지역 : ' + value)
            for article, value in (('84', '60퍼센트 이하'), ('85', '100퍼센트 이상 250퍼센트 이하'))]
    legal = dict(reference_date='2026-12-01', evidence=rows)
    original = deepcopy(request)
    refs = expected_ratio_references(source, request, spatial, legal, [], {}, None)
    assert refs['far_percent']['value'] == '250'
    assert refs['bcr_percent']['value'] == '60'
    assert refs['far_percent']['basis'] == 'national_decree_upper_bound'
    assert not refs['far_percent']['applied']
    assert request == original
    # The expected path uses the same retained-edition policy as legal review.
    for row in rows:
        row['effective_date'] = '2026-07-01'
        row['version_id'] = '287269'
    assert not expected_ratio_references(source, request, spatial, legal, [], {}, None)
    spatial['zoning']['state'] = 'partial'
    assert not expected_ratio_references(source, request, spatial, legal, [], {}, None)


def test_expected_financing_recomputes_interest_without_discarding_fees():
    base = untimed()
    request, meta, result = expected_finance(base, {}, {}, None)
    month = request['finance']['schedule'][0]['month']
    request['finance']['schedule'][0]['fees_paid'] = dict(
        value=12345, unit='KRW', status='assumed', as_of=request['plan']['reference_date'],
        source_ref='user-fee', note='user fee')
    for row in request['finance']['schedule']:
        row['interest_paid'] = None
    rebuilt, meta, result = expected_finance(request, {}, {}, None)
    assert rebuilt['finance']['schedule'][0]['month'] == month
    assert rebuilt['finance']['schedule'][0]['fees_paid']['value'] == 12345
    assert rebuilt['finance']['schedule'][0]['fees_paid']['source_ref'] == 'user-fee'
    assert meta['financing']['supplied_fees_krw'] == 12345
    assert result['status'] == 'calculated'


def test_expected_site_area_reuses_verified_linked_regional_record(monkeypatch):
    from services.ax import expected_development as dev

    request = untimed()
    request['plan']['areas']['legal_site_area_m2'] = None
    source = {'project_review': {'catalog_id': 'national:1', 'regional_evidence': {}}}
    record = dict(record_id='linked-record', source={'reference_date': '2026-01-01'},
                  fields={'area_m2': dict(status='observed', semantic='site_area', unit='m2', value='10000')})
    monkeypatch.setattr(dev, 'verified_regional_record', lambda source, allow_linked: ('regional:2', record))
    monkeypatch.setattr(dev, '_apply', lambda request, trial, ref: request.update(plan=trial) is None)
    result = dev.catalog_site_area(source, request)
    assert result['value'] == '10000'
    assert result['source']['catalog_id'] == 'regional:2'
    assert request['plan']['areas']['legal_site_area_m2'] == '10000'
    source['project_review']['identity_conflict'] = True
    assert dev.catalog_site_area(source, request) is None


def test_cross_project_profile_uses_retained_expected_plan_and_finance_basis(monkeypatch):
    from types import SimpleNamespace
    from services.ax import project_comparison as pc

    original = {'request': {'plan': {'total_units': None}}, 'quantity_result': {'values': {}}}
    plan = {'total_units': 100, 'evidence_status': 'assumed'}
    quantity = {'values': {'total_units': 100, 'total_gfa_m2': 13000}}
    expected_view = {'request': {'plan': plan}, 'quantity_result': quantity}
    reference = {'report_basis': 'expected_report'}
    economics = {'status': 'partial', 'rows': [], 'baseline_reference': reference}
    retained = {'snapshot': {'snapshot_hash': 'hash', 'input_basis': {'current_plan_scope': 'expected_report'},
                'sections': {'economics': economics, 'comparisons': {}, 'development': {
                    'current_plan': plan, 'current_quantity': quantity, 'current_scope': 'expected_report'}}}}
    monkeypatch.setattr(pc, '_project_meta', lambda view: dict(catalog_id='p', official_project_id=None,
                        source_snapshot='s', source_version='v', identity_conflict=False))
    monkeypatch.setattr(pc, '_cross_project_finance_basis', lambda view: {'units': view['request']['plan']['total_units']})
    baseline = SimpleNamespace(view=expected_view, reference=reference)
    profile = pc._extract_profile(original, binding={}, retained_review=retained, retained_baseline=baseline)
    assert next(row for row in profile['development_rows'] if row['field'] == 'total_gfa_m2')['value'] == 13000
    assert profile['economics']['comparable_basis'] == {'units': 100}
    assert pc._extract_profile(original, binding={}, retained_review=retained)['economics']['comparable_basis'] is None


def test_standalone_cost_reuses_expected_development_and_recollects_cohort(monkeypatch):
    from services.ax import preliminary as pre
    request = untimed()
    before = deepcopy(request)
    product = dict(evidence=dict(classification='supported_benchmark', area_basis='total_gfa_m2',
                                 unit_rate_p50_krw_m2=1000000, total_construction_cost_krw=None),
                   inputs_used={'households': 100})
    enriched = dict(evidence=dict(classification='supported_benchmark', total_construction_cost_krw=100000000),
                    benchmark_cohort={'cohort_ref': 'new-cohort'})
    calls = []
    def collect(view, purposes, **kwargs):
        calls.append(view['request'])
        return {'construction_cost': product if len(calls) == 1 else enriched}
    monkeypatch.setattr(pre, 'collect', collect)
    monkeypatch.setattr(pre, 'initialize_development_plan', lambda source, request: request)
    monkeypatch.setattr(pre, 'fill_regional_allocations', lambda *args, **kwargs: None)
    prepared = []
    monkeypatch.setattr(pre, 'prepare_expected_development', lambda *args: prepared.append(args[1]))
    monkeypatch.setattr(pre, 'recommend_for_session', lambda view: {'inputs_used': product['inputs_used']})
    monkeypatch.setattr(pre, 'scale_evidence', lambda *args, **kwargs: {})
    envelope = dict(session_id='s', event_version=1, view={'request': request, 'source': {}})
    result = pre.comparable_workflow(None, None, envelope, 'op', {'path': 'comparables', 'purposes': ['construction_cost']})
    assert len(prepared) == 1 and prepared[0] is not request
    assert len(calls) == 2 and calls[1] is prepared[0]
    assert result['purposes']['construction_cost']['benchmark_cohort']['cohort_ref'] == 'new-cohort'
    assert request == before


def test_expected_financing_rate_table_uses_calculated_rate_not_macro_latest():
    from services.ax.review import expected_financing_rate_table
    expected = {'assumptions': {'financing': {'rate_bps': 631,
                'rate_evidence': {'basis': 'ecos_cd91_plus_standard_spread', 'spread_bps': 350,
                                  'source': {'observation_date': '2026-01-01', 'rate_percent': '2.81'}}}}}
    table = expected_financing_rate_table(expected)
    row = table['rows'][0]
    assert table['id'] == 'expected_financing_rate'
    assert row['value'] == '6.31'
    assert row['reference_date'] == '2026-01-01'
    assert '350bp' in row['rate_basis']
    assert expected_financing_rate_table({}) is None



def test_expected_cost_policy_preserves_project_scope_and_uses_existing_resolver(monkeypatch):
    from services.ax import comparables as comp
    request = untimed()
    request['plan']['total_units'] = 100
    before = deepcopy(request)
    inputs = {'province': '서울특별시', 'project_type': 'residential_improvement',
              'households': 100, 'total_gfa_m2': '13000'}
    calls = []
    def resolve(**kwargs):
        calls.append(kwargs)
        return dict(classification='supported_benchmark', source_ref='national',
                    sample_n=24, total_construction_cost_krw=13000000)
    monkeypatch.setattr(comp, 'recommend_for_session', lambda view, use_direct_cost:
                        dict(cost={'normalized_scope': 'residential_improvement'}, inputs_used=inputs))
    monkeypatch.setattr(comp, 'resolve_cost_assumption', resolve)
    rec = comp.expected_construction_recommendation({'request': request})
    assert calls == [dict(province=None, project_type='redevelopment', households=100,
                          total_gfa_m2='13000')]
    assert rec['expected_cost_proxy']['original_scope'] == 'residential_improvement'
    assert rec['inputs_used']['project_type'] == 'residential_improvement'
    assert request == before


def test_standalone_cost_proxy_can_start_from_unsupported_scope(monkeypatch):
    from services.ax import preliminary as pre
    request = untimed()
    before = deepcopy(request)
    product = dict(evidence=dict(classification='insufficient_data',
                                 normalized_scope='residential_improvement',
                                 total_construction_cost_krw=None), inputs_used={'households': 100})
    calls = []
    def collect(view, purposes, **kwargs):
        calls.append(kwargs)
        if not kwargs.get('expected_cost'):
            return {'construction_cost': product}
        return {'construction_cost': dict(evidence=dict(classification='supported_benchmark',
                    total_construction_cost_krw=100000000),
                    expected_cost_proxy={'basis': 'national_residential_construction_proxy'})}
    monkeypatch.setattr(pre, 'collect', collect)
    monkeypatch.setattr(pre, 'initialize_development_plan', lambda source, request: request)
    monkeypatch.setattr(pre, 'fill_regional_allocations', lambda *args, **kwargs: None)
    monkeypatch.setattr(pre, 'prepare_expected_development', lambda *args: None)
    monkeypatch.setattr(pre, 'recommend_for_session', lambda view: {'inputs_used': product['inputs_used']})
    monkeypatch.setattr(pre, 'scale_evidence', lambda *args, **kwargs: {})
    envelope = dict(session_id='s', event_version=1, view={'request': request, 'source': {}})
    result = pre.comparable_workflow(None, None, envelope, 'op', {'path': 'comparables', 'purposes': ['construction_cost']})
    assert result['status'] == 'supported'
    assert calls[-1]['expected_cost'] is True
    assert result['purposes']['construction_cost']['expected_cost_proxy']['basis'] == 'national_residential_construction_proxy'
    assert request == before


def test_cost_fallback_never_retains_old_nearest_case_target(monkeypatch):
    from services.ax import preliminary as pre
    request = untimed()
    cost = dict(classification='supported_benchmark', source_ref='same',
                area_basis='total_gfa_m2', unit_rate_p50_krw_m2=1000000,
                total_construction_cost_krw=None)
    product = dict(evidence=cost, inputs_used={'households': 100, 'total_gfa_m2': None},
                   benchmark_cohort={'observations': [{'sample_id': 'old'}],
                                     'closest': [{'sample_id': 'old'}], 'target_total_gfa_m2': '1'})
    def collect(view, purposes, **kwargs):
        if kwargs.get('expected_cost'):
            raise OSError('refresh unavailable')
        return {'construction_cost': product}
    monkeypatch.setattr(pre, 'collect', collect)
    monkeypatch.setattr(pre, 'initialize_development_plan', lambda source, request: request)
    monkeypatch.setattr(pre, 'fill_regional_allocations', lambda *args, **kwargs: None)
    monkeypatch.setattr(pre, 'prepare_expected_development', lambda *args: None)
    monkeypatch.setattr(pre, 'recommend_for_session', lambda view: {'inputs_used': product['inputs_used']})
    monkeypatch.setattr(pre, 'scale_evidence', lambda *args, **kwargs: {})
    monkeypatch.setattr(pre, 'resolve_cost_assumption', lambda **kwargs:
                        dict(cost, total_construction_cost_krw=100000000))
    def unavailable(*args):
        raise OSError('cohort unavailable')
    monkeypatch.setattr(pre, 'reference', unavailable)
    envelope = dict(session_id='s', event_version=1, view={'request': request, 'source': {}})
    result = pre.comparable_workflow(None, None, envelope, 'op', {'path': 'comparables', 'purposes': ['construction_cost']})
    enriched = result['purposes']['construction_cost']
    assert enriched['inputs_used']['total_gfa_m2'] == enriched['expected_total']['total_gfa_m2']
    assert enriched['benchmark_cohort']['closest'] == []
    assert enriched['benchmark_cohort']['target_total_gfa_m2'] is None
    assert enriched['benchmark_cohort']['observations'] == product['benchmark_cohort']['observations']
    assert product['benchmark_cohort']['closest'] == [{'sample_id': 'old'}]
    # If the cohort producer is available, reuse its result with the new target.
    monkeypatch.setattr(pre, 'reference', lambda: {})
    monkeypatch.setattr(pre, 'benchmark_cohort', lambda cost, inputs, day, data:
                        dict(target_total_gfa_m2=inputs['total_gfa_m2'], closest=[{'sample_id': 'new'}]))
    result = pre.comparable_workflow(None, None, envelope, 'op', {'path': 'comparables', 'purposes': ['construction_cost']})
    enriched = result['purposes']['construction_cost']
    assert enriched['benchmark_cohort']['target_total_gfa_m2'] == enriched['expected_total']['total_gfa_m2']
    assert enriched['benchmark_cohort']['closest'] == [{'sample_id': 'new'}]


def test_expected_financing_rate_preserves_existing_input_as_of():
    from services.ax.review import expected_financing_rate_table
    table = expected_financing_rate_table({'assumptions': {'financing': {
        'rate_bps': 600, 'rate_evidence': {'basis': 'existing_rate',
                                          'source': {'as_of': '2026-01-02'}}}}})
    assert table['rows'][0]['reference_date'] == '2026-01-02'


def research_placeholder_request():
    """Production P33 import shape: no known facility or actual debt schedule."""
    request = untimed()
    finance = request['finance']
    unknown = dict(value=None, unit='KRW', status='unknown',
                   as_of=request['plan']['reference_date'], note='Unconfirmed')
    finance['opening_debt'] = deepcopy(unknown)
    finance['loan'].update(facility_id='unknown-research-placeholder',
                           borrower_id='unknown-research-placeholder',
                           interest_mode='opening_balance_rate', purpose='Unavailable',
                           available_from=None, maturity=None, limit=deepcopy(unknown))
    return request


def test_expected_financing_accepts_only_unconfirmed_research_placeholder():
    original = research_placeholder_request()
    before = deepcopy(original)
    request, metadata, result = expected_finance(original, {}, {}, None)
    assert original == before
    assert request['finance']['loan']['interest_mode'] == 'explicit_schedule'
    assert metadata['financing']['rate_bps'] == 650
    assert result['status'] == 'calculated'
    assert result['economics']['finance_cost'] > 0
    assert result['maximum_cash_deficit'] is not None

    # An actual facility, actual borrower, known limit or outstanding debt must
    # retain the existing loan semantics instead of receiving assumed interest.
    for group, field, value in (
            ('loan', 'facility_id', 'actual-facility'),
            ('loan', 'borrower_id', 'actual-borrower'),
            ('loan', 'limit', evidence(1000000)),
            ('finance', 'opening_debt', evidence(1000000))):
        protected = deepcopy(before)
        target = protected['finance']['loan'] if group == 'loan' else protected['finance']
        target[field] = value
        candidate, metadata, _ = expected_finance(protected, {}, {}, None)
        assert 'financing' not in metadata
        assert candidate['finance']['loan']['interest_mode'] == 'opening_balance_rate'
        assert candidate['finance']['schedule'] == []


def test_expected_report_without_screening_remains_detached_and_preserves_guards():
    from dataclasses import replace
    import pytest
    from services.ax.review import finance_section
    from services.ax.standard_economics import review_baseline, expected_review_baseline
    from services.data_adapter.service import digest
    from services.x1_consumer.pipeline import Pipeline
    from services.x1_consumer.sessions import SessionStore

    template = fixture('gocheok')
    request = research_placeholder_request()
    pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
    store = SessionStore(lambda _: pipeline)
    envelope = store.create('gocheok')
    view = envelope['view']
    assert view['screening_input'] is None
    with pytest.raises(ValueError, match='screening_attachment_required'):
        pipeline.begin()
    report_binding = dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                          source_snapshot=view['snapshot_id'], input_hash=digest(view['request']))
    original = review_baseline(store, envelope, report_binding)
    assert original.provenance['reason'] == 'screening_attachment_required'

    request, assumptions, finance = expected_finance(view['request'], {}, {}, None)
    candidate = dict(candidate_request=request, quantity=c1_engine.calculate(request['plan']),
                     finance=finance, assumptions=assumptions)
    proposed = expected_review_baseline(envelope, original, candidate)
    assert proposed is not original
    assert proposed.reference['report_basis'] == 'expected_report'
    assert proposed.reference['registered_session_result'] is False
    assert proposed.reference['report_approval_eligible'] is False
    assert proposed.view['screening_state'] == 'needs_data'
    assert proposed.view['legal_status'] == 'needs_expert'
    proposed.check_binding(store, envelope)
    metrics = {row['metric']: row['value'] for row in
               finance_section(proposed.result, 'expected_report', standard_baseline=True)['rows']}
    assert all(metrics[key] is not None for key in (
        'revenue', 'cost_before_finance', 'finance_cost',
        'scoped_margin_after_finance', 'maximum_cash_deficit'))

    for reason in ('invalid_run_binding', 'project_identity_conflict',
                   'source_state_requires_explicit_refresh_or_fallback_selection',
                   'pf_evidence_changed_or_unavailable'):
        rejected = replace(original, provenance=dict(original.provenance, reason=reason))
        assert expected_review_baseline(envelope, rejected, candidate) is rejected
    mismatched = dict(candidate, finance=dict(finance, binding={}))
    assert expected_review_baseline(envelope, original, mismatched) is original
    assert store.get(envelope['session_id']) == envelope
    assert not store.reverse.operations
    with pytest.raises(ValueError, match='screening_attachment_required'):
        pipeline.begin()

def test_normal_finance_default_reuses_expected_total_without_adopting_schedule():
    from services.ax.expected_finance import expected_total_assumption
    original = untimed()
    envelope = dict(view=dict(request=original, source=dict(
        project_review=dict(catalog_id='catalog:fixture:1'))))
    before = deepcopy(original)
    default = expected_total_assumption(envelope, macro={}, project_pf={})
    assert original == before
    assert default['mode'] == 'total'
    assert default['total']['value'] > 0
    assert default['allocation_method'] == 'cumulative_deficit'
    original['finance']['cost_assumption'] = default
    partial = session.calculate(original, session.binding(original))
    assert partial['scoped_metrics']['finance_cost'] == default['total']['value']
    assert original['finance']['schedule'] == []
    assert original['scenario']['periods'] is None
    assert expected_total_assumption(envelope, macro={}, project_pf={}) == default

    from services.x1_consumer.pipeline import Pipeline
    template = fixture('gocheok')
    pipeline = Pipeline(template.response, before, template.mapping, template.screening_service)
    pipeline.attach_screening(pipeline.revision, template.screening_input, template.rule_id,
                              template.screening_mapping)
    ticket = pipeline.begin(automatic_cost=default)
    assert pipeline.accept(Pipeline.execute(ticket, pipeline.screening_service))
    assert pipeline.request['plan'] == before['plan']
    assert pipeline.request['scenario']['periods'] is None
    assert pipeline.request['finance']['schedule'] == []
    assert pipeline.current['binding'] == session.binding(pipeline.request)
    assert pipeline.current['scoped_metrics']['finance_cost'] == default['total']['value']

    for assumption in (dict(mode='excluded'), dict(mode='monthly'),
                       dict(mode='total', total=evidence(1200))):
        original['finance']['cost_assumption'] = assumption
        assert expected_total_assumption(envelope, macro={}, project_pf={}) is None

def test_normal_finance_default_uses_applied_schedule():
    from services.ax.expected_finance import expected_total_assumption
    original = untimed()
    original['project_schedule'] = dict(construction_start='2027-01',
                                        construction_end='2028-12', sale_start='2027-09',
                                        payments=None)
    original['scenario']['periods'] = [
        f'{2027 + offset // 12}-{offset % 12 + 1:02d}' for offset in range(24)]
    sync_construction_semantic_scope(original)
    envelope = dict(view=dict(request=original, source=dict(
        project_review=dict(catalog_id='catalog:fixture:1'))))
    before = deepcopy(original)
    assumption = expected_total_assumption(envelope, macro={}, project_pf={})
    assert original == before
    assert assumption['mode'] == 'total'
    assert '24개월' in assumption['total']['note']
    _, _, expected = expected_finance(original, {}, {}, None)
    assert assumption['total']['value'] == expected['economics']['finance_cost']
