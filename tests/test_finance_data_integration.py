import sys
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain.finance.construction_benchmarks import (
    assess_direct_contract_cost,
    resolve_cost_assumption,
    select_best_construction_cost_evidence,
    select_direct_unit_rate_from_project,
)
from services.review_ui.atlas_catalog import legacy_edition
from services.review_ui.investment_projection import _assumptions, _loan_rows
from services.review_ui.project_review import build_project, initialize_project_finance, inspect_project
from services.review_ui.project_screening import project_screening
from services.source_geo.redevelopment_seed import normalize_published_sale_schedule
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
    if seed_source.get('published_sale_schedule') is not None:
        fields['published_sale_schedule'] = deepcopy(seed_source['published_sale_schedule'])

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

    # P4: compatible direct unit-rate auto-selects total_gfa_m2 with observed GFA preserved.
    assert req['plan']['construction_basis'] == 'total_gfa_m2'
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

    import json as _json
    note_meta = _json.loads(req['p33_construction_total']['note'])
    assert note_meta['classification'] == 'direct_contract_evidence'
    assert note_meta['source_classification'] == 'initial_consortium_total'
    assert note_meta['pricing_mode'] == 'initial_consortium_total'
    assert note_meta['document_id'] == '20251223800423'

    from services.review_ui.construction_benchmarks import build_cost_adoption_request, recommend_for_session
    from services.x1_consumer.sessions import SessionError
    rec = recommend_for_session({'source': source, 'request': req})
    assert rec['combined_classification'] == 'direct_contract_evidence'
    assert rec['cost']['classification'] == 'direct_contract_evidence'
    assert rec['cost']['source_classification'] == 'initial_consortium_total'
    assert rec['cost']['pricing_mode'] == 'initial_consortium_total'
    assert rec['cost']['evidence_status'] == 'derived'
    assert rec['cost']['total_construction_cost_krw'] == 616808000000
    assert rec['cost']['unit_rate_p50_krw_m2'] is None
    assert rec['cost']['document_id'] == '20251223800423'
    # Already evaluated direct contract evidence must not be reassessed as raw evidence.
    re_resolved = resolve_cost_assumption(
        province='서울특별시',
        project_type='redevelopment',
        households=770,
        direct_contract=rec['cost'],
    )
    assert re_resolved['classification'] == 'direct_contract_evidence'
    assert re_resolved['total_construction_cost_krw'] == 616808000000
    assert assess_direct_contract_cost(rec['cost'])['total_construction_cost_krw'] == 616808000000
    with pytest.raises(SessionError) as exc_info:
        build_cost_adoption_request(req, rec)
    assert exc_info.value.code == 'direct_contract_evidence_takes_precedence'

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
    # 1161 (Seoul Jung-gu) -> supported_benchmark P50 auto-adopted with total_gfa_m2 basis (P4)
    _, req_1161 = inspect_project(_catalog_id(1161))
    assert req_1161['scenario']['construction_rate_krw_m2'] == '2667401'
    assert req_1161['plan']['construction_basis'] == 'total_gfa_m2'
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


def test_f3_unit_rate_requires_structured_field_and_resolves_conflicts(monkeypatch):
    # 1. field=None observation with monetary unit must NOT be auto-adopted as direct unit rate
    project_untagged = {
        'observations': [
            {
                'field': None,
                'label': '참고 단가',
                'value': '7500000',
                'unit': '원/평',
                'reference_date': '2025-04-01',
                'source_url': 'https://example.org/untagged',
                'verification': 'reviewed',
                'kind': 'observed',
                'is_latest_valid': True,
            },
        ],
        'finance': [
            {
                'label': '참고 금융 행',
                'value': '7600000',
                'unit': '원/평',
                'date': '2025-04-02',
                'url': 'https://example.org/fin-untagged',
                'status': 'observed',
            },
        ],
    }
    assert select_direct_unit_rate_from_project(project_untagged) is None
    assert select_best_construction_cost_evidence(project_untagged)[:3] == (None, None, None)

    # Fallback to benchmark (1161) while preserving field=None observation as reference
    src_1161, req_1161_init = inspect_project(_catalog_id(1161))
    src_untagged = deepcopy(src_1161['response'])
    src_untagged['project_review']['observations'] = deepcopy(project_untagged['observations'])
    req_mock = initialize_project_finance(src_untagged, deepcopy(req_1161_init))
    assert src_untagged['project_review']['observations'][0]['value'] == '7500000'
    assert req_mock['construction_benchmark']['cost']['p50_krw_m2'] == 2667401
    assert req_mock['scenario']['construction_rate_krw_m2'] == '2667401'

    # 2. Conflicting historical contract total (2023-03) vs newer valid amendment unit rate (2024-10)
    conflict_project = {
        'observations': [
            {
                'field': 'construction_contract',
                'label': '기존 도급액',
                'value': '580000000000',
                'unit': '원',
                'edition': '2023-03-01',
                'reference_date': '2023-03-01',
                'source_url': 'https://example.org/old-contract',
                'verification': 'reviewed',
                'kind': 'initial_contract',
                'classification': 'disclosed_whole_contract',
                'is_latest_valid': True,
            },
            {
                'field': 'construction_cost_amendment',
                'label': '변경 공사비 단가',
                'value': '7130000',
                'unit': '원/평',
                'edition': '2024-10-30',
                'reference_date': '2024-10-30',
                'source_url': 'https://example.org/amendment-rate',
                'verification': 'reviewed',
                'kind': 'contract_amendment',
                'classification': 'amendment',
                'is_latest_valid': True,
            },
        ],
        'finance': [],
    }
    kind, chosen, direct_dur, _ = select_best_construction_cost_evidence(conflict_project)
    assert kind == 'unit_rate'
    assert chosen is not None and chosen['original_value'] == '7130000'
    assert chosen['converted_rate_krw_m2'] == '2156825'
    assert direct_dur is None

    # 3. Observations missing is_latest_valid must NOT fabricate is_latest_valid=True,
    #    and terminated/superseded/prior records are excluded.
    unverified_project = {
        'observations': [
            {
                'field': 'construction_contract',
                'label': '해지 도급',
                'value': '610000000000',
                'unit': '원',
                'edition': '2025-01-01',
                'reference_date': '2025-01-01',
                'source_url': 'https://example.org/terminated',
                'verification': 'reviewed',
                'classification': 'termination',
                'is_latest_valid': True,
            },
            {
                'field': 'construction_contract',
                'label': '만료 미표기 도급',
                'value': '620000000000',
                'unit': '원',
                'edition': '2025-02-01',
                'reference_date': '2025-02-01',
                'source_url': 'https://example.org/missing-latest',
                'verification': 'reviewed',
                'classification': 'disclosed_whole_contract',
            },
        ],
        'finance': [],
    }
    kind_u, chosen_u, _, unconfirmed_u = select_best_construction_cost_evidence(unverified_project)
    assert kind_u is None and chosen_u is None
    assert len(unconfirmed_u) == 0  # external contracts unconfirmed is separate; observations missing is_latest_valid excluded cleanly

    # 4. Ambiguous tied same-edition unit rate candidates are rejected safely
    tied_project = {
        'observations': [
            {
                'field': 'construction_cost_amendment',
                'label': '변경 단가 A',
                'value': '7100000',
                'unit': '원/평',
                'edition': '2025-03-01',
                'reference_date': '2025-03-01',
                'source_url': 'https://example.org/a',
                'verification': 'reviewed',
                'kind': 'contract_amendment',
                'classification': 'amendment',
                'is_latest_valid': True,
            },
            {
                'field': 'construction_cost_amendment',
                'label': '변경 단가 B',
                'value': '7300000',
                'unit': '원/평',
                'edition': '2025-03-01',
                'reference_date': '2025-03-01',
                'source_url': 'https://example.org/b',
                'verification': 'reviewed',
                'kind': 'contract_amendment',
                'classification': 'amendment',
                'is_latest_valid': True,
            },
        ],
        'finance': [],
    }
    assert select_direct_unit_rate_from_project(tied_project) is None
    assert select_best_construction_cost_evidence(tied_project)[:3] == (None, None, None)

    # 5. C4: Newer non-amendment rate without established supersession must NOT replace initial contract total
    non_superseding_project = {
        'observations': [
            {
                'field': 'construction_contract',
                'label': '최초 도급계약 총액',
                'value': '580000000000',
                'unit': '원',
                'edition': '2024-01-15',
                'reference_date': '2024-01-15',
                'source_url': 'https://example.org/contract-2024',
                'verification': 'reviewed',
                'kind': 'initial_contract',
                'classification': 'disclosed_whole_contract',
                'vat_basis': 'excluded',
                'is_latest_valid': True,
            },
            {
                'field': 'construction_contract',
                'label': '후속 단순 단가 관측',
                'value': '7800000',
                'unit': '원/평',
                'edition': '2025-02-01',
                'reference_date': '2025-02-01',
                'source_url': 'https://example.org/plain-rate-2025',
                'verification': 'reviewed',
                'kind': 'observed',
                'is_latest_valid': True,
                'supersedes': '2024-01-15',  # Unpropagated/hypothetical metadata must not bypass conflict fallback
            },
        ],
        'finance': [],
    }
    selected_non_sup = select_direct_unit_rate_from_project(non_superseding_project)
    assert selected_non_sup is not None and 'supersedes' not in selected_non_sup
    kind_c, chosen_c, _, unconfirmed_c = select_best_construction_cost_evidence(non_superseding_project)
    assert kind_c is None and chosen_c is None
    assert any(c.get('reason') == 'unresolved_total_unit_rate_conflict' for c in unconfirmed_c)

    # 6. D1: Amendment contract total uses source_classification while keeping evaluated classification='direct_contract_evidence'
    amendment_total_project = {
        'external_evidence': {
            'contracts': [
                {
                    'record_id': 'c-amend',
                    'receipt_no': '20250501000001',
                    'relationship': 'verified',
                    'status': 'disclosure_available',
                    'publication_date': '2025-05-01',
                    'observation': {
                        'is_latest_valid': True,
                        'classification': 'amendment',
                        'total_amount_krw': 650000000000,
                        'vat_basis': 'excluded',
                        'contract_date': '2025-05-01',
                        'public_disclosure_url': 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20250501000001',
                    },
                },
            ],
        },
        'observations': [
            {
                'field': 'construction_contract',
                'label': '기존 단가',
                'value': '7000000',
                'unit': '원/평',
                'edition': '2024-01-15',
                'reference_date': '2024-01-15',
                'source_url': 'https://example.org/old-rate',
                'verification': 'reviewed',
                'kind': 'initial_contract',
                'is_latest_valid': True,
            },
        ],
        'finance': [],
    }
    kind_a, chosen_a, _, _ = select_best_construction_cost_evidence(amendment_total_project)
    assert kind_a == 'total'
    assert chosen_a is not None
    assert chosen_a['classification'] == 'direct_contract_evidence'
    assert chosen_a['source_classification'] == 'amendment'
    assert chosen_a['total_construction_cost_krw'] == 650000000000

    # Consistent C4 path: Gocheok 4 initial adoption & recommend_for_session agree on direct unit rate
    from services.review_ui.construction_benchmarks import recommend_for_session
    cid_806 = _with_mock_db_project(monkeypatch, _catalog_id(806))
    src_806, req_806 = inspect_project(cid_806)
    rec_806 = recommend_for_session({'source': src_806['response'], 'request': req_806})
    assert req_806['scenario']['construction_rate_krw_m2'] == '2156825'
    assert rec_806['cost']['classification'] == 'direct_contract_evidence'
    assert rec_806['cost']['unit_rate_p50_krw_m2'] == 2156825.0


def test_f5_payment_assumption_persists_through_session_and_clears_on_manual_edit():
    src_resp, init_req = inspect_project(_catalog_id(1161))
    source = src_resp['response']
    pip = build_project(source, init_req)

    periods = ['2026-01', '2026-02', '2026-03', '2026-04']
    req = deepcopy(pip.view()['request'])
    req['plan']['construction_basis'] = 'total_gfa_m2'
    req['plan']['construction_basis_area_m2'] = None
    req['scenario']['periods'] = periods
    req['scenario']['receipt_weights'] = [None] * 4
    req['scenario']['payment_weights'] = ['0.177100', '0.322900', '0.322900', '0.177100']
    req['finance']['schedule'] = [{
        'month': m,
        'fees_paid': {'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': '2026-11-05', 'note': 'u'},
        'interest_paid': {'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': '2026-11-05', 'note': 'u'},
    } for m in periods]
    req['project_schedule'] = {
        'construction_start': '2026-01',
        'construction_end': '2026-04',
        'sale_start': None,
        'payments': None,
    }
    req['construction_benchmark'] = {
        **(req.get('construction_benchmark') or {}),
        'payment_assumption': {
            'classification': 'simulation_assumption',
            'pattern': 'mid_concentrated',
            'construction_start': '2026-01',
            'construction_end': '2026-04',
            'total_bps': 10000,
        },
    }
    sync_construction_semantic_scope(req, includes_finance=False, preserve_includes_finance=True)

    pip.edit(pip.view()['revision'], req)
    v1 = pip.view()
    assert v1['request']['construction_benchmark']['payment_assumption']['pattern'] == 'mid_concentrated'
    assert v1['request']['scenario']['receipt_weights'] == [None] * 4

    calc_view = _calc(pip, source)
    assert calc_view['calculation_state'] == 'current'
    assert calc_view['request']['construction_benchmark']['payment_assumption']['classification'] == 'simulation_assumption'
    # Receipt weights are still blank -> monthly cash flow remains unavailable cleanly
    assert calc_view['result']['periods'] is None

    # Restoring request into a fresh pipeline preserves payment_assumption
    pip2 = build_project(source, init_req)
    pip2.edit(pip2.view()['revision'], calc_view['request'])
    restored = pip2.view()
    assert restored['request']['construction_benchmark']['payment_assumption']['pattern'] == 'mid_concentrated'

    # Clearing payment_assumption (as Frontend does on manual payment weight edits) removes it cleanly
    manual_req = deepcopy(restored['request'])
    manual_req['scenario']['payment_weights'] = ['0.250000', '0.250000', '0.250000', '0.250000']
    manual_req['construction_benchmark'].pop('payment_assumption', None)
    pip2.edit(restored['revision'], manual_req)
    assert 'payment_assumption' not in pip2.view()['request']['construction_benchmark']

    # C5: Even if caller leaves stale payment_assumption in payload after altering weights or dates, session strips it
    stale_weights_req = deepcopy(restored['request'])
    stale_weights_req['scenario']['payment_weights'] = ['0.250000', '0.250000', '0.250000', '0.250000']
    pip2.edit(pip2.view()['revision'], stale_weights_req)
    assert 'payment_assumption' not in pip2.view()['request'].get('construction_benchmark', {})

    stale_dates_req = deepcopy(restored['request'])
    stale_dates_req['project_schedule']['construction_end'] = '2026-03'
    pip2.edit(pip2.view()['revision'], stale_dates_req)
    assert 'payment_assumption' not in pip2.view()['request'].get('construction_benchmark', {})


def test_f6_normalized_published_sale_schedule_without_hardcoded_project_rules():
    # Incomplete notice stays published_partial with NO fabricated default ratios or dates
    incomplete = normalize_published_sale_schedule(
        {
            'reference_date': '2026-05-01',
            'sale_start': '2026-06',
            'deposit_first': {'scheduled_date': '2026-06-15'},
            'deposit_second': {'rate_of_unit_price': 0.1},
            'balance': {'due_rule': '입주지정일', 'rate_of_unit_price': None},
        },
        source_ref='https://example.org/notice',
    )
    assert incomplete is not None
    assert incomplete['status'] == 'published_partial'
    assert incomplete['actual_receipts_verified'] is False
    assert [e['kind'] for e in incomplete['entries']] == ['deposit', 'balance']
    assert incomplete['entries'][0]['bps'] == 1000
    assert incomplete['entries'][1]['bps'] is None
    assert incomplete['entries'][1]['status'] == 'unconfirmed'

    # No file reads or project-specific dataset/hash logic inside project_review.py
    import services.review_ui.project_review as pr_mod
    assert not hasattr(pr_mod, 'NOTICE_HASH')
    pr_source = Path(pr_mod.__file__).read_text(encoding='utf-8')
    assert 'gocheok4_initial_sale_dataset' not in pr_source

    # Any project (e.g., 1161) connects a complete normalized published_sale_schedule generically
    src_resp, req_init = inspect_project(_catalog_id(1161))
    source = deepcopy(src_resp['response'])
    req = deepcopy(req_init)
    periods = ['2026-06', '2026-07', '2026-08']
    req['scenario']['periods'] = periods
    req['scenario']['receipt_weights'] = [None] * 3
    req['scenario']['payment_weights'] = [None] * 3
    req['finance']['schedule'] = [{
        'month': m,
        'fees_paid': {'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': '2026-11-05', 'note': 'u'},
        'interest_paid': {'value': None, 'status': 'unknown', 'unit': 'KRW', 'as_of': '2026-11-05', 'note': 'u'},
    } for m in periods]
    complete = normalize_published_sale_schedule(
        {
            'reference_date': '2026-06-01',
            'sale_start': '2026-06',
            'deposit_first': {'scheduled_date': '2026-06-15'},
            'deposit_second': {'rate_of_unit_price': 0.2},
            'balance': {'scheduled_date': '2026-08-20', 'rate_of_unit_price': 0.8},
        },
        source_ref='https://example.org/generic-notice',
    )
    assert complete['status'] == 'published'
    source['project_review']['published_sale_schedule'] = complete
    connected = initialize_project_finance(source, req)
    assert connected['project_schedule']['sale_start'] == '2026-06'
    assert general_sale_weights(connected) == ['0.2000', '0.0000', '0.8000']
