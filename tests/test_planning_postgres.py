import json
from contextlib import contextmanager
from unittest.mock import patch

from shapely.geometry import box, mapping

from services.review_ui import planning_postgres
from services.review_ui.atlas_designations import spatial_designations
from services.review_ui.atlas_planning import parcel_intersections


class Result:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


def test_query_reports_repair_incomplete_and_truncation_without_provider(monkeypatch):
    geom = mapping(box(126.8, 37.5, 126.801, 37.501))

    class DB:
        def execute(self, sql, params=()):
            if sql.startswith(('SET TRANSACTION', 'SET LOCAL')):
                return Result([])
            if 'planning_active_edition' in sql:
                return Result([('edition-1', None, 'admin-1')])
            if 'ST_Covers(public.ST_Union' in sql:
                return Result([(True,)])
            if 'SELECT EXISTS' in sql:
                return Result([(True,)])
            if 'SELECT z.source_key' in sql:
                return Result([('first', 'vworld_spatial_repaired_reference', {'properties': {'uname': '참고'}}, json.dumps(geom), 'overlap'),
                               ('second', 'vworld_spatial_unverified', {'properties': {}}, json.dumps(geom), 'overlap')])
            raise AssertionError(sql)

    @contextmanager
    def connection():
        yield DB()

    monkeypatch.setattr(planning_postgres, 'connection', connection)
    monkeypatch.setattr(planning_postgres, 'LIMIT', 1)
    with patch('requests.get', side_effect=AssertionError('provider must not be called')):
        result = planning_postgres.query(['LT_C_UQ111'], geometry=geom)[0]
    assert result['dataset_edition'] == 'edition-1'
    assert result['state'] == 'partial' and result['truncated']
    assert result['partial_reasons'] == ['unresolved_geometry', 'feature_limit']
    assert result['features'][0]['properties']['geometry_quality'] == 'repaired_reference'
    assert result['features'][0]['properties']['code'] is None
    monkeypatch.setattr(planning_postgres, 'MAP_GEOMETRY_BYTES', len(json.dumps(geom)))
    display = planning_postgres.query(['LT_C_UQ111'], geometry=geom, map_view=True)[0]
    assert display['truncated'] and display['state'] == 'partial'
    assert display['partial_reasons'] == ['unresolved_geometry', 'feature_limit']
    assert len(display['features']) == 1
    assert display['features'][0]['properties'] == {
        'label': '참고', 'code': None, 'provider_id': 'first',
        'dataset_edition': 'edition-1', 'geometry_quality': 'repaired_reference',
    }


def test_parcel_query_uses_selected_identity_and_retains_unsupported_scope():
    reply = [{'layer': layer, 'matches': [], 'state': 'no_result'} for layer in
             ('LT_C_UQ111', 'LT_C_UQ121', 'LT_C_UQ123', 'LT_C_UPISUQ161')]
    rows = [dict(layer=item['layer'], features=[], state='no_result') for item in reply]
    with patch('services.review_ui.planning_postgres.query', return_value=rows) as query:
        result = parcel_intersections(None, '1153010600101480001', 'parcel-edition')
    assert query.call_args.kwargs == {'pnu': '1153010600101480001', 'parcel_edition': 'parcel-edition'}
    designation = spatial_designations(result)
    assert designation['groups']['zone']['state'] == 'unavailable'
    assert designation['legal_status'] == 'reference_only_needs_expert'
    assert '전체 지정' in designation['limitation']
