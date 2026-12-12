import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from shapely.geometry import box

from services.review_ui import atlas_redevelopment_postgres as ned
from services.review_ui import project_spatial_evidence as spatial
from services.review_ui.atlas_parcels import InventoryUnavailable
from tests.test_atlas_reference_parcels import EDITION, REF, SOURCE, VERSION, boundary, parcel


CATALOG_ID = 'molit:15160169:' + 'a' * 64 + ':1'
POINT = [126.855, 37.505]
LOCATION = dict(pnu='1153010600100010000', coordinates=POINT, parcel_edition=EDITION)
BASIC = dict(fields={'시도': '서울특별시', '시군구': '구로구'}, source_url=None)
PLAN = dict(state='ok', coverage='full', partial_reasons=[], dataset_edition='plan-1',
            source_url=None, observed_at=None, reference_date=None, legal_status='reference_only_needs_expert',
            features=[
                dict(properties=dict(relation='overlap', source_metadata=dict(properties=dict(dgm_nm='제2종일반주거지역')))),
                dict(properties=dict(relation='touching', source_metadata=dict(properties=dict(dgm_nm='상업지역')))),
                dict(properties=dict(relation='contained', source_metadata=dict(properties=dict(dgm_nm='준주거지역')))),
            ])


@pytest.mark.parametrize('versions,state', [
    ((VERSION,), 'single'), ((VERSION, 'c' * 64), 'ambiguous'), ((), 'no_observed_intersection'),
])
def test_stored_point_lookup(monkeypatch, versions, state):
    conn = MagicMock()
    db = conn.return_value.__enter__.return_value
    db.execute.return_value.fetchall.return_value = [
        (REF, {'source_version': version}, 'snapshot', {}, json.dumps(boundary()['geometry']))
        for version in versions
    ]
    db.execute.return_value.fetchone.return_value = (True,)
    monkeypatch.setattr(ned, 'connection', conn)
    result, feature = ned.point_references(POINT)
    assert result == state
    if state == 'single':
        assert feature['properties']['source_version'] == VERSION
    else:
        assert feature is None
    sql, args = db.execute.call_args_list[2].args
    assert 'ST_Intersects(r.geom,q.geom)' in sql
    assert args == (*POINT, ned.SOURCE)


@pytest.fixture
def project(monkeypatch):
    monkeypatch.setattr(spatial, 'database_mode', lambda: True)
    monkeypatch.setattr(spatial, '_project_location', lambda *_: (BASIC, LOCATION))
    planning = MagicMock(return_value=[dict(PLAN, layer=layer) for layer in spatial.LAYERS])
    monkeypatch.setattr(spatial, 'planning_query', planning)
    return planning


def test_project_boundary_area_and_partial_parcel_observations(monkeypatch, project):
    ref = boundary()
    monkeypatch.setattr(spatial, 'point_references', lambda point: ('single', ref))
    rows = [parcel(1, box(126.849, 37.502, 126.851, 37.503))]
    monkeypatch.setattr(spatial, 'PostgresParcelInventory',
                        lambda: SimpleNamespace(viewport=lambda *_: (rows, 'unknown', (SOURCE,))))
    result = spatial.project_spatial_evidence(CATALOG_ID)
    assert result['boundary']['area_m2'] > result['parcels']['intersection_area_sum_m2'] > 0
    assert result['boundary']['official_boundary_verified'] is False
    assert result['parcels']['state'] == 'partial' and result['parcels']['observed_count'] == 1
    assert result['zoning']['scope'] == 'reference_boundary'
    assert result['zoning']['classifications'] == ['제2종일반주거지역', '준주거지역']
    assert result['zoning']['dataset_edition'] == 'plan-1'
    assert {row['layer'] for row in result['planning']} == set(spatial.LAYERS)
    assert all(row['scope'] == 'reference_boundary' and row['boundary_id'] == REF for row in result['planning'])
    assert all(match['relation'] != 'touching' for row in result['planning'] for match in row['matches'])
    project.assert_called_once_with(tuple(spatial.LAYERS), geometry=ref['geometry'])


@pytest.mark.parametrize('resolution', ['ambiguous', 'no_observed_intersection', 'unavailable'])
def test_project_fallback_retains_resolution_state(monkeypatch, project, resolution):
    lookup = MagicMock(return_value=(resolution, None))
    if resolution == 'unavailable':
        lookup.side_effect = InventoryUnavailable('source_geo_unavailable')
    monkeypatch.setattr(spatial, 'point_references', lookup)
    result = spatial.project_spatial_evidence(CATALOG_ID)
    lookup.assert_called_once_with(POINT)
    assert result['boundary_state'] == resolution and 'boundary' not in result
    assert result['zoning']['scope'] == 'reference_parcel'
    assert result['zoning']['classifications'] == ['제2종일반주거지역', '준주거지역']
    project.assert_called_once_with(tuple(spatial.LAYERS), pnu=LOCATION['pnu'], parcel_edition=EDITION)


def test_project_keeps_boundary_when_other_sources_fail(monkeypatch, project):
    monkeypatch.setattr(spatial, 'point_references', lambda _: ('single', boundary()))
    monkeypatch.setattr(spatial, 'PostgresParcelInventory', MagicMock(side_effect=InventoryUnavailable('inventory')))
    project.side_effect = InventoryUnavailable('planning')
    result = spatial.project_spatial_evidence(CATALOG_ID)
    assert result['boundary']['area_m2'] > 0
    assert result['parcels']['state'] == 'parcel_unavailable'
    assert result['zoning']['state'] == 'unavailable'


def test_point_fallback_preserves_existing_zoning_relationships(monkeypatch, project):
    monkeypatch.setattr(spatial, '_project_location', lambda *_: (BASIC, LOCATION | {'parcel_edition': None}))
    monkeypatch.setattr(spatial, 'point_references', lambda _: ('no_observed_intersection', None))
    result = spatial.project_spatial_evidence(CATALOG_ID)
    assert result['zoning']['scope'] == 'reference_point'
    assert '상업지역' in result['zoning']['classifications']
    project.assert_called_once_with(tuple(spatial.LAYERS), geometry=dict(type='Point', coordinates=POINT))


@pytest.mark.parametrize('geometry_found', [True, False])
def test_regional_pnu_binds_only_to_corroborated_cadastral_geometry(monkeypatch, geometry_found):
    ref = SimpleNamespace(edition_id='cadastre-v1', source_snapshot_id='cadastre-snapshot', sha256='digest')
    monkeypatch.setattr(spatial, 'parcel_refs', lambda _: {'11': ref})
    db = MagicMock()
    db.execute.return_value.fetchone.return_value = (geometry_found,)
    reference = dict(LOCATION, parcel_edition=None, source_edition='regional-v1')
    point, bound = spatial._bind_regional_parcel(db, (POINT, reference))
    assert db.execute.call_args.args[1] == (LOCATION['pnu'], 'cadastre-v1', *POINT)
    assert point == POINT and bound['source_edition'] == 'regional-v1'
    assert bound['parcel_edition'] == ('cadastre-v1' if geometry_found else None)


def test_planning_only_consumption_does_not_intersect_parcels(monkeypatch, project):
    monkeypatch.setattr(spatial, 'point_references', lambda _: ('single', boundary()))
    intersect = MagicMock()
    monkeypatch.setattr(spatial, 'intersect', intersect)
    result = spatial.project_spatial_evidence(CATALOG_ID, include_quantities=False)
    intersect.assert_not_called()
    assert {row['layer'] for row in result['planning']} == set(spatial.LAYERS)
    assert 'parcels' not in result
