"""Targeted tests for F10 Estimated Rights Value & Contribution Simulation and F13/F14/F15/F17 removal."""

from copy import deepcopy
from http.server import ThreadingHTTPServer
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from domain.finance.dev1_model import CONTRACT, MODEL
from domain.redevelopment import SimulationInputError, simulate_contribution
from services.review_ui.project_assessment import assess_project
from services.review_ui.project_review import EVIDENCE_FIELDS
from services.review_ui.server import Handler
from services.x1_consumer.factory import build_pipeline


def _api(base_url, path, body=None):
    data = None if body is None else json.dumps(body).encode('utf-8')
    headers = {'Content-Type': 'application/json'} if body is not None else {}
    req = Request(base_url + path, data=data, headers=headers, method='GET' if body is None else 'POST')
    with urlopen(req, timeout=5) as resp:
        return json.load(resp)


@pytest.fixture(scope='module')
def server_url():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_domain_calculations_positive_zero_negative_and_shortfall():
    # 1. Positive contribution (by housing type)
    positive = simulate_contribution({
        'member_sale_price_ratio_pct': '80',
        'housing_type_allocations': [
            {'type_id': '59A', 'general_sale_price_krw': 1_000_000_000, 'member_units': 10},
            {'type_id': '84A', 'general_sale_price_krw': 1_500_000_000, 'member_units': 5},
        ],
        'selected_housing_type': '84A',
        'reserved_units': 2,
        'c1_member_including_reserved_units': 17,
        'rental_units': 20,
        'general_sale_revenue_krw': 20_000_000_000,
        'other_revenue_krw': 0,
        'direct_construction_cost_krw': 15_000_000_000,
        'financing_cost_krw': 1_000_000_000,
        'other_project_costs_krw': 2_000_000_000,
        'aggregate_prior_asset_valuation_krw': 10_000_000_000,
        'individual_prior_asset_valuation_krw': 500_000_000,
    })
    assert positive['status'] == 'calculated'
    out = positive['outputs']
    # Member sale prices: 59A -> 800M, 84A -> 1,200M. Member revenue = 10*800M + 5*1,200M = 14,000M.
    assert out['association_member_sale_price_krw'] == 1_200_000_000
    assert out['association_member_sale_revenue_krw'] == 14_000_000_000
    assert out['estimated_total_revenue_krw'] == 34_000_000_000
    assert out['estimated_total_project_cost_krw'] == 18_000_000_000
    # Rate = (34B - 18B) / 10B * 100 = 160.00%
    assert out['estimated_proportional_rate_pct'] == '160.00'
    # Rights value = 500M * 1.60 = 800M; Contribution = 1,200M - 800M = +400M
    assert out['estimated_rights_value_krw'] == 800_000_000
    assert out['estimated_member_contribution_krw'] == 400_000_000
    assert out['contribution_direction'] == 'additional_payment'
    assert out['is_project_shortfall'] is False
    assert positive['units']['rental_units_excluded'] == 20

    # 2. Zero contribution
    zero = simulate_contribution({
        'member_sale_price_ratio_pct': '80',
        'representative_general_sale_price_krw': 1_000_000_000,
        'confirmed_member_units': 10,
        'general_sale_revenue_krw': 10_000_000_000,
        'other_revenue_krw': 0,
        'direct_construction_cost_krw': 7_000_000_000,
        'financing_cost_krw': 1_000_000_000,
        'other_project_costs_krw': 0,
        'aggregate_prior_asset_valuation_krw': 10_000_000_000,
        'individual_prior_asset_valuation_krw': 800_000_000,
    })
    assert zero['outputs']['estimated_proportional_rate_pct'] == '100.00'
    assert zero['outputs']['estimated_rights_value_krw'] == 800_000_000
    assert zero['outputs']['estimated_member_contribution_krw'] == 0
    assert zero['outputs']['contribution_direction'] == 'zero'

    # 3. Negative contribution (refund direction)
    negative = simulate_contribution({
        'member_sale_price_ratio_pct': '80',
        'representative_general_sale_price_krw': 1_000_000_000,
        'confirmed_member_units': 10,
        'general_sale_revenue_krw': 10_000_000_000,
        'other_revenue_krw': 0,
        'direct_construction_cost_krw': 7_000_000_000,
        'financing_cost_krw': 1_000_000_000,
        'other_project_costs_krw': 0,
        'aggregate_prior_asset_valuation_krw': 10_000_000_000,
        'individual_prior_asset_valuation_krw': 950_000_000,
    })
    assert negative['outputs']['estimated_rights_value_krw'] == 950_000_000
    assert negative['outputs']['estimated_member_contribution_krw'] == -150_000_000
    assert negative['outputs']['contribution_direction'] == 'refund_direction'

    # 4. Negative proportional rate -> assumed project financial shortfall
    shortfall = simulate_contribution({
        'member_sale_price_ratio_pct': '80',
        'representative_general_sale_price_krw': 1_000_000_000,
        'confirmed_member_units': 10,
        'general_sale_revenue_krw': 5_000_000_000,
        'other_revenue_krw': 0,
        'direct_construction_cost_krw': 15_000_000_000,
        'financing_cost_krw': 1_000_000_000,
        'other_project_costs_krw': 2_000_000_000,
        'aggregate_prior_asset_valuation_krw': 10_000_000_000,
        'individual_prior_asset_valuation_krw': 500_000_000,
    })
    assert shortfall['outputs']['is_project_shortfall'] is True
    assert shortfall['outputs']['proportional_rate_direction'] == 'shortfall'
    assert shortfall['outputs']['estimated_proportional_rate_pct'] == '-50.00'


def test_domain_missing_and_invalid_inputs():
    # Zero and negative aggregate prior asset valuation -> uncalculable
    for agg in (0, -100):
        res = simulate_contribution({
            'member_sale_price_ratio_pct': '80',
            'representative_general_sale_price_krw': 1_000_000_000,
            'confirmed_member_units': 10,
            'general_sale_revenue_krw': 10_000_000_000,
            'other_revenue_krw': 0,
            'direct_construction_cost_krw': 5_000_000_000,
            'financing_cost_krw': 500_000_000,
            'other_project_costs_krw': 0,
            'aggregate_prior_asset_valuation_krw': agg,
            'individual_prior_asset_valuation_krw': 500_000_000,
        })
        assert res['status'] == 'uncalculable'
        assert res['reason'] == 'non_positive_aggregate_prior_asset_valuation'
        assert res['outputs'] is None

    # Missing required inputs -> uncalculable without silently replacing with zero
    missing = simulate_contribution({
        'member_sale_price_ratio_pct': '80',
        'representative_general_sale_price_krw': 1_000_000_000,
        'confirmed_member_units': 10,
        'general_sale_revenue_krw': 10_000_000_000,
        'direct_construction_cost_krw': 5_000_000_000,
        'financing_cost_krw': 500_000_000,
        'aggregate_prior_asset_valuation_krw': 10_000_000_000,
        'individual_prior_asset_valuation_krw': None,
    })
    assert missing['status'] == 'uncalculable'
    assert missing['reason'] == 'missing_required_inputs'
    assert set(missing['missing_inputs']) == {
        'other_revenue_krw',
        'other_project_costs_krw',
        'individual_prior_asset_valuation_krw',
    }

    # Member + reserved exceeding C1 allocation -> rejected
    with pytest.raises(SimulationInputError, match='member_units_exceed_c1_allocation'):
        simulate_contribution({
            'member_sale_price_ratio_pct': '80',
            'representative_general_sale_price_krw': 1_000_000_000,
            'confirmed_member_units': 15,
            'reserved_units': 5,
            'c1_member_including_reserved_units': 18,
            'general_sale_revenue_krw': 10_000_000_000,
            'other_revenue_krw': 0,
            'direct_construction_cost_krw': 5_000_000_000,
            'financing_cost_krw': 500_000_000,
            'other_project_costs_krw': 0,
            'aggregate_prior_asset_valuation_krw': 10_000_000_000,
            'individual_prior_asset_valuation_krw': 500_000_000,
        })


def test_http_c1_finance_integration_recalculation_and_invalidation(server_url):
    session = _api(server_url, '/api/x1/sessions', {'case': 'synthetic'})
    sid = session['session_id']
    calc = _api(server_url, f'/api/x1/sessions/{sid}/commands', {
        'operation': 'calculate',
        'operation_id': 'calc-0',
        'revision': session['view']['revision'],
    })
    assert calc['view']['result']['status'] == 'calculated'
    expected_rev = calc['view']['result']['economics']['revenue']
    expected_cost = calc['view']['result']['economics']['cost_before_finance']
    expected_fin = calc['view']['result']['economics']['finance_cost']

    # Initial GET returns Finance-derived numbers and uncalculable missing assumptions
    prefill = _api(server_url, f'/api/x1/sessions/{sid}/redevelopment/contribution-simulation')
    assert prefill['finance']['general_sale_revenue_krw'] == expected_rev
    assert prefill['finance']['direct_construction_cost_krw'] == expected_cost
    assert prefill['finance']['financing_cost_krw'] == expected_fin
    assert prefill['status'] == 'uncalculable'
    assert prefill['c1']['housing_types'][0]['type_id'] == 'S60'
    assert prefill['c1']['housing_types'][0]['general_sale_price_krw'] == 10

    # POST calculates using active Finance + C1 + user assumptions
    sim = _api(server_url, f'/api/x1/sessions/{sid}/redevelopment/contribution-simulation', {
        'event_version': calc['event_version'],
        'assumptions': {
            'member_sale_price_ratio_pct': '80',
            'confirmed_member_units': 20,
            'individual_prior_asset_valuation_krw': 100,
            'aggregate_prior_asset_valuation_krw': 1000,
            'other_revenue_krw': 0,
            'other_project_costs_krw': 200,
        },
    })
    assert sim['status'] == 'calculated'
    assert sim['provenance']['general_sale_revenue_krw']['source_kind'] == 'derived_finance'
    assert sim['provenance']['representative_general_sale_price_krw']['source_kind'] == 'derived_c1'
    # Member sale price = 10 * 80% = 8; Member rev = 20 * 8 = 160
    # Total rev = 1000 + 160 + 0 = 1160; Total cost = 580 + 8 + 200 = 788
    # Rate = (1160 - 788) / 1000 * 100 = 37.20%; Rights = 100 * 37.2% = 37; Contribution = 8 - 37 = -29
    assert expected_fin == 8
    assert sim['simulation']['outputs']['estimated_proportional_rate_pct'] == '37.20'
    assert sim['simulation']['outputs']['estimated_rights_value_krw'] == 37
    assert sim['simulation']['outputs']['estimated_member_contribution_krw'] == -29

    # Editing Plan/Scenario invalidates simulation until Finance is recalculated
    edited_req = deepcopy(calc['view']['request'])
    edited_req['scenario']['price_rows'][0]['price_krw'] = 20
    edited = _api(server_url, f'/api/x1/sessions/{sid}/commands', {
        'operation': 'edit',
        'operation_id': 'edit-1',
        'revision': calc['view']['revision'],
        'request': edited_req,
    })
    stale_sim = _api(server_url, f'/api/x1/sessions/{sid}/redevelopment/contribution-simulation')
    assert stale_sim['status'] == 'stale'
    assert stale_sim['simulation'] is None

    # Stale event_version is rejected with 409
    with pytest.raises(HTTPError) as conflict:
        _api(server_url, f'/api/x1/sessions/{sid}/redevelopment/contribution-simulation', {
            'event_version': calc['event_version'],
            'assumptions': {'confirmed_member_units': 20},
        })
    assert conflict.value.code == 409

    # Recalculating Finance updates simulation inputs automatically
    new_plan_version = edited['view']['request']['plan']['version']
    screening_mapping = deepcopy(calc['view']['screening_mapping'])
    screening_mapping['plan_version'] = new_plan_version
    attached = _api(server_url, f'/api/x1/sessions/{sid}/commands', {
        'operation': 'attach_screening',
        'operation_id': 'attach-2',
        'revision': edited['view']['revision'],
        'input': calc['view']['screening_input'],
        'rule_id': calc['view']['rule_id'],
        'mapping': screening_mapping,
    })
    recalc = _api(server_url, f'/api/x1/sessions/{sid}/commands', {
        'operation': 'calculate',
        'operation_id': 'calc-2',
        'revision': attached['view']['revision'],
    })
    assert recalc['view']['result']['economics']['revenue'] == 2000
    updated_sim = _api(server_url, f'/api/x1/sessions/{sid}/redevelopment/contribution-simulation', {
        'event_version': recalc['event_version'],
        'assumptions': {
            'member_sale_price_ratio_pct': '80',
            'confirmed_member_units': 20,
            'individual_prior_asset_valuation_krw': 100,
            'aggregate_prior_asset_valuation_krw': 1000,
            'other_revenue_krw': 0,
            'other_project_costs_krw': 200,
        },
    })
    assert updated_sim['status'] == 'calculated'
    # Price = 20 -> Member price = 16; Member rev = 320; Total rev = 2320; Total cost = 788; Rate = 153.20%
    assert updated_sim['simulation']['outputs']['association_member_sale_price_krw'] == 16
    assert updated_sim['simulation']['outputs']['estimated_proportional_rate_pct'] == '153.20'
    assert updated_sim['simulation']['outputs']['estimated_rights_value_krw'] == 153
    assert updated_sim['simulation']['outputs']['estimated_member_contribution_krw'] == -137


def test_official_evidence_priority_double_counting_guard_and_f17_removal():
    assert 'official_contribution' not in EVIDENCE_FIELDS
    pipeline = build_pipeline('synthetic')
    # Inject official pre_development_valuation + aggregate association_revenue/expenditure into a copy of the view
    envelope = {'session_id': '0' * 32, 'event_version': 0, 'view': pipeline.view()}
    envelope['view']['source']['project_review'] = {
        'catalog_id': 'molit:15160169:' + ('0' * 64) + ':806',
        'key': 'gocheok4',
        'official_project_id': '530900000056X73',
        'identity_url': None,
        'catalog_date': '2026-01-01',
        'status': 'partial',
        'spatial': [],
        'finance': [],
        'observations': [
            {
                'field': 'pre_development_valuation',
                'label': '종전자산 평가총액',
                'value': 2000,
                'unit': '원',
                'document_id': '구로구 2024-161',
                'edition': '구로구 2024-161',
                'reference_date': '2024-08-26',
                'source_url': 'https://example.invalid/doc',
                'source_sha256': None,
                'scope': '인가 계획',
                'verification': 'reviewed',
                'kind': 'approved_estimate',
            },
            {
                'field': 'association_revenue',
                'label': '조합 수입',
                'value': 50000,
                'unit': '원',
                'document_id': '구로구 2024-161',
                'edition': '구로구 2024-161',
                'reference_date': '2024-08-26',
                'source_url': 'https://example.invalid/doc',
                'source_sha256': None,
                'scope': '전체 사업수입 총액',
                'verification': 'reviewed',
                'kind': 'approved_estimate',
            },
            {
                'field': 'association_expenditure',
                'label': '조합 사업비',
                'value': 45000,
                'unit': '원',
                'document_id': '구로구 2024-161',
                'edition': '구로구 2024-161',
                'reference_date': '2024-08-26',
                'source_url': 'https://example.invalid/doc',
                'source_sha256': None,
                'scope': '전체 사업비 총액',
                'verification': 'reviewed',
                'kind': 'approved_estimate',
            },
        ],
        'notices': [],
        'identification': {'state': 'ready', 'catalog_edition': 'e', 'relationships': []},
        'external_evidence': {'contracts': [], 'approvals': [], 'contract_state': 'missing', 'approval_state': 'missing'},
        'basic_information': {'fields': {}, 'source_url': 'https://example.invalid/c', 'reference_date': None, 'catalog_edition': 'e', 'status': 'observed'},
    }
    assessment = assess_project(envelope['view']['source']['project_review'], {})
    assert assessment['finance']['count'] == 3

    from services.review_ui.redevelopment_simulation import run_simulation
    res = run_simulation(envelope, {
        'confirmed_member_units': 10,
        'individual_prior_asset_valuation_krw': 100,
        'other_revenue_krw': 0,
        'other_project_costs_krw': 0,
    })
    assert res['status'] == 'calculated'
    # Official pre_development_valuation (2000) is prioritized automatically
    assert res['provenance']['aggregate_prior_asset_valuation_krw']['source_kind'] == 'official_evidence'
    assert res['provenance']['aggregate_prior_asset_valuation_krw']['value'] == 2000
    # Aggregate association_revenue/expenditure are NOT double-counted into other_revenue / other_project_costs
    assert res['official_evidence']['association_revenue']['scope_compatible_as_other_revenue'] is False
    assert res['official_evidence']['association_expenditure']['scope_compatible_as_other_costs'] is False
    assert res['simulation']['outputs']['estimated_total_revenue_krw'] == 1000 + 80
    assert res['simulation']['outputs']['estimated_total_project_cost_krw'] == 580 + 8


def test_finance_contract_and_calculation_unchanged():
    pipeline = build_pipeline('synthetic')
    view = pipeline.view()
    result = view['result']
    assert view['request']['contract_version'] == CONTRACT == 'dev1-financial-2.0'
    assert view['request']['model_version'] == MODEL == 'dev1-monthly-2.0'
    assert result['status'] == 'calculated'
    assert result['economics']['revenue'] == 1000
    assert result['economics']['cost_before_finance'] == 580
    assert result['economics']['finance_cost'] == 8
    assert result['economics']['scoped_margin_after_finance'] == 412
    assert result['maximum_cash_deficit'] == 0
