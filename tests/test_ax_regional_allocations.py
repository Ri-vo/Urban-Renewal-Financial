"""Focused #410 catalog household approximation regressions."""
from contextlib import nullcontext
from copy import deepcopy
from unittest.mock import patch

import pytest

from services.ax import preliminary
from services.ax.expected_development import reference_ratios
from services.review_ui import project_review


def regional_row(kind='공동주택재건축', existing=600, rental=100, expected_report=False):
    catalog_id = project_review.SOURCE_ID + ':fixture:1'
    record = dict(
        record_id='fixture-1',
        source=dict(source_name='seoul-20260630.xlsx', edition='fixture',
                    reference_date='2026-06-30', source_url='https://example.test/source'),
        fields=dict(households=dict(status='observed', unit='households',
                                    semantic='planned_supply_total', value=1000,
                                    source_column=24),
                    far_percent=dict(status='unknown')),
        raw_source={'9': {'value': kind}, '11': {'value': existing}, '26': {'value': rental}},
    )
    source = dict(project_review=dict(catalog_id=catalog_id,
                                      regional_evidence=dict(record, catalog_id=catalog_id)))
    selected = dict(canonical_catalog_id=catalog_id, record=record)
    with patch.object(project_review, 'database_mode', return_value=True), \
         patch.object(project_review, 'connection', return_value=nullcontext(None)), \
         patch.object(project_review, 'read_regional_evidence', return_value=selected):
        return project_review.regional_planned_allocations(source, include_redevelopment_proxy=expected_report)


def request():
    return dict(plan=dict(site_id='site-1', plan_id='plan-1', version=1,
                          source_version='fixture', reference_date='2026-06-30',
                          area_unit='m2', scope='general_sale_notice',
                          evidence_status='unknown', evidence_ids=['fixture'],
                          products=None, total_units=1000,
                          allocations=dict(general_sale=None, rental=None, member_including_reserved=None),
                          areas={}, area_partition='unknown', construction_basis='total_gfa_m2'))


def fill(req, data, intent=None):
    with patch.object(preliminary, 'regional_planned_allocations', return_value=data):
        return preliminary.fill_regional_allocations({}, req, intent or {})


@pytest.mark.parametrize('rental,expected', [(100, 300), (0, 400)])
def test_apartment_proxy_with_explicit_rental(rental, expected):
    req = request()
    data = regional_row(rental=rental)
    result = fill(req, data)
    assert result['basis'] == 'same_row_existing_household_proxy_residual'
    assert req['plan']['allocations'] == dict(general_sale=expected, rental=rental,
                                             member_including_reserved=600)
    assert req['plan']['evidence_status'] == 'assumed'
    assert data['existing_households_evidence_id'] in req['plan']['evidence_ids']


@pytest.mark.parametrize('kind,existing,rental', [
    ('재개발', 600, 100), ('단독주택재건축', 600, 100),
    ('재건축', 600, 100), ('공동주택재건축', None, 100),
    ('공동주택재건축', 0, 100), ('공동주택재건축', 600, None),
    ('공동주택재건축', 950, 100),
])
def test_ineligible_proxy_remains_unallocated(kind, existing, rental):
    req = request()
    fill(req, regional_row(kind, existing, rental))
    assert req['plan']['allocations']['general_sale'] is None
    assert req['plan']['allocations']['member_including_reserved'] is None


def test_official_and_fixed_conditions_take_precedence():
    data = regional_row()
    req = request()
    req['plan']['allocations']['member_including_reserved'] = 500
    result = fill(req, data)
    assert result['basis'] == 'same_row_plan_allocation_residual'
    assert req['plan']['allocations']['general_sale'] == 400
    req = request()
    req['plan']['allocations']['general_sale'] = 250
    before = deepcopy(req)
    assert fill(req, data) is None
    assert req == before
    req = request()
    before = deepcopy(req)
    assert fill(req, data, dict(fixed=['general_sale'])) is None
    assert req == before


def test_expected_report_redevelopment_proxy_and_different_reference_date():
    req = request()
    req['plan']['reference_date'] = '2026-10-31'
    req['plan']['evidence_status'] = 'assumed'
    data = regional_row('재개발', expected_report=True)
    with patch.object(preliminary, 'regional_planned_allocations', return_value=data) as lookup:
        result = preliminary.fill_regional_allocations({}, req, {}, expected_report=True)
    lookup.assert_called_once_with({}, include_redevelopment_proxy=True, allow_linked=True)
    assert result['source']['reference_date'] == '2026-06-30'
    assert req['plan']['allocations']['general_sale'] == 300
    assert req['plan']['reference_date'] == '2026-10-31'


def test_expected_far_uses_verified_linked_regional_record():
    canonical_id = 'national:fixture:1'
    regional_id = project_review.SOURCE_ID + ':fixture:1'
    record = dict(record_id='fixture-1',
                  source=dict(reference_date='2026-06-30'),
                  fields=dict(households=dict(status='unknown'),
                              far_percent=dict(status='observed', unit='percent',
                                               semantic='new_build_far', value='249.5')))
    selected = dict(canonical_catalog_id=canonical_id, record=record)
    source = dict(project_review=dict(catalog_id=canonical_id,
                                      regional_evidence=dict(record, catalog_id=regional_id,
                                                             assumptions={})))
    req = request()
    before = deepcopy(req)
    with patch.object(project_review, 'database_mode', return_value=True), \
         patch.object(project_review, 'connection', return_value=nullcontext(None)), \
         patch.object(project_review, 'read_regional_evidence', return_value=selected):
        result = reference_ratios(source, req)['catalog_far']
        assert result['value'] == '249.5'
        assert result['source']['catalog_id'] == regional_id
        assert not result['applied']
        assert req == before
        selected['canonical_catalog_id'] = 'national:fixture:2'
        assert reference_ratios(source, req) == {}


def test_spatial_member_preview_resolves_confirmed_alias_without_direct_evidence():
    edition = 'molit:15160169:' + 'a' * 64
    catalog_id = f'{edition}:1'
    regional_edition = project_review.SOURCE_ID + ':fixture'
    source = dict(project_review=dict(catalog_id=catalog_id))
    record = dict(
        record_id='fixture-2',
        source=dict(source_name='gg-main.xlsx', edition='fixture',
                    reference_date='2026-06-30', source_url='https://example.test/source'),
        fields=dict(households=dict(status='observed', unit='households',
                                    semantic='project_implementation_households', value=1000,
                                    source_column=16), far_percent=dict(status='unknown')),
        raw_source={'17': {'value': 600}, '19': {'value': 100}},
    )
    selected = dict(canonical_catalog_id=catalog_id, record=record)
    plan = request()['plan']
    with patch.object(project_review, 'database_mode', return_value=True), \
         patch.object(project_review, 'connection', return_value=nullcontext(None)), \
         patch.object(project_review, 'catalog_snapshot', return_value=([], {}, regional_edition, {})), \
         patch('services.review_ui.source_geo_postgres._active_aliases', return_value=({}, {1: [2]})), \
         patch.object(project_review, 'read_regional_evidence', return_value=selected) as read:
        preview = project_review.member_input_preview(source, plan)
        assert preview['value'] == 600
        assert preview['kind'] == 'planned'
        assert preview['evidence_id'].startswith('regional-planned-member:')
        read.assert_called_once_with(None, regional_edition + ':2')
        assert plan['allocations']['member_including_reserved'] is None

        selected['canonical_catalog_id'] = f'{edition}:9'
        assert project_review.member_input_preview(source, plan) is None
