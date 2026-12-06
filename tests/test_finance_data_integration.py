import sys
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.review_ui.atlas_catalog import legacy_edition
from services.review_ui.investment_projection import _assumptions, _loan_rows
from services.review_ui.project_review import build_project, initialize_project_finance, inspect_project
from services.review_ui.project_screening import project_screening
from services.x1_consumer.finance_input import sync_construction_semantic_scope
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.project_schedule import general_sale_weights
from tests.test_project_review_field_keys import MAIN_SNAPSHOTS


def _catalog_id(num: int) -> str:
    edition, _ = legacy_edition()
    return f'{edition}:{num}'


def _calc(pip: Pipeline, source: dict):
    view = pip.view()
    if pip.screening_input is None:
        req = view['request']
        site = source['records'][0]
        payload, service = project_screening(source, req['plan'])
        pip.screening_service = service
        pip.attach_screening(view['revision'], payload, 'SC-03', dict(
            source_site_id=site['site_id'], source_site_version=site['version'], source_snapshot=source['snapshot_id'],
            plan_site_id=req['plan']['site_id'], plan_version=req['plan']['version'],
            screening_site_id=site['site_id'], screening_site_version=site['version'],
            screening_plan_version=payload['plan_version'],
            basis='Recorded project, legal rules inactive and parcel membership unverified.',
        ))
    ticket = pip.begin()
    assert pip.accept(Pipeline.execute(ticket, pip.screening_service))
    return pip.view()


def _with_mock_db_project(monkeypatch, catalog_id: str, extra_observations=None, extra_finance=None):
    from services.source_geo.redevelopment_seed import REVIEWED_SEEDS, reviewed_seed
    import services.review_ui.project_review as pr_mod
    import services.review_ui.atlas_catalog as atlas_mod

    seed_row, seed_site, seed_source, seed_request, seed_spatial, seed_finance = reviewed_seed(catalog_id)
    catalog_row = atlas_mod.lookup(catalog_id)
    num = int(catalog_id.rsplit(':', 1)[1])
    review_key, _, _, _, official_id = REVIEWED_SEEDS[catalog_id]

    observations = list(extra_observations or [])
    finance_rows = list(extra_finance if extra_finance is not None else seed_finance)
    fields = {
        'site': seed_site,
        'request': deepcopy(seed_request),
        'spatial': list(seed_spatial),
        'finance': finance_rows,
        'development_plan_inputs': None,
    }
    if seed_source.get('legal_notice_evidence') is not None:
        fields['legal_notice_evidence'] = deepcopy(seed_source['legal_notice_evidence'])

    evidence = {
        'binding': {
            'catalog_id': catalog_id,
            'review_key': review_key,
            'site_id': seed_site['site_id'],
            'official_project_id': official_id,
            'catalog_raw_digest': 'digest',
            'evidence_snapshot': 'ev-snap',
        },
        'fields': fields,
        'observations': observations,
        'notices': [],
        'identity_conflict': False,
    }

    monkeypatch.setattr(pr_mod, 'database_mode', lambda: True)
    monkeypatch.setattr(pr_mod, 'project_evidence', lambda cid: (catalog_row, evidence))
    return catalog_id


def test_gocheok_806_auto_initializes_unit_rate_schedule_and_preserves_prior_and_snapshot(monkeypatch):
    cid = _catalog_id(806)
    gocheok_obs = [
        {
            'field': 'construction_contract',
            'label': '기존 공사비',
            'value': '6940000',
            'unit': '원/평',
            'document_id': '32086338/F0000107999160',
            'edition': '32086338/F0000107999160',
            'reference_date': '2023-03-01',
            'source_url': 'https://opengov.seoul.go.kr/og/com/download.php?nid=32086338&rid=F0000107999160',
            'verification': 'reviewed',
            'kind': 'initial_contract',
            'classification': 'prior',
            'is_latest_valid': False,
        },
        {
            'field': 'construction_cost_amendment',
            'label': '변경 공사비',
            'value': '7130000',
            'unit': '원/평',
            'document_id': '32086338/F0000107999160',
            'edition': '32086338/F0000107999160',
            'reference_date': '2024-10-30',
            'source_url': 'https://opengov.seoul.go.kr/og/com/download.php?nid=32086338&rid=F0000107999160',
            'verification': 'reviewed',
            'kind': 'contract_amendment',
            'classification': 'amendment',
            'is_latest_valid': True,
        },
    ]
    _with_mock_db_project(monkeypatch, cid, extra_observations=gocheok_obs)

    reply, req = inspect_project(cid)
    source = reply['response']
    project = source['project_review']

    # Snapshot is independent of post-snapshot finance initialization and published schedule enrichment.
    assert len(source['snapshot_id']) == 64

    # Direct unit rate adopted (7,130,000 * 0.3025 = 2,156,825 KRW/m2), VAT & finance not fabricated.
    assert req.get('p33_construction_total') is None
    assert req['scenario']['construction_rate_krw_m2'] == '2156825'
    ev = req['budget']['base_evidence']['construction']
    assert ev['status'] == 'observed'
    assert ev['vat_basis'] == 'unknown'
    assert req['semantic_scope']['cost_finance']['construction']['includes_finance'] is None

    # Basis area stays explicit/unconfirmed with observed GFA preserved as candidate.
    assert req['plan']['construction_basis'] == 'explicit'
    assert req['plan']['construction_basis_area_m2'] is None
    assert req['plan']['areas']['observed_total_gfa_m2'] == '147240.4031'

    # Supported duration benchmark initialized without fabricating start month.
    dur = (req.get('construction_benchmark') or {}).get('duration')
    assert dur is not None
    assert dur['classification'] == 'supported_benchmark'
    assert dur['adopted_months'] > 0
    assert dur['construction_start'] is None
    assert dur['construction_end'] is None

    # Published sale payment rules attached without fabricating contract/occupancy dates.
    pub = project.get('published_sale_schedule')
    assert pub is not None
    assert pub['status'] == 'published_partial'
    assert pub['actual_receipts_verified'] is False
    assert pub['expected_occupancy_month'] == '2028-08'
    assert sum(e['bps'] for e in pub['entries']) == 10_000
    assert len([e for e in pub['entries'] if e['kind'] == 'installment' and e['month']]) == 6
    assert req.get('project_schedule') is None

    # Prior observation kept in project reference evidence.
    assert any(o.get('classification') == 'prior' for o in project['observations'])

    # Execute Pipeline calculation: initial is revenue-only partial; after user confirms GFA + VAT + finance=False, C computes.
    pip = build_project(source, req)
    v1 = _calc(pip, source)
    assert v1['result']['scoped_metrics']['revenue'] == 584993500000
    assert 'cost_before_finance' not in v1['result']['scoped_metrics']

    confirmed = deepcopy(req)
    confirmed['plan']['construction_basis'] = 'total_gfa_m2'
    confirmed['plan']['construction_basis_area_m2'] = None
    confirmed['budget']['base_evidence']['construction']['vat_basis'] = 'excluded'
    sync_construction_semantic_scope(confirmed, includes_finance=False, preserve_includes_finance=False)
    pip.edit(v1['revision'], confirmed)
    v2 = _calc(pip, source)
    expected_c = int(Decimal('147240.4031') * Decimal('2156825'))
    assert v2['result']['scoped_metrics']['revenue'] == 584993500000
    assert v2['result']['scoped_metrics']['cost_before_finance'] == expected_c
    assert v2['result']['scoped_metrics']['scoped_margin_before_finance'] == 584993500000 - expected_c
    assert v2['request']['construction_benchmark']['duration']['adopted_months'] == dur['adopted_months']
    sections = _assumptions(v2['request'], v2['result'], _loan_rows(v2['request']['finance']))
    duration_rows = [row for sec in sections for row in sec['rows'] if row and row[0] == '공사기간 벤치마크']
    assert duration_rows
    assert f"{dur['adopted_months']}개월 (착공 월 미입력)" in duration_rows[0][2]


def test_sindang_1185_adopts_derived_consortium_total_and_contract_duration(monkeypatch):
    cid = _catalog_id(1185)
    sindang_obs = [
        {
            'field': 'construction_contract',
            'label': '컨소시엄 공사계약액 · 부가세 별도',
            'value': 616808000000,
            'unit': '원',
            'document_id': '20251223800423',
            'edition': 'GS 51% 및 HDC 49% 최초 공시 합계',
            'reference_date': '2025-12-23',
            'source_url': 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423',
            'verification': 'derived',
            'kind': 'derived',
            'classification': 'initial_consortium_total',
            'vat_basis': 'excluded',
        },
    ]
    _with_mock_db_project(monkeypatch, cid, extra_observations=sindang_obs)

    reply, req = inspect_project(cid)
    source = reply['response']

    assert len(source['snapshot_id']) == 64
    assert req['scenario']['construction_rate_krw_m2'] is None
    assert req['p33_construction_total']['value'] == 616808000000
    assert req['p33_construction_total']['status'] == 'derived'
    assert req['budget']['base_evidence']['construction']['vat_basis'] == 'excluded'
    assert req['semantic_scope']['cost_finance']['construction']['includes_finance'] is None

    dur = req['construction_benchmark']['duration']
    assert dur['classification'] == 'direct_contract_evidence'
    assert dur['adopted_months'] == 42
    assert dur['construction_start'] is None

    # Confirming includes_finance=False keeps duration benchmark metadata and renders Excel export without None~None.
    pip = build_project(source, req)
    edited = deepcopy(req)
    sync_construction_semantic_scope(edited, includes_finance=False, preserve_includes_finance=False)
    pip.edit(pip.view()['revision'], edited)
    v = pip.view()
    assert v['request']['construction_benchmark']['duration']['adopted_months'] == 42

    export_req = deepcopy(v['request'])
    export_req['plan']['products'] = []
    export_req['scenario']['price_rows'] = []
    sections = _assumptions(export_req, {}, _loan_rows(export_req['finance']))
    duration_rows = [row for sec in sections for row in sec['rows'] if row and row[0] == '공사기간 벤치마크']
    assert duration_rows
    assert '42개월 (착공 월 미입력)' in duration_rows[0][2]


def test_ordinary_projects_benchmark_gate_and_session_edit_rules():
    # 1161 (Seoul Jung-gu) -> supported_benchmark P50 auto-adopted
    _, req_1161 = inspect_project(_catalog_id(1161))
    assert req_1161['scenario']['construction_rate_krw_m2'] == '2667401'
    assert req_1161['plan']['construction_basis'] == 'explicit'
    assert req_1161['plan']['construction_basis_area_m2'] is None
    assert req_1161['construction_benchmark']['cost']['classification'] == 'supported_benchmark'
    assert req_1161['construction_benchmark']['duration']['adopted_months'] == 33

    # 1566 (reference_only) & 1481 (insufficient_data) -> NOT auto-adopted
    for num in (1566, 1481):
        _, req = inspect_project(_catalog_id(num))
        assert req['scenario']['construction_rate_krw_m2'] is None
        assert req.get('p33_construction_total') is None
        assert req['budget']['base_evidence']['construction']['status'] == 'unknown'
        assert not (req.get('construction_benchmark') or {}).get('duration')

    # Check session.py preserves cost benchmark when confirming total_gfa_m2 and duration benchmark on matching span.
    src_1161, req_1161 = inspect_project(_catalog_id(1161))
    source = src_1161['response']
    pip = build_project(source, req_1161)

    confirmed = deepcopy(req_1161)
    confirmed['plan']['construction_basis'] = 'total_gfa_m2'
    confirmed['plan']['construction_basis_area_m2'] = None
    periods_33 = [f'{2026 + (5 + i) // 12}-{(5 + i) % 12 + 1:02d}' for i in range(33)]
    confirmed['scenario']['periods'] = periods_33
    confirmed['scenario']['receipt_weights'] = [None] * 33
    confirmed['scenario']['payment_weights'] = [None] * 33
    confirmed['finance']['schedule'] = [{
        'month': m,
        'fees_paid': {'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': '2026-11-05', 'note': 'u'},
        'interest_paid': {'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': '2026-11-05', 'note': 'u'},
    } for m in periods_33]
    confirmed['project_schedule'] = {
        'construction_start': periods_33[0],
        'construction_end': periods_33[-1],
        'sale_start': None,
        'payments': None,
    }
    sync_construction_semantic_scope(confirmed, includes_finance=False, preserve_includes_finance=True)
    pip.edit(pip.view()['revision'], confirmed)
    view = pip.view()
    assert view['request']['construction_benchmark']['cost']['p50_krw_m2'] == 2667401
    assert view['request']['construction_benchmark']['duration']['adopted_months'] == 33
    assert view['request']['construction_benchmark']['duration']['construction_start'] == periods_33[0]

    # Changing span away from 33m clears duration benchmark metadata cleanly.
    mismatched = deepcopy(view['request'])
    mismatched['project_schedule']['construction_end'] = periods_33[-2]
    pip.edit(view['revision'], mismatched)
    view2 = pip.view()
    assert 'duration' not in (view2['request'].get('construction_benchmark') or {})


def test_priority_preserves_existing_user_input_and_connects_complete_published_schedule():
    src_1161, req_1161 = inspect_project(_catalog_id(1161))
    source = deepcopy(src_1161['response'])
    user_req = deepcopy(req_1161)
    user_req['scenario']['construction_rate_krw_m2'] = '3100000'
    user_req['budget']['base_evidence']['construction'] = {
        'status': 'assumed',
        'source_ref': 'user-input-construction',
        'as_of': '2026-11-05',
        'vat_basis': 'excluded',
        'note': 'custom user rate',
    }
    sync_construction_semantic_scope(user_req, includes_finance=False, preserve_includes_finance=False)

    # Inject a complete horizon-compatible published general-sale schedule
    periods = ['2026-01', '2026-02', '2026-03', '2026-04']
    user_req['scenario']['periods'] = periods
    user_req['scenario']['receipt_weights'] = None
    user_req['scenario']['payment_weights'] = [None] * 4
    user_req['finance']['schedule'] = [{
        'month': m,
        'fees_paid': {'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': '2026-11-05', 'note': 'u'},
        'interest_paid': {'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': '2026-11-05', 'note': 'u'},
    } for m in periods]
    user_req['project_schedule'] = None
    source['project_review']['published_sale_schedule'] = {
        'source_ref': 'notice-complete',
        'reference_date': '2026-01-05',
        'sale_start': '2026-01',
        'status': 'published',
        'actual_receipts_verified': False,
        'entries': [
            {'kind': 'deposit', 'month': '2026-01', 'bps': 1000},
            {'kind': 'installment', 'month': '2026-02', 'bps': 6000},
            {'kind': 'balance', 'month': '2026-04', 'bps': 3000},
        ],
    }

    res = initialize_project_finance(source, user_req)
    # Priority 1: User rate MUST NOT be overwritten
    assert res['scenario']['construction_rate_krw_m2'] == '3100000'
    assert res['budget']['base_evidence']['construction']['source_ref'] == 'user-input-construction'
    # Complete schedule connected cleanly
    assert res['project_schedule']['sale_start'] == '2026-01'
    assert general_sale_weights(res) == ['0.1000', '0.6000', '0.0000', '0.3000']
