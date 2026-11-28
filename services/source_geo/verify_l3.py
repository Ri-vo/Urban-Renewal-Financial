"""Read-only DB-L3 reconciliation and representative spatial-query verification."""
import argparse
import json
import os
import time
from contextlib import closing
from pathlib import Path

import psycopg
from pyproj import Transformer
from shapely import from_wkb
from shapely.geometry import box, shape
from shapely.ops import transform
from services.source_geo.ingest import read_index
from services.source_geo.run_batches import building_prefix, parcel_prefix


def counts(conn):
    out={}
    with conn.cursor() as cur:
        for table in ('parcels','buildings'):
            start=time.perf_counter()
            cur.execute(f'''SELECT edition,count(*),count(*) FILTER (WHERE public.ST_SRID(geom)<>5186),
                  count(*) FILTER (WHERE NOT public.ST_IsValid(geom)),
                  count(*) FILTER (WHERE public.GeometryType(geom)='MULTIPOLYGON')
                  FROM geo.{table} GROUP BY edition ORDER BY edition''')
            out[table]={'rows':cur.fetchall(),'seconds':round(time.perf_counter()-start,2)}
        cur.execute("""SELECT count(*) FILTER (WHERE pnu IS DISTINCT FROM CASE
                       WHEN attributes->>'pnu' ~ '^[0-9]{19}$' THEN attributes->>'pnu' ELSE NULL END),
                       count(*) FILTER (WHERE source_id IS DISTINCT FROM attributes->>'source_id'),
                       count(*) FILTER (WHERE source_shard||':'||source_row::text IS DISTINCT FROM attributes->>'building_id'),
                       count(*) FILTER (WHERE pnu IS NULL) FROM geo.buildings""")
        out['building_identifier_discrepancies_and_null_pnu']=cur.fetchone()
        if any(out['building_identifier_discrepancies_and_null_pnu'][:3]):raise ValueError('building identifiers do not match preserved source')
        if any(row[2] or row[3] for table in ('parcels','buildings') for row in out[table]['rows']):raise ValueError('spatial invalidity or SRID mismatch')
        for table in ('parcels','buildings','planning_zones'):
            cur.execute('SELECT pg_table_size(%s::regclass),pg_indexes_size(%s::regclass),pg_total_relation_size(%s::regclass)',(f'geo.{table}',)*3)
            out.setdefault(table,{})['sizes']=cur.fetchone()
        cur.execute("SELECT pg_relation_size('geo.parcels_geom_gist'),pg_relation_size('geo.buildings_geom_gist')")
        out['spatial_index_sizes']=cur.fetchone()
        cur.execute("SELECT count(*),count(*) FILTER (WHERE geom IS NULL),count(*) FILTER (WHERE status='attribute_only_unverified') FROM geo.planning_zones")
        out['planning_zones']['counts']=cur.fetchone()
        cur.execute("SELECT count(*) FROM evidence.source_records WHERE status='malformed_source_row'")
        out['planning_malformed_fragments']=cur.fetchone()[0]
    return out


def building_samples(conn,index):
    ids=(1,50000,695701,695702,1000000,1695695,1695696,1993884,1993885,2993871)
    inverse=Transformer.from_crs(4326,5186,always_xy=True);matched=0;max_difference=0.0
    with closing(read_index(index)) as sq,conn.cursor() as cur:
        for index_id in ids:
            row=sq.execute('SELECT feature FROM buildings WHERE id=?',(index_id,)).fetchone()
            if row is None:raise ValueError('building sample absent from index')
            data=json.loads(row[0]);props=data['properties'];shard,source_row=props['building_id'].rsplit(':',1)
            edition=shard.split('(')[0];expected=transform(inverse.transform,shape(data['geometry']))
            cur.execute('SELECT public.ST_AsBinary(geom),pnu,source_id FROM geo.buildings WHERE edition=%s AND source_shard=%s AND source_row=%s',(edition,shard,int(source_row)))
            found=cur.fetchone()
            if not found:raise ValueError('building sample absent from PostGIS')
            actual=from_wkb(bytes(found[0]));difference=expected.hausdorff_distance(actual);max_difference=max(max_difference,difference)
            raw_pnu=props.get('pnu');pnu=raw_pnu if isinstance(raw_pnu,str) and len(raw_pnu)==19 and raw_pnu.isascii() and raw_pnu.isdigit() else None
            if difference>0.0001 or found[1]!=pnu or found[2]!=props.get('source_id'):raise ValueError('building sample differs from index')
            matched+=1
    return {'matched':matched,'max_hausdorff_m':max_difference,'tolerance_m':0.0001}


def viewport(conn,indexdir):
    with conn.cursor() as cur:
        cur.execute("SELECT public.ST_X(public.ST_PointOnSurface(geom)),public.ST_Y(public.ST_PointOnSurface(geom)) FROM geo.parcels WHERE edition=%s AND pnu=%s",('AL_D002_11_20261108','1153010600101480001'))
        center=cur.fetchone()
        if not center:raise ValueError('viewport anchor parcel missing')
        x,y=center;bounds=(x-200,y-200,x+200,y+200);envelope=box(*bounds);plans={}
        for table in ('parcels','buildings'):
            q=f'''SELECT count(*) FROM geo.{table} WHERE geom && public.ST_MakeEnvelope(%s,%s,%s,%s,5186)
                 AND public.ST_Intersects(geom,public.ST_MakeEnvelope(%s,%s,%s,%s,5186))'''
            cur.execute(q,bounds*2);value=cur.fetchone()[0]
            cur.execute('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '+q,bounds*2);plan=cur.fetchone()[0][0]
            plans[table]={'postgis_count':value,'execution_ms':plan['Execution Time'],'plan':plan['Plan']}
        cur.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM geo.parcels WHERE edition=%s AND pnu=%s",('AL_D002_11_20261108','1153010600101480001'))
        pnu_plan=cur.fetchone()[0][0]
    expected_parcels=0
    for region in ('11','41'):
        with closing(read_index(indexdir/f'parcels-{region}.sqlite')) as sq:
            for (blob,) in sq.execute('''SELECT p.geometry FROM parcel p JOIN parcel_bounds b ON b.id=p.id
                  WHERE b.minx<=? AND b.maxx>=? AND b.miny<=? AND b.maxy>=?''',(bounds[2],bounds[0],bounds[3],bounds[1])):
                expected_parcels+=int(from_wkb(bytes(blob)).intersects(envelope))
    to_geographic=Transformer.from_crs(5186,4326,always_xy=True);to_native=Transformer.from_crs(4326,5186,always_xy=True)
    west,south,east,north=to_geographic.transform_bounds(*bounds,densify_pts=21)
    expected_buildings=0
    with closing(read_index(indexdir/'buildings-ready.sqlite')) as sq:
        for (feature,) in sq.execute('''SELECT p.feature FROM buildings p JOIN building_bounds b ON b.id=p.id
                  WHERE b.minx<=? AND b.maxx>=? AND b.miny<=? AND b.maxy>=?''',(east,west,north,south)):
            expected_buildings+=int(transform(to_native.transform,shape(json.loads(feature)['geometry'])).intersects(envelope))
    if plans['parcels']['postgis_count']!=expected_parcels or plans['buildings']['postgis_count']!=expected_buildings:
        raise ValueError('PostGIS viewport differs from SQLite spatial results')
    return {'bounds_5186':bounds,'parcels':plans['parcels'],'buildings':plans['buildings'],
            'sqlite_counts':{'parcels':expected_parcels,'buildings':expected_buildings},
            'pnu_lookup_ms':pnu_plan['Execution Time'],'pnu_plan':pnu_plan['Plan']}


def main():
    p=argparse.ArgumentParser();p.add_argument('--part',choices=('counts','building-samples','viewport','parcel-prefix','building-prefix'),required=True)
    p.add_argument('--indexdir',type=Path,required=True);p.add_argument('--region',choices=('11','41'));p.add_argument('--cursor',type=int);p.add_argument('--start-id',type=int,default=0);p.add_argument('--dsn-env',default='SOURCE_GEO_POSTGRES_DSN');a=p.parse_args()
    if not os.environ.get(a.dsn_env):p.error('DSN environment variable is not set')
    with psycopg.connect(os.environ[a.dsn_env],autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            if cur.fetchone()[0]!='source_geo':raise ValueError('wrong target database')
        if a.part=='counts':result=counts(conn)
        elif a.part=='building-samples':result=building_samples(conn,a.indexdir/'buildings-ready.sqlite')
        elif a.part=='viewport':result=viewport(conn,a.indexdir)
        elif a.part=='parcel-prefix':result=parcel_prefix(conn,a.indexdir/f'parcels-{a.region}.sqlite',f'AL_D002_{a.region}_20261108',a.cursor)
        else:result=building_prefix(conn,a.indexdir/'buildings-ready.sqlite',f'AL_D010_{a.region}_20261109',a.region,a.start_id,a.cursor)
        print(json.dumps(result,ensure_ascii=False,default=str))


if __name__=='__main__':main()
