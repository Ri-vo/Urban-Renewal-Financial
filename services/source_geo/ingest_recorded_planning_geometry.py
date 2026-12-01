"""Project the pinned B1 VWorld packet into planning_zones without re-fetching it."""
import hashlib
import json
import os

import psycopg
from psycopg.types.json import Jsonb
from shapely.geometry import shape

from services.review_ui.evidence_packets import R3_PLANNING


def ingest(conn):
    source_id, digest = R3_PLANNING['zones'][1]
    sid = f'{source_id}:{digest}'
    with conn.transaction(), conn.cursor() as cur:
        row = cur.execute("""SELECT s.sha256, r.payload->>'text' FROM evidence.source_snapshots s
            JOIN evidence.source_records r USING (snapshot_id)
            WHERE s.snapshot_id=%s AND r.record_key='document'""", (sid,)).fetchone()
        if not row or row[0] != digest or hashlib.sha256(row[1].encode('utf8')).hexdigest() != digest:
            raise ValueError('recorded planning packet missing or hash mismatch')
        response = json.loads(row[1])['response']
        features = response['result']['featureCollection']['features']
        if response['status'] != 'OK' or int(response['record']['total']) != 13 or len(features) != 13:
            raise ValueError('unexpected recorded planning packet')
        seen = set()
        inserted = 0
        for feature in features:
            key = feature['id']
            geom = shape(feature['geometry'])
            if key in seen or not key.startswith('LT_C_UQ111.') or geom.is_empty or not geom.is_valid or geom.geom_type not in ('Polygon', 'MultiPolygon'):
                raise ValueError('invalid or duplicate recorded feature')
            seen.add(key)
            raw = feature['properties']
            attributes = {'layer': 'LT_C_UQ111', 'provider_id': key, 'properties': raw,
                          'coverage': 'historical_gocheok_bbox_only', 'source_crs': 'EPSG:4326'}
            geometry = json.dumps(feature['geometry'], ensure_ascii=False)
            params = (sid, key, raw.get('atrb_se'), raw.get('dgm_nm') or raw.get('uname'),
                      Jsonb(attributes), geometry)
            cur.execute("""INSERT INTO geo.planning_zones(snapshot_id,source_key,zone_code,zone_name,status,attributes,geom)
                VALUES (%s,%s,%s,%s,'recorded_spatial_unverified',%s,
                    public.ST_Transform(public.ST_SetSRID(public.ST_GeomFromGeoJSON(%s),4326),5186))
                ON CONFLICT DO NOTHING""", params)
            inserted += cur.rowcount
            check = cur.execute("""SELECT zone_code IS NOT DISTINCT FROM %s AND zone_name IS NOT DISTINCT FROM %s
                AND status='recorded_spatial_unverified' AND attributes=%s AND
                public.ST_Equals(geom,public.ST_Transform(public.ST_SetSRID(public.ST_GeomFromGeoJSON(%s),4326),5186))
                FROM geo.planning_zones WHERE snapshot_id=%s AND source_key=%s""",
                (params[2], params[3], params[4], geometry, sid, key)).fetchone()
            if not check or not check[0]:
                raise ValueError('existing planning feature conflicts with recorded packet')
    return {'snapshot_id': sid, 'features': len(seen), 'inserted': inserted}


if __name__ == '__main__':
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        raise SystemExit('SOURCE_GEO_POSTGRES_DSN is not configured')
    with psycopg.connect(dsn, autocommit=True) as db:
        if db.execute('SELECT current_database()').fetchone()[0] != 'source_geo':
            raise ValueError('refusing connection outside source_geo')
        print(json.dumps(ingest(db)))
