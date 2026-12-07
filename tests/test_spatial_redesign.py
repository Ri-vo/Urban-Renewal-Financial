"""Regressions for URF spatial workspace redesign and C1 quantity decoupling (P1-P8)."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
from http.server import HTTPServer
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from domain.quantity import c1_engine as c1
from services.review_ui.construction_benchmarks import recommend_for_session
from services.review_ui.project_review import (
    catalog_only_request,
    initialize_development_plan,
    initialize_project_finance,
)
from services.review_ui.selection import build_selected, select_source
from services.review_ui.sources import inspect
from services.x1_consumer.api import Handler
from services.x1_consumer.sessions import SessionStore


def _base_source_and_request():
    response = inspect('recorded')['response']
    target = next(r for r in response['records'] if r['site_id'] != 'independent-manual')
    source, _ = select_source({
        'source_case': 'recorded',
        'source_snapshot': response['snapshot_id'],
        'site_id': target['site_id'],
        'use_fallback': False,
        'confirm_assumptions': True,
    })
    request = catalog_only_request(target['site_id'], '2026-11-05', 'spatial-redesign-test')
    source['project_review'] = {
        'site_id': target['site_id'],
        'site_name': '테스트사업지',
        'catalog_date': '2026-11-05',
        'identity_conflict': False,
        'catalog_row': {'시도': '서울특별시', '시군구': '구로구'},
        'observations': [],
        'spatial': [],
        'finance': [],
        'notices': [],
    }
    return source, request


def test_initialize_development_plan_adopts_unambiguous_official_data_and_skips_conflicts():
    source, request = _base_source_and_request()
    source['project_review']['observations'] = [
        {
            'document_id': 'doc-area-1',
            'kind': 'approved_plan',
            'verification': 'reviewed',
            'status': 'observed',
            'field': 'site_area_m2',
            'value': '33672.80',
            'unit': '㎡',
        },
        {
            'document_id': 'doc-area-1',
            'kind': 'approved_plan',
            'verification': 'reviewed',
            'status': 'observed',
            'field': 'building_footprint_m2',
            'value': '6820.33',
            'unit': '㎡',
        },
        {
            'document_id': 'doc-area-1',
            'kind': 'approved_plan',
            'verification': 'reviewed',
            'status': 'observed',
            'field': 'gross_floor_area_m2',
            'value': '147240.40',
            'unit': '㎡',
        },
        {
            'document_id': 'doc-units-1',
            'kind': 'approved_plan',
            'verification': 'reviewed',
            'status': 'observed',
            'field': 'total_units',
            'value': 983,
            'unit': '세대',
        },
        # Conflicting general_sale_units values must NOT be auto-adopted
        {
            'document_id': 'doc-units-a',
            'kind': 'approved_plan',
            'verification': 'reviewed',
            'status': 'observed',
            'field': 'general_sale_units',
            'value': 576,
            'unit': '세대',
        },
        {
            'document_id': 'doc-units-b',
            'kind': 'approved_plan',
            'verification': 'reviewed',
            'status': 'observed',
            'field': 'general_sale_units',
            'value': 560,
            'unit': '세대',
        },
    ]

    initialized = initialize_development_plan(source, request)
    plan = initialized['plan']
    assert plan['areas']['legal_site_area_m2'] == '33672.80'
    assert plan['areas']['building_footprint_m2'] == '6820.33'
    assert plan['areas']['observed_total_gfa_m2'] == '147240.40'
    assert plan['total_units'] == 983
    # P2: Never invent housing types or break ties silently on conflict
    assert plan['products'] is None
    assert plan['allocations']['general_sale'] is None
    assert plan['allocations']['member_including_reserved'] is None
    assert plan['allocations']['rental'] is None
    assert 'doc-area-1' in plan['evidence_ids']
    assert 'doc-units-1' in plan['evidence_ids']


def test_initialize_development_plan_preserves_existing_user_overrides():
    source, request = _base_source_and_request()
    source['project_review']['observations'] = [
        {
            'document_id': 'doc-area-1',
            'status': 'observed',
            'field': 'gross_floor_area_m2',
            'value': '147240.40',
            'unit': '㎡',
        },
        {
            'document_id': 'doc-units-1',
            'status': 'observed',
            'field': 'total_units',
            'value': 983,
            'unit': '세대',
        },
    ]
    request['plan']['areas']['observed_total_gfa_m2'] = '155000'
    request['plan']['total_units'] = 1000
    request['plan']['evidence_status'] = 'assumed'

    initialized = initialize_development_plan(source, request)
    assert initialized['plan']['areas']['observed_total_gfa_m2'] == '155000'
    assert initialized['plan']['total_units'] == 1000


def test_revised_plan_does_not_fall_back_to_historical_official_gfa():
    source, request = _base_source_and_request()
    project = source['project_review']
    project['observations'] = [
        {
            'document_id': 'doc-area-1',
            'status': 'observed',
            'field': 'gross_floor_area_m2',
            'value': '147240.40',
            'unit': '㎡',
        },
    ]
    edited_req = deepcopy(request)
    edited_req['plan']['version'] = 2
    edited_req['plan']['evidence_status'] = 'assumed'
    edited_req['plan']['areas']['observed_total_gfa_m2'] = None
    edited_req['plan']['areas']['assumed_total_gfa_m2'] = None
    edited_req['plan']['areas']['assumed_far_percent'] = '250'
    edited_req['plan']['areas']['legal_site_area_m2'] = '30000'

    rec = recommend_for_session({
        'request': edited_req,
        'source': source,
        'result': None,
    })
    # Must NOT silently pull historical 147240.40
    assert rec['inputs_used']['total_gfa_m2'] != '147240.40'


def test_initialize_project_finance_sets_total_gfa_default_basis_p4():
    source, request = _base_source_and_request()
    source['project_review']['observations'] = [
        {
            'document_id': 'doc-area-1',
            'status': 'observed',
            'field': 'gross_floor_area_m2',
            'value': '100000',
            'unit': '㎡',
        },
    ]

    plan_req = initialize_development_plan(source, request)
    fin_req = initialize_project_finance(source, plan_req)
    if fin_req['scenario'].get('construction_rate_krw_m2') is not None:
        assert fin_req['plan']['construction_basis'] == 'total_gfa_m2'


def test_session_view_exposes_independent_c1_quantity_result_and_can_undo():
    source, _ = _base_source_and_request()
    pipeline = build_selected(source)
    store = SessionStore(lambda _case: pipeline)

    initial_sess = store.create()
    sid = initial_sess['session_id']
    initial_view = initial_sess['view']
    assert initial_view['can_undo'] is False
    assert initial_view['quantity_result'] is not None
    assert initial_view['quantity_result']['model_version'] == c1.MODEL
    assert initial_view['result'] is None

    # Edit development plan while Finance inputs remain empty (blocked_missing_inputs)
    edited_req = deepcopy(initial_view['request'])
    edited_req['plan']['areas']['legal_site_area_m2'] = '20000'
    edited_req['plan']['areas']['building_footprint_m2'] = '4000'
    edited_req['plan']['areas']['observed_total_gfa_m2'] = '80000'
    edited_req['plan']['evidence_status'] = 'assumed'

    edited_sess = store.command(sid, {
        'operation': 'edit',
        'operation_id': 'op-edit-1',
        'revision': initial_view['revision'],
        'request': edited_req,
    })
    edited_view = edited_sess['view']
    assert edited_view['can_undo'] is True
    assert Decimal(edited_view['quantity_result']['values']['observed_total_gfa_m2']) == Decimal('80000')
    assert Decimal(edited_view['quantity_result']['values']['bcr_percent']) == Decimal('20')

    # Undo restores initial plan and clears can_undo
    undone_sess = store.command(sid, {
        'operation': 'undo',
        'operation_id': 'op-undo-1',
        'revision': edited_view['revision'],
    })
    undone_view = undone_sess['view']
    assert undone_view['can_undo'] is False
    assert (
        undone_view['quantity_result']['values']['observed_total_gfa_m2']
        == initial_view['quantity_result']['values']['observed_total_gfa_m2']
    )


def test_x1_quantity_endpoint_calculates_statelessly():
    _, base_req = _base_source_and_request()
    plan = deepcopy(base_req['plan'])
    plan['total_units'] = 120
    plan['allocations'] = {'general_sale': 80, 'member_including_reserved': 30, 'rental': 10}
    plan['products'] = [
        {
            'type_id': '59A',
            'permit_type_id': '59A',
            'units': 80,
            'private_m2': '59.5',
            'common_m2': '20.5',
            'other_common_m2': '30.0',
            'supply_m2': '80.0',
            'contract_m2': '110.0',
            'allocation': 'general_sale',
        }
    ]
    plan['areas'].update({
        'legal_site_area_m2': '10000',
        'building_footprint_m2': '2500',
        'observed_total_gfa_m2': None,
        'observed_far_gfa_m2': '25000',
        'assumed_far_percent': None,
        'assumed_total_gfa_m2': None,
    })

    server = HTTPServer(('127.0.0.1', 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f'http://127.0.0.1:{server.server_port}'
        req = Request(
            f'{base}/api/x1/quantity',
            data=json.dumps({'plan': plan}).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        with urlopen(req) as res:
            body = json.loads(res.read().decode('utf-8'))
        assert body['values']['bcr_percent'] == '25.00'
        assert body['values']['mathematical_far_percent'].startswith('250')
        assert body['values']['observed_far_gfa_m2'] == '25000'
        assert str(body['values']['general_sale_units']) == '80'

        bad_req = Request(
            f'{base}/api/x1/quantity',
            data=json.dumps({'plan': {**plan, 'total_units': -5}}).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        with pytest.raises(HTTPError) as exc:
            urlopen(bad_req)
        assert exc.value.code == 422
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_r2_conflicting_notice_blocks_fallback_only_for_conflicted_field():
    source, request = _base_source_and_request()
    # Latest notices disagree on recorded_gross_floor_area_m2 (147240 vs 150000),
    # while earlier/unconflicted document still provides legal_site_area_m2.
    source['project_review']['regulatory_evidence'] = {
        'administrative_notices': {
            'status': 'conflicting',
            'selected_area_edition': None,
            'editions': [
                {
                    'document_id': 'doc-2025-a',
                    'source_sha256': 'a' * 64,
                    'reference_date': '2025-08-14',
                    'recorded_values': {
                        'recorded_gross_floor_area_m2': {'status': 'confirmed', 'values': ['147240.40']},
                    },
                },
                {
                    'document_id': 'doc-2025-b',
                    'source_sha256': 'b' * 64,
                    'reference_date': '2025-08-14',
                    'recorded_values': {
                        'recorded_gross_floor_area_m2': {'status': 'confirmed', 'values': ['150000.00']},
                    },
                },
            ],
        },
    }
    source['project_review']['observations'] = [
        {
            'document_id': 'doc-early-site',
            'kind': 'approved_plan',
            'verification': 'reviewed',
            'status': 'observed',
            'reference_date': '2023-05-01',
            'field': 'site_area_m2',
            'value': '33672.80',
            'unit': '㎡',
        },
        {
            'document_id': 'doc-2025-a',
            'kind': 'approved_plan',
            'verification': 'reviewed',
            'status': 'observed',
            'reference_date': '2025-08-14',
            'field': 'gross_floor_area_m2',
            'value': '147240.40',
            'unit': '㎡',
        },
    ]
    source['project_review']['spatial'] = [
        {
            'label': '총연면적',
            'field': 'gross_floor_area_m2',
            'value': '147240.40',
            'unit': '㎡',
            'version': 'doc-2025-a',
            'date': '2025-08-14',
            'url': 'https://example.com',
            'sha256': 'a' * 64,
            'applied': True,
            'status': 'observed',
        },
    ]

    initialized = initialize_development_plan(source, request)
    # Conflict blocks observed_total_gfa_m2 fallback, while non-conflicted earlier site_area_m2 stays usable
    assert initialized['plan']['areas'].get('observed_total_gfa_m2') is None
    assert initialized['plan']['areas'].get('legal_site_area_m2') == '33672.80'

    rec = recommend_for_session({'request': initialized, 'source': source, 'result': None})
    assert rec['inputs_used']['total_gfa_m2'] is None


def test_r3a_aggregate_general_sale_without_products_preserves_quantity_and_blocks_mock_revenue():
    _, base_req = _base_source_and_request()
    plan = deepcopy(base_req['plan'])
    plan['products'] = None
    plan['total_units'] = 983
    plan['allocations'] = {'general_sale': 576, 'member_including_reserved': 259, 'rental': 148}

    q = c1.calculate(plan)
    assert q['values']['general_sale_units'] == 576
    assert q['general_sale_coverage'] == 'aggregate'

    scenario = deepcopy(base_req['scenario'])
    scenario['price_rows'] = []
    mock = c1.mock_finance(q, scenario)
    assert mock['general_sale_revenue_krw'] is None


def test_r4a_incompatible_unit_rate_area_basis_is_not_substituted_to_total_gfa():
    source, request = _base_source_and_request()
    request['plan']['areas']['observed_total_gfa_m2'] = '100000'
    request['plan']['construction_basis'] = 'explicit'
    request['plan']['construction_basis_area_m2'] = None
    source['project_review']['observations'] = [
        {
            'document_id': 'doc-rate-incompat',
            'kind': 'initial_contract',
            'verification': 'reviewed',
            'field': 'construction_contract',
            'label': '공급면적 기준 단가',
            'value': '7000000',
            'unit': '원/평',
            'area_basis': 'supply_m2',
            'vat_basis': 'excluded',
            'reference_date': '2025-05-08',
            'source_url': 'https://example.com/rate',
        },
    ]

    fin_req = initialize_project_finance(source, request)
    assert fin_req['scenario']['construction_rate_krw_m2'] is not None
    assert fin_req['plan']['construction_basis'] == 'explicit'

    # Unknown basis preliminary estimate defaults to total_gfa_m2 with explicit assumption metadata
    source['project_review']['observations'][0].pop('area_basis')
    fin_prelim = initialize_project_finance(source, request)
    assert fin_prelim['plan']['construction_basis'] == 'total_gfa_m2'
    note_obj = json.loads(fin_prelim['budget']['base_evidence']['construction']['note'])
    assert note_obj['area_basis_assumption'] == 'preliminary_total_gfa'
