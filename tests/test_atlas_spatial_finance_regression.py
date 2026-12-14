"""Regression tests for C4 (unavailable market evidence) and C5 (Spatial -> Finance propagation)."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal

from services.market_intelligence import sale_price_benchmark
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.project_review import catalog_only_request, initialize_project_finance
from services.x1_consumer.finance_input import sync_construction_semantic_scope
from services.x1_consumer.session import Session, binding, calculate


def _base_source(site_id: str = 'site-reg-1'):
    return {
        'contract_version': 'b1-data-v1',
        'source': 'sites',
        'mode': 'recorded',
        'state': 'partial',
        'source_version': 'v1',
        'snapshot_id': 'snap-reg-1',
        'freshness': {'retrieval': 'recorded', 'reference': 'unverified'},
        'usage_rights': 'allowed',
        'records': [
            {
                'site_id': site_id,
                'version': 'v1',
                'usage_rights': 'allowed',
                'fields': {
                    'site_name': {'value': '회귀검증구역', 'evidence': {'status': 'observed'}},
                    'district': {'value': '서울특별시 용산구', 'evidence': {'status': 'observed'}},
                    'project_type': {'value': '재개발', 'evidence': {'status': 'observed'}},
                },
            }
        ],
        'total_count': 1,
        'project_review': {
            'catalog_id': 'cat-reg-1',
            'key': 'proj-reg-1',
            'status': 'catalog_only',
            'basic_information': {
                'fields': {'시도': '서울특별시', '시군구': '용산구'},
                'catalog_edition': 'cat-2026-12',
            },
            'spatial': [],
            'finance': [],
            'observations': [],
            'notices': [],
            'external_evidence': {'contracts': [], 'approvals': []},
        },
    }


def test_c4_unavailable_market_evidence_does_not_block_finance_init_or_session_edit(monkeypatch):
    def _raise_unavailable(*_args, **_kwargs):
        raise InventoryUnavailable('market_db_offline')

    monkeypatch.setattr(sale_price_benchmark, 'get_sites', _raise_unavailable)
    monkeypatch.setattr(sale_price_benchmark, '_default_market_loader', _raise_unavailable)
    monkeypatch.setattr(sale_price_benchmark, '_default_supply_loader', _raise_unavailable)

    source = _base_source()
    request = catalog_only_request('site-reg-1', '2026-12-01', 'cat-reg-1')
    request['plan']['evidence_status'] = 'assumed'
    request['plan']['products'] = [
        {
            'type_id': '84A',
            'permit_type_id': '84A',
            'allocation': 'general_sale',
            'units': 60,
            'private_m2': '84.9',
            'common_m2': '25.1',
            'other_common_m2': '0',
            'supply_m2': None,
            'contract_m2': None,
            'derive_areas': True,
        }
    ]
    request['plan']['allocations'] = {
        'general_sale': 60,
        'member_including_reserved': 40,
        'rental': 0,
    }
    request['plan']['total_units'] = 100
    request['scenario']['construction_rate_krw_m2'] = '2500000'
    request['budget']['base_evidence']['construction'].update(
        status='assumed', source_ref='user-input-construction', note='user cost',
    )

    initialized = initialize_project_finance(source, request)
    # Unavailable market evidence leaves sale prices unresolved without failing or erasing other inputs.
    assert initialized['scenario']['construction_rate_krw_m2'] == '2500000'
    assert initialized['scenario']['price_rows'] is None
    assert 'sale_price_benchmarks' not in initialized

    mapping = {
        'site_id': 'site-reg-1',
        'site_version': 'v1',
        'snapshot_id': 'snap-reg-1',
        'plan_site_id': 'site-reg-1',
        'basis': 'catalog',
    }
    session = Session(source, initialized, mapping)
    edited = deepcopy(session.request)
    edited['scenario']['price_rows'] = [
        {'row_id': 'studio-0', 'type_id': '84A', 'units': 60, 'price_krw': None, 'floor': '미지정'}
    ]
    session.edit(session.revision, edited)
    assert session.request['scenario']['price_rows'][0]['price_krw'] is None
    assert 'sale_price_benchmarks' not in session.request


def test_c5_spatial_parcel_area_far_edit_propagates_to_review_request_quantity_and_finance():
    source = _base_source()
    source['project_review']['regional_evidence'] = {'assumptions': {}}
    request = catalog_only_request('site-reg-1', '2026-12-01', 'cat-reg-1')
    request['plan']['evidence_status'] = 'assumed'
    mapping = {
        'site_id': 'site-reg-1',
        'site_version': 'v1',
        'snapshot_id': 'snap-reg-1',
        'plan_site_id': 'site-reg-1',
        'basis': 'catalog',
    }
    session = Session(source, request, mapping)

    edited = deepcopy(session.request)
    edited['plan']['evidence_status'] = 'assumed'
    edited['plan']['evidence_ids'] = ['parcel-area|seoul-2026-12|1117010100100010000']
    edited['plan']['areas'].update(
        legal_site_area_m2='4000',
        assumed_far_percent='250',
        assumed_total_gfa_m2='10000',
    )
    edited['plan']['construction_basis'] = 'explicit'
    edited['plan']['construction_basis_area_m2'] = '9000'
    edited['plan']['products'] = [
        {
            'type_id': '59A',
            'permit_type_id': '59A',
            'allocation': 'general_sale',
            'units': 50,
            'private_m2': '59.9',
            'common_m2': '20.1',
            'other_common_m2': '0',
            'supply_m2': None,
            'contract_m2': None,
            'derive_areas': True,
        },
        {
            'type_id': '84A',
            'permit_type_id': '84A',
            'allocation': 'general_sale',
            'units': 30,
            'private_m2': '84.9',
            'common_m2': '25.1',
            'other_common_m2': '0',
            'supply_m2': None,
            'contract_m2': None,
            'derive_areas': True,
        },
    ]
    edited['plan']['allocations'] = {
        'general_sale': 80,
        'member_including_reserved': 120,
        'rental': 20,
    }
    edited['plan']['total_units'] = 220
    edited['scenario']['price_rows'] = [
        {'row_id': 'row-59a', 'type_id': '59A', 'units': 50, 'price_krw': 800_000_000, 'floor': '미지정'},
        {'row_id': 'row-84a', 'type_id': '84A', 'units': 30, 'price_krw': 1_100_000_000, 'floor': '미지정'},
    ]
    edited['scenario']['construction_rate_krw_m2'] = '3000000'
    edited['budget']['base_evidence']['general_sale'].update(
        status='assumed', source_ref='user-input-general-sale', note='user prices',
    )
    edited['budget']['base_evidence']['construction'].update(
        status='assumed', source_ref='user-input-construction', as_of='2026-12-01', vat_basis='excluded', note='user rate',
    )
    sync_construction_semantic_scope(
        edited, includes_finance=False, preserve_includes_finance=False,
        evidence_ref='user-input-construction', create_if_missing=True,
    )

    session.edit(session.revision, edited, market_bundle={
        'region': '서울특별시 용산구', 'sites': {}, 'market': None, 'supply': None, 'unavailable': False,
    })
    view = session.view()
    plan = view['request']['plan']
    qty = view['quantity_result']['values']

    # Committed ReviewRequest & C1 quantities reflect all Spatial edits.
    assert 'parcel-area|seoul-2026-12|1117010100100010000' in plan['evidence_ids']
    assert qty['legal_site_area_m2'] == Decimal('4000')
    assert qty['total_gfa_m2'] == Decimal('10000')
    assert qty['construction_basis_area_m2'] == Decimal('9000')
    assert qty['total_units'] == 220
    assert qty['member_units'] == 120
    assert qty['general_sale_units'] == 80
    assert [(p['type_id'], p['units']) for p in plan['products']] == [('59A', 50), ('84A', 30)]

    # Finance calculation consumes updated committed development values.
    calc_result = calculate(session.request, binding(session.request))
    scoped = calc_result.get('scoped_metrics') or {}
    # 50 * 800M + 30 * 1,100M = 73,000,000,000 KRW; construction = 9,000 m2 * 3,000,000 = 27,000,000,000 KRW
    assert scoped.get('revenue') == 73_000_000_000
    assert scoped.get('cost_before_finance') == 27_000_000_000
