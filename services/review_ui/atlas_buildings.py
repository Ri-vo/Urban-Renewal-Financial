"""Read bounded AL_D010 building features from a locally prepared SQLite R-tree."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from shapely.errors import GEOSException
from shapely.geometry import box, shape

from .atlas_parcels import parse_viewport

MAX_FEATURES = 3000
MAP_MAX_FEATURES = 6000
# Product display groups for observed source codes; not a complete official codebook.
GROUPS = {'01000': 'detached', '02000': 'multifamily', '03000': 'neighborhood',
          '04000': 'neighborhood', '10000': 'education', '14000': 'office', '17000': 'industrial'}


def category(code, name):
    return GROUPS.get(code, 'unknown') if code and name else 'unknown'


def query(query_string, index_path=None, *, map_view=False):
    bounds, zoom = parse_viewport(query_string)
    result = {'type': 'FeatureCollection', 'state': 'unavailable', 'coverage': 'unknown',
              'features': [], 'source_editions': [], 'partial_reasons': []}
    if zoom < (15 if map_view else 16) or bounds[2] - bounds[0] > .1 or bounds[3] - bounds[1] > .1:
        result['state'] = 'zoom_in_required'
        return result
    path = index_path or os.environ.get('ATLAS_BUILDING_INDEX')
    if not path or not Path(path).is_file():
        return result
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)) as db:
            metadata = dict(db.execute('SELECT key, value FROM metadata'))
            if metadata.get('schema') != 'al_d010_v1':
                raise ValueError('unsupported index')
            west, south, east, north = bounds
            rows = db.execute('''SELECT b.feature FROM building_bounds r JOIN buildings b ON b.id=r.id
                WHERE r.maxx>=? AND r.minx<=? AND r.maxy>=? AND r.miny<=?
                ORDER BY b.id''', (west, east, south, north))
            window = box(*bounds)
            invalid = 0
            for row in rows:
                try:
                    feature = json.loads(row[0])
                    geometry = shape(feature['geometry'])
                    if geometry.is_empty or not geometry.is_valid:
                        invalid += 1
                    elif geometry.intersects(window):
                        if len(result['features']) == MAX_FEATURES:
                            result['partial_reasons'].append('feature_limit')
                            break
                        result['features'].append(feature)
                except (ValueError, TypeError, KeyError, AttributeError, GEOSException):
                    invalid += 1
            if invalid or int(metadata.get('invalid_count', '0')):
                result['partial_reasons'].append('invalid_geometries_skipped')
            if metadata.get('complete') != 'true':
                result['partial_reasons'].append('index_incomplete')
            result['source_editions'] = json.loads(metadata.get('source_editions', '[]'))
            result['state'] = 'partial' if result['partial_reasons'] else 'ok'
            result['coverage'] = 'partial' if result['partial_reasons'] else 'unknown'
    except (OSError, sqlite3.Error, ValueError, TypeError, json.JSONDecodeError):
        result.update(state='query_failed', features=[], partial_reasons=['index_unavailable'])
    return result
