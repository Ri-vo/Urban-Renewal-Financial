"""Focused #426 -> #410 regressions using retained ordinance and real C1."""
from copy import deepcopy
from unittest.mock import patch

import pytest

from domain.quantity import c1_engine
from services.ax.preliminary import apply_legal_constraints, finalize_legal_constraints, fill_supply
from services.data_adapter.service import digest
from services.review_ui import legal_retrieval as legal
from services.review_ui.project_regulatory import regulatory_binding


def source(status='spatial_reference', coverage='full', labels=('제2종일반주거지역',),
           observed='2026-12-01T00:00:00+00:00'):
    project = dict(catalog_id='catalog:edition:1', catalog_context=dict(project_type='재건축'),
                   basic_information=dict(fields={'시도': '서울특별시'}))
    result = dict(source_version='source-v1', snapshot_id='snapshot-v1',
                  records=[dict(site_id='site-1', version='site-v1')], project_review=project)
    evidence = dict(jurisdiction=dict(status='confirmed', province='서울특별시'),
                    planning=[dict(layer='LT_C_UQ111', status=status, coverage=coverage,
                                   dataset_edition='planning-v1', observed_at=observed,
                                   scope='reference_parcel', references=[dict(pnu='fixture')],
                                   project_coverage='partial',
                                   matches=[dict(label=label, provider_id=str(i))
                                            for i, label in enumerate(labels)])])
    project['regulatory_evidence'] = dict(evidence, binding=dict(
        regulatory_binding(result), evidence_digest=digest(evidence)))
    return result


def retrieve(project):
    with patch.object(legal, 'database_mode', return_value=False), \
         patch.object(legal, '_xml_rows', return_value=[]):
        return legal.retrieve(project, site_id='site-1', reference_date='2026-12-11',
                              review_topics=['development_scale', 'housing_mix'])


def plan():
    return dict(site_id='site-1', plan_id='plan-1', version=1, source_version='source-v1',
                reference_date='2026-12-11', area_unit='m2', scope='general_sale_notice',
                evidence_status='unknown', evidence_ids=['fixture'], products=None,
                total_units=30, allocations=dict(general_sale=25, rental=None, member_including_reserved=None),
                areas=dict(legal_site_area_m2='1000', above_grade_excluded_m2='0', below_grade_gfa_m2='500'),
                area_partition='unknown', construction_basis='total_gfa_m2')


def test_retained_ordinance_consumed_by_c1_without_legal_activation():
    result = retrieve(source())
    constraints = result['legal_constraints']
    assert {c['metric']: c['value'] for c in constraints['constraints']} == {
        'bcr_percent': '60', 'far_percent': '200'}
    assert result['evidence'] and result['current_legal_threshold'] is None
    assert not result['activation_enabled']
    assert all(c['applicability'] == 'conditional' and c['denominator'] == 'legal_site_area_m2'
               and c['evidence']['version_id'] == '2149501' for c in constraints['constraints'])
    original = plan()
    request = dict(plan=deepcopy(original))
    rows = apply_legal_constraints(request, result, {'development_scale'}, {}, [])
    q = c1_engine.calculate(request['plan'])
    finalize_legal_constraints(rows, q)
    assert q['values']['far_counted_gfa_m2'] == 2000
    assert q['values']['building_footprint_m2'] == 600
    assert q['values']['total_gfa_m2'] == 2500
    assert q['values']['construction_basis_area_m2'] == 2500
    assert all(row['status'] == 'applied_conditional' for row in rows)
    assert q['legal_status'] == 'needs_expert'
    assert original['areas'].get('assumed_far_percent') is None


@pytest.mark.parametrize('project, reason', [
    (source(status='partial', coverage='partial'), 'zoning_partial_coverage'),
    (source(status='no_match', labels=()), 'zoning_verified_absence'),
    (source(status='missing', coverage='unknown', labels=()), 'zoning_missing_evidence'),
    (source(labels=('제2종일반주거지역', '제3종일반주거지역')), 'mixed_or_unsupported_reference_zoning'),
    (source(observed='2026-12-12T00:00:00+00:00'), 'zoning_date_unverified_or_after_reference_date'),
])
def test_no_unverified_zoning_promoted(project, reason):
    result = retrieve(project)
    assert result['evidence']
    assert not result['legal_constraints']['constraints']
    assert any(m['reason'] == reason for m in result['legal_constraints']['missing'])


def test_fixed_and_observed_ratio_preserved():
    result = retrieve(source())
    p = plan()
    p['evidence_status'] = 'assumed'
    p['areas']['assumed_far_percent'] = '300'
    req = dict(plan=p)
    rows = apply_legal_constraints(req, result, {'development_scale'}, {}, ['assumed_far_percent'])
    finalize_legal_constraints(rows, c1_engine.calculate(req['plan']))
    far = next(r for r in rows if r['constraint']['metric'] == 'far_percent')
    assert far['fixed_or_requested'] and far['final_check'] == 'above_conditional_limit'
    assert req['plan']['areas']['assumed_far_percent'] == '300'
    p = plan()
    p['areas']['observed_far_gfa_m2'] = '2700'
    req = dict(plan=p)
    rows = apply_legal_constraints(req, result, {'development_scale'}, {}, [])
    assert req['plan']['areas']['observed_far_gfa_m2'] == '2700'
    assert next(r for r in rows if r['constraint']['metric'] == 'far_percent')['status'] == 'conditional_limit_conflict'


def test_known_product_supply_above_conditional_cap_is_not_adopted():
    result = retrieve(source())
    p = plan()
    p['products'] = [dict(type_id='84', permit_type_id='84', allocation='general_sale',
                          units=25, private_m2='84', supply_m2='100')]
    req = dict(plan=p)
    rows = apply_legal_constraints(req, result, {'development_scale'}, {'housing_units': {'84': 25}}, [])
    finalize_legal_constraints(rows, c1_engine.calculate(req['plan']))
    far = next(r for r in rows if r['constraint']['metric'] == 'far_percent')
    assert far['fixed_or_requested'] and far['final_check'] == 'above_conditional_limit'
    assert req['plan']['areas'].get('assumed_far_percent') is None
    assert req['plan']['products'][0]['units'] == 25


def test_fill_supply_reuses_c1_bound_and_keeps_partial_result():
    req = dict(plan=plan(), scenario=dict(price_rows=None))
    apply_legal_constraints(req, retrieve(source()), {'development_scale'}, {}, [])
    market = dict(reviewed_supply=dict(prototypes=[dict(
        public_sale_units=25, models=[dict(key=['84'], exclusive_m2='84', supply_m2='100',
                                           general_units=25, special_units=0, max_advertised_price_krw=100000000)],
        source=dict(edition='fixture', reference_date='2026-12-11'))]))
    assert fill_supply(req, market, []) is None
    assert req['plan']['products'] is None
    assert c1_engine.calculate(req['plan'])['values']['far_counted_gfa_m2'] == 2000


def test_published_plan_ratio_precedes_ordinary_reference():
    p = plan()
    req = dict(plan=p)
    official = dict(published_percent='270', definition='far_counted_floor_area_over_site_area',
                    evidence=dict(document_id='notice', edition='2025', source_sha256='a' * 64),
                    arithmetic=dict(legal_site_area='1000', scope='documented-site-scope',
                                    arithmetic_status='unresolved'))
    with patch('services.ax.preliminary._published_scale_references',
               return_value={'far_percent': official}):
        rows = apply_legal_constraints(req, retrieve(source()), {'development_scale'}, {}, [])
    q = c1_engine.calculate(req['plan'])
    finalize_legal_constraints(rows, q)
    far = next(row for row in rows if row['constraint']['metric'] == 'far_percent')
    assert q['values']['mathematical_far_percent'] == 270
    assert far['status'] == 'applied_published_reference'
    assert far['final_check'] == 'matches_published_plan_above_general_reference'


def test_newer_known_ordinance_blocks_old_numeric_reference():
    # Existing retained source is the 2026-07-13 edition. A newer eligible
    # registered edition unavailable to the retrieval path must not be ignored.
    pins = dict(legal.APPROVED_FULL_PACKETS)
    pins[('L14', '9999999', '2026-12-01')] = ('unavailable.json', 'a' * 64)
    with patch.object(legal, 'APPROVED_FULL_PACKETS', pins):
        result = retrieve(source())
    assert result['evidence']
    assert not result['legal_constraints']['constraints']
    assert any(row['reason'] == 'latest_registered_ordinance_edition_unavailable'
               for row in result['legal_constraints']['missing'])
