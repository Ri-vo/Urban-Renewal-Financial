"""Run bounded, resumable DB-L3 batches after verifying the retained prefix."""
import argparse
import hashlib
import json
import os
import subprocess
import time
from contextlib import closing
from pathlib import Path

import psycopg
from services.source_geo.ingest import file_hash, ingest_buildings, ingest_parcels, read_index


def parcel_prefix(conn, index, edition, cursor):
    digest=hashlib.sha256();count=0
    with closing(read_index(index)) as sq:
        for pnu,shard,row in sq.execute('SELECT pnu,shard,source_row FROM parcel WHERE id<=? ORDER BY pnu',(cursor,)):
            digest.update(f'{pnu}\t{shard}\t{row}\n'.encode());count+=1
    with conn.cursor() as cur:
        cur.execute('SELECT count(*) FROM geo.parcels WHERE edition=%s',(edition,)); actual=cur.fetchone()[0]
        other=hashlib.sha256()
        with cur.copy('COPY (SELECT pnu,source_shard,source_row FROM geo.parcels WHERE edition=%s ORDER BY pnu) TO STDOUT',(edition,)) as copy:
            for chunk in copy:other.update(chunk)
    if count!=cursor or actual!=cursor or digest.digest()!=other.digest():raise ValueError('parcel prefix differs from SQLite')
    return digest.hexdigest()


def building_prefix(conn,index,edition,region,start,cursor):
    checksums={};count=0
    with closing(read_index(index)) as sq:
        for (feature,) in sq.execute('SELECT feature FROM buildings WHERE id>? AND id<=? ORDER BY id',(start,cursor)):
            data=json.loads(feature)['properties']; shard,row=data['building_id'].rsplit(':',1)
            if shard.split('_')[2]!=region:raise ValueError('building region cursor mismatch')
            checksums.setdefault(shard,hashlib.sha256()).update(f'{shard}\t{int(row)}\n'.encode());count+=1
    with conn.cursor() as cur:
        cur.execute('SELECT count(*),count(DISTINCT source_shard) FROM geo.buildings WHERE edition=%s',(edition,));actual,nshards=cur.fetchone()
        if actual!=count or count!=cursor-start or nshards!=len(checksums):raise ValueError('building prefix count differs from SQLite')
        for shard,digest in checksums.items():
            other=hashlib.sha256()
            with cur.copy('COPY (SELECT source_shard,source_row FROM geo.buildings WHERE edition=%s AND source_shard=%s ORDER BY source_row) TO STDOUT',(edition,shard)) as copy:
                for chunk in copy:other.update(chunk)
            if digest.digest()!=other.digest():raise ValueError('building prefix differs from SQLite')
    return {shard:value.hexdigest() for shard,value in checksums.items()}


def validate_proof(index,archive,proof_path):
    proof=json.loads(Path(proof_path).read_text(encoding='utf8'))
    shards = proof.get('shards') or []
    counts = {'source_rows': 'source', 'accepted': 'accepted', 'invalid': 'invalid', 'deleted': 'deleted'}
    if (proof.get('partial') is not False or not shards or not proof.get('accepted')
            or len({row['shard'] for row in shards}) != len(shards)
            or any(type(row[field]) is not int or row[field] < 0 for row in shards for field in counts.values())
            or any(row['source'] != row['accepted'] + row['invalid'] + row['deleted'] for row in shards)
            or any(proof.get(total) != sum(row[field] for row in shards) for total, field in counts.items())):
        raise ValueError('building replay proof incomplete')
    if file_hash(index)!=proof.get('index_sha256'):raise ValueError('building index hash differs from proof')
    archives={x['name']:x['sha256'] for x in proof['archives']}
    if file_hash(archive)!=archives.get(Path(archive).name):raise ValueError('building archive hash differs from proof')
    return proof


def probe_disk(argv,minimum):
    if not isinstance(argv,list) or not argv or not all(isinstance(x,str) and x for x in argv):raise ValueError('disk probe must be a nonempty JSON string array')
    try:result=subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=60,check=False)
    except subprocess.TimeoutExpired:raise ValueError('disk probe timed out') from None
    if result.returncode:raise ValueError('disk probe failed')
    try:available=int(result.stdout.decode('ascii').strip())
    except (UnicodeError,ValueError):raise ValueError('disk probe must return available bytes') from None
    if available<minimum:raise ValueError('disk free space below threshold')
    return available


def save_checkpoint(path,identity,cursor):
    temporary=path.with_name(path.name+'.tmp')
    with temporary.open('w',encoding='utf8') as f:
        json.dump({'identity':identity,'cursor':cursor},f,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(temporary,path)


def load_checkpoint(path,identity,initial):
    if not path.exists():return initial
    saved=json.loads(path.read_text(encoding='utf8'))
    if saved.get('identity')!=identity or not isinstance(saved.get('cursor'),int):raise ValueError('checkpoint identity mismatch')
    return saved['cursor']


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--kind',choices=('parcels','buildings'),required=True)
    p.add_argument('--region',required=True);p.add_argument('--index',type=Path,required=True);p.add_argument('--archive',type=Path,required=True)
    p.add_argument('--after-id',type=int,required=True);p.add_argument('--end-id',type=int,required=True);p.add_argument('--start-id',type=int,default=0)
    p.add_argument('--proof',type=Path);p.add_argument('--index-sha256');p.add_argument('--batch-size',type=int,default=100000);p.add_argument('--max-batches',type=int,default=0)
    p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--disk-probe-argv-json',required=True);p.add_argument('--minimum-free-bytes',type=int,default=4000000000)
    p.add_argument('--dsn-env',default='SOURCE_GEO_POSTGRES_DSN');a=p.parse_args()
    if not (0<=a.start_id<=a.after_id<=a.end_id) or a.batch_size<1 or a.max_batches<0 or a.minimum_free_bytes<1:p.error('invalid cursor, batch size, or disk threshold')
    if not os.environ.get(a.dsn_env):p.error('DSN environment variable is not set')
    probe=json.loads(a.disk_probe_argv_json)
    if a.kind=='parcels' and (not a.index_sha256 or file_hash(a.index)!=a.index_sha256):raise ValueError('parcel index hash differs from expected identity')
    if a.kind=='buildings':
        if not a.proof:p.error('buildings require complete archive/index proof')
        validate_proof(a.index,a.archive,a.proof)
    edition=a.archive.stem;archive_hash=file_hash(a.archive)
    if len(edition.split('_')) != 4 or edition.split('_')[2] != a.region or len(a.region) != 2 or not a.region.isascii() or not a.region.isdigit():
        p.error('region must match the archive region code')
    identity={'kind':a.kind,'region':a.region,'edition':edition,'archive_sha256':archive_hash,
              'index_sha256':a.index_sha256 if a.kind=='parcels' else json.loads(a.proof.read_text(encoding='utf8'))['index_sha256'],
              'start_id':a.start_id,'end_id':a.end_id}
    cursor=load_checkpoint(a.checkpoint,identity,a.after_id)
    if not a.start_id<=cursor<=a.end_id:raise ValueError('checkpoint cursor outside requested range')
    with psycopg.connect(os.environ[a.dsn_env],autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            if cur.fetchone()[0]!='source_geo':raise ValueError('refusing connection outside source_geo')
            table='parcel_editions' if a.kind=='parcels' else 'building_editions'
            cur.execute(f'SELECT source_sha256 FROM geo.{table} WHERE edition=%s',(edition,));r=cur.fetchone()
            if (r and r[0] != archive_hash) or (not r and cursor != 0):
                raise ValueError('deployed edition archive mismatch')
        if a.kind=='parcels':checks=parcel_prefix(conn,a.index,edition,cursor)
        else:checks=building_prefix(conn,a.index,edition,a.region,a.start_id,cursor)
        print(json.dumps({'event':'prefix_verified','cursor':cursor,'checksums':checks}),flush=True)
        batches=0
        while cursor<a.end_id and (not a.max_batches or batches<a.max_batches):
            available=probe_disk(probe,a.minimum_free_bytes);started=time.monotonic()
            count=min(a.batch_size,a.end_id-cursor)
            if a.kind=='parcels':result=ingest_parcels(conn,a.index,a.archive,count,cursor);next_id=result['last_index_id']
            else:
                result=ingest_buildings(conn,a.index,[a.archive],count,{a.region:cursor},a.end_id)
                next_id=result['last_index_ids'][a.region]
            if result['source_accepted']<=0 or result['inserted']!=result['source_accepted'] or next_id<=cursor:raise ValueError('batch did not advance cleanly')
            cursor=next_id;save_checkpoint(a.checkpoint,identity,cursor);batches+=1
            print(json.dumps({'event':'batch_committed','cursor':cursor,'available_before_bytes':available,
                              'seconds':round(time.monotonic()-started,2),'result':result}),flush=True)
        final_free=probe_disk(probe,a.minimum_free_bytes)
        print(json.dumps({'event':'stopped','cursor':cursor,'end_id':a.end_id,'complete':cursor==a.end_id,'available_bytes':final_free}),flush=True)


if __name__=='__main__':main()
