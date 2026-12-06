"""Targeted tests for F10 simulation correctness fixes, simplification, and Finance invariance."""

from copy import deepcopy
from http.server import ThreadingHTTPServer
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from domain.finance.dev1_model import CONTRACT, MODEL
from domain.redevelopment import SimulationInputError, simulate_contribution
from services.review_ui.project_review import EVIDENCE_FIELDS
from services.review_ui.redevelopment_simulation import run_simulation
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


def test_domain_modes_directions_and_p1_3_allocation_conservation():
    # Housing-type mode: positive contribution + rental exclusion + derived confirmed units (17 - 2 = 15)
    pos = simulate_contribution({
        'member_sale_price_ratio_pct': '80',
        'housing_type_allocations': [
            {'type_id': '59A', 'general_sale_price_krw': 1_000_000_000, 'member_units': 10},
            {'type_id': '84A', 'general_sale_price_krw': 1_500_000_000, 'member_units': 5},
        ],
        'selected_housing_type': '84A', 'reserved_units': 2, 'c1_member_including_reserved_units': 17,
        'rental_units': 20, 'general_sale_revenue_krw': 20_000_000_000, 'other_revenue_krw': 0,
        'direct_construction_cost_krw': 15_000_000_000, 'financing_cost_krw': 1_000_000_000,
        'other_project_costs_krw': 2_000_000_000, 'aggregate_prior_asset_valuation_krw': 10_000_000_000,
        'individual_prior_asset_valuation_krw': 500_000_000,
    })
    assert pos['status'] == 'calculated'
    assert pos['outputs']['estimated_proportional_rate_pct'] == '160.00'
    assert pos['outputs']['estimated_rights_value_krw'] == 800_000_000
    assert pos['outputs']['estimated_member_contribution_krw'] == 400_000_000
    assert pos['units']['total_confirmed_member_units'] == 15
    assert pos['units']['rental_units_excluded'] == 20

    # Zero & negative contribution (refund direction) + shortfall proportional rate
    base = dict(member_sale_price_ratio_pct='80', representative_general_sale_price_krw=1_000_000_000,
                confirmed_member_units=10, general_sale_revenue_krw=10_000_000_000, other_revenue_krw=0,
                direct_construction_cost_krw=7_000_000_000, financing_cost_krw=1_000_000_000,
                other_project_costs_krw=0, aggregate_prior_asset_valuation_krw=10_000_000_000)
    zero = simulate_contribution({**base, 'individual_prior_asset_valuation_krw': 800_000_000})
    assert (zero['outputs']['estimated_member_contribution_krw'], zero['outputs']['contribution_direction']) == (0, 'zero')
    neg = simulate_contribution({**base, 'individual_prior_asset_valuation_krw': 950_000_000})
    assert (neg['outputs']['estimated_member_contribution_krw'], neg['outputs']['contribution_direction']) == (-150_000_000, 'refund_direction')
    short = simulate_contribution({**base, 'general_sale_revenue_krw': 2_000_000_000, 'direct_construction_cost_krw': 15_000_000_000, 'individual_prior_asset_valuation_krw': 500_000_000})
    assert short['outputs']['is_project_shortfall'] is True
    assert short['outputs']['proportional_rate_direction'] == 'shortfall'

    # P1-3: Unaccounted units (400 - 300 - 20 = 80) must be rejected
    with pytest.raises(SimulationInputError, match='member_allocation_conservation_mismatch'):
        simulate_contribution({**base, 'c1_member_including_reserved_units': 400, 'confirmed_member_units': 300, 'reserved_units': 20, 'individual_prior_asset_valuation_krw': 500_000_000})

    # Uncalculable states: non-positive aggregate valuation & missing required inputs
    assert simulate_contribution({**base, 'aggregate_prior_asset_valuation_krw': 0, 'individual_prior_asset_valuation_krw': 500_000_000})['reason'] == 'non_positive_aggregate_prior_asset_valuation'
    missing = simulate_contribution({'member_sale_price_ratio_pct': '80', 'confirmed_member_units': 10, 'representative_general_sale_price_krw': 100})
    assert missing['status'] == 'uncalculable' and 'other_revenue_krw' in missing['missing_inputs']


def test_p1_1_market_eligibility_and_p2_1_official_valuation_eligibility(monkeypatch):
    assert 'official_contribution' not in EVIDENCE_FIELDS
    pipeline = build_pipeline('synthetic')
    envelope = {'session_id': '0' * 32, 'event_version': 0, 'view': pipeline.view()}

    # P1-1: Mock sites with insufficient_sample model median and indicative_basis requiring explicit area
    fake_sites = {
        'site_a': {
            'verified_product_identity': {
                'site_id': 's1', 'site_version': 'v1', 'source_version': 'sv1', 'source_snapshot': 'snap1',
                'official_site_id': 'OFF-1', 'jurisdiction': '11530', 'business_scope': 'redev', 'administrative_edition': 'ed1',
            },
            'site': {'official_ref': ['seoul_cleanup', 'OFF-1']},
            'indicators': {'resale_market': {'exploratory_housing_prices': {
                'models': {'59A': {'comparisons': {'primary': {'state': 'insufficient_sample', 'observed_transaction_price_krw': {'median': 999_000_000}}}}},
                'indicative_basis': {'state': 'indicative_basis', 'distribution_krw_per_exclusive_m2': {'median': 10_000_000}},
            }}},
        }
    }
    monkeypatch.setattr('services.review_ui.redevelopment_simulation.get_sites', lambda: fake_sites)
    monkeypatch.setattr('services.review_ui.redevelopment_simulation.resolve_product_site', lambda sites, env, sid, allow_reference=True: ('site_a', {}))

    # Without existing_reference_area_m2: never auto-adopts insufficient_sample or planned housing area
    no_area = run_simulation(envelope, {'confirmed_member_units': 10, 'aggregate_prior_asset_valuation_krw': 1000, 'other_revenue_krw': 0, 'other_project_costs_krw': 0})
    assert no_area['market_reference']['state'] == 'area_required'
    assert no_area['provenance']['individual_prior_asset_valuation_krw']['value'] is None

    # With explicit existing_reference_area_m2 (even if null sent for individual valuation): applies eligible market_reference on first request
    with_area = run_simulation(envelope, {'confirmed_member_units': 10, 'aggregate_prior_asset_valuation_krw': 1000, 'existing_reference_area_m2': '50', 'individual_prior_asset_valuation_krw': None, 'other_revenue_krw': 0, 'other_project_costs_krw': 0})
    assert with_area['status'] == 'calculated'
    assert with_area['market_reference']['state'] == 'eligible'
    assert with_area['market_reference']['suggested_krw'] == 500_000_000
    assert with_area['provenance']['individual_prior_asset_valuation_krw']['source_kind'] == 'market_reference'

    # P2-1: Mock mode project_review is NOT eligible as official valuation; recorded + verified binding IS eligible
    rec = deepcopy(envelope)
    rec['view']['source'].update(mode='recorded', state='partial', freshness={'retrieval': 'recorded', 'reference': 'unverified'})
    site = rec['view']['source']['records'][0]
    rec['view']['mapping'].update(site_id=site['site_id'], site_version=site['version'])
    obs_base = dict(field='pre_development_valuation', label='종전자산 평가총액', unit='원', document_id='구로구 2024-161',
                    edition='구로구 2024-161', reference_date='2024-08-26', source_url='https://example.invalid/d',
                    source_sha256=None, scope='인가 계획', verification='reviewed', kind='approved_estimate')
    rec['view']['source']['project_review'] = {
        'catalog_id': 'c:1', 'key': 'gocheok4', 'official_project_id': '530900000056X73',
        'observations': [{**obs_base, 'value': 2000}, {**obs_base, 'field': 'association_revenue', 'value': 50000}],
    }
    eligible = run_simulation(rec, {'confirmed_member_units': 10, 'individual_prior_asset_valuation_krw': 100, 'other_revenue_krw': 0, 'other_project_costs_krw': 0})
    assert eligible['official_valuation']['status'] == 'eligible' and eligible['official_valuation']['value'] == 2000
    assert eligible['official_valuation']['has_aggregate_totals'] is True
    assert eligible['provenance']['aggregate_prior_asset_valuation_krw']['source_kind'] == 'official_evidence'

    # Wrong unit or ambiguous observations must NOT be auto-adopted
    rec['view']['source']['project_review']['observations'] = [{**obs_base, 'value': 2000, 'unit': '억원'}]
    assert run_simulation(rec, {})['official_valuation']['status'] == 'missing'
    rec['view']['source']['project_review']['observations'] = [{**obs_base, 'value': 2000}, {**obs_base, 'value': 3000}]
    assert run_simulation(rec, {})['official_valuation']['status'] == 'ambiguous'


def test_http_c1_finance_integration_recalculation_and_invalidation(server_url):
    session = _api(server_url, '/api/x1/sessions', {'case': 'synthetic'})
    sid = session['session_id']
    calc = _api(server_url, f'/api/x1/sessions/{sid}/commands', {'operation': 'calculate', 'operation_id': 'calc-0', 'revision': session['view']['revision']})

    sim = _api(server_url, f'/api/x1/sessions/{sid}/redevelopment/contribution-simulation', {
        'event_version': calc['event_version'],
        'assumptions': {
            'member_sale_price_ratio_pct': '80', 'confirmed_member_units': 20,
            'individual_prior_asset_valuation_krw': 100, 'aggregate_prior_asset_valuation_krw': 1000,
            'other_revenue_krw': 0, 'other_project_costs_krw': 200,
        },
    })
    assert sim['status'] == 'calculated'
    assert sim['simulation']['outputs']['estimated_proportional_rate_pct'] == '37.20'
    assert sim['simulation']['outputs']['estimated_member_contribution_krw'] == -29

    edited_req = deepcopy(calc['view']['request'])
    edited_req['scenario']['price_rows'][0]['price_krw'] = 20
    edited = _api(server_url, f'/api/x1/sessions/{sid}/commands', {
        'operation': 'edit', 'operation_id': 'edit-1', 'revision': calc['view']['revision'], 'request': edited_req,
    })
    assert _api(server_url, f'/api/x1/sessions/{sid}/redevelopment/contribution-simulation')['status'] == 'stale'
    with pytest.raises(HTTPError) as conflict:
        _api(server_url, f'/api/x1/sessions/{sid}/redevelopment/contribution-simulation', {'event_version': calc['event_version'], 'assumptions': {'confirmed_member_units': 20}})
    assert conflict.value.code == 409

    mapping = deepcopy(calc['view']['screening_mapping'])
    mapping['plan_version'] = edited['view']['request']['plan']['version']
    attached = _api(server_url, f'/api/x1/sessions/{sid}/commands', {
        'operation': 'attach_screening', 'operation_id': 'attach-2', 'revision': edited['view']['revision'],
        'input': calc['view']['screening_input'], 'rule_id': calc['view']['rule_id'], 'mapping': mapping,
    })
    recalc = _api(server_url, f'/api/x1/sessions/{sid}/commands', {'operation': 'calculate', 'operation_id': 'calc-2', 'revision': attached['view']['revision']})
    updated = _api(server_url, f'/api/x1/sessions/{sid}/redevelopment/contribution-simulation', {
        'event_version': recalc['event_version'],
        'assumptions': {
            'member_sale_price_ratio_pct': '80', 'confirmed_member_units': 20,
            'individual_prior_asset_valuation_krw': 100, 'aggregate_prior_asset_valuation_krw': 1000,
            'other_revenue_krw': 0, 'other_project_costs_krw': 200,
        },
    })
    assert updated['simulation']['outputs']['association_member_sale_price_krw'] == 16
    assert updated['simulation']['outputs']['estimated_proportional_rate_pct'] == '153.20'


def test_finance_contract_and_calculation_unchanged():
    view = build_pipeline('synthetic').view()
    result = view['result']
    assert view['request']['contract_version'] == CONTRACT == 'dev1-financial-2.0'
    assert view['request']['model_version'] == MODEL == 'dev1-monthly-2.0'
    assert (result['economics']['revenue'], result['economics']['cost_before_finance'], result['economics']['finance_cost']) == (1000, 580, 8)
