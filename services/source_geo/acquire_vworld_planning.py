"""Resume a serial VWorld acquisition through a private loopback worker.

Requires SOURCE_GEO_POSTGRES_DSN and the IAP-forwarded VWORLD_WORKER_PORT.
"""
import argparse
import hashlib
import json
import math
import os
import re
import socket
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from shapely.geometry import box, shape

from services.review_ui.atlas_planning import LAYERS, parse_page

EDITION = os.environ.get('PLANNING_BOUNDARY_EDITION', 'sgis-2025q2-11-31')
BASE_SNAPSHOT = os.environ.get('PLANNING_BASE_SNAPSHOT')
DATASET = os.environ.get('PLANNING_DATASET', 'vworld:planning:20261201')
if not re.fullmatch(r'vworld:planning:[A-Za-z0-9_-]{1,64}', DATASET):
    raise ValueError('invalid_planning_dataset')
CONFIG = {'dataset': DATASET, 'boundary_edition': EDITION, 'grid_degrees': 0.03,
          'layers': sorted(LAYERS), 'page_size': 100, 'worker_concurrency': 1}
if BASE_SNAPSHOT:
    CONFIG['base_snapshot'] = BASE_SNAPSHOT
DIGEST = hashlib.sha256(json.dumps(CONFIG, sort_keys=True).encode()).hexdigest()
SID = DATASET + ':' + DIGEST


def subdivisions(bounds):
    x0, y0, x1, y1 = bounds
    xm, ym = (x0+x1)/2, (y0+y1)/2
    return [(x0,y0,xm,ym), (xm,y0,x1,ym), (x0,ym,xm,y1), (xm,ym,x1,y1)]


def tiles(bounds, geometry):
    x0,y0,x1,y1 = bounds
    nx, ny = max(1,math.ceil((x1-x0)/.03)), max(1,math.ceil((y1-y0)/.03))
    for i in range(nx):
        for j in range(ny):
            b = (x0+(x1-x0)*i/nx, y0+(y1-y0)*j/ny,
                 x0+(x1-x0)*(i+1)/nx, y0+(y1-y0)*(j+1)/ny)
            if geometry.intersects(box(*b)):
                yield i,j,b


def boundary_grid(db, edition):
    expected = db.execute("""SELECT provenance->'source'->'counts'->>'sigungu'
        FROM geo.administrative_editions WHERE edition=%s AND NOT synthetic""", (edition,)).fetchone()
    rows = db.execute("""SELECT code,public.ST_AsGeoJSON(public.ST_Transform(geom,4326))
        FROM geo.administrative_boundaries WHERE edition=%s AND level='sigungu' ORDER BY code""", (edition,)).fetchall()
    if not expected or not expected[0] or not rows or len(rows) != int(expected[0]):
        raise ValueError('planning_boundary_edition_incomplete')
    return rows


def seed_from_base(cur, snapshot, base, edition):
    metadata = cur.execute("""SELECT s.metadata FROM evidence.source_snapshots s
        JOIN geo.planning_validated_editions v ON v.snapshot_id=s.snapshot_id
        WHERE s.snapshot_id=%s AND v.scope='planning' AND s.status='observed'""", (base,)).fetchone()
    if not metadata or metadata[0]['grid_degrees'] != CONFIG['grid_degrees'] or metadata[0]['layers'] != CONFIG['layers']:
        raise ValueError('planning_base_snapshot_incompatible')
    old_edition = metadata[0]['boundary_edition']
    if cur.execute("""SELECT 1 FROM geo.administrative_boundaries old
        LEFT JOIN geo.administrative_boundaries new ON new.edition=%s AND new.level=old.level AND new.code=old.code
        WHERE old.edition=%s AND old.level='sigungu'
          AND (new.code IS NULL OR NOT public.ST_Equals(old.geom,new.geom)) LIMIT 1""",
        (edition, old_edition)).fetchone():
        raise ValueError('planning_base_grid_changed')
    cur.execute("""INSERT INTO evidence.source_records
        SELECT %s,record_key,source_identifier,status,payload
        FROM evidence.source_records WHERE snapshot_id=%s""", (snapshot, base))
    cur.execute("""INSERT INTO geo.planning_zones
        SELECT %s,source_key,zone_code,zone_name,status,attributes,geom
        FROM geo.planning_zones WHERE snapshot_id=%s""", (snapshot, base))


def initialise(conn):
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("""INSERT INTO evidence.source_snapshots(snapshot_id,source_id,sha256,acquired_at,status,metadata)
            VALUES (%s,%s,%s,now(),'acquiring',%s) ON CONFLICT DO NOTHING""", (SID,DATASET,DIGEST,Jsonb(CONFIG)))
        created = cur.rowcount == 1
        row = cur.execute('SELECT source_id,sha256,metadata FROM evidence.source_snapshots WHERE snapshot_id=%s',(SID,)).fetchone()
        if row != (DATASET,DIGEST,CONFIG):
            raise ValueError('acquisition configuration conflict')
        boundaries = boundary_grid(cur, EDITION)
        if created and BASE_SNAPSHOT:
            seed_from_base(cur, SID, BASE_SNAPSHOT, EDITION)
        existing = {key: payload for key, payload in cur.execute("""SELECT record_key,payload
            FROM evidence.source_records WHERE snapshot_id=%s AND status='planning_partition'""", (SID,))}
        rows=[]
        for code, data in boundaries:
            geom=shape(json.loads(data))
            for i,j,b in tiles(geom.bounds,geom):
                for layer in LAYERS:
                    key=f'{layer}:{code}:{i}:{j}'
                    payload={'layer':layer,'region':code[:2], 'admin_code':code,'bounds':b,'depth':0,'state':'pending'}
                    if key in existing and existing[key]['bounds'] != list(b):
                        raise ValueError('planning_existing_grid_changed')
                    if key not in existing:
                        rows.append((SID,key,code,Jsonb(payload)))
        with cur.connection.cursor() as batch:
            batch.executemany("""INSERT INTO evidence.source_records(snapshot_id,record_key,source_identifier,status,payload)
                VALUES (%s,%s,%s,'planning_partition',%s) ON CONFLICT DO NOTHING""",rows)
    return len(rows)


def fetch(worker, layer, bounds):
    features=[]; total0=None
    for page in range(1,6):
        worker.stdin.write(json.dumps({'layer':layer,'bounds':bounds,'page':page})+'\n'); worker.stdin.flush()
        line=worker.stdout.readline()
        if not line:
            raise RuntimeError('worker_terminated')
        result=json.loads(line)
        if result.get('http') != 200:
            raise RuntimeError('worker_http_or_transport:'+str(result.get('http',result.get('transport_error'))) + ':' + str(result.get('input_length')) + ':' + str(result.get('starts_object'))+':'+str(result.get('short_input_codes')))
        if result.get('non_json'):
            raise RuntimeError('provider_non_json:'+str(result.get('content_type'))+':'+str(result.get('bytes')))
        body=result['body']; data=body.get('response',{})
        if data.get('status') not in ('OK','NOT_FOUND'):
            raise RuntimeError('provider_error:'+str(data.get('error',{}).get('code','unknown')))
        try:
            rows,total,pages=parse_page(body,page)
        except ValueError as exc:
            if str(exc)=='planning_feature_limit': return None, page
            raise RuntimeError(str(exc)) from exc
        if total >= 500: return None, page
        if total0 is not None and total != total0: raise RuntimeError('provider_total_changed')
        total0=total; features.extend(rows)
        if page >= pages: return features,page
    raise RuntimeError('pagination_incomplete')


def write_partition(conn, key, payload, features, requests):
    invalid=[]; conflicts=[]; duplicate_response=[]; seen=set(); duplicates=0; inserted=0
    observed=datetime.now(timezone.utc).isoformat()
    with conn.transaction(), conn.cursor() as cur:
        valid=[]
        for ordinal,feature in enumerate(features):
            fid=feature.get('id'); raw=feature.get('properties'); geometry=feature.get('geometry')
            try:
                g=shape(geometry)
                if not isinstance(fid,str) or not fid.startswith(payload['layer']+'.') or not isinstance(raw,dict) or g.is_empty or not g.is_valid or g.geom_type not in ('Polygon','MultiPolygon') or not g.intersects(box(*payload['bounds'])):
                    raise ValueError('invalid feature')
            except Exception:
                invalid.append(str(fid))
                cur.execute("""INSERT INTO evidence.source_records VALUES (%s,%s,%s,'planning_invalid',%s)
                    ON CONFLICT DO NOTHING""",(SID,key+':invalid:'+str(ordinal),str(fid),Jsonb(feature)))
                continue
            attrs={'layer':payload['layer'],'provider_id':fid,'properties':raw,'source_crs':'EPSG:4326',
                   'first_observed_at':observed,'first_partition':key}
            if fid in seen:
                duplicate_response.append(fid)
            seen.add(fid)
            valid.append({'id':fid,'raw':raw,'attributes':attrs,'geometry':geometry,'ordinal':ordinal,'feature':feature})
        if valid:
            values=Jsonb(valid)
            inserted_ids={row[0] for row in cur.execute("""INSERT INTO geo.planning_zones
                (snapshot_id,source_key,zone_code,zone_name,status,attributes,geom)
                SELECT %s, v->>'id', v->'raw'->>'atrb_se',
                  COALESCE(v->'raw'->>'dgm_nm',v->'raw'->>'uname'),
                  'vworld_spatial_unverified',v->'attributes',
                  public.ST_Transform(public.ST_SetSRID(public.ST_GeomFromGeoJSON(v->'geometry'),4326),5186)
                FROM jsonb_array_elements(%s::jsonb) AS t(v)
                ON CONFLICT DO NOTHING RETURNING source_key""",(SID,values)).fetchall()}
            inserted=len(inserted_ids)
            compared=cur.execute("""SELECT v->>'id',
                z.attributes->'properties'=v->'raw' AND public.ST_Equals(z.geom,
                public.ST_Transform(public.ST_SetSRID(public.ST_GeomFromGeoJSON(v->'geometry'),4326),5186))
                FROM jsonb_array_elements(%s::jsonb) WITH ORDINALITY AS t(v,n)
                LEFT JOIN geo.planning_zones z ON z.snapshot_id=%s AND z.source_key=v->>'id'
                ORDER BY n""",(values,SID)).fetchall()
            first=set()
            for item,(fid,equal) in zip(valid,compared,strict=True):
                if not equal:
                    conflicts.append(fid)
                    cur.execute("""INSERT INTO evidence.source_records VALUES (%s,%s,%s,'planning_conflict',%s)
                        ON CONFLICT DO NOTHING""",(SID,key+':conflict:'+str(item['ordinal']),fid,Jsonb(item['feature'])))
                elif fid in inserted_ids and fid not in first:
                    first.add(fid)
                else:
                    duplicates+=1
        payload.update(state='partial' if invalid or conflicts or duplicate_response else 'success' if features else 'empty',
                       acquired_at=observed, requests=requests, returned=len(features), inserted=inserted,
                       duplicates=duplicates, invalid_ids=invalid, conflict_ids=conflicts,
                       duplicate_response_ids=duplicate_response)
        cur.execute('UPDATE evidence.source_records SET payload=%s WHERE snapshot_id=%s AND record_key=%s',
                    (Jsonb(payload),SID,key))
    return payload


def run(conn, worker, limit, regions=(), layers=()):
    done=0
    while limit is None or done<limit:
        row=conn.execute("""SELECT record_key,payload FROM evidence.source_records WHERE snapshot_id=%s
            AND status='planning_partition' AND payload->>'state'='pending'
            AND (NOT %s OR payload->>'region'=ANY(%s))
            AND (NOT %s OR payload->>'layer'=ANY(%s))
            ORDER BY record_key LIMIT 1""", (SID, bool(regions), list(regions), bool(layers), list(layers))).fetchone()
        if not row: break
        key,payload=row
        try:
            features,requests=fetch(worker,payload['layer'],payload['bounds'])
            if features is None:
                if payload['depth']>=12: raise RuntimeError('subdivision_depth_exceeded')
                with conn.transaction(), conn.cursor() as cur:
                    for n,b in enumerate(subdivisions(payload['bounds'])):
                        child=dict(payload,bounds=b,depth=payload['depth']+1,state='pending')
                        cur.execute("INSERT INTO evidence.source_records VALUES (%s,%s,%s,'planning_partition',%s) ON CONFLICT DO NOTHING",
                                    (SID,key+'.'+str(n),payload['admin_code'],Jsonb(child)))
                    payload.update(state='split',requests=requests)
                    cur.execute('UPDATE evidence.source_records SET payload=%s WHERE snapshot_id=%s AND record_key=%s',(Jsonb(payload),SID,key))
            else: write_partition(conn,key,payload,features,requests)
            done+=1
            print(json.dumps({'partition':key,'state':payload['state'],'processed':done},ensure_ascii=False),flush=True)
        except Exception as exc:
            payload.update(state='failed',error=str(exc)[:200],failed_at=datetime.now(timezone.utc).isoformat())
            with conn.transaction():
                conn.execute('UPDATE evidence.source_records SET payload=%s WHERE snapshot_id=%s AND record_key=%s',(Jsonb(payload),SID,key))
            print(json.dumps({'partition':key,'state':'failed','error':str(exc)[:200]}),flush=True)
            raise
    return done


def recover_invalid_evidence(conn, worker):
    """Refetch only partial partitions missing isolated source features."""
    rows = conn.execute("""SELECT r.record_key,r.payload FROM evidence.source_records r
        WHERE r.snapshot_id=%s AND r.status='planning_partition' AND r.payload->>'state'='partial'
        AND jsonb_array_length(coalesce(r.payload->'invalid_ids','[]'::jsonb)) >
          (SELECT count(*) FROM evidence.source_records i WHERE i.snapshot_id=r.snapshot_id
           AND ((i.status='planning_invalid' AND left(i.record_key,length(r.record_key)+9)=r.record_key||':invalid:')
             OR (i.status='planning_invalid_recovery' AND left(i.record_key,length(r.record_key)+18)=r.record_key||':invalid-recovery:')))
        ORDER BY r.record_key""", (SID,)).fetchall()
    for key, payload in rows:
        features, requests = fetch(worker, payload['layer'], payload['bounds'])
        if features is None:
            raise RuntimeError('recovery_response_requires_subdivision:' + key)
        wanted = set(payload['invalid_ids'])
        recovered = [f for f in features if str(f.get('id')) in wanted]
        if {str(f.get('id')) for f in recovered} != wanted:
            raise RuntimeError('recovery_feature_missing_or_changed:' + key)
        with conn.transaction():
            for feature in recovered:
                fid = str(feature['id'])
                conn.execute("""INSERT INTO evidence.source_records VALUES
                    (%s,%s,%s,'planning_invalid_recovery',%s) ON CONFLICT DO NOTHING""",
                    (SID, key+':invalid-recovery:'+hashlib.sha256(fid.encode()).hexdigest(), fid,
                     Jsonb({'feature':feature,'requests':requests,'recovered_at':datetime.now(timezone.utc).isoformat()})))
        print(json.dumps({'partition':key,'recovered':len(recovered),'requests':requests}), flush=True)


def reconcile_geometry(conn):
    """Apply the same transactional repair policy after future acquisitions."""
    sql = (Path(__file__).with_name('recover_vworld_planning.sql')).read_text(encoding='utf8')
    conn.execute("SELECT set_config('urf.planning_snapshot',%s,false)", (SID,))
    conn.execute(sql)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit',type=int)
    parser.add_argument('--region', action='append', default=[], help='Limit this run to a SGIS province code')
    parser.add_argument('--layer', action='append', choices=sorted(LAYERS), default=[], help='Limit this run to a planning layer')
    parser.add_argument('--limit-per-region', type=int, help='Bound acquisition independently for each selected province')
    parser.add_argument('--retry-failed',action='store_true')
    parser.add_argument('--recover-invalid-evidence',action='store_true')
    args=parser.parse_args()
    if args.limit_per_region is not None and (args.limit_per_region < 1 or not args.region or args.limit is not None):
        parser.error('--limit-per-region requires --region and cannot be combined with --limit')
    dsn=os.environ['SOURCE_GEO_POSTGRES_DSN']
    worker_port=int(os.environ['VWORLD_WORKER_PORT'])
    with psycopg.connect(dsn,autocommit=True) as conn:
        if conn.execute('SELECT current_database()').fetchone()[0]!='source_geo': raise ValueError('wrong database')
        if not conn.execute('SELECT pg_try_advisory_lock(hashtext(%s))',(DATASET,)).fetchone()[0]:
            raise RuntimeError('planning_collector_already_running')
        if conn.execute('SELECT 1 FROM geo.planning_validated_editions WHERE snapshot_id=%s', (SID,)).fetchone():
            raise RuntimeError('planning_edition_already_validated')
        print('initial_partitions',initialise(conn),flush=True)
        if args.retry_failed:
            conn.execute("UPDATE evidence.source_records SET payload=jsonb_set(payload,'{state}',to_jsonb('pending'::text)) WHERE snapshot_id=%s AND status='planning_partition' AND payload->>'state'='failed'",(SID,))
        with socket.create_connection(('127.0.0.1',worker_port),timeout=60) as sock:
            sock.settimeout(120)
            with sock.makefile('rw',encoding='utf8',newline='\n',buffering=1) as stream:
                class Worker:
                    stdin=stream
                    stdout=stream
                if args.recover_invalid_evidence:
                    recover_invalid_evidence(conn,Worker())
                elif args.limit_per_region is not None:
                    for region in dict.fromkeys(args.region):
                        for layer in dict.fromkeys(args.layer or [None]):
                            run(conn, Worker(), args.limit_per_region, [region], [layer] if layer else ())
                else:
                    run(conn, Worker(), args.limit, args.region, args.layer)
        if not args.recover_invalid_evidence:
            reconcile_geometry(conn)


if __name__=='__main__': main()
