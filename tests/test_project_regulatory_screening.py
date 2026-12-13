"""Regressions for project-to-Screening evidence scope and source failures."""
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from services.data_adapter.service import digest
from services.source_geo.edition_refs import EditionRef
from services.review_ui import project_regulatory as regulatory
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.project_screening import notice_observations, project_screening

PNU = '1153010600101480001'
EDITION = 'molit:15160169:' + 'a' * 64
SOURCE = 'https://example.org/retained'
PLAN = {'site_id': 'record:regional', 'version': 2, 'reference_date': '2026-12-01'}


def project():
    return {
        'catalog_id': EDITION + ':5',
        'basic_information': dict(fields={'시도': '서울특별시', '시군구': '구로구'},
                                  reference_date='2026-12-01', source_url=SOURCE, catalog_edition=EDITION),
        'identification': dict(state='ready', relationships=[]),
        'catalog_date': '2026-12-01',
    }


def notice(key, day, sha='a', **values):
    return dict(document_id=key, edition=key, reference_date=day, source_url=SOURCE,
                source_sha256=sha * 64, status='original_obtained', observations=values)


def selected_source(item):
    return dict(records=[dict(site_id=PLAN['site_id'], version='v1')], project_review=item,
                source_version='source-v1', snapshot_id='c' * 64)


def bind(item, evidence):
    item['regulatory_evidence'] = evidence | {'binding': {
        **regulatory.regulatory_binding(selected_source(item)), 'evidence_digest': digest(evidence),
    }}


def screening(item):
    return project_screening(selected_source(item), PLAN)


def test_recorded_ratios_and_areas_keep_notice_edition():
    item = project()
    item['notices'] = [
        notice('old', '2020-03-11', site_area_m2='10', far_counted_gfa_m2='30'),
        notice('new', '2021-03-11', 'b', site_area_m2='11', gross_floor_area_m2='22',
               floor_area_ratio_pct='200', building_coverage_ratio_pct='40'),
        notice('candidate', '2022-03-11', 'c', site_area_m2='100') | {'relationship': 'candidate'},
        notice('newer-unavailable', '2023-01-01', 'd') | {'status': 'contents_unavailable'},
    ]
    history = notice_observations(item)
    assert history['status'] == 'partial'
    assert history['selected_area_edition'] == ['new', 'b' * 64]
    recorded = history['editions'][1]['recorded_values']
    assert recorded['floor_area_ratio_pct']['values'] == ['200']
    assert recorded['building_coverage_ratio_pct']['values'] == ['40']
    assert history['editions'][2]['recorded_values'] == {}
    payload, service = screening(item)
    assert set(payload['areas']) == {'legal_site_area_m2', 'recorded_gross_floor_area_m2'}
    assert payload['areas']['legal_site_area_m2']['legal_definition'] == 'historical_notice:new'
    assert payload['areas']['legal_site_area_m2']['evidence_id'] == 'new:' + 'b' * 64
    result = service.evaluate(payload, 'SC-03')
    assert result['rule_scope']['active_real_rules'] == 0
    assert result['result']['threshold'] is None
    assert result['hold']['legal_approval'] is False


def test_conflicting_values_and_editions_fail_closed():
    item = project()
    item['notices'] = [notice('same-day', '2025-01-01', site_area_m2='100'),
                       notice('same-day', '2025-01-01', 'b', site_area_m2='200')]
    payload, _ = screening(item)
    assert payload['source_conflict']
    assert payload['areas'] == {}
    item['notices'].pop()
    item['observations'] = [dict(field='development_plan', label='획지 합계', unit='㎡', value=value,
                                 document_id='same-day', source_sha256='a' * 64, kind='approved_plan')
                            for value in ('100', '200')]
    payload, _ = screening(item)
    assert payload['source_conflict']
    assert 'recorded_total_lot_area_m2' not in payload['areas']
    assert payload['areas']['legal_site_area_m2']['value'] == '100'


def test_atlas_and_buildinghub_references_do_not_supply_business_extent():
    item = project()
    item['identification']['location'] = dict(
        pnu=PNU, parcel_edition='parcel-edition', parcel_sha256='b' * 64, coordinates=[126.85, 37.5],
        source_edition=EDITION, source_record='5', source_sha256='a' * 64, source_url=SOURCE,
        reference_date='2026-12-01')
    item['identification']['relationships'] = [
        dict(dataset='r8:membership', status='supported', edition='schedule-edition', record_id='lot',
             provenance=dict(pnu=PNU, official_schedule={'status': 'success'}))]
    from services.review_ui.buildinghub_acquisition import hub
    layer = dict(layer='LT_C_UQ111', state='partial', coverage='partial', dataset_edition='planning-edition',
                 matches=[dict(label='제2종일반주거지역', relation='overlap')], scope='reference_parcel',
                 pnu=PNU, parcel_edition='parcel-edition')
    registry_row = dict(pnu=PNU, snapshot_id='register-edition', operation='building_permit',
                        page_response_sha256='d' * 64, retrieved_at='2025-12-01T00:00:00+00:00',
                        record=dict(pnu=PNU, record_id='permit-1', values={'bcRat': '60'}))

    class BoundaryRows:
        def execute(self, sql, args=()):
            return self

        def fetchall(self):
            return [('11070', '구로구', 'admin-edition', SOURCE, date(2025, 6, 30), 'c' * 64,
                     'administrative', True)]

    @contextmanager
    def connection():
        yield BoundaryRows()

    with (patch.object(regulatory, 'database_mode', return_value=True),
          patch.object(regulatory, 'resolve_planning_edition', return_value=SimpleNamespace(boundary_edition='admin-edition')),
          patch.object(regulatory, 'connection', connection),
          patch.object(regulatory, 'parcel_refs', return_value={'11': EditionRef('parcel', '11', 'parcel-edition')}),
          patch('services.review_ui.atlas_planning.parcel_intersections') as atlas,
          patch.object(regulatory, 'project_spatial_evidence', return_value=dict(
              location=item['identification']['location'], planning=[layer])) as common,
          patch('services.review_ui.buildinghub_acquisition.recorded', return_value=([registry_row], 'available'))):
        regulatory_evidence = regulatory.spatial_regulatory_evidence(item)
    atlas.assert_not_called()
    common.assert_called_once_with(item['catalog_id'], include_quantities=False)
    assert regulatory_evidence['jurisdiction']['code'] == '11070'
    assert regulatory_evidence['jurisdiction']['legal_code'] == '11530'
    assert [row['status'] for row in regulatory_evidence['parcels']] == ['spatial_reference', 'partial']
    assert regulatory_evidence['planning'][0]['status'] == 'partial'
    assert [r['scope'] for r in regulatory_evidence['planning'][0]['references']] == [
        'reference_parcel', 'partial_schedule_parcel']
    assert regulatory_evidence['planning'][0]['project_coverage'] == 'partial'
    retained = regulatory_evidence['building_registry']['records'][0]
    assert retained['record']['values']['bcRat'] == '60'
    assert retained['record']['provenance']['endpoint'] == hub.BASE + hub.OPS['building_permit'][0]
    assert retained['record']['provenance']['response_sha256'] == 'd' * 64
    bind(item, regulatory_evidence)
    payload, _ = screening(item)
    assert payload['jurisdiction_code'] == '11530'
    assert payload['parcel_ids'] == payload['zoning'] == []
    assert payload['areas'] == {}


def test_regional_representative_coordinates_remain_point_scoped():
    item = project()
    item['regional_evidence'] = {
        'catalog_id': item['catalog_id'], 'source': dict(edition='regional-edition', source_record='1',
            source_url=SOURCE, source_sha256='e' * 64, reference_date='2026-12-01'),
        'address': {'normalized_lot': None, 'raw': '1153010600100010000',
                    'location': {'location': {'pnu': PNU, 'point': [126.85, 37.5]}}},
    }
    from services.review_ui.project_spatial_evidence import _regional_project_location
    point, metadata = _regional_project_location(item['regional_evidence'])
    location = dict(metadata, coordinates=point)
    parcels = regulatory._parcel_references(item, location)
    spatial = dict(location=location, planning=[
        dict(layer='LT_C_UPISUQ161', state='ok', scope='reference_point', matches=[{'label': '지구단위계획'}]),
    ])
    result = regulatory._project_planning(spatial, parcels, 'ready')
    assert parcels[0]['status'] == 'spatial_reference'
    assert result[0]['scope'] == 'reference_point'
    assert result[0]['status'] == 'spatial_reference'
    bind(item, {'parcels': parcels})
    payload, _ = screening(item)
    assert payload['evidence'][0]['state'] == 'derived'
    assert payload['evidence'][0]['locator'].startswith('Regional catalog vicinity only')
    assert payload['parcel_ids'] == payload['zoning'] == []


def test_missing_spatial_coverage_and_source_failure_are_separate():
    for state, expected in [('location_unavailable', 'missing'), ('unavailable', 'unavailable')]:
        result = regulatory._project_planning({'state': state}, [], 'ready')
        assert {row['status'] for row in result} == {expected}
    item = project()
    item['identity_conflict'] = True
    with patch.object(regulatory, 'connection') as db:
        assert regulatory.spatial_regulatory_evidence(item)['status'] == 'conflicting'
        db.assert_not_called()
    payload, _ = screening(item)
    assert payload['source_conflict']
    assert payload['evidence'] == []


@pytest.mark.parametrize('field', ['catalog_id', 'catalog_edition', 'site_id', 'site_version',
                                  'source_version', 'source_snapshot', 'official_project_id', 'evidence_digest'])
def test_screening_withholds_misbound_regulatory_evidence(field):
    item = project()
    item['notices'] = [notice('plan', '2025-01-01', site_area_m2='100')]
    bind(item, {'administrative_notices': notice_observations(item)})
    assert screening(item)[0]['areas']['legal_site_area_m2']['value'] == '100'
    item['regulatory_evidence']['binding'][field] = 'incorrect'
    assert regulatory.checked_regulatory_evidence(selected_source(item))[1] == field + '_mismatch'
    payload, _ = screening(item)
    assert not payload['evidence'] and not payload['areas']
    assert not payload['source_conflict']


def test_screening_withholds_modified_or_unbound_packet():
    item = project()
    bind(item, {'administrative_notices': notice_observations(item)})
    item['regulatory_evidence']['administrative_notices']['status'] = 'invalid'
    assert regulatory.checked_regulatory_evidence(selected_source(item))[1] == 'evidence_digest_mismatch'
    assert screening(item)[0]['evidence'] == []
    item['regulatory_evidence'].pop('binding')
    assert regulatory.checked_regulatory_evidence(selected_source(item))[1] == 'binding_missing'
    assert screening(item)[0]['evidence'] == []


def test_representative_and_schedule_queries_preserve_distinct_geometry_and_failures():
    item = project()
    item['identification']['location'] = dict(pnu=PNU, source_edition='address-source', coordinates=[126.85, 37.5])
    supported = dict(dataset='r8:membership', status='supported', edition='schedule-edition', record_id='lot',
                     provenance=dict(pnu=PNU, official_schedule={'status': 'success'}))
    item['identification']['relationships'] = [supported, supported, supported | {'record_id': 'revision'},
         supported | {'record_id': 'outside-inventory',
                      'provenance': dict(supported['provenance'], pnu='2629011100100450000')}]
    location = item['identification']['location']
    parcels = regulatory._parcel_references(item, location)

    @contextmanager
    def connection():
        yield object()

    layer = dict(layer='LT_C_UQ111', state='ok', coverage='full', matches=[{'provider_id': 'zone-1'}])
    with (patch.object(regulatory, 'connection', connection),
          patch.object(regulatory, 'parcel_refs', return_value={
              '11': EditionRef('parcel', '11', 'new-edition', sha256='a' * 64)}),
          patch('services.review_ui.atlas_planning.parcel_intersections', side_effect=[
              InventoryUnavailable('parcel_selection_stale')]) as atlas):
        spatial = dict(location=location, planning=[dict(layer, scope='reference_point')])
        result = regulatory._project_planning(spatial, parcels, 'ready')
    atlas.assert_called_once_with(None, PNU, 'new-edition')
    zoning = [r for r in result if r['layer'] == 'LT_C_UQ111']
    assert [r['scope'] for r in zoning] == ['reference_point', 'partial_schedule_parcel', 'partial_schedule_parcel']
    assert zoning[0]['coverage'] == 'full' and zoning[0]['project_coverage'] == 'partial'
    assert [r['reason'] for r in zoning[1:]] == ['schedule_parcel_geometry_missing'] * 2
    assert [r['source_record'] for r in zoning[1]['references']] == ['lot', 'revision']
    assert zoning[1]['references'][0]['parcel_sha256'] == 'a' * 64
    assert zoning[2]['references'][0]['source_record'] == 'outside-inventory'


def test_regulatory_layers_derive_independent_states_and_keep_query_evidence():
    from services.review_ui.project_regulatory_evaluation import evaluate_project_regulations

    item = project()
    query = dict(coverage='full', dataset_edition='published-edition', source_url=SOURCE,
                 project_coverage='partial', scope='reference_point', references=[{'scope': 'reference_point'}])
    bind(item, {'planning': [
        query | dict(layer='LT_C_UQ111', status='spatial_reference', matches=[{'provider_id': 'zone'}]),
        query | dict(layer='LT_C_UQ121', status='no_match', matches=[]),
        query | dict(layer='LT_C_UQ123', status='partial', matches=[], coverage='partial',
                     partial_reasons=['outside_dataset_footprint']),
        query | dict(layer='LT_C_UPISUQ161', status='unavailable', matches=[], coverage='unknown',
                     reason='planning_edition_unavailable'),
    ]})
    result = evaluate_project_regulations(selected_source(item))
    spatial = result['spatial']
    assert {key: layer['status'] for key, layer in spatial.items()} == {
        'LT_C_UQ111': 'confirmed_observation', 'LT_C_UQ121': 'verified_absence',
        'LT_C_UQ123': 'partial_coverage', 'LT_C_UPISUQ161': 'source_failure',
    }
    assert spatial['LT_C_UQ121']['project_coverage'] == 'partial'
    assert spatial['LT_C_UQ121']['queries'][0]['dataset_edition'] == 'published-edition'
    assert spatial['LT_C_UQ123']['reasons'] == ['outside_dataset_footprint', 'project_extent_unverified']
    assert result['ratios']['BCR']['status'] == 'missing_evidence'


def test_spatial_partial_and_binding_failure_do_not_erase_independent_diagnostics():
    from services.review_ui.project_regulatory_evaluation import evaluate_project_regulations

    item = project()
    full = dict(layer='LT_C_UQ111', status='no_match', matches=[], coverage='full', dataset_edition='plan',
                scope='reference_parcel', references=[{'scope': 'reference_parcel'}], project_coverage='partial')
    missing = full | dict(status='missing', coverage='unknown', reason='schedule_parcel_geometry_missing')
    bind(item, {'planning': [full, missing, missing | dict(layer='LT_C_UQ123', status='edition_mismatch',
                                                           reason='parcel_selection_stale')]})
    result = evaluate_project_regulations(selected_source(item))
    assert result['spatial']['LT_C_UQ111']['status'] == 'partial_coverage'
    assert [q['status'] for q in result['spatial']['LT_C_UQ111']['queries']] == [
        'verified_absence', 'missing_evidence']
    assert result['spatial']['LT_C_UQ123']['status'] == 'binding_conflict'
    item['regulatory_evidence']['binding']['source_snapshot'] = 'other-snapshot'
    result = evaluate_project_regulations(selected_source(item))
    assert result['binding']['status'] == 'source_snapshot_mismatch'
    assert all(row['status'] == 'binding_conflict' and row['queries'] == []
               for row in result['spatial'].values())
    del item['regulatory_evidence']
    assert evaluate_project_regulations(selected_source(item))['binding']['status'] == 'missing'


def test_notice_diagnostic_uses_same_edition_legal_areas_only():
    from services.review_ui.project_regulatory_evaluation import evaluate_project_regulations

    item = project()
    item['notices'] = [notice('older', '2020-01-01', 'c', site_area_m2='100', far_counted_gfa_m2='800'),
                       notice('later', '2025-01-01', site_area_m2='100', building_footprint_m2='20',
                              gross_floor_area_m2='800', building_coverage_ratio_pct='20.00',
                              floor_area_ratio_pct='300.00')]
    bind(item, {'administrative_notices': notice_observations(item)})
    result = evaluate_project_regulations(selected_source(item))
    bcr, far = (result['ratios'][key]['observations'][0] for key in ('BCR', 'FAR'))
    assert bcr['arithmetic']['arithmetic_status'] == 'matches_published'
    assert far['arithmetic']['reason'] == 'far_floor_area_missing'
    assert far['arithmetic']['calculated_percent'] is None
    assert far['limit_comparison']['state'] == 'non_comparable'
    assert far['evidence']['document_id'] == 'later'
    assert result['legal_status'] == 'needs_expert' and not result['legal_approval']


@pytest.mark.parametrize(('change', 'relation', 'reason'), [
    ({}, 'above_limit', None),
    ({'limit_scope': 'another-scope'}, None, 'incompatible_scope'),
    ({'limit_applies_to_edition': 'old'}, None, 'incompatible_edition'),
    ({'limit_definition': 'other'}, None, 'incompatible_limit_definition'),
    ({'limit_source': 'https://example.org/unretrieved'}, None, 'applicable_limit_unverified'),
])
def test_limit_comparison_requires_bound_scope_edition_definition_and_document(change, relation, reason):
    from dataclasses import asdict
    from services.review_ui.legal_notices import bind_notice_evidence
    from services.review_ui.project_regulatory_evaluation import evaluate_project_regulations
    from services.screening_adapter.ratio_evidence import RatioEvidence

    item = project()
    bind(item, {})
    source = selected_source(item)
    definition = 'footprint_over_site_area'
    observed = RatioEvidence(site_id=PLAN['site_id'], scope='documented-site-scope',
        definition=definition, edition='new', reference_date='2025-01-01', source=SOURCE, metric='BCR',
        approved_value='24', plan_limit='23', limit_source=SOURCE, limit_kind='plan_limit', limit_edition='limit',
        limit_applies_to_edition='new', limit_date='2024-01-01', limit_scope='documented-site-scope',
        limit_definition=definition, source_verified=True, limit_source_verified=True)
    previous = asdict(observed) | dict(edition='old', reference_date='2022-01-01', approved_value='21')
    refs = [dict(edition=key, publication_date=day, official_url=SOURCE, sha256=sha * 64,
                 document_status='original_obtained')
            for key, day, sha in [('old', '2022-01-01', 'b'), ('limit', '2024-01-01', 'c'), ('new', '2025-01-01', 'd')]]
    bind_notice_evidence(source, source['records'][0], {'history': dict(notices=refs,
        ratios=[previous, asdict(observed) | change], edition_comparisons=[dict(before='old', after='new')])})
    result = evaluate_project_regulations(source)
    bcr = result['ratios']['BCR']
    assert bcr['historical_changes'][0]['delta'] == '3'
    comparison = bcr['observations'][1]['limit_comparison']
    assert comparison['reason'] == reason
    assert comparison.get('relation') == relation
    assert comparison['delta'] == ('1' if relation else None)
    assert result['legal_status'] == 'needs_expert'
    source['legal_notice_evidence']['source_snapshot'] = 'wrong'
    blocked = evaluate_project_regulations(source)
    assert blocked['binding']['reviewed_history_status'] == 'reviewed_history_binding_invalid'
    assert blocked['ratios']['BCR']['status'] == 'binding_conflict'
    assert not blocked['ratios']['BCR']['observations']


def test_conflicting_notice_histories_never_emit_unqualified_observations():
    from dataclasses import asdict
    from services.review_ui.legal_notices import bind_notice_evidence
    from services.review_ui.project_regulatory_evaluation import evaluate_project_regulations
    from services.screening_adapter.ratio_evidence import RatioEvidence

    # 1. Same-day conflicting area/ratio editions fail closed on regulatory_evaluations.
    item = project()
    item['notices'] = [
        notice('same-day', '2025-01-01', site_area_m2='100', floor_area_ratio_pct='200'),
        notice('same-day', '2025-01-01', 'b', site_area_m2='200'),
    ]
    bind(item, {'administrative_notices': notice_observations(item)})
    result = evaluate_project_regulations(selected_source(item))
    assert result['ratios']['FAR']['status'] == 'evidence_conflict'
    assert result['ratios']['FAR']['observations'] == []
    assert len(result['ratios']['FAR']['conflicts']) == 2
    assert 'conflicting_notice_history' in result['ratios']['FAR']['reasons']

    # 2. A single notice with a conflicting area/ratio field cannot emit an observation.
    single = project()
    single['notices'] = [notice('plan', '2025-01-01', site_area_m2='100', floor_area_ratio_pct='200')]
    single['observations'] = [
        dict(field='development_plan', label='용적률 산정용 연면적', unit='㎡', value=value,
             document_id='plan', source_sha256='a' * 64, kind='approved_plan')
        for value in ('200', '250')
    ]
    bind(single, {'administrative_notices': notice_observations(single)})
    single_eval = evaluate_project_regulations(selected_source(single))
    assert single_eval['ratios']['FAR']['status'] == 'evidence_conflict'
    assert single_eval['ratios']['FAR']['observations'] == []
    assert single_eval['ratios']['FAR']['conflicts'][0]['fields'] == ['far_counted_gfa_m2']

    # 3. Earlier-date ratio-only conflict cannot leak into observations even when latest edition is clean.
    earlier = project()
    earlier['notices'] = [
        notice('old-a', '2020-01-01', 'a', floor_area_ratio_pct='200'),
        notice('old-b', '2020-01-01', 'b', floor_area_ratio_pct='250'),
        notice('latest', '2025-01-01', 'c', site_area_m2='100'),
    ]
    history = notice_observations(earlier)
    assert history['status'] == 'partial'
    bind(earlier, {'administrative_notices': history})
    earlier_eval = evaluate_project_regulations(selected_source(earlier))
    assert earlier_eval['ratios']['FAR']['status'] == 'evidence_conflict'
    assert earlier_eval['ratios']['FAR']['observations'] == []
    assert len(earlier_eval['ratios']['FAR']['conflicts']) == 2

    # 4. Bound reviewed history suppresses only conflicting editions and preserves independently verified ones.
    reviewed_item = project()
    reviewed_item['notices'] = [
        notice('ed-2020', '2020-01-01', 'c', site_area_m2='100', building_coverage_ratio_pct='18'),
        notice('ed-2022', '2022-01-01', 'd', site_area_m2='100', building_coverage_ratio_pct='19'),
        notice('same-day', '2025-01-01', 'a', site_area_m2='100', building_coverage_ratio_pct='20'),
        notice('same-day', '2025-01-01', 'b', site_area_m2='200'),
    ]
    bind(reviewed_item, {'administrative_notices': notice_observations(reviewed_item)})
    source = selected_source(reviewed_item)
    obs_2020 = RatioEvidence(site_id=PLAN['site_id'], scope='documented', definition='footprint_over_site_area',
                             edition='ed-2020', reference_date='2020-01-01', source=SOURCE, metric='BCR',
                             approved_value='18', source_verified=True)
    obs_2022 = RatioEvidence(site_id=PLAN['site_id'], scope='documented', definition='footprint_over_site_area',
                             edition='ed-2022', reference_date='2022-01-01', source=SOURCE, metric='BCR',
                             approved_value='19', source_verified=True)
    obs_2025 = RatioEvidence(site_id=PLAN['site_id'], scope='documented', definition='footprint_over_site_area',
                             edition='same-day', reference_date='2025-01-01', source=SOURCE, metric='BCR',
                             approved_value='20', source_verified=True)
    refs = [
        dict(edition='ed-2020', publication_date='2020-01-01', official_url=SOURCE, sha256='c' * 64,
             document_status='original_obtained'),
        dict(edition='ed-2022', publication_date='2022-01-01', official_url=SOURCE, sha256='d' * 64,
             document_status='original_obtained'),
        dict(edition='same-day', publication_date='2025-01-01', official_url=SOURCE, sha256='a' * 64,
             document_status='original_obtained'),
    ]
    bind_notice_evidence(source, source['records'][0], {'history': dict(
        notices=refs,
        ratios=[asdict(obs_2020), asdict(obs_2022), asdict(obs_2025)],
        edition_comparisons=[dict(before='ed-2020', after='ed-2022'), dict(before='ed-2022', after='same-day')],
    )})
    reviewed_eval = evaluate_project_regulations(source)
    bcr = reviewed_eval['ratios']['BCR']
    assert bcr['status'] == 'evidence_conflict'
    assert [row['evidence']['edition'] for row in bcr['observations']] == ['ed-2020', 'ed-2022']
    assert len(bcr['historical_changes']) == 1
    assert bcr['historical_changes'][0]['before']['edition'] == 'ed-2020'
    assert bcr['historical_changes'][0]['after']['edition'] == 'ed-2022'
    assert bcr['historical_changes'][0]['delta'] == '1'
    assert any(c['evidence']['document_id'] == 'same-day' for c in bcr['conflicts'])
