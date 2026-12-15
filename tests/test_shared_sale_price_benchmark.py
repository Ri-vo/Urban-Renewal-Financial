"""Targeted regression tests for shared sale price benchmark and cross-workspace integration."""
from copy import deepcopy
from unittest.mock import patch

from services.ax.preliminary import preliminary_workflow
from services.ax.standard_economics import review_baseline
from services.market_intelligence.sale_price_benchmark import (
    BENCHMARK_VERSION,
    populate_sale_price_benchmarks,
    resolve_project_sale_price_benchmarks,
)
from services.review_ui.project_review import catalog_only_request, initialize_project_finance
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.finance_input import sync_construction_semantic_scope
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.risk import inspect_grid_axes, prepare_baseline, run_point
from services.x1_consumer.session import binding, calculate
from services.x1_consumer.sessions import SessionStore
from services.screening_adapter.service import ScreeningService


def _source(region='서울특별시 동작구', *, site_id='site-dongjak-1', official_id='OFFICIAL-001',
            key='dongjak_1', identity_conflict=False):
    site_version = 'a' * 64
    snapshot_id = 'b' * 64
    return {
        'contract_version': 'b1-data-v1',
        'source': 'sites',
        'mode': 'recorded',
        'state': 'partial',
        'source_version': 'src-v1',
        'snapshot_id': snapshot_id,
        'freshness': {'retrieval': 'recorded', 'reference': 'unverified'},
        'records': [{
            'site_id': site_id,
            'version': site_version,
            'fields': {
                'site_name': {'value': '동작 테스트 구역', 'evidence': {'status': 'observed'}},
                'district': {'value': region, 'evidence': {'status': 'observed'}},
                'project_type': {'value': '재개발', 'evidence': {'status': 'observed'}},
            },
        }],
        'total_count': 1,
        'project_review': {
            'catalog_id': 'cat:1',
            'key': key,
            'official_project_id': official_id,
            'catalog_date': '2026-10-01',
            'identity_conflict': identity_conflict,
            'vicinity': {'address': f'{region} 노량진동 100'},
            'basic_information': {'fields': {'시도': region.split()[0], '시군구': region.split()[1]}},
            'observations': [],
            'notices': [],
            'spatial': [],
            'finance': [],
            'external_evidence': {'contracts': [], 'approvals': []},
        },
    }


def _request(site_id='site-dongjak-1', *, products=None, price_rows=None,
             construction_rate=None, total_gfa=None, gs_status='unknown', reference_date='2026-10-31'):
    req = catalog_only_request(site_id, reference_date, 'cat:1')
    req['plan']['products'] = products
    if products:
        gs_units = sum(p['units'] for p in products if isinstance(p.get('units'), int))
        req['plan']['allocations']['general_sale'] = gs_units
    if total_gfa is not None:
        req['plan']['areas']['assumed_total_gfa_m2'] = str(total_gfa)
        req['plan']['construction_basis'] = 'total_gfa_m2'
        req['plan']['evidence_status'] = 'assumed'
    req['scenario']['price_rows'] = price_rows
    req['budget']['base_evidence']['general_sale']['status'] = gs_status
    if construction_rate is not None:
        req['scenario']['construction_rate_krw_m2'] = str(construction_rate)
        req['budget']['base_evidence']['construction'].update(
            status='assumed',
            source_ref='test-cost-ref',
            as_of='2026-10-01',
            vat_basis='excluded',
            note='test cost',
        )
        sync_construction_semantic_scope(
            req, includes_finance=False, preserve_includes_finance=False,
            evidence_ref='test-cost-ref', create_if_missing=True,
        )
    return req


def _market_packet(edition='molit:ed-2026-10', *, bands=None):
    return {
        'districts': ['11590'],
        'sources': {'transactions': {'edition_id': edition}},
        'analysis': {
            'state': 'observed',
            'period': ['2025-11-01', '2026-10-31'],
            'sample_version': 'c' * 64,
            'area_price_breakdown': bands if bands is not None else [
                {
                    'area_min_m2': 55,
                    'area_max_exclusive_m2': 60,
                    'new': {
                        'state': 'reference_only',
                        'transaction_count': 12,
                        'complex_count': 4,
                        'sparse_complexes': False,
                        'krw_per_exclusive_m2': {'q1': 13_500_000, 'median': 14_200_000, 'q3': 15_000_000},
                    },
                },
                {
                    'area_min_m2': 80,
                    'area_max_exclusive_m2': 85,
                    'new': {
                        'state': 'reference_only',
                        'transaction_count': 15,
                        'complex_count': 5,
                        'sparse_complexes': False,
                        'krw_per_exclusive_m2': {'q1': 12_800_000, 'median': 13_200_000, 'q3': 13_800_000},
                    },
                },
                {
                    # 3 transactions from only 1 complex -> NOT eligible!
                    'area_min_m2': 110,
                    'area_max_exclusive_m2': 115,
                    'new': {
                        'state': 'reference_only',
                        'transaction_count': 3,
                        'complex_count': 1,
                        'sparse_complexes': True,
                        'krw_per_exclusive_m2': {'q1': 11_000_000, 'median': 12_000_000, 'q3': 12_500_000},
                    },
                },
            ],
        },
    }


def _official_sites(official_id='OFFICIAL-001', key='dongjak_1', price_59=890_000_000):
    return {
        key: {
            'site': {'official_ref': ['seoul_cleanup', official_id]},
            '_evidence_version': 'e' * 64,
            'indicators': {
                'supply': {
                    'state': 'observed',
                    'spatial_scope': 'reviewed_site_binding',
                    'announcements': [{
                        'key': 'notice-initial-1',
                        'state': 'observed',
                        'kind': 'initial',
                        'published_date': '2026-09-15',
                        'models': [{
                            'state': 'observed',
                            'house_type': '59A',
                            'exclusive_m2': '59.9',
                            'general_units': 100,
                            'special_units': 20,
                            'max_advertised_price_krw': price_59,
                        }],
                    }],
                },
            },
        },
    }


def _make_store(source, req):
    site = source['records'][0]
    mapping = {
        'site_id': site['site_id'],
        'site_version': site['version'],
        'snapshot_id': source['snapshot_id'],
        'plan_site_id': req['plan']['site_id'],
        'basis': 'test-mapping',
    }
    screening_svc = ScreeningService()

    def build():
        p = Pipeline(source, req, mapping, screening_svc)
        payload = {
            'site_id': site['site_id'],
            'site_version': site['version'],
            'plan_version': str(req['plan']['version']),
            'fields': {},
        }
        s_map = {
            'source_site_id': site['site_id'],
            'source_site_version': site['version'],
            'source_snapshot': source['snapshot_id'],
            'plan_site_id': req['plan']['site_id'],
            'plan_version': req['plan']['version'],
            'screening_site_id': site['site_id'],
            'screening_site_version': site['version'],
            'screening_plan_version': str(req['plan']['version']),
            'basis': 'test-screening',
        }
        p.attach_screening(p.revision, payload, 'SC-03', s_map)
        return p

    store = SessionStore(lambda _case: build_pipeline('synthetic'))
    env = store.create(build=build)
    return store, env


def test_case1_verified_official_notice_and_priority1_preservation():
    """Representative Case 1: Official project notice resolves as observed; existing user price is preserved."""
    source = _source()
    products = [
        {'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'},
        {'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 80, 'private_m2': '84.9', 'supply_m2': '112.0'},
    ]
    price_rows = [
        {'row_id': 'r-59', 'type_id': '59A', 'units': 100, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'r-84', 'type_id': '84A', 'units': 80, 'price_krw': 1_250_000_000, 'floor': '미지정'},
    ]
    req = _request(products=products, price_rows=price_rows)
    updated, res = populate_sale_price_benchmarks(
        source, req,
        sites=_official_sites(price_59=890_000_000),
        market_loader=lambda _r: _market_packet(),
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    rows = {r['row_id']: r for r in updated['scenario']['price_rows']}
    # Priority 2: verified official project sale notice
    assert rows['r-59']['price_krw'] == 890_000_000
    assert updated['sale_price_benchmarks']['rows']['r-59']['value_kind'] == 'observed'
    assert updated['sale_price_benchmarks']['rows']['r-59']['source_classification'] == 'official_project_sale_notice'
    # Priority 1: existing user-entered price preserved
    assert rows['r-84']['price_krw'] == 1_250_000_000
    assert 'r-84' not in updated['sale_price_benchmarks']['rows']
    res_by_id = {item['row_id']: item for item in res['rows']}
    assert res_by_id['r-84']['eligibility_status'] == 'preserved'


def test_case2_and_case3_multi_type_matching_and_insufficient_complexes():
    """Representative Cases 2 & 3: Area-normalized transaction median vs insufficient complex count (3 tx / 1 complex)."""
    source = _source()
    products = [
        {'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 120, 'private_m2': '59.9', 'supply_m2': '82.0'},
        {'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 180, 'private_m2': '84.9', 'supply_m2': '112.0'},
        {'type_id': '114A', 'permit_type_id': '114A', 'allocation': 'general_sale', 'units': 40, 'private_m2': '114.5', 'supply_m2': '145.0'},
    ]
    price_rows = [
        {'row_id': 'studio-0', 'type_id': '59A', 'units': 120, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'studio-1', 'type_id': '84A', 'units': 180, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'studio-2', 'type_id': '114A', 'units': 40, 'price_krw': None, 'floor': '미지정'},
    ]
    req = _request(products=products, price_rows=price_rows)
    updated, res = populate_sale_price_benchmarks(
        source, req,
        sites={},
        market_loader=lambda _r: _market_packet(),
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    rows = {r['row_id']: r for r in updated['scenario']['price_rows']}
    # Area-normalized: 14,200,000 * 59.9 = 850,580,000; 13,200,000 * 84.9 = 1,120,680,000
    assert rows['studio-0']['price_krw'] == 850_580_000
    assert rows['studio-1']['price_krw'] == 1_120_680_000
    # 114A has 3 transactions from only 1 complex -> MUST stay unresolved (None, never 0!)
    assert rows['studio-2']['price_krw'] is None
    res_by_id = {item['row_id']: item for item in res['rows']}
    assert res_by_id['studio-2']['eligibility_status'] == 'ineligible'
    assert res_by_id['studio-2']['unavailability_reason'] == 'insufficient_independent_complexes'
    assert updated['sale_price_benchmarks']['rows']['studio-0']['value_kind'] == 'market_assumed'
    assert updated['sale_price_benchmarks']['rows']['studio-0']['supporting_distribution_krw']['q1'] < 850_580_000
    assert updated['budget']['base_evidence']['general_sale']['status'] == 'assumed'
    # Incomplete revenue must NOT be misrepresented as complete project profitability in DEV1
    calc = calculate(updated, binding(updated))
    assert calc['status'] == 'blocked_missing_inputs'
    assert 'revenue' not in (calc.get('scoped_metrics') or {})
    assert 'scoped_margin_before_finance' not in (calc.get('scoped_metrics') or {})


def test_comparable_initial_notices_reference_only_vs_eligible():
    """Priority 4: <3 comparable projects remain reference-only; >=3 independent initial general notices are eligible."""
    source = _source()
    products = [{'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 50, 'private_m2': '59.9', 'supply_m2': '82.0'}]
    price_rows = [{'row_id': 'r-59', 'type_id': '59A', 'units': 50, 'price_krw': None, 'floor': '미지정'}]
    req = _request(products=products, price_rows=price_rows)

    def proto(site, price):
        return {
            'source': {'site': site, 'edition': f'ed-{site}', 'notice_key': f'n-{site}', 'reference_date': '2026-08-01'},
            'public_sale_units': 100,
            'models': [{'house_type': '59A', 'exclusive_m2': '59.9', 'general_units': 60, 'special_units': 40, 'max_advertised_price_krw': price}],
        }

    # Only 2 comparable projects -> reference_only, NOT adopted
    _, res_two = populate_sale_price_benchmarks(
        source, req, sites={}, market_loader=lambda _r: None,
        supply_loader=lambda *_a: {'state': 'reference_only', 'prototypes': [proto('comp_a', 800_000_000), proto('comp_b', 850_000_000)]},
    )
    assert res_two['rows'][0]['eligibility_status'] == 'reference_only'
    assert res_two['rows'][0]['resolved_price_krw'] is None
    assert len(res_two['rows'][0]['reference_observations']) == 2

    # 3 independent comparable projects -> eligible market_assumed
    updated_three, res_three = populate_sale_price_benchmarks(
        source, req, sites={}, market_loader=lambda _r: None,
        supply_loader=lambda *_a: {
            'state': 'reference_only',
            'prototypes': [proto('comp_a', 800_000_000), proto('comp_b', 850_000_000), proto('comp_c', 900_000_000)],
        },
    )
    assert res_three['rows'][0]['eligibility_status'] == 'eligible'
    # Area-normalized: round(850,000,000 / 59.9) = 14,190,317 KRW/m2 -> 14,190,317 * 59.9 = 849,999,988
    assert updated_three['scenario']['price_rows'][0]['price_krw'] == 849_999_988
    assert updated_three['sale_price_benchmarks']['rows']['r-59']['source_classification'] == 'comparable_initial_sale_notices'


def test_lifecycle_area_change_unit_change_manual_edit_floor_rows_and_staleness():
    """Verify lifecycle rules: Spatial add -> area change invalidation -> unit count preservation -> manual edit -> floor rows -> stale refresh."""
    source = _source()
    req0 = _request(products=None, price_rows=None, construction_rate='8500000', total_gfa='25000')
    store, env = _make_store(source, req0)

    with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', return_value=_market_packet()), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}):
        # 1. Spatial adds two housing types (59A + 84A) with floor-specific rows on 84A
        edit1 = deepcopy(env['view']['request'])
        edit1['plan']['products'] = [
            {'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'},
            {'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '84.9', 'supply_m2': '112.0'},
        ]
        edit1['plan']['allocations']['general_sale'] = 200
        edit1['scenario']['price_rows'] = [
            {'row_id': 'r-59', 'type_id': '59A', 'units': 100, 'price_krw': None, 'floor': '미지정'},
            {'row_id': 'r-84-low', 'type_id': '84A', 'units': 40, 'price_krw': None, 'floor': '1-5층'},
            {'row_id': 'r-84-high', 'type_id': '84A', 'units': 60, 'price_krw': None, 'floor': '6층 이상'},
        ]
        env = store.command(env['session_id'], {'operation': 'edit', 'operation_id': 'op-1', 'revision': env['view']['revision'], 'request': edit1})
        rows = {r['row_id']: r for r in env['view']['request']['scenario']['price_rows']}
        assert rows['r-59']['price_krw'] == 850_580_000
        # Multi-floor rows preserve identity and get uniform housing-type price (no invented floor premium)
        assert rows['r-84-low']['price_krw'] == 1_120_680_000
        assert rows['r-84-high']['price_krw'] == 1_120_680_000
        assert rows['r-84-low']['floor'] == '1-5층'
        assert rows['r-84-high']['floor'] == '6층 이상'
        assert env['view']['request']['sale_price_benchmarks']['rows']['r-84-low']['uniform_across_floors'] is True

        # 2. General-sale unit count changes on 59A -> preserves per-household price and benchmark provenance
        edit2 = deepcopy(env['view']['request'])
        edit2['plan']['products'][0]['units'] = 120
        edit2['plan']['allocations']['general_sale'] = 220
        edit2['scenario']['price_rows'][0]['units'] = 120
        env = store.command(env['session_id'], {'operation': 'edit', 'operation_id': 'op-2', 'revision': env['view']['revision'], 'request': edit2})
        assert env['view']['request']['scenario']['price_rows'][0]['price_krw'] == 850_580_000
        assert 'r-59' in env['view']['request']['sale_price_benchmarks']['rows']

        # 3. User manually edits r-84-low price -> preserved as user-entered, benchmark provenance removed ONLY for r-84-low
        edit3 = deepcopy(env['view']['request'])
        edit3['scenario']['price_rows'][1]['price_krw'] = 1_100_000_000
        env = store.command(env['session_id'], {'operation': 'edit', 'operation_id': 'op-3', 'revision': env['view']['revision'], 'request': edit3})
        assert env['view']['request']['scenario']['price_rows'][1]['price_krw'] == 1_100_000_000
        assert 'r-84-low' not in env['view']['request']['sale_price_benchmarks']['rows']
        assert 'r-84-high' in env['view']['request']['sale_price_benchmarks']['rows']

        # 4. Housing-type private_m2 changes on 59A (59.9 -> 58.0) -> invalidates ONLY 59A auto benchmark & re-resolves
        edit4 = deepcopy(env['view']['request'])
        edit4['plan']['products'][0]['private_m2'] = '58.0'
        env = store.command(env['session_id'], {'operation': 'edit', 'operation_id': 'op-4', 'revision': env['view']['revision'], 'request': edit4})
        # 14,200,000 * 58.0 = 823,600,000
        assert env['view']['request']['scenario']['price_rows'][0]['price_krw'] == 823_600_000
        # Manual r-84-low and untouched r-84-high stay intact
        assert env['view']['request']['scenario']['price_rows'][1]['price_krw'] == 1_100_000_000
        assert env['view']['request']['scenario']['price_rows'][2]['price_krw'] == 1_120_680_000

        # 5. Construction cost change preserves sale prices & provenance
        edit5 = deepcopy(env['view']['request'])
        edit5['scenario']['construction_rate_krw_m2'] = '9000000'
        env = store.command(env['session_id'], {'operation': 'edit', 'operation_id': 'op-5', 'revision': env['view']['revision'], 'request': edit5})
        assert env['view']['request']['scenario']['price_rows'][0]['price_krw'] == 823_600_000
        assert 'r-59' in env['view']['request']['sale_price_benchmarks']['rows']

    # 6. Market source edition changes -> stale detected, refresh updates ONLY stale auto-benchmark rows, never manual r-84-low!
    newer_packet = _market_packet(edition='molit:ed-2026-11', bands=[
        {
            'area_min_m2': 55, 'area_max_exclusive_m2': 60,
            'new': {'state': 'reference_only', 'transaction_count': 14, 'complex_count': 4, 'sparse_complexes': False,
                    'krw_per_exclusive_m2': {'q1': 14_000_000, 'median': 15_000_000, 'q3': 16_000_000}},
        },
        {
            'area_min_m2': 80, 'area_max_exclusive_m2': 85,
            'new': {'state': 'reference_only', 'transaction_count': 16, 'complex_count': 5, 'sparse_complexes': False,
                    'krw_per_exclusive_m2': {'q1': 13_000_000, 'median': 14_000_000, 'q3': 14_500_000}},
        },
    ])
    stale_check = resolve_project_sale_price_benchmarks(
        source, env['view']['request'],
        sites={}, market_loader=lambda _r: newer_packet, check_staleness=True,
    )
    assert set(stale_check['stale_row_ids']) == {'r-59', 'r-84-high'}
    refreshed, _ = populate_sale_price_benchmarks(
        source, env['view']['request'], refresh_stale=True,
        sites={}, market_loader=lambda _r: newer_packet,
    )
    ref_rows = {r['row_id']: r for r in refreshed['scenario']['price_rows']}
    assert ref_rows['r-59']['price_krw'] == 870_000_000      # 15,000,000 * 58.0
    assert ref_rows['r-84-high']['price_krw'] == 1_188_600_000  # 14,000,000 * 84.9
    assert ref_rows['r-84-low']['price_krw'] == 1_100_000_000   # Manual price preserved!
    assert len(refreshed['scenario']['price_rows']) == 3        # No duplicate rows


def test_risk_construction_only_and_full_2d_with_shared_benchmark():
    """Risk executes construction-only without sale prices, and full 2D once shared benchmark populates prices."""
    source = _source()
    # Construction-only baseline (no sale prices)
    req_cost_only = _request(products=None, price_rows=None, construction_rate='8500000', total_gfa='20000')
    store, env = _make_store(source, req_cost_only)
    env = store.command(env['session_id'], {'operation': 'calculate', 'operation_id': 'calc-cost', 'revision': env['view']['revision']})
    baseline = store.risk_baseline(env['session_id'])
    group = store.run_risk(baseline, 'risk-cost-only', 'construction_cost', ['8500000', '9350000'])
    assert group['state'] == 'finished'
    assert all(p['state'] == 'calculated' for p in group['points'])
    # Cost delta calculated; profitability / margin remains uncalculated (not misrepresented as profit)
    assert group['points'][1]['metrics']['cost_before_finance']['delta'] == 17_000_000_000
    assert group['points'][1]['metrics']['scoped_margin_before_finance']['reason'] is not None
    assert group['points'][1]['metrics']['scoped_margin_after_finance']['reason'] is not None

    # Now add housing type -> shared benchmark auto-populates sale price -> full 2D sensitivity works
    with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', return_value=_market_packet()), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}):
        edit = deepcopy(env['view']['request'])
        edit['plan']['products'] = [
            {'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 150, 'private_m2': '84.9', 'supply_m2': '112.0'},
        ]
        edit['plan']['allocations']['general_sale'] = 150
        edit['scenario']['price_rows'] = [
            {'row_id': 'studio-0', 'type_id': '84A', 'units': 150, 'price_krw': None, 'floor': '미지정'},
        ]
        env = store.command(env['session_id'], {'operation': 'edit', 'operation_id': 'op-add-84', 'revision': env['view']['revision'], 'request': edit})
    # Re-attach screening after plan edit and calculate
    site = source['records'][0]
    env = store.command(env['session_id'], {
        'operation': 'attach_screening', 'operation_id': 'scr-2', 'revision': env['view']['revision'],
        'input': {'site_id': site['site_id'], 'site_version': site['version'], 'plan_version': str(env['view']['request']['plan']['version']), 'fields': {}},
        'rule_id': 'SC-03',
        'mapping': {
            'source_site_id': site['site_id'], 'source_site_version': site['version'], 'source_snapshot': source['snapshot_id'],
            'plan_site_id': env['view']['request']['plan']['site_id'], 'plan_version': env['view']['request']['plan']['version'],
            'screening_site_id': site['site_id'], 'screening_site_version': site['version'],
            'screening_plan_version': str(env['view']['request']['plan']['version']), 'basis': 'test-screening',
        },
    })
    env = store.command(env['session_id'], {'operation': 'calculate', 'operation_id': 'calc-both', 'revision': env['view']['revision']})
    axes = inspect_grid_axes(env['view']['request'])
    assert axes['sale_price']['available'] is True
    assert axes['construction_cost']['available'] is True
    baseline2 = store.risk_baseline(env['session_id'])
    grid = store.run_risk_grid(baseline2, 'grid-2d', [-10, 0, 10], [-10, 0, 10])
    assert grid['state'] == 'finished'
    assert len(grid['cells']) == 9
    assert all(c['state'] == 'calculated' for c in grid['cells'])


def test_ax_preliminary_reuses_shared_benchmark_without_mutating_active_session():
    """AX preliminary workflow reuses the shared benchmark policy and never mutates the active session."""
    source = _source()
    products = [
        {'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'},
    ]
    req = _request(products=products, price_rows=None, construction_rate='8500000', total_gfa='15000')
    req['plan']['project_scope_type'] = 'redevelopment'
    store, env = _make_store(source, req)
    original_request = deepcopy(env['view']['request'])

    shared_comparisons = {
        'market': {
            'state': 'partial',
            'area_comparison': {
                'rows': _market_packet()['analysis']['area_price_breakdown'],
                'period': ['2025-11-01', '2026-10-31'],
                'districts': ['11590'],
                'market_sources': {'transactions': {'edition_id': 'molit:ed-2026-10'}},
                'sample_version': 'c' * 64,
                'market_state': 'observed',
            },
            'reviewed_supply': {'state': 'insufficient_data', 'prototypes': []},
        },
    }
    with patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}):
        preview = preliminary_workflow(
            store.reverse, None, env, 'ax-op-1',
            {'path': 'preliminary', 'purposes': ['public_sale_revenue']},
            shared_comparisons=shared_comparisons,
        )
    assert preview['public_sale_revenue_krw'] == 100 * 850_580_000
    assert 'sale_price_benchmarks' in preview['assumptions']
    assert preview['candidate_request']['sale_price_benchmarks']['rows']['studio-0']['value_kind'] == 'market_assumed'
    # Active session MUST remain completely untouched!
    assert store.get(env['session_id'])['view']['request'] == original_request

    # Standard economics review_baseline on a session carrying the benchmark exposes provenance
    store2, env2 = _make_store(source, preview['candidate_request'])
    rb = review_baseline(store2, env2, {'session_id': env2['session_id'], 'event_version': env2['event_version']})
    assert rb.provenance['assumptions']['sale_price_benchmarks'] is not None


def test_risk_sale_only_sensitivity_without_construction_cost():
    """Risk executes sale-revenue-only sensitivity when construction cost is missing, without claiming project profit."""
    source = _source()
    products = [
        {'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'},
    ]
    req = _request(products=products, price_rows=None, construction_rate=None, total_gfa=None)
    populated, _ = populate_sale_price_benchmarks(
        source, req, create_missing_rows=True, sites={}, market_loader=lambda _r: _market_packet(),
    )
    store, env = _make_store(source, populated)
    env = store.command(env['session_id'], {'operation': 'calculate', 'operation_id': 'calc-sale', 'revision': env['view']['revision']})
    baseline = store.risk_baseline(env['session_id'])
    group = store.run_risk(baseline, 'risk-sale-only', 'sale_price', [850_580_000, 900_000_000])
    assert group['state'] == 'finished'
    assert all(p['state'] == 'calculated' for p in group['points'])
    assert group['points'][1]['metrics']['revenue']['delta'] == 100 * (900_000_000 - 850_580_000)
    assert group['points'][1]['metrics']['scoped_margin_before_finance']['reason'] is not None
    assert group['points'][1]['metrics']['scoped_margin_after_finance']['reason'] is not None


def test_c1_mixed_official_and_market_assumed_sets_aggregate_assumed():
    """C1: Mixing official project notice row and market-assumed row marks aggregate general_sale as assumed while keeping row-level official provenance."""
    source = _source()
    products = [
        {'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'},
        {'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 80, 'private_m2': '84.9', 'supply_m2': '112.0'},
    ]
    price_rows = [
        {'row_id': 'r-59', 'type_id': '59A', 'units': 100, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'r-84', 'type_id': '84A', 'units': 80, 'price_krw': None, 'floor': '미지정'},
    ]
    req = _request(products=products, price_rows=price_rows, gs_status='observed')
    updated, _ = populate_sale_price_benchmarks(
        source, req, sites=_official_sites(price_59=890_000_000),
        market_loader=lambda _r: _market_packet(),
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    assert updated['sale_price_benchmarks']['rows']['r-59']['value_kind'] == 'observed'
    assert updated['sale_price_benchmarks']['rows']['r-84']['value_kind'] == 'market_assumed'
    assert updated['budget']['base_evidence']['general_sale']['status'] == 'assumed'


def test_c2_refresh_unavailable_retains_stale_notice_staleness_and_noop():
    """C2: Stale refresh without replacement keeps value as explicit stale_assumption; notice editions detect staleness; no-op refresh does not bump version."""
    source = _source()
    products = [{'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 50, 'private_m2': '59.9', 'supply_m2': '82.0'}]
    price_rows = [{'row_id': 'r-59', 'type_id': '59A', 'units': 50, 'price_krw': None, 'floor': '미지정'}]
    req = _request(products=products, price_rows=price_rows, construction_rate='8500000', total_gfa='10000')

    def proto(site, price, ed):
        return {
            'source': {'site': site, 'edition': ed, 'notice_key': f'n-{site}', 'reference_date': '2026-08-01'},
            'public_sale_units': 100,
            'models': [{'house_type': '59A', 'exclusive_m2': '59.9', 'general_units': 60, 'special_units': 40, 'max_advertised_price_krw': price}],
        }

    # Initial population from comparable notices (ed-1)
    populated, _ = populate_sale_price_benchmarks(
        source, req, sites={}, market_loader=lambda _r: None,
        supply_loader=lambda *_a: {'state': 'reference_only', 'prototypes': [
            proto('a', 800_000_000, 'ed-1'), proto('b', 850_000_000, 'ed-1'), proto('c', 900_000_000, 'ed-1')
        ]},
    )
    assert populated['scenario']['price_rows'][0]['price_krw'] == 849_999_988

    # Notice edition changes to ed-2 -> detected as stale!
    stale_probe = resolve_project_sale_price_benchmarks(
        source, populated, sites={}, market_loader=lambda _r: None,
        supply_loader=lambda *_a: {'state': 'reference_only', 'prototypes': [
            proto('a', 810_000_000, 'ed-2'), proto('b', 860_000_000, 'ed-2'), proto('c', 910_000_000, 'ed-2')
        ]}, check_staleness=True,
    )
    assert stale_probe['stale_row_ids'] == ['r-59']

    # Refresh when replacement evidence is unavailable (e.g. only 2 notices in new edition) -> retains price explicitly marked stale
    stale_refreshed, _ = populate_sale_price_benchmarks(
        source, populated, refresh_stale=True, sites={}, market_loader=lambda _r: None,
        supply_loader=lambda *_a: {'state': 'reference_only', 'prototypes': [
            proto('a', 810_000_000, 'ed-2'), proto('b', 860_000_000, 'ed-2')
        ]},
    )
    assert stale_refreshed['scenario']['price_rows'][0]['price_krw'] == 849_999_988
    assert stale_refreshed['sale_price_benchmarks']['rows']['r-59']['stale'] is True
    assert stale_refreshed['sale_price_benchmarks']['rows']['r-59']['eligibility_status'] == 'stale_assumption'

    # No-op refresh via SessionStore does NOT bump scenario.version or invalidate current calculation
    store, env = _make_store(source, populated)
    env = store.command(env['session_id'], {'operation': 'calculate', 'operation_id': 'calc-1', 'revision': env['view']['revision']})
    rev_before = env['view']['revision']
    scen_ver_before = env['view']['request']['scenario']['version']
    same_env = store.command(
        env['session_id'],
        {'operation': 'refresh_sale_price_benchmarks', 'operation_id': 'ref-noop', 'revision': rev_before},
        sale_price_benchmark_resolver=lambda cur, _cmd: cur['view']['request'],
    )
    assert same_env['view']['revision'] == rev_before
    assert same_env['view']['request']['scenario']['version'] == scen_ver_before
    assert same_env['view']['calculation_state'] == 'current'


def test_c3_restore_preserves_verified_and_marks_unverified_benchmark():
    """C3: Saved review restore verifies automatic benchmark provenance and marks unverified rows explicitly (never direct user input)."""
    source = _source()
    products = [{'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'}]
    price_rows = [{'row_id': 'r-59', 'type_id': '59A', 'units': 100, 'price_krw': None, 'floor': '미지정'}]
    req = _request(products=products, price_rows=price_rows)
    saved, _ = populate_sale_price_benchmarks(source, req, sites={}, market_loader=lambda _r: _market_packet())

    # 1. Verified restore with matching market packet
    store_ok, env_ok = _make_store(source, req)
    with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', return_value=_market_packet()), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}):
        restored_ok = store_ok.command(
            env_ok['session_id'],
            {'operation': 'restore', 'operation_id': 'rst-1', 'revision': env_ok['view']['revision'], 'request': saved},
        )
    assert restored_ok['view']['request']['sale_price_benchmarks']['rows']['r-59']['eligibility_status'] == 'eligible'
    assert restored_ok['view']['restore_verification']['items'][0]['state'] == 'verified'

    # 2. Unverified restore when market snapshot unavailable -> retains price as unverified_restored market_assumed
    store_fail, env_fail = _make_store(source, req)
    with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', return_value=None), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value=None):
        restored_fail = store_fail.command(
            env_fail['session_id'],
            {'operation': 'restore', 'operation_id': 'rst-2', 'revision': env_fail['view']['revision'], 'request': saved},
        )
    bench = restored_fail['view']['request']['sale_price_benchmarks']['rows']['r-59']
    assert restored_fail['view']['request']['scenario']['price_rows'][0]['price_krw'] == 850_580_000
    assert bench['value_kind'] == 'market_assumed'
    assert bench['eligibility_status'] == 'unverified_restored'
    assert bench['stale'] is True
    assert restored_fail['view']['restore_verification']['items'][0]['reason'] == 'market_snapshot_unavailable'


def test_c4_reference_date_rejects_post_reference_transactions():
    """C4: Transaction period ending after plan.reference_date is rejected as market_period_after_reference_date."""
    source = _source()
    products = [{'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'}]
    price_rows = [{'row_id': 'r-59', 'type_id': '59A', 'units': 100, 'price_krw': None, 'floor': '미지정'}]
    # reference_date 2026-10-01 < transaction period end 2026-10-31
    req = _request(products=products, price_rows=price_rows, reference_date='2026-10-01')
    updated, res = populate_sale_price_benchmarks(
        source, req, sites={}, market_loader=lambda _r: _market_packet(),
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    assert updated['scenario']['price_rows'][0]['price_krw'] is None
    assert res['rows'][0]['eligibility_status'] == 'ineligible'
    assert res['rows'][0]['unavailability_reason'] == 'market_period_after_reference_date'


def test_c6_edit_prefetches_market_outside_global_session_lock_and_skips_unrelated_edits():
    """C6: Market evidence prefetch runs outside SessionStore._lock; unrelated edits perform zero market queries."""
    source = _source()
    req0 = _request(products=None, price_rows=None, construction_rate='8500000', total_gfa='20000')
    store, env = _make_store(source, req0)
    calls = []

    def spy_loader(src, plan, **_kw):
        # Verify the global session store lock is NOT held while loading market evidence!
        acquired = store._lock.acquire(blocking=False)
        if acquired:
            store._lock.release()
        # Note: RLock is reentrant on same thread, so check _is_owned() via private CPython/threading state or thread check:
        import threading
        lock_free = []
        t = threading.Thread(target=lambda: lock_free.append(store._lock.acquire(blocking=False) and (store._lock.release() or True)))
        t.start()
        t.join()
        calls.append(lock_free[0])
        return dict(region='서울특별시 동작구', sites={}, market=_market_packet()['analysis'] and {
            'rows': _market_packet()['analysis']['area_price_breakdown'],
            'period': ['2025-11-01', '2026-10-31'], 'districts': ['11590'], 'edition': 'molit:ed-2026-10',
        }, supply=None, unavailable=False)

    with patch('services.market_intelligence.sale_price_benchmark.load_evidence_bundle', side_effect=spy_loader):
        # 1. Unrelated edit (construction rate only) -> ZERO market queries!
        edit_cost = deepcopy(env['view']['request'])
        edit_cost['scenario']['construction_rate_krw_m2'] = '9000000'
        env = store.command(env['session_id'], {'operation': 'edit', 'operation_id': 'op-cost', 'revision': env['view']['revision'], 'request': edit_cost})
        assert calls == []

        # 2. Adding a housing type -> prefetches ONCE outside the global session lock!
        edit_add = deepcopy(env['view']['request'])
        edit_add['plan']['products'] = [{'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'}]
        edit_add['plan']['allocations']['general_sale'] = 100
        edit_add['scenario']['price_rows'] = [{'row_id': 'r-59', 'type_id': '59A', 'units': 100, 'price_krw': None, 'floor': '미지정'}]
        env = store.command(env['session_id'], {'operation': 'edit', 'operation_id': 'op-add', 'revision': env['view']['revision'], 'request': edit_add})
        assert calls == [True]
        assert env['view']['request']['scenario']['price_rows'][0]['price_krw'] == 850_580_000

def test_f1_explicit_adoption_removes_automatic_benchmark_and_refresh_preserves_price():
    source = _source()
    products = [dict(type_id='59A', permit_type_id='59A', allocation='general_sale', units=100,
                     private_m2='59.9', supply_m2='82.0')]
    rows = [dict(row_id='r-59', type_id='59A', units=100, price_krw=None, floor='미지정')]
    req, _ = populate_sale_price_benchmarks(
        source, _request(products=products, price_rows=rows), sites={},
        market_loader=lambda _: _market_packet(), reviewed_supply={})
    store, env = _make_store(source, req)
    candidate = dict(row_id='r-59', price_krw=920_000_000,
                     method='user_assumption_with_market_observation',
                     observation=dict(id='obs-59', date='2026-10-20', price_krw=920_000_000))
    adopted = store.command(env['session_id'], dict(
        operation='adopt_market_price', operation_id='f1', revision=env['view']['revision'],
        selection={}, confirmed=True, confirmation_token='test'),
        market_price_resolver=lambda *_: candidate)['view']['request']
    assert 'sale_price_benchmarks' not in adopted
    assert adopted['p32_price_adoptions']['r-59'] == candidate
    refreshed, _ = populate_sale_price_benchmarks(
        source, adopted, refresh_stale=True, sites={}, market_loader=lambda _: _market_packet('new'),
        reviewed_supply={})
    assert refreshed == adopted


def test_f2_stale_official_price_cannot_be_replaced_by_market_assumption():
    source = _source()
    products = [dict(type_id='59A', permit_type_id='59A', allocation='general_sale', units=100,
                     private_m2='59.9', supply_m2='82.0')]
    rows = [dict(row_id='r-59', type_id='59A', units=100, price_krw=None, floor='미지정')]
    sites = _official_sites()
    req, _ = populate_sale_price_benchmarks(
        source, _request(products=products, price_rows=rows), sites=sites,
        market_loader=lambda _: _market_packet(), reviewed_supply={})
    sites['dongjak_1']['_evidence_version'] = 'f' * 64
    sites['dongjak_1']['indicators']['supply']['announcements'] = []
    refreshed, _ = populate_sale_price_benchmarks(
        source, req, refresh_stale=True, sites=sites, market_loader=lambda _: _market_packet(),
        reviewed_supply={})
    assert refreshed['scenario']['price_rows'][0]['price_krw'] == 890_000_000
    rec = refreshed['sale_price_benchmarks']['rows']['r-59']
    assert rec['source_classification'] == 'official_project_sale_notice'
    assert rec['eligibility_status'] == 'stale_assumption'
    assert refreshed['budget']['base_evidence']['general_sale']['status'] == 'assumed'


def test_f3_restore_rejects_tampered_provenance_and_drops_unbound_record():
    source = _source()
    products = [dict(type_id='59A', permit_type_id='59A', allocation='general_sale', units=100,
                     private_m2='59.9', supply_m2='82.0')]
    rows = [dict(row_id='r-59', type_id='59A', units=100, price_krw=None, floor='미지정')]
    req = _request(products=products, price_rows=rows)
    saved, _ = populate_sale_price_benchmarks(
        source, req, sites={}, market_loader=lambda _: _market_packet(), reviewed_supply={})
    for mismatch in (False, True):
        tampered = deepcopy(saved)
        rec = tampered['sale_price_benchmarks']['rows']['r-59']
        rec['transaction_count'] = 999999
        if mismatch:
            rec['resolved_price_krw'] += 1
        store, env = _make_store(source, req)
        with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', return_value=_market_packet()), \
             patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}):
            result = store.command(env['session_id'], dict(
                operation='restore', operation_id='f3', revision=env['view']['revision'],
                request=tampered))['view']
        assert result['restore_verification']['items'][0]['state'] == 'unverified'
        assert result['request']['scenario']['price_rows'][0]['price_krw'] == 850_580_000
        if mismatch:
            assert 'sale_price_benchmarks' not in result['request']
        else:
            restored = result['request']['sale_price_benchmarks']['rows']['r-59']
            assert restored['eligibility_status'] == 'unverified_restored'
            assert 'transaction_count' not in restored
            assert 'supporting_distribution_krw' not in restored


def test_expanded_market_reference_is_applied_only_to_expected_report():
    source = _source()
    products = [dict(type_id='59A', permit_type_id='59A', allocation='general_sale',
                     units=100, private_m2='59.9', supply_m2='82.0')]
    rows = [dict(row_id='r-59', type_id='59A', units=100, price_krw=None, floor='미지정')]
    req = _request(products=products, price_rows=rows)
    before = deepcopy(req)
    resolution = dict(region='서울특별시 동작구', source_edition='fixture',
                      rows=[dict(row_id='r-59', type_id='59A', resolved_price_krw=900_000_000,
                                 eligibility_status='reference_only', benchmark_level='L2',
                                 value_kind='market_assumed', source_date='2026-10-01',
                                 source_edition='fixture')])
    with patch('services.market_intelligence.sale_price_benchmark.resolve_project_sale_price_benchmarks',
               side_effect=lambda *a, **kw: deepcopy(resolution)):
        ordinary, _ = populate_sale_price_benchmarks(source, req, bundle={})
        expected, _ = populate_sale_price_benchmarks(source, req, bundle={}, expected_report=True)
    assert ordinary['scenario']['price_rows'][0]['price_krw'] is None
    assert expected['scenario']['price_rows'][0]['price_krw'] == 900_000_000
    assert expected['sale_price_benchmarks']['rows']['r-59']['confirmation'] == 'ax_expected_report'
    assert expected['budget']['base_evidence']['general_sale']['status'] == 'assumed'
    assert req == before

def test_missing_mix_flows_to_finance_risk_and_saved_restore(monkeypatch):
    from domain.quantity.c1_engine import calculate as quantity
    from services.market_intelligence import sale_price_benchmark as pricing

    source = _source()
    saved = _request()
    saved['plan']['total_units'] = 1564
    saved['plan']['allocations']['general_sale'] = 300
    monkeypatch.setattr(pricing, 'get_sites', lambda: {})
    monkeypatch.setattr(pricing, '_default_market_loader', lambda _region, **_kwargs: _market_packet())
    monkeypatch.setattr(pricing, '_default_supply_loader', lambda *_args: None)
    with patch.object(pricing, 'populate_sale_price_benchmarks', wraps=pricing.populate_sale_price_benchmarks) as populate:
        current = initialize_project_finance(source, saved, cost=False, duration=False)
        call = populate.call_args
        assert call.kwargs['create_missing_rows'] is True
        assert all(r['price_krw'] is None for r in call.args[1]['scenario']['price_rows'])

    products = current['plan']['products']
    rows = current['scenario']['price_rows']
    assert [(p['type_id'], p['private_m2'], p['supply_m2'], p['units']) for p in products] == [
        ('59', '59', '82', 180), ('84', '84', '110', 120),
    ]
    assert current['plan']['total_units'] == 1564
    assert quantity(current['plan'])['values']['general_sale_units'] == 300
    assert [(r['type_id'], r['units'], r['price_krw']) for r in rows] == [
        ('59', 180, 837_800_000), ('84', 120, 1_108_800_000),
    ]
    assert any(ref.startswith('housing-mix|expected|ax_expected_report_v1|')
               for ref in current['plan']['evidence_ids'])
    assert initialize_project_finance(source, current, cost=False, duration=False) == current

    before_store, before = _make_store(source, saved)
    before = before_store.command(before['session_id'], dict(
        operation='calculate', operation_id='before', revision=before['view']['revision'],
    ))
    assert before['view']['request']['scenario']['price_rows'] == rows
    assert before['view']['result']['scoped_metrics']['revenue'] == 283_860_000_000
    assert before['view']['screening_mapping']['plan_version'] == before['view']['request']['plan']['version']
    assert before['view']['screening_mapping']['screening_plan_version'] == before['view']['screening_input']['plan_version']
    generated_baseline = before_store.risk_baseline(before['session_id'])
    generated_risk = before_store.run_risk(generated_baseline, 'risk-after-auto-mix', 'sale_price',
                                          [837_800_000, 900_000_000], row_id=rows[0]['row_id'])
    assert all(point['state'] == 'calculated' for point in generated_risk['points'])

    store, env = _make_store(source, current)
    env = store.command(env['session_id'], dict(
        operation='calculate', operation_id='calc-generated', revision=env['view']['revision'],
    ))
    baseline = store.risk_baseline(env['session_id'])
    group = store.run_risk(baseline, 'generated-sale-risk', 'sale_price', [837_800_000, 900_000_000],
                           row_id=rows[0]['row_id'])
    assert group['state'] == 'finished'
    assert all(p['state'] == 'calculated' for p in group['points'])
    assert group['points'][0]['metrics']['revenue']['baseline'] == 283_860_000_000
    assert group['points'][1]['metrics']['revenue']['delta'] == 11_196_000_000

    store, env = _make_store(source, saved)
    command = dict(operation='restore', operation_id='restore-missing-mix', revision=env['view']['revision'],
                   request=saved)
    restored = store.command(env['session_id'], command)
    assert restored['view']['revision'] == env['view']['revision'] + 1
    assert restored['view']['request']['plan']['products'] == products
    assert restored['view']['request']['scenario']['price_rows'] == rows
    assert restored['view']['restore_verification']['items'] == []
    assert store.command(env['session_id'], command) == restored
    undone = store.command(env['session_id'], dict(operation='undo', operation_id='undo-mix',
                                                  revision=restored['view']['revision']))
    assert undone['view']['request']['plan']['products'] is None
    assert undone['view']['request']['scenario']['price_rows'] is None


def test_mix_prefers_exact_official_then_comparable_and_keeps_explicit_inputs(monkeypatch):
    from services.market_intelligence import sale_price_benchmark as pricing

    source = _source()
    saved = _request()
    saved['plan']['total_units'] = 1564
    saved['plan']['allocations']['general_sale'] = 300
    own = _official_sites()
    other = _official_sites(official_id='OTHER', key='another')
    for key, entry, house_type, units in (
            ('dongjak_1', own['dongjak_1'], '59A', 300), ('another', other['another'], '59B', 150)):
        supply = entry['indicators']['supply']
        supply['new_supply_units'] = units
        notice = supply['announcements'][0]
        notice.update(models_state='observed', notice_supply_units=units,
                      official_address='서울특별시 동작구 노량진동' if key == 'dongjak_1' else '서울특별시 마포구 공덕동')
        notice['models'][0].update(key=[house_type], house_type=house_type, supply_m2='82',
                                   general_units=units-20, special_units=20)

    sites = dict(own, **other)
    monkeypatch.setattr(pricing, 'get_sites', lambda: sites)
    monkeypatch.setattr(pricing, '_default_market_loader', lambda _region, **_kwargs: None)
    monkeypatch.setattr(pricing, '_default_supply_loader', lambda *_args: None)

    official = initialize_project_finance(source, saved, cost=False, duration=False)
    assert [(p['type_id'], p['units']) for p in official['plan']['products']] == [('59A', 300)]
    assert official['scenario']['price_rows'][0]['price_krw'] == 890_000_000
    assert any(ref.startswith('housing-mix|official|') for ref in official['plan']['evidence_ids'])

    sites.pop('dongjak_1')
    comparable = initialize_project_finance(source, saved, cost=False, duration=False)
    assert [(p['type_id'], p['units']) for p in comparable['plan']['products']] == [('59B', 300)]
    assert comparable['scenario']['price_rows'][0]['price_krw'] is None
    assert any('|another|notice-initial-1|' in ref for ref in comparable['plan']['evidence_ids'])

    manual = deepcopy(official)
    manual['scenario']['price_rows'][0]['price_krw'] = 777_000_000
    manual.pop('sale_price_benchmarks')
    assert initialize_project_finance(source, manual, cost=False, duration=False) == manual
    zero = deepcopy(saved)
    zero['plan']['allocations']['general_sale'] = 0
    assert initialize_project_finance(source, zero, cost=False, duration=False) == zero


def test_finance_recalculation_retries_unpriced_rows_and_preserves_manual_price(monkeypatch):
    from services.market_intelligence import sale_price_benchmark as pricing

    source = _source()
    products = [dict(type_id='59A', permit_type_id='59A', allocation='general_sale',
                     units=100, private_m2='59.9', supply_m2='82'),
                dict(type_id='84A', permit_type_id='84A', allocation='general_sale',
                     units=20, private_m2='84', supply_m2='110')]
    rows = [dict(row_id='r-59', type_id='59A', units=100, price_krw=None, floor='미지정'),
            dict(row_id='r-84', type_id='84A', units=20, price_krw=777_000_000, floor='미지정')]
    req = _request(products=products, price_rows=rows)
    packet = _market_packet(bands=[])
    packet['analysis']['progressive_cohorts'] = {'5:10': {'50': {
        'transaction_count': 12, 'complex_count': 4,
        'krw_per_exclusive_m2': {'median': 14_200_000}}}}
    monkeypatch.setattr(pricing, 'get_sites', lambda: {})
    monkeypatch.setattr(pricing, '_default_market_loader', lambda _region, **_kwargs: packet)
    monkeypatch.setattr(pricing, '_default_supply_loader', lambda *_args: None)
    store, env = _make_store(source, req)
    saved_plan = deepcopy(env['view']['request']['plan'])
    env = store.command(env['session_id'], dict(operation='calculate', operation_id='retry-prices',
                                               revision=env['view']['revision']))
    current = env['view']['request']
    assert current['plan'] == saved_plan
    assert current['scenario']['price_rows'][0]['price_krw'] == 850_580_000
    assert current['scenario']['price_rows'][1]['price_krw'] == 777_000_000
    record = current['sale_price_benchmarks']['rows']['r-59']
    assert record['confirmation'] == 'finance_expected_report'
    assert record['eligibility_status'] == 'expected_reference'
    assert current['budget']['base_evidence']['general_sale']['status'] == 'assumed'
    bundle = pricing.load_finance_evidence_bundle(source, current['plan'])
    assert pricing.verify_applied_benchmark(source, current, 'r-59', record, bundle=bundle) is None
    assert pricing.verify_applied_benchmark(source, current, 'r-59', dict(record, transaction_count=999), bundle=bundle) is not None
    assert env['view']['result']['scoped_metrics']['revenue'] == 100 * 850_580_000 + 20 * 777_000_000

def test_finance_province_fallback_is_per_housing_type_and_refreshes_expected_price(monkeypatch):
    from services.market_intelligence import sale_price_benchmark as pricing
    source = _source()
    products = [dict(type_id='59A', permit_type_id='59A', allocation='general_sale',
                     units=100, private_m2='59.9', supply_m2='82'),
                dict(type_id='84A', permit_type_id='84A', allocation='general_sale',
                     units=20, private_m2='84', supply_m2='110')]
    rows = [dict(row_id='r-59', type_id='59A', units=100, price_krw=None, floor='미지정'),
            dict(row_id='r-84', type_id='84A', units=20, price_krw=None, floor='미지정')]
    req = _request(products=products, price_rows=rows)
    local = pricing._normalize_market(_market_packet(bands=_market_packet()['analysis']['area_price_breakdown'][:1]), None)
    broader = pricing._normalize_market(_market_packet(), None)
    broader.update(scope='province', region='서울특별시')
    bundle = dict(region='서울특별시 동작구', sites={}, market=local, supply=None, unavailable=False)
    def prepared(market):
        return dict(bundle, finance_expected_bundle=dict(bundle, expected_report=True, province_market=market))
    current, _ = pricing.populate_finance_sale_prices(source, req, bundle=prepared(broader))
    assert current['scenario']['price_rows'][0]['price_krw'] == 850_580_000
    assert current['scenario']['price_rows'][1]['price_krw'] == 1_108_800_000
    rec = current['sale_price_benchmarks']['rows']['r-84']
    assert rec['geographic_scope']['scope'] == 'province'
    assert pricing.verify_applied_benchmark(source, current, 'r-84', rec, bundle=prepared(broader)) is None
    province_reads = []

    def load_province(region, *, allow_province):
        province_reads.append((region, allow_province))
        return _market_packet()

    monkeypatch.setattr(pricing, '_default_market_loader', load_province)
    ax, _ = pricing.populate_sale_price_benchmarks(source, req, bundle=bundle, expected_report=True)
    assert province_reads == [('서울특별시', True)]
    ax_rec = ax['sale_price_benchmarks']['rows']['r-84']
    assert ax['scenario']['price_rows'] == current['scenario']['price_rows']
    assert ax_rec['confirmation'] == 'ax_expected_report'
    assert ax_rec['value_kind'] == 'market_assumed'
    updated_market = deepcopy(broader)
    updated_market['edition'] = 'new-edition'
    updated_market['rows'][1]['new']['krw_per_exclusive_m2']['median'] = 14_000_000
    updated, _ = pricing.populate_finance_sale_prices(source, current, bundle=prepared(updated_market),
                                                       refresh_stale=True, target_row_ids={'r-84'})
    assert updated['scenario']['price_rows'][1]['price_krw'] == 1_176_000_000
    assert updated['scenario']['price_rows'][0] == current['scenario']['price_rows'][0]
    assert updated['sale_price_benchmarks']['rows']['r-84']['confirmation'] == 'finance_expected_report'

def test_finance_empty_price_rows_are_automatically_populated(monkeypatch):
    from services.market_intelligence import sale_price_benchmark as pricing

    source = _source()
    monkeypatch.setattr(pricing, 'get_sites', lambda: {})
    monkeypatch.setattr(pricing, '_default_market_loader', lambda _region, **_kw: _market_packet())
    monkeypatch.setattr(pricing, '_default_supply_loader', lambda *_a: None)
    products = [dict(type_id='59A', permit_type_id='59A', allocation='general_sale',
                     units=100, private_m2='59.9', supply_m2='82')]
    req = _request(products=products, price_rows=[])
    assert pricing.needs_finance_sale_prices(source, req)
    populated, _ = pricing.populate_finance_sale_prices(source, req, create_missing_rows=True)
    assert populated['scenario']['price_rows'][0]['price_krw'] == 850_580_000
    # The C1 binding treats an empty list with positive product units as a
    # quantity mismatch. Stored requests represent missing rows with null.
    req['scenario']['price_rows'] = None
    store, env = _make_store(source, req)
    env = store.command(env['session_id'], dict(operation='calculate', operation_id='empty-rows',
                                               revision=env['view']['revision']))
    assert env['view']['request']['scenario']['price_rows'][0]['price_krw'] == 850_580_000


def test_restored_unverified_finance_estimate_remains_automatic(monkeypatch):
    from services.market_intelligence import sale_price_benchmark as pricing

    source = _source()
    products = [dict(type_id='59A', permit_type_id='59A', allocation='general_sale',
                     units=100, private_m2='59.9', supply_m2='82')]
    rows = [dict(row_id='r-59', type_id='59A', units=100, price_krw=None, floor='미지정')]
    req = _request(products=products, price_rows=rows)
    packet = _market_packet(bands=[])
    packet['analysis']['progressive_cohorts'] = {'5:10': {'50': {
        'transaction_count': 12, 'complex_count': 4,
        'krw_per_exclusive_m2': {'median': 14_200_000}}}}
    monkeypatch.setattr(pricing, 'get_sites', lambda: {})
    monkeypatch.setattr(pricing, '_default_supply_loader', lambda *_a: None)
    monkeypatch.setattr(pricing, '_default_market_loader', lambda _region, **_kw: packet)
    saved, _ = pricing.populate_finance_sale_prices(source, req)
    assert saved['sale_price_benchmarks']['rows']['r-59']['confirmation'] == 'finance_expected_report'

    store, initial = _make_store(source, req)
    monkeypatch.setattr(pricing, '_default_market_loader', lambda _region, **_kw: None)
    env = store.command(initial['session_id'], dict(operation='restore', operation_id='unverified-expected',
                                                   revision=initial['view']['revision'], request=saved))
    current = env['view']['request']
    rec = current['sale_price_benchmarks']['rows']['r-59']
    assert rec['eligibility_status'] == 'unverified_restored'
    assert rec['stale'] is True
    assert rec['source_edition'] is None
    assert 'transaction_count' not in rec
    assert pricing.finance_expected_row_ids(current) == {'r-59'}

    # Reattach the independent screening evidence, then retry with a new market edition.
    env = store.command(env['session_id'], dict(operation='attach_screening', operation_id='restore-screening',
        revision=env['view']['revision'], input=initial['view']['screening_input'],
        rule_id=initial['view']['rule_id'], mapping=dict(initial['view']['screening_mapping'],
            plan_version=current['plan']['version'])))
    packet['sources']['transactions']['edition_id'] = 'new-edition'
    packet['analysis']['progressive_cohorts']['5:10']['50']['krw_per_exclusive_m2']['median'] = 15_000_000
    monkeypatch.setattr(pricing, '_default_market_loader', lambda _region, **_kw: packet)
    env = store.command(env['session_id'], dict(operation='calculate', operation_id='retry-restored',
                                               revision=env['view']['revision']))
    current = env['view']['request']
    assert current['scenario']['price_rows'][0]['price_krw'] == 898_500_000
    assert current['sale_price_benchmarks']['rows']['r-59']['eligibility_status'] == 'expected_reference'
