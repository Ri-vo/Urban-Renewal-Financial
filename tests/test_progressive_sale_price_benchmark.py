"""Targeted regression tests for progressive sale price benchmark fallback (L0-L5)."""
from copy import deepcopy
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest

from services.ax.preliminary import preliminary_workflow
from services.market_intelligence.geographic import area_price_breakdown, progressive_benchmark_cohorts
from services.market_intelligence.sale_price_benchmark import (
    adopt_expanded_sale_price_benchmark,
    populate_sale_price_benchmarks,
    resolve_project_sale_price_benchmarks,
    verify_applied_benchmark,
)
from services.x1_consumer.sessions import SessionError
from tests.test_shared_sale_price_benchmark import (
    _make_store,
    _market_packet,
    _official_sites,
    _request,
    _source,
)


def _cohort(tx_n, cx_n, median_unit, q1=None, q3=None):
    return {
        'state': 'reference_only' if tx_n >= 3 else 'insufficient_data',
        'transaction_count': tx_n,
        'complex_count': cx_n,
        'sparse_complexes': cx_n < 3,
        'krw_per_exclusive_m2': (
            {'q1': q1 or int(median_unit * 0.95), 'median': median_unit, 'q3': q3 or int(median_unit * 1.05)}
            if tx_n >= 3 else None
        ),
    }


def _progressive_packet(
    *,
    edition='molit:ed-2026-10',
    period=None,
    l1_bands=None,
    cohorts=None,
):
    pkt = _market_packet(edition=edition, bands=l1_bands if l1_bands is not None else [])
    if period is not None:
        pkt['analysis']['period'] = period
    pkt['analysis']['progressive_cohorts'] = cohorts or {}
    return pkt


def test_progressive_levels_priority_l0_to_l5_and_single_query():
    """Cases 1-10, 20: L0/L1 priority, sequential L2->L3->L4->L5 fallback, thresholds, ref_date, single retrieval."""
    source = _source()
    products = [
        {'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 50, 'private_m2': '59.9', 'supply_m2': '82.0'},
        {'type_id': '74A', 'permit_type_id': '74A', 'allocation': 'general_sale', 'units': 40, 'private_m2': '74.5', 'supply_m2': '98.0'},
        {'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 60, 'private_m2': '84.9', 'supply_m2': '112.0'},
        {'type_id': '99A', 'permit_type_id': '99A', 'allocation': 'general_sale', 'units': 30, 'private_m2': '99.5', 'supply_m2': '128.0'},
        {'type_id': '114A', 'permit_type_id': '114A', 'allocation': 'general_sale', 'units': 20, 'private_m2': '114.5', 'supply_m2': '145.0'},
        {'type_id': '49A', 'permit_type_id': '49A', 'allocation': 'general_sale', 'units': 25, 'private_m2': '49.5', 'supply_m2': '68.0'},
    ]
    price_rows = [
        {'row_id': 'r-manual', 'type_id': '49A', 'units': 25, 'price_krw': 650_000_000, 'floor': '미지정'},
        {'row_id': 'r-l1', 'type_id': '59A', 'units': 50, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'r-l2', 'type_id': '74A', 'units': 40, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'r-l3', 'type_id': '84A', 'units': 60, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'r-l4', 'type_id': '99A', 'units': 30, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'r-l5', 'type_id': '114A', 'units': 20, 'price_krw': None, 'floor': '미지정'},
    ]
    req = _request(products=products, price_rows=price_rows)

    packet = _progressive_packet(
        l1_bands=[
            # 59A (55-60): L1 eligible
            {'area_min_m2': 55, 'area_max_exclusive_m2': 60, 'new': _cohort(8, 4, 14_000_000)},
            # 74A (70-75): L1 insufficient (2 complexes)
            {'area_min_m2': 70, 'area_max_exclusive_m2': 75, 'new': _cohort(5, 2, 13_000_000)},
        ],
        cohorts={
            '5:10': {
                # 74A -> band 70 (70-80): L2 eligible
                '70': _cohort(6, 3, 12_000_000),
                # 84A -> band 80 (80-90): L2 insufficient (2 tx)
                '80': _cohort(2, 2, 12_500_000),
            },
            '10:5': {
                # 74A -> band 70 also eligible in L3, but L2 must win!
                '70': _cohort(10, 5, 11_000_000),
                # 84A -> band 80 (80-85): L3 eligible
                '80': _cohort(9, 4, 11_500_000),
                # 99A -> band 95 (95-100): L3 sparse (2 complexes)
                '95': _cohort(4, 2, 10_500_000),
            },
            '10:15': {
                # 99A -> band 90 (90-105): L4 eligible
                '90': _cohort(7, 3, 10_000_000),
                # 114A -> band 105 (105-120): only 2 complexes -> L5 unavailable!
                '105': _cohort(5, 2, 9_500_000),
            },
        },
    )

    loader_calls = []

    def counting_loader(region):
        loader_calls.append(region)
        return packet

    updated, res = populate_sale_price_benchmarks(
        source, req,
        sites={},
        market_loader=counting_loader,
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )

    # Case 20: Single district market retrieval across all 6 housing types & L1-L4
    assert loader_calls == ['서울특별시 동작구']

    rows = {r['row_id']: r for r in updated['scenario']['price_rows']}
    by_id = {item['row_id']: item for item in res['rows']}

    # Case 1: Manual price preserved (L0)
    assert rows['r-manual']['price_krw'] == 650_000_000
    assert by_id['r-manual']['benchmark_level'] == 'L0'
    assert by_id['r-manual']['eligibility_status'] == 'preserved'

    # Case 4: L1 auto-adopted into Finance
    assert rows['r-l1']['price_krw'] == int(round(Decimal('14000000') * Decimal('59.9')))
    assert updated['sale_price_benchmarks']['rows']['r-l1']['benchmark_level'] == 'L1'
    assert 'r-l1' not in (updated['sale_price_benchmarks'].get('references') or {})

    # Cases 5, 6, 7, 11: L2, L3, L4 resolved sequentially as reference_only, NOT auto-adopted into Finance!
    assert rows['r-l2']['price_krw'] is None
    assert rows['r-l3']['price_krw'] is None
    assert rows['r-l4']['price_krw'] is None
    refs = updated['sale_price_benchmarks']['references']
    assert refs['r-l2']['benchmark_level'] == 'L2'
    assert refs['r-l2']['resolved_price_krw'] == int(round(Decimal('12000000') * Decimal('74.5')))
    assert refs['r-l2']['geographic_scope']['area_band_m2'] == [70, 80]
    assert refs['r-l2']['temporal_scope']['building_age_years'] == [0, 5]

    assert refs['r-l3']['benchmark_level'] == 'L3'
    assert refs['r-l3']['resolved_price_krw'] == int(round(Decimal('11500000') * Decimal('84.9')))
    assert refs['r-l3']['geographic_scope']['area_band_m2'] == [80, 85]
    assert refs['r-l3']['temporal_scope']['building_age_years'] == [0, 10]

    assert refs['r-l4']['benchmark_level'] == 'L4'
    assert refs['r-l4']['resolved_price_krw'] == int(round(Decimal('10000000') * Decimal('99.5')))
    assert refs['r-l4']['geographic_scope']['area_band_m2'] == [90, 105]
    assert refs['r-l4']['temporal_scope']['building_age_years'] == [0, 10]

    # Cases 8, 9: L5 unavailable when thresholds (3 tx, 3 complexes) are not met
    assert rows['r-l5']['price_krw'] is None
    assert 'r-l5' not in refs
    assert by_id['r-l5']['benchmark_level'] == 'L5'
    assert by_id['r-l5']['resolved_price_krw'] is None

    # Case 10: Reference-date compatibility blocks expanded references too
    early_req = _request(products=[products[2]], price_rows=[price_rows[3]], reference_date='2026-09-30')
    early_updated, early_res = populate_sale_price_benchmarks(
        source, early_req, sites={}, market_loader=lambda _r: packet,
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    assert early_updated['scenario']['price_rows'][0]['price_krw'] is None
    assert 'sale_price_benchmarks' not in early_updated
    assert early_res['rows'][0]['unavailability_reason'] == 'market_period_after_reference_date'


def test_official_and_p32_adoption_protected_from_expanded_benchmarks():
    """Cases 2, 3: Official project notice and explicit P32 adoption are never overwritten by L2-L4."""
    source = _source()
    products = [
        {'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'},
        {'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 80, 'private_m2': '84.9', 'supply_m2': '112.0'},
    ]
    price_rows = [
        {'row_id': 'r-59', 'type_id': '59A', 'units': 100, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'r-84', 'type_id': '84A', 'units': 80, 'price_krw': 1_100_000_000, 'floor': '미지정'},
    ]
    req = _request(products=products, price_rows=price_rows)
    req['p32_price_adoptions'] = {
        'r-84': {'row_id': 'r-84', 'price_krw': 1_100_000_000, 'approval_ref': 'P32-APR-1'},
    }
    packet = _progressive_packet(cohorts={'10:5': {'55': _cohort(8, 4, 12_000_000), '80': _cohort(8, 4, 11_000_000)}})
    updated, _ = populate_sale_price_benchmarks(
        source, req, sites=_official_sites(price_59=890_000_000), market_loader=lambda _r: packet,
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    rows = {r['row_id']: r for r in updated['scenario']['price_rows']}
    assert rows['r-59']['price_krw'] == 890_000_000
    assert updated['sale_price_benchmarks']['rows']['r-59']['benchmark_level'] == 'L0'
    assert rows['r-84']['price_krw'] == 1_100_000_000
    assert 'r-84' not in updated['sale_price_benchmarks']['rows']
    assert 'references' not in updated['sale_price_benchmarks']


def test_explicit_finance_adoption_and_saved_review_verification_and_refresh():
    """Cases 12, 18, 19: Explicit Finance adoption preserves provenance, refresh keeps expanded class, restore rejects tampered metadata."""
    source = _source()
    products = [{'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 80, 'private_m2': '84.9', 'supply_m2': '112.0'}]
    price_rows = [{'row_id': 'r-84', 'type_id': '84A', 'units': 80, 'price_krw': None, 'floor': '미지정'}]
    req = _request(products=products, price_rows=price_rows, construction_rate='8500000', total_gfa='15000')
    packet_v1 = _progressive_packet(edition='molit:ed-v1', cohorts={'10:5': {'80': _cohort(10, 4, 11_500_000)}})
    packet_v2 = _progressive_packet(edition='molit:ed-v2', cohorts={'10:5': {'80': _cohort(12, 5, 12_000_000)}})

    populated, _ = populate_sale_price_benchmarks(
        source, req, sites={}, market_loader=lambda _r: packet_v1,
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    assert populated['scenario']['price_rows'][0]['price_krw'] is None
    assert populated['sale_price_benchmarks']['references']['r-84']['benchmark_level'] == 'L3'

    # Case 12 & C3: Explicit adoption requires displayed reference binding
    expected_v1 = int(round(Decimal('11500000') * Decimal('84.9')))
    with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', return_value=packet_v1), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}), \
         patch('services.market_intelligence.sale_price_benchmark._default_supply_loader', return_value={'state': 'insufficient_data', 'prototypes': []}):
        # C3: Reject mismatched displayed price or source edition
        with pytest.raises(SessionError) as mismatch_exc:
            adopt_expanded_sale_price_benchmark(
                source, populated, 'r-84',
                expected_price_krw=expected_v1 + 10_000_000,
                expected_benchmark_level='L3',
                expected_source_edition='molit:ed-v1',
            )
        assert mismatch_exc.value.code == 'expanded_benchmark_reference_changed'
        assert mismatch_exc.value.status == 409

        adopted = adopt_expanded_sale_price_benchmark(
            source, populated, 'r-84',
            expected_price_krw=expected_v1,
            expected_benchmark_level='L3',
            expected_source_edition='molit:ed-v1',
        )

    assert adopted['scenario']['price_rows'][0]['price_krw'] == expected_v1
    rec = adopted['sale_price_benchmarks']['rows']['r-84']
    assert rec['benchmark_level'] == 'L3'
    assert rec['eligibility_status'] == 'adopted_reference'
    assert rec['confirmation'] == 'explicit_user_adoption'
    assert rec['value_kind'] == 'market_assumed'
    assert adopted['budget']['base_evidence']['general_sale']['status'] == 'assumed'
    assert 'references' not in adopted['sale_price_benchmarks']

    # C3: Reject when server evidence changed to a newer edition after display
    with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', return_value=packet_v2), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}), \
         patch('services.market_intelligence.sale_price_benchmark._default_supply_loader', return_value={'state': 'insufficient_data', 'prototypes': []}):
        with pytest.raises(SessionError) as stale_adopt_exc:
            adopt_expanded_sale_price_benchmark(
                source, populated, 'r-84',
                expected_price_krw=expected_v1,
                expected_benchmark_level='L3',
                expected_source_edition='molit:ed-v1',
            )
        assert stale_adopt_exc.value.code == 'expanded_benchmark_reference_changed'
        assert stale_adopt_exc.value.status == 409

    # Cannot overwrite already priced row
    with pytest.raises(SessionError) as exc:
        adopt_expanded_sale_price_benchmark(
            source, adopted, 'r-84',
            expected_price_krw=expected_v1,
            expected_benchmark_level='L3',
            expected_source_edition='molit:ed-v1',
        )
    assert exc.value.code == 'sale_price_row_already_priced'

    # Case 19: Saved review verification passes for valid adopted L3, rejects tampered metadata
    bundle_v1 = {
        'region': '서울특별시 동작구', 'sites': {},
        'market': {'rows': [], 'progressive_cohorts': packet_v1['analysis']['progressive_cohorts'],
                   'period': packet_v1['analysis']['period'], 'districts': ['11590'], 'edition': 'molit:ed-v1'},
        'supply': {'state': 'insufficient_data', 'prototypes': []}, 'unavailable': False,
    }
    assert verify_applied_benchmark(source, adopted, 'r-84', rec, bundle=bundle_v1) is None

    tampered = deepcopy(adopted)
    tampered['sale_price_benchmarks']['rows']['r-84']['benchmark_level'] = 'L1'
    assert verify_applied_benchmark(source, tampered, 'r-84', tampered['sale_price_benchmarks']['rows']['r-84'], bundle=bundle_v1) == 'market_sample_changed'

    # C1: Refresh on new edition (even with newly eligible L1!) MUST NOT overwrite explicitly adopted L3!
    packet_v2_with_l1 = _progressive_packet(
        edition='molit:ed-v2',
        l1_bands=[{'area_min_m2': 80, 'area_max_exclusive_m2': 85, 'new': _cohort(15, 5, 13_500_000)}],
        cohorts={'10:5': {'80': _cohort(12, 5, 12_000_000)}},
    )
    refreshed, _ = populate_sale_price_benchmarks(
        source, adopted, refresh_stale=True, sites={}, market_loader=lambda _r: packet_v2_with_l1,
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    assert refreshed['scenario']['price_rows'][0]['price_krw'] == expected_v1
    refreshed_rec = refreshed['sale_price_benchmarks']['rows']['r-84']
    assert refreshed_rec['benchmark_level'] == 'L3'
    assert refreshed_rec['confirmation'] == 'explicit_user_adoption'
    assert refreshed_rec['eligibility_status'] == 'stale_assumption'
    assert refreshed_rec['stale'] is True
    assert refreshed_rec['unavailability_reason'] == 'expanded_reference_reverification_required'
    assert refreshed_rec['source_edition'] == 'molit:ed-v1'


def test_c2_legacy_pr474_saved_benchmark_restoration_compatibility():
    """C2: Legacy PR #474 saved benchmarks (without benchmark_level or area_band_width_m2) restore cleanly; tampered ones fail."""
    source = _source()
    products = [
        {'type_id': '59A', 'permit_type_id': '59A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '59.9', 'supply_m2': '82.0'},
        {'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 80, 'private_m2': '84.9', 'supply_m2': '112.0'},
    ]
    price_rows = [
        {'row_id': 'r-59', 'type_id': '59A', 'units': 100, 'price_krw': None, 'floor': '미지정'},
        {'row_id': 'r-84', 'type_id': '84A', 'units': 80, 'price_krw': None, 'floor': '미지정'},
    ]
    req = _request(products=products, price_rows=price_rows)
    pkt = _market_packet()
    populated, _ = populate_sale_price_benchmarks(
        source, req, sites=_official_sites(price_59=890_000_000), market_loader=lambda _r: pkt,
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    # Strip the two newly introduced PR #478 fields to simulate a PR #474 saved review
    legacy = deepcopy(populated)
    legacy['sale_price_benchmarks']['rows']['r-59'].pop('benchmark_level', None)
    legacy['sale_price_benchmarks']['rows']['r-84'].pop('benchmark_level', None)
    legacy['sale_price_benchmarks']['rows']['r-84']['geographic_scope'].pop('area_band_width_m2', None)

    bundle = {
        'region': '서울특별시 동작구',
        'sites': _official_sites(price_59=890_000_000),
        'market': {'rows': pkt['analysis']['area_price_breakdown'], 'progressive_cohorts': {},
                   'period': pkt['analysis']['period'], 'districts': ['11590'], 'edition': 'molit:ed-2026-10'},
        'supply': {'state': 'insufficient_data', 'prototypes': []},
        'unavailable': False,
    }
    assert verify_applied_benchmark(source, legacy, 'r-59', legacy['sale_price_benchmarks']['rows']['r-59'], bundle=bundle) is None
    assert verify_applied_benchmark(source, legacy, 'r-84', legacy['sale_price_benchmarks']['rows']['r-84'], bundle=bundle) is None

    # Tampered legacy record (altered transaction_count) must still be rejected
    tampered_legacy = deepcopy(legacy)
    tampered_legacy['sale_price_benchmarks']['rows']['r-84']['transaction_count'] = 999
    assert verify_applied_benchmark(source, tampered_legacy, 'r-84', tampered_legacy['sale_price_benchmarks']['rows']['r-84'], bundle=bundle) == 'market_sample_changed'


def test_risk_2d_and_1d_with_expanded_references_isolated_from_finance():
    """Cases 13, 14, 15: Risk 2D matrix executes with expanded L2-L4 references without mutating authoritative Finance."""
    source = _source()
    # Non-catalog review retains the opt-in, detached Risk reference path.
    source['project_review'].pop('catalog_id', None)
    products = [{'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '84.9', 'supply_m2': '112.0'}]
    price_rows = [{'row_id': 'r-84', 'type_id': '84A', 'units': 100, 'price_krw': None, 'floor': '미지정'}]
    req = _request(products=products, price_rows=price_rows, construction_rate='8500000', total_gfa='15000')
    packet = _progressive_packet(cohorts={'10:5': {'80': _cohort(10, 4, 11_500_000)}})

    populated, _ = populate_sale_price_benchmarks(
        source, req, sites={}, market_loader=lambda _r: packet,
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    # Authoritative Finance has NO sale price (only construction cost -> scoped partial result)
    assert populated['scenario']['price_rows'][0]['price_krw'] is None

    store, env = _make_store(source, populated)
    env = store.command(env['session_id'], {'operation': 'calculate', 'operation_id': 'calc-1', 'revision': env['view']['revision']})
    before_view = deepcopy(store.get(env['session_id'])['view'])
    baseline = store.risk_baseline(env['session_id'])

    # Without expanded references -> sale_price axis is unavailable (existing behavior preserved)
    grid_default = store.run_risk_grid(baseline, 'grid-default', ['-5', '0', '5'], ['-5', '0', '5'])
    assert grid_default['axes']['sale_price']['available'] is False
    assert 'reference_assumptions' not in grid_default

    # With explicitly selected expanded references -> 2D matrix executes cleanly with ONE market retrieval!
    loader_calls = []

    def counting_loader(region):
        loader_calls.append(region)
        return packet

    with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', side_effect=counting_loader), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}), \
         patch('services.market_intelligence.sale_price_benchmark._default_supply_loader', return_value={'state': 'insufficient_data', 'prototypes': []}):
        grid_ref = store.run_risk_grid(
            baseline, 'grid-expanded', ['-5', '0', '5'], ['-5', '0', '5'],
            use_expanded_sale_references=True,
        )
        # C7 #13: Only 1 market query for the entire 9-cell 2D grid!
        assert loader_calls == ['서울특별시 동작구']
        assert grid_ref['state'] == 'finished'
        assert grid_ref['axes']['sale_price']['available'] is True
        assert grid_ref['axes']['construction_cost']['available'] is True
        assert grid_ref['reference_assumptions']['mode'] == 'risk_expanded_sale_benchmark'
        assert grid_ref['reference_assumptions']['isolated_from_finance'] is True
        assert grid_ref['reference_assumptions']['applied_rows'][0]['benchmark_level'] == 'L3'
        assert all(cell['state'] == 'calculated' for cell in grid_ref['cells'])
        assert all(cell['metrics']['scoped_margin_before_finance']['reason'] is None for cell in grid_ref['cells'])

        # 1D sale_price also works with expanded references
        ref_price = int(round(Decimal('11500000') * Decimal('84.9')))
        group_ref = store.run_risk(
            baseline, 'risk-1d-expanded', 'sale_price', [ref_price, int(ref_price * 1.05)],
            row_id='r-84', use_expanded_sale_references=True,
        )
        assert group_ref['state'] == 'finished'
        assert group_ref['reference_assumptions']['isolated_from_finance'] is True
        assert all(pt['state'] == 'calculated' for pt in group_ref['points'])

    # C5.1: Stale/changed market edition MUST reject stored reference rather than silently substituting!
    packet_v2 = _progressive_packet(edition='molit:ed-2026-11', cohorts={'10:5': {'80': _cohort(12, 5, 12_500_000)}})
    with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', return_value=packet_v2), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}), \
         patch('services.market_intelligence.sale_price_benchmark._default_supply_loader', return_value={'state': 'insufficient_data', 'prototypes': []}):
        with pytest.raises(SessionError) as stale_risk_exc:
            store.run_risk_grid(
                baseline, 'grid-expanded-stale', ['-5', '0', '5'], ['-5', '0', '5'],
                use_expanded_sale_references=True,
            )
        assert stale_risk_exc.value.code == 'expanded_benchmark_reference_changed'
        assert stale_risk_exc.value.status == 409

    # Case 14: Authoritative Finance scenario and results are 100% untouched!
    after_view = store.get(env['session_id'])['view']
    assert after_view == before_view
    assert after_view['request']['scenario']['price_rows'][0]['price_krw'] is None


def test_c4_risk_1d_with_temporary_price_rows_when_authoritative_rows_absent():
    """C4: Risk 1D sale_price works with temporary studio-0 row when authoritative scenario.price_rows is None."""
    source = _source()
    # Non-catalog review retains the opt-in, detached Risk reference path.
    source['project_review'].pop('catalog_id', None)
    products = [{'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '84.9', 'supply_m2': '112.0'}]
    req = _request(products=products, price_rows=None, construction_rate='8500000', total_gfa='15000')
    packet = _progressive_packet(cohorts={'10:5': {'80': _cohort(10, 4, 11_500_000)}})

    populated, _ = populate_sale_price_benchmarks(
        source, req, create_missing_rows=True, sites={}, market_loader=lambda _r: packet,
        supply_loader=lambda *_a: {'state': 'insufficient_data', 'prototypes': []},
    )
    assert populated['scenario']['price_rows'] is None
    assert 'studio-0' in populated['sale_price_benchmarks']['references']

    store, env = _make_store(source, populated)
    env = store.command(env['session_id'], {'operation': 'calculate', 'operation_id': 'calc-temp', 'revision': env['view']['revision']})
    baseline = store.risk_baseline(env['session_id'])
    ref_price = int(round(Decimal('11500000') * Decimal('84.9')))

    with patch('services.market_intelligence.sale_price_benchmark._default_market_loader', return_value=packet), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}), \
         patch('services.market_intelligence.sale_price_benchmark._default_supply_loader', return_value={'state': 'insufficient_data', 'prototypes': []}):
        group = store.run_risk(
            baseline, 'risk-1d-temp', 'sale_price', [ref_price, int(ref_price * 1.1)],
            row_id='studio-0', use_expanded_sale_references=True,
        )
    assert group['state'] == 'finished'
    assert group['target_row']['row_id'] == 'studio-0'
    assert all(pt['state'] == 'calculated' for pt in group['points'])
    # Authoritative Finance price_rows stays None!
    assert store.get(env['session_id'])['view']['request']['scenario']['price_rows'] is None


def test_ax_preliminary_exposes_expanded_references_without_promoting_baseline():
    """Case 17: AX preliminary preview exposes L2-L4 as alternative assumptions without mutating baseline inputs."""
    source = _source()
    products = [{'type_id': '84A', 'permit_type_id': '84A', 'allocation': 'general_sale', 'units': 100, 'private_m2': '84.9', 'supply_m2': '112.0'}]
    req = _request(products=products, price_rows=None, construction_rate='8500000', total_gfa='15000')
    req['plan']['project_scope_type'] = 'redevelopment'
    store, env = _make_store(source, req)
    original_request = deepcopy(env['view']['request'])

    packet = _progressive_packet(cohorts={'10:15': {'75': _cohort(6, 3, 10_000_000)}})
    fake_market_ev = {
        'area_comparison': {
            'rows': [],
            'progressive_cohorts': packet['analysis']['progressive_cohorts'],
            'period': packet['analysis']['period'],
            'districts': ['11590'],
            'market_sources': {'transactions': {'edition_id': 'molit:ed-2026-10'}},
        },
        'reviewed_supply': {'state': 'insufficient_data', 'prototypes': []},
    }
    fake_evidence = {
        'market': fake_market_ev,
        'construction_cost': {'evidence': {'classification': 'insufficient_data'}},
        'construction_duration': {'evidence': {'classification': 'insufficient_data'}},
        'development_scale': {'classification': 'insufficient_data', 'observations': []},
    }
    with patch('services.ax.preliminary.collect', return_value=fake_evidence), \
         patch('services.market_intelligence.sale_price_benchmark.get_sites', return_value={}):
        out = preliminary_workflow(
            None, {}, env, 'ax-prog-1',
            {'path': 'preliminary', 'purposes': ['public_sale_revenue']},
        )
    # Authoritative session untouched
    assert store.get(env['session_id'])['view']['request'] == original_request
    # Preview does NOT promote L4 into applied sale_price_benchmarks
    assert 'sale_price_benchmarks' not in out['assumptions']
    alt = out['assumptions']['sale_price_reference_alternatives']
    assert alt['applied_to_baseline'] is False
    assert alt['rows']['studio-0']['benchmark_level'] == 'L4'


def test_geographic_progressive_cohorts_single_pass_aggregation():
    """Verify geographic.progressive_benchmark_cohorts builds L2/L3/L4 from the same selected rows without age > 10."""
    rows = [
        # Age 3 (0-5y), area 82 -> 5m² band 80, 10m² band 80, 15m² band 75
        {'id': 't1', 'transaction_complex_id': 'c1', 'day': date(2026, 6, 1), 'build_year': 2023, 'exclusive_m2': '82.0', 'price_krw': 820_000_000, 'price_per_m2': Decimal('10000000')},
        # Age 4 (0-5y), area 87 -> 5m² band 85, 10m² band 80, 15m² band 75
        {'id': 't2', 'transaction_complex_id': 'c2', 'day': date(2026, 6, 2), 'build_year': 2022, 'exclusive_m2': '87.0', 'price_krw': 957_000_000, 'price_per_m2': Decimal('11000000')},
        # Age 2 (0-5y), area 89 -> 5m² band 85, 10m² band 80, 15m² band 75
        {'id': 't3', 'transaction_complex_id': 'c3', 'day': date(2026, 6, 3), 'build_year': 2024, 'exclusive_m2': '89.0', 'price_krw': 1_068_000_000, 'price_per_m2': Decimal('12000000')},
        # Age 8 (6-10y), area 81 -> excluded from L1/L2, included in L3/L4
        {'id': 't4', 'transaction_complex_id': 'c4', 'day': date(2026, 6, 4), 'build_year': 2018, 'exclusive_m2': '81.0', 'price_krw': 729_000_000, 'price_per_m2': Decimal('9000000')},
        # Age 15 (>10y) -> MUST be excluded from all L1-L4 cohorts!
        {'id': 't5', 'transaction_complex_id': 'c5', 'day': date(2026, 6, 5), 'build_year': 2011, 'exclusive_m2': '82.0', 'price_krw': 656_000_000, 'price_per_m2': Decimal('8000000')},
    ]
    l1 = area_price_breakdown(rows)
    cohorts = progressive_benchmark_cohorts(rows)
    # L1 80-85 only has 1 tx (t1)
    b80 = next(r for r in l1 if r['area_min_m2'] == 80)
    assert b80['new']['transaction_count'] == 1
    # L2 (0-5y, 10m² band 80-90) has t1, t2, t3 (3 tx, 3 complexes)
    assert cohorts['5:10']['80']['transaction_count'] == 3
    assert cohorts['5:10']['80']['complex_count'] == 3
    assert cohorts['5:10']['80']['krw_per_exclusive_m2']['median'] == 11_000_000
    # L3 (0-10y, 5m² band 80-85) has t1 and t4 (age 15 t5 excluded!)
    assert cohorts['10:5']['80']['transaction_count'] == 2
    assert cohorts['10:5']['80']['complex_count'] == 2
    # L4 (0-10y, 15m² band 75-90) has t1, t2, t3, t4 (4 tx, 4 complexes; t5 excluded!)
    assert cohorts['10:15']['75']['transaction_count'] == 4
    assert cohorts['10:15']['75']['complex_count'] == 4
