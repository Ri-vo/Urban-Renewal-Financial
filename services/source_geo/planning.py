"""Ingest retained planning CSV attributes without inferring geometry or legal status."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
from zipfile import ZipFile

import psycopg
from psycopg.types.json import Jsonb
from services.source_geo.ingest import snapshot


def rows_from_archive(path):
    with ZipFile(path) as outer:
        for nested_name in sorted(outer.namelist()):
            if not nested_name.lower().endswith('.zip'):raise ValueError('unexpected planning archive member')
            with ZipFile(io.BytesIO(outer.read(nested_name))) as inner:
                for member in sorted(inner.namelist()):
                    if not member.lower().endswith('.csv'):raise ValueError('unexpected nested planning member')
                    with inner.open(member) as binary:
                        reader=csv.reader(io.TextIOWrapper(binary,encoding='cp949',newline=''))
                        header=next(reader)
                        if not header or len(set(header))!=len(header):raise ValueError('invalid planning header')
                        for ordinal,values in enumerate(reader,1):
                            key=f'{nested_name}!{member}:{ordinal}'
                            if len(values)!=len(header):
                                yield key,None,{'member':member,'ordinal':ordinal,'columns':header,'values':values},True
                            else:
                                record=dict(zip(header,values))
                                name=record.get('area_nm') or record.get('ZONE_NAME') or None
                                yield key,name,{'member':member,'ordinal':ordinal,'record':record},False


def ingest(conn,path,batch_size=20000,check_disk=None,max_rows=None):
    if batch_size<1 or (max_rows is not None and max_rows<1):raise ValueError('batch size and max rows must be positive')
    path=Path(path)
    with conn.transaction(),conn.cursor() as cur:
        sid,digest=snapshot(cur,'planning:klip-upis-004',path,metadata={'file':path.name,'format':'nested CSV attributes','geometry':'unavailable'})
    total=inserted=malformed=malformed_inserted=0;batch=[]
    def flush(items):
        if check_disk:check_disk()
        with conn.transaction(),conn.cursor() as cur:
            cur.execute('CREATE TEMP TABLE planning_stage (source_key text,zone_name text,payload jsonb,malformed boolean) ON COMMIT DROP')
            with cur.copy('COPY planning_stage FROM STDIN') as cp:
                for key,name,payload,bad in items:cp.write_row((key,name,Jsonb(payload),bad))
            cur.execute("""INSERT INTO geo.planning_zones(snapshot_id,source_key,zone_code,zone_name,status,attributes,geom)
                           SELECT %s,source_key,NULL,zone_name,'attribute_only_unverified',payload,NULL
                           FROM planning_stage WHERE NOT malformed ON CONFLICT DO NOTHING""",(sid,));good=cur.rowcount
            cur.execute("""INSERT INTO evidence.source_records(snapshot_id,record_key,source_identifier,status,payload)
                           SELECT %s,source_key,NULL,'malformed_source_row',payload FROM planning_stage WHERE malformed
                           ON CONFLICT DO NOTHING""",(sid,));bad=cur.rowcount
            cur.execute("""SELECT count(*) FROM planning_stage s LEFT JOIN geo.planning_zones p ON p.snapshot_id=%s AND p.source_key=s.source_key
                           WHERE NOT s.malformed AND (p.source_key IS NULL OR p.zone_name IS DISTINCT FROM s.zone_name OR p.attributes IS DISTINCT FROM s.payload)""",(sid,))
            if cur.fetchone()[0]:raise ValueError('planning zone conflict differs from source')
            cur.execute("""SELECT count(*) FROM planning_stage s LEFT JOIN evidence.source_records r ON r.snapshot_id=%s AND r.record_key=s.source_key
                           WHERE s.malformed AND (r.record_key IS NULL OR r.payload IS DISTINCT FROM s.payload)""",(sid,))
            if cur.fetchone()[0]:raise ValueError('malformed planning record differs from source')
        return good,bad
    for item in rows_from_archive(path):
        if max_rows is not None and total>=max_rows:break
        total+=1;malformed+=int(item[3]);batch.append(item)
        if len(batch)>=batch_size:
            good,bad=flush(batch);inserted+=good;malformed_inserted+=bad;batch.clear()
            print(json.dumps({'processed':total,'inserted':inserted,'malformed':malformed}),flush=True)
    if batch:
        good,bad=flush(batch);inserted+=good;malformed_inserted+=bad
    return {'source_snapshot':sid,'sha256':digest,'parsed_records':total-malformed,'malformed_fragments':malformed,
            'inserted_zones':inserted,'inserted_source_fragments':malformed_inserted}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',type=Path,required=True);p.add_argument('--batch-size',type=int,default=20000);p.add_argument('--dsn-env',default='SOURCE_GEO_POSTGRES_DSN');a=p.parse_args()
    if not os.environ.get(a.dsn_env):p.error('DSN environment variable is not set')
    with psycopg.connect(os.environ[a.dsn_env],autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            if cur.fetchone()[0]!='source_geo':raise ValueError('refusing connection outside source_geo')
        print(json.dumps(ingest(conn,a.archive,a.batch_size),ensure_ascii=False))


if __name__=='__main__':main()
