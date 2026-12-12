"""Exercise the built React Atlas against real Review HTTP handler responses in-process."""
import json
import os
import sqlite3
import sys
from contextlib import closing, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from shapely.geometry import MultiPolygon, Polygon, box, mapping

from services.review_ui.atlas_buildings import query
from tests.atlas_parcel_fixture import (
    ADDRESS_ROWS, CANDIDATE, GYEONGGI, InProcessHandler, exchange, parcel_feature,
)
from tests.site_identity_fixture import use_synthetic_catalog



def outlines(_inventory, _membership, *, site_id):
    pnu = CANDIDATE if site_id.endswith(':first') else GYEONGGI
    feature = parcel_feature(pnu, *ADDRESS_ROWS[pnu])
    return 200, dict(type='FeatureCollection', state='ok', queried_site_id=site_id,
                     membership=dict(state='available', mode='recorded', relationships=[
                         dict(pnu=pnu, site_id=site_id, site_name='Synthetic Renewal Site',
                              source_version='synthetic-identity-catalog-v1', pnu_identity=dict(status='success'),
                              official_membership=dict(status='blocked')),
                     ]), features=[feature])


def create_index(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('CREATE TABLE metadata(key,value); CREATE TABLE buildings(id,feature);'
                         'CREATE VIRTUAL TABLE building_bounds USING rtree(id,minx,maxx,miny,maxy);')
        db.executemany('INSERT INTO metadata VALUES (?,?)', [
            ('schema', 'al_d010_v1'), ('complete', 'true'), ('source_editions', '["synthetic-al-d010"]'),
        ])
        for index, pnu in enumerate((CANDIDATE, GYEONGGI)):
            parcel = ADDRESS_ROWS[pnu][0]
            footprint = parcel.centroid.buffer(.000035, quad_segs=1)
            feature = dict(type='Feature', properties=dict(building_id=str(index)), geometry=mapping(footprint))
            db.execute('INSERT INTO buildings VALUES (?,?)', (index, json.dumps(feature)))
            w, s, e, n = footprint.bounds
            db.execute('INSERT INTO building_bounds VALUES (?,?,?,?,?)', (index, w, e, s, n))
        db.commit()


def planning_features(layer, bounds, _bucket):
    if layer == 'LT_C_UQ123':
        raise ValueError('planning_provider_error')
    if layer == 'LT_C_UQ121':
        return [], '2026-11-26T00:00:00Z', 0
    w, s, e, n = bounds
    dx, dy = (e - w) / 10, (n - s) / 10
    outer = box(w + dx, s + dy, w + 5 * dx, s + 5 * dy)
    hole = box(w + 2 * dx, s + 2 * dy, w + 3 * dx, s + 3 * dy)
    part = Polygon(outer.exterior.coords, [hole.exterior.coords])
    geometry = MultiPolygon([part, box(e - 3 * dx, n - 3 * dy, e - dx, n - dy)])
    return [dict(type='Feature', properties=dict(label='Synthetic planning'),
                 geometry=mapping(geometry))], '2026-11-26T00:00:00Z', 1


def serve():
    with TemporaryDirectory() as temporary:
        index = Path(temporary) / 'fixture.sqlite'
        create_index(index)
        path = index
        identity = nullcontext() if os.environ.get('ATLAS_CATALOG_ONLY') else use_synthetic_catalog()
        with identity, \
                patch('services.review_ui.atlas_parcels.candidate_response', side_effect=outlines), \
                patch('services.review_ui.server.query_buildings', side_effect=lambda qs, *, map_view=False: query(qs, path, map_view=map_view)), \
                patch('services.review_ui.atlas_planning.retrieve', side_effect=planning_features):
            for line in sys.stdin:
                request = json.loads(line)
                path = index.with_suffix('.missing') if request['missingIndex'] else index
                print(json.dumps(exchange(request['path'], 18767, handler=InProcessHandler)), flush=True)


if __name__ == '__main__':
    serve()
