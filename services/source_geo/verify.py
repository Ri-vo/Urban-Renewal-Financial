"""Read-only DB-L2 verification against the already validated parcel SQLite indexes."""
import argparse
import json
import os
from contextlib import closing
from pathlib import Path

import psycopg
from shapely import from_wkb
from shapely.geometry import box
from services.source_geo.ingest import read_index


def verify(conn, indices):
    with conn.cursor() as cur:
        cur.execute('''SELECT edition,pnu,public.ST_AsBinary(geom) FROM (
          (SELECT edition,pnu,geom FROM geo.parcels WHERE edition LIKE 'AL_D002_11_%' ORDER BY source_row LIMIT 4)
          UNION ALL (SELECT edition,pnu,geom FROM geo.parcels WHERE edition LIKE 'AL_D002_41_%' ORDER BY source_row LIMIT 4)
          UNION ALL (SELECT edition,pnu,geom FROM geo.parcels WHERE public.GeometryType(geom)='POLYGON' AND public.ST_NumInteriorRings(geom)>0 LIMIT 1)
          UNION ALL (SELECT edition,pnu,geom FROM geo.parcels WHERE public.GeometryType(geom)='MULTIPOLYGON' LIMIT 1)
        ) s''')
        rows=cur.fetchall()
        if len(rows)!=10:raise ValueError('expected both regions, a hole and a multipolygon in retained samples')
        comparisons=[]
        for edition,pnu,postgis_wkb in rows:
            region=edition.split('_')[2]
            with closing(read_index(indices[region])) as sq:
                row=sq.execute('SELECT geometry FROM parcel WHERE pnu=?',(pnu,)).fetchone()
            if row is None:raise ValueError('PNU missing from SQLite index')
            expected=from_wkb(bytes(row[0])); actual=from_wkb(bytes(postgis_wkb))
            if not expected.equals(actual):raise ValueError('parcel geometry differs from SQLite')
            point=expected.representative_point();outside=box(expected.bounds[2]+100,expected.bounds[3]+100,expected.bounds[2]+101,expected.bounds[3]+101)
            cur.execute('''SELECT public.ST_Contains(geom,public.ST_SetSRID(public.ST_MakePoint(%s,%s),5186)),
                                  public.ST_Intersects(geom,public.ST_MakeEnvelope(%s,%s,%s,%s,5186))
                           FROM geo.parcels WHERE edition=%s AND pnu=%s''',
                        (point.x,point.y,*outside.bounds,edition,pnu))
            observed=cur.fetchone()
            if observed!=(expected.contains(point),expected.intersects(outside)):raise ValueError('spatial predicate differs from SQLite geometry')
            comparisons.append({'edition':edition,'pnu':pnu,'geom_type':expected.geom_type,'holes':sum(len(p.interiors) for p in ([expected] if expected.geom_type=='Polygon' else expected.geoms))})
        expected_keys={
            ('catalog','redevelopment_projects'):'PRIMARY KEY (snapshot_id, source_row)',
            ('geo','parcels'):'PRIMARY KEY (edition, pnu)',
            ('geo','buildings'):'PRIMARY KEY (edition, source_shard, source_row)',
            ('geo','site_parcel_memberships'):'PRIMARY KEY (snapshot_id, site_key, parcel_edition, pnu)',
            ('market','apartment_transactions'):'PRIMARY KEY (snapshot_id, page_key, row_ordinal)',
            ('market','sale_announcements'):'PRIMARY KEY (snapshot_id, house_manage_no, pblanc_no)',
        }
        cur.execute("""SELECT n.nspname,c.relname,pg_get_constraintdef(k.oid) FROM pg_constraint k
                       JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace
                       WHERE k.contype='p' AND n.nspname IN ('catalog','evidence','geo','market')""")
        actual_keys={(a,b):definition for a,b,definition in cur.fetchall()}
        if any(actual_keys.get(key)!=value for key,value in expected_keys.items()):raise ValueError('primary key contract mismatch')
        cur.execute("""SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                       JOIN pg_index i ON i.indexrelid=c.oid JOIN pg_am a ON a.oid=c.relam
                       WHERE n.nspname='geo' AND a.amname='gist'""")
        if not {'parcels_geom_gist','buildings_geom_gist','planning_zones_geom_gist','spatial_references_geom_gist'} <= {r[0] for r in cur.fetchall()}:
            raise ValueError('missing spatial GiST index')
        cur.execute("""SELECT count(*) FROM pg_constraint k JOIN pg_namespace n ON n.oid=k.connamespace
                       WHERE n.nspname IN ('catalog','evidence','geo','market') AND k.contype='f'""")
        if cur.fetchone()[0]:raise ValueError('unexpected mandatory foreign key')
        cur.execute("SELECT count(*) FROM geo.site_parcel_memberships WHERE official_membership IS NOT NULL OR status <> 'reference_unverified'")
        if cur.fetchone()[0]!=0:raise ValueError('unverified membership was promoted')
        cur.execute("SELECT count(*) FROM geo.parcels WHERE public.ST_SRID(geom)<>5186 OR NOT public.ST_IsValid(geom)")
        if cur.fetchone()[0]:raise ValueError('invalid parcel geometry')
        cur.execute("SELECT count(*) FROM geo.buildings WHERE public.ST_SRID(geom)<>5186 OR NOT public.ST_IsValid(geom)")
        if cur.fetchone()[0]:raise ValueError('invalid building geometry')
    return {'sqlite_pnu_spatial_matches':len(comparisons),'hole_examples':sum(x['holes']>0 for x in comparisons),
            'multipolygon_examples':sum(x['geom_type']=='MultiPolygon' for x in comparisons),'membership_promotions':0,
            'primary_keys_checked':len(expected_keys),'gist_indexes_checked':4,'foreign_keys':0}


def main():
    p=argparse.ArgumentParser();p.add_argument('--seoul-index',required=True);p.add_argument('--gyeonggi-index',required=True);p.add_argument('--dsn-env',default='SOURCE_GEO_POSTGRES_DSN');a=p.parse_args()
    if not os.environ.get(a.dsn_env):p.error('DSN environment variable is not set')
    with psycopg.connect(os.environ[a.dsn_env]) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            if cur.fetchone()[0]!='source_geo':raise ValueError('refusing connection outside source_geo')
        print(json.dumps(verify(conn,{'11':Path(a.seoul_index),'41':Path(a.gyeonggi_index)})))


if __name__=='__main__':main()
