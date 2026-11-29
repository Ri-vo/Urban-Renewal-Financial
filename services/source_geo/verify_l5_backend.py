"""Compare retained SQLite and PostgreSQL via actual local HTTP; no data writes.

Set URF_SOURCE_GEO_POSTGRES_DSN, ATLAS_PARCEL_INDEX and ATLAS_BUILDING_INDEX.
The database connection may be an operator-provided temporary IAP tunnel.
"""
import json
import os
import threading
from http.server import ThreadingHTTPServer
from time import perf_counter
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

import psycopg
from shapely.geometry import shape

from services.review_ui.server import Handler
from services.review_ui.source_geo_postgres import connection, native_bounds


def request(port, path):
    start = perf_counter()
    try:
        with urlopen(f'http://127.0.0.1:{port}{path}', timeout=60) as response:
            return response.status, json.load(response), round((perf_counter()-start)*1000, 1)
    except HTTPError as error:
        return error.code, json.load(error), round((perf_counter()-start)*1000, 1)


def compare_features(file_result, database_result, key):
    left = {feature['properties'][key]: feature for feature in file_result['features']}
    right = {feature['properties'][key]: feature for feature in database_result['features']}
    assert left.keys() == right.keys(), f'{key} identities differ'
    maximum = 0.0
    for identity in left:
        assert left[identity]['properties'] == right[identity]['properties'], f'{key} properties differ'
        distance = shape(left[identity]['geometry']).hausdorff_distance(shape(right[identity]['geometry']))
        maximum = max(maximum, distance)
    assert maximum < 1e-8, f'{key} geometry differs by {maximum} degrees'
    return {'records': len(left), 'max_geometry_distance_degrees': maximum}


def plan(db, query, params):
    doc, = db.execute('EXPLAIN (ANALYZE, FORMAT JSON) ' + query, params).fetchone()
    root = doc[0]
    indexes = []
    def visit(node):
        if 'Index Name' in node:
            indexes.append(node['Index Name'])
        for child in node.get('Plans', []):
            visit(child)
    visit(root['Plan'])
    return {'execution_ms': root['Execution Time'], 'indexes': indexes}


def main():
    for key in ('URF_SOURCE_GEO_POSTGRES_DSN', 'ATLAS_PARCEL_INDEX', 'ATLAS_BUILDING_INDEX'):
        if not os.environ.get(key):
            raise SystemExit(f'{key} is required')
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    report = {'comparisons': [], 'database': {}}
    try:
        cases = [
            ('pnu', '/api/atlas/address-search?pnu=1111010100100010000', None),
            ('candidate_outlines', '/api/atlas/candidate-outlines', 'pnu'),
            ('address', '/api/atlas/address-search?' + urlencode({'q': '서울특별시 종로구 청운동 1'}), 'pnu'),
            ('address_suffix', '/api/atlas/address-search?' + urlencode({'q': '청운동 1'}), 'pnu'),
            ('seoul_parcels', '/api/atlas/parcels?bbox=126.975,37.570,126.977,37.572&zoom=17', 'pnu'),
            ('seoul_buildings', '/api/atlas/buildings?bbox=126.975,37.570,126.977,37.572&zoom=17', 'building_id'),
            ('gyeonggi_parcels', '/api/atlas/parcels?bbox=127.164,37.2132,127.165,37.2142&zoom=17', 'pnu'),
            ('gyeonggi_buildings', '/api/atlas/buildings?bbox=127.164,37.2132,127.165,37.2142&zoom=17', 'building_id'),
            ('catalog', '/api/atlas/catalog?province=%EC%84%9C%EC%9A%B8%ED%8A%B9%EB%B3%84%EC%8B%9C&page=1&page_size=20', None),
            ('catalog_search', '/api/atlas/catalog?q=%EA%B3%A0%EC%B2%99&page_size=100', None),
            ('membership', '/api/atlas/membership?pnu=1153010600100630006', None),
            ('b1_recorded_source', '/api/review/source?case=recorded', None),
        ]
        if os.environ.get('P32_MARKET_SNAPSHOT'):
            if not os.environ.get('URF_P32_SNAPSHOT_SHA256'):
                raise SystemExit('URF_P32_SNAPSHOT_SHA256 is required for P32 PostgreSQL comparison')
            cases.append(('p32_retained_snapshot', '/api/p32/market-evidence?site=gocheok4&scope=district&months=12', None))
        for label, path, key in cases:
            os.environ['URF_SOURCE_GEO_MODE'] = 'file'
            file_code, file_result, file_ms = request(server.server_port, path)
            os.environ['URF_SOURCE_GEO_MODE'] = 'postgres'
            db_code, db_result, db_ms = request(server.server_port, path)
            assert file_code == db_code == 200, f'{label} HTTP {file_code}/{db_code}'
            if key:
                detail = compare_features(file_result, db_result, key)
                for field in ('state', 'coverage', 'partial_reasons', 'source_editions', 'sources'):
                    assert file_result.get(field) == db_result.get(field), f'{label} {field} differs'
            else:
                assert file_result == db_result, f'{label} response differs'
                detail = {'exact': True}
            report['comparisons'].append({'case': label, 'file_http_ms': file_ms,
                                           'database_http_ms': db_ms, **detail})
        with connection() as db:
            user, readonly = db.execute("SELECT current_user,current_setting('transaction_read_only')").fetchone()
            report['database'].update(user=user, transaction_read_only=readonly)
            pnu = '1111010100100010000'
            bounds = native_bounds((126.975,37.570,126.977,37.572))
            report['database']['pnu_plan'] = plan(db, 'SELECT pnu FROM geo.parcels WHERE edition=%s AND pnu=%s', ('AL_D002_11_20261108',pnu))
            report['database']['address_plan'] = plan(db,
                'SELECT pnu FROM geo.parcels WHERE edition=%s AND reverse(address)=%s LIMIT 20',
                ('AL_D002_11_20261108', '서울특별시 종로구 청운동 1'[::-1]))
            for name, table in [('parcel', 'parcels'), ('building', 'buildings')]:
                report['database'][name+'_viewport_plan'] = plan(db,
                    f'SELECT count(*) FROM geo.{table} WHERE geom && public.ST_MakeEnvelope(%s,%s,%s,%s,5186)', bounds)
            size, = db.execute('SELECT pg_database_size(current_database())').fetchone()
            report['database']['database_bytes'] = size
        # Verify grants independently of the session's read-only default.
        with psycopg.connect(os.environ['URF_SOURCE_GEO_POSTGRES_DSN'],
                             options='-c default_transaction_read_only=off') as db:
            try:
                db.execute('DELETE FROM geo.parcels WHERE false')
                raise AssertionError('reader can delete')
            except psycopg.errors.InsufficientPrivilege:
                report['database']['write_denied'] = True
                db.rollback()
        original_dsn = os.environ['URF_SOURCE_GEO_POSTGRES_DSN']
        try:
            os.environ['URF_SOURCE_GEO_POSTGRES_DSN'] = 'host=127.0.0.1 port=1 dbname=source_geo user=invalid connect_timeout=1'
            for path in ('/api/atlas/address-search?pnu=1111010100100010000', '/api/atlas/catalog?page=1',
                         '/api/atlas/buildings?bbox=126.975,37.570,126.977,37.572&zoom=17'):
                assert request(server.server_port, path)[0] == 503, 'database failure must not fall back'
            report['database']['connection_failure_http'] = 503
        finally:
            os.environ['URF_SOURCE_GEO_POSTGRES_DSN'] = original_dsn
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()
