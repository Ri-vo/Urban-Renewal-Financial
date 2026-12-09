"""DB-L2 offline evidence and validated SQLite-index import; no provider calls."""
import argparse
import csv
from contextlib import closing
import hashlib
import importlib
import json
import re
import sqlite3
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[2]


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def snapshot(cur, source_id, path, *, reference_date=None, acquired_at=None, metadata=None):
    digest = file_hash(path)
    key = f'{source_id}:{digest}'
    cur.execute('''INSERT INTO evidence.source_snapshots(snapshot_id,source_id,sha256,reference_date,acquired_at,status,metadata)
                   VALUES (%s,%s,%s,%s,%s,'observed',%s) ON CONFLICT (source_id,sha256) DO NOTHING''',
                (key, source_id, digest, reference_date, acquired_at, Jsonb(metadata or {})))
    return key, digest


def ingest_catalog(conn, path, manifest):
    """Import a compatible MOLIT catalog as a new, inactive source edition."""
    from services.review_ui.atlas_catalog import R6

    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest['sha256'] or manifest['encoding'] != 'cp949':
        raise ValueError('catalog_source_mismatch')
    records, failures = R6.parse(raw)
    if not records or failures or len(raw) != manifest['bytes']:
        raise ValueError('catalog_source_incomplete')
    with conn.transaction(), conn.cursor() as cur:
        sid, _ = snapshot(cur, 'molit:15160169', path, reference_date=manifest['reference_date'],
                          acquired_at=manifest['retrieved_at'], metadata={'url': manifest['url'], 'encoding': manifest['encoding']})
        if sid != 'molit:15160169:' + manifest['sha256']:
            raise ValueError('catalog_source_mismatch')
        batch = []
        for item in records:
            fields = item['raw']
            household = fields[R6.FIELDS[-1]].strip()
            count = None if household in R6.MISSING else int(household)
            if count is not None and count < 0:
                raise ValueError('catalog_invalid_household_count')
            batch.append((sid, item['source_row'], *(fields[key] for key in R6.FIELDS[:5]), count, Jsonb(fields)))
        cur.executemany("""INSERT INTO catalog.redevelopment_projects VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'unverified',%s)
            ON CONFLICT DO NOTHING""", batch)
        return {'snapshot_id': sid, 'record_count': len(records), 'inserted': cur.rowcount}


def insert_small(conn, membership_csv=None, notices_csv=None, boundary_project=None, boundary_files=()):
    counts = {}
    with conn.transaction():
        with conn.cursor() as cur:
            manifest = json.loads((ROOT/'experiments/r6-nationwide-catalog/source_manifest.json').read_text(encoding='utf8'))
            m = next(x for x in manifest if x['file'] == 'molit.csv')
            raw = ROOT/'experiments/r6-nationwide-catalog/raw/molit.csv'
            if file_hash(raw) != m['sha256']:
                raise ValueError('R6 source hash mismatch')
            sid, _ = snapshot(cur, 'molit:15160169', raw, reference_date=m['reference_date'], acquired_at=m['retrieved_at'], metadata={'url': m['url'], 'encoding':m['encoding']})
            records=json.loads((ROOT/'experiments/r6-nationwide-catalog/reports/records.json').read_text(encoding='utf8'))
            if len(records)!=1566 or len({x['source_row'] for x in records}) != 1566:
                raise ValueError('R6 expected 1566 distinct source rows')
            batch=[]
            for item in records:
                d=item['raw']; n=d['공급 예정 세대수'].strip(); n=int(n) if n.isdigit() else None
                batch.append((sid,item['source_row'],d['시도'],d['시군구'],d['구역명칭'],d['현 사업추진단계'],d['사업유형'],n,Jsonb(d)))
            cur.executemany("""INSERT INTO catalog.redevelopment_projects VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'unverified',%s)
                               ON CONFLICT DO NOTHING""",batch)
            count=cur.rowcount
            counts['catalog.redevelopment_projects']={'source':len(records),'inserted':count}
            api=importlib.import_module('experiments.r8-legal-api.legal_api')
            legal_count=legal_source=0
            for path in sorted((ROOT/'experiments/r8-legal-api/fixtures').glob('*_body.xml')):
                prov=json.loads(path.with_suffix('.provenance.json').read_text(encoding='utf8'))
                if file_hash(path)!=prov['excerpt_sha256']:
                    raise ValueError(f'law excerpt hash mismatch: {path.name}')
                spec=prov['source_reference']; sid,_=snapshot(cur,'law:'+prov['capture_id'],path,acquired_at=prov['retrieved_at'],metadata=prov)
                rec={'target':spec['target'],'operation':'body','provider':'A','endpoint':'https://www.law.go.kr/DRF/lawService.do',
                     'params':spec,'response_sha256':prov['raw_response_sha256'],'retrieved_at':prov['retrieved_at'],'outcome':'success'}
                data=api.normalize(path.read_bytes(),rec,'unknown')
                for row in data['provisions']:
                    if row.get('branch') or not row.get('reference') or not row.get('text_xml'): continue
                    legal_source+=1
                    cur.execute('''INSERT INTO evidence.legal_articles VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''',
                                (sid,data['document_id'],spec['MST'],row['reference'],data['effective_date'],row['text_xml'],
                                 data['verification_status'],Jsonb({'coverage':prov['coverage'],'raw_response_sha256':prov['raw_response_sha256']})))
                    legal_count+=cur.rowcount
            counts['evidence.legal_articles']={'source':legal_source,'inserted':legal_count}
            path=ROOT/'services/review_ui/data/administrative_context.json'
            sid,_=snapshot(cur,'review:administrative_context',path)
            data=json.loads(path.read_text(encoding='utf8')); identities=notices=0
            for site, value in data['sites'].items():
                for i,item in enumerate(value.get('identity_evidence',[])):
                    cur.execute('INSERT INTO catalog.site_identity_links VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                                (sid,site,str(item.get('source_id') or i),'unverified',Jsonb(item))); identities+=cur.rowcount
                for i,item in enumerate(value.get('notice_evidence',[])):
                    key=site+':'+str(item.get('evidence_id') or i)
                    cur.execute('INSERT INTO evidence.official_notices VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                                (sid,key,None,value.get('notice_id'),None,'observed_evidence',Jsonb(item))); notices+=cur.rowcount
            counts['catalog.site_identity_links']={'inserted':identities}
            counts['evidence.official_notices']={'inserted':notices}
            path=ROOT/'services/review_ui/data/gocheok4_buildinghub_20261122.json'; sid,_=snapshot(cur,'buildinghub:gocheok4',path)
            data=json.loads(path.read_text(encoding='utf8')); inserted=total=0
            for page in data['pages']:
                for row in page['records']:
                    total+=1
                    cur.execute('INSERT INTO evidence.building_registry VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                                (sid,row['operation'],row['record_id'],row.get('pnu'),'observed',Jsonb({'record':row,'page_response_sha256':page['response_sha256'],'retrieved_at':page['retrieved_at']})))
                    inserted+=cur.rowcount
            counts['evidence.building_registry']={'source':total,'inserted':inserted}
            path=ROOT/'urban-renewal-data/data/contractor_disclosures.json'; sid,_=snapshot(cur,'kind:contractor_disclosures',path)
            data=json.loads(path.read_text(encoding='utf8')); inserted=0
            for row in data['records']:
                cur.execute('INSERT INTO evidence.contract_disclosures VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                            (sid,row['source_id'],None,row['issuer'],row['project_name'],row['publication_date'],row['status'],Jsonb(row)));inserted+=cur.rowcount
            counts['evidence.contract_disclosures']={'source':len(data['records']),'inserted':inserted}
            if notices_csv:
                path=Path(notices_csv); manifest_path=path.parent/'manifest.json'; manifest_item=None
                if manifest_path.exists():
                    candidates=[x for x in json.loads(manifest_path.read_text(encoding='utf8')) if x.get('file')==path.name]
                    if len(candidates)!=1 or candidates[0].get('sha256')!=file_hash(path):raise ValueError('announcement manifest hash mismatch')
                    manifest_item=candidates[0]
                sid,_=snapshot(cur,'applyhome:15101046',path,acquired_at=manifest_item.get('retrieved_utc') if manifest_item else None,metadata=manifest_item or {})
                if manifest_item:
                    cur.execute('UPDATE evidence.source_snapshots SET acquired_at=COALESCE(acquired_at,%s), metadata=metadata || %s WHERE snapshot_id=%s',
                                (manifest_item.get('retrieved_utc'),Jsonb(manifest_item),sid))
                with path.open(encoding='cp949',newline='') as f: rows=[r for r in csv.DictReader(f) if r['주택관리번호']=='2022000846' and r['공고번호']=='2022000846']
                if len(rows)!=1: raise ValueError('designated announcement must match exactly one row')
                row=rows[0];date_text=row.get('모집공고일') or None
                cur.execute('INSERT INTO market.sale_announcements VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                            (sid,row['주택관리번호'],row['공고번호'],date_text,'observed',Jsonb(row)))
                counts['market.sale_announcements']={'source':1,'inserted':cur.rowcount}
            if boundary_project:
                project=Path(boundary_project); projects=json.loads(project.read_text(encoding='utf8'))
                by_hash={file_hash(p):Path(p) for p in boundary_files}
                inserted=total=0
                for item in projects:
                    replay=item.get('reference_replay') or {}; source=replay.get('boundary_source') or {}
                    digest=source.get('response_sha256'); path=by_hash.get(digest)
                    if path is None:continue
                    if source.get('crs')!='EPSG:4326':raise ValueError('unsupported reference boundary CRS')
                    payload=json.loads(path.read_text(encoding='utf8'));features=payload.get('features',[])
                    sid,_=snapshot(cur,'r8-d:boundary:'+item['case'],path,acquired_at=source.get('observed_at'),metadata=source)
                    for i,feature in enumerate(features):
                        total+=1
                        cur.execute("""INSERT INTO geo.spatial_references VALUES (%s,%s,4326,'reference_unverified',%s,
                                       public.ST_Transform(public.ST_SetSRID(public.ST_GeomFromGeoJSON(%s),4326),5186)) ON CONFLICT DO NOTHING""",
                                    (sid,item['case']+':'+str(i),Jsonb({'boundary_source':source,'properties':feature.get('properties',{}),'official_comparison_gate':item.get('official_comparison_gate')}),Jsonb(feature['geometry'])))
                        inserted+=cur.rowcount
                counts['geo.spatial_references']={'source':total,'inserted':inserted}
            if membership_csv:
                path=Path(membership_csv);sid,_=snapshot(cur,'r8-d:reference-membership',path)
                with path.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
                batch=[(sid,row['case'],row['parcel_edition'],row['pnu'],row['reference_relation'],None,'reference_unverified',Jsonb(row)) for row in rows]
                cur.executemany('INSERT INTO geo.site_parcel_memberships VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',batch)
                inserted=cur.rowcount
                counts['geo.site_parcel_memberships']={'source':len(rows),'inserted':inserted}
    return counts


def read_index(path):
    return sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)


def ingest_parcels(conn, index_path, archive, limit, after_id=0):
    if limit <= 0 or after_id < 0: raise ValueError('limit must be positive and cursor nonnegative')
    with closing(read_index(index_path)) as sq:
        region,edition,stored_hash,report=sq.execute('SELECT region,edition,digest,report FROM edition').fetchone()
        digest=file_hash(archive)
        if digest != stored_hash: raise ValueError('parcel archive and index hash mismatch')
        with conn.transaction(), conn.cursor() as cur:
            sid,_=snapshot(cur,'ald002:'+region,archive,metadata={'edition':edition,'index_report':json.loads(report)})
            cur.execute('INSERT INTO geo.parcel_editions VALUES (%s,%s,%s,5186,%s) ON CONFLICT DO NOTHING',(edition,sid,digest,Jsonb({'region':region})))
            cur.execute('SELECT source_sha256 FROM geo.parcel_editions WHERE edition=%s',(edition,))
            if cur.fetchone()[0]!=digest: raise ValueError('parcel edition already bound to another archive')
            cur.execute('CREATE TEMP TABLE parcel_stage (pnu text,address text,area float8,geom bytea,shard text,row_no bigint,attrs jsonb) ON COMMIT DROP')
            count=0; last_id=after_id
            with cur.copy('COPY parcel_stage FROM STDIN') as copy:
                for index_id,pnu,address,area,geom,shard,row_no,attrs in sq.execute('SELECT id,pnu,address,area,geometry,shard,source_row,attributes FROM parcel WHERE id>? ORDER BY id LIMIT ?', (after_id,limit)):
                    copy.write_row((pnu,address,area,bytes(geom),shard,row_no,Jsonb(json.loads(attrs))));count+=1;last_id=index_id
            cur.execute('''INSERT INTO geo.parcels SELECT %s,pnu,shard,row_no,address,area,attrs,public.ST_GeomFromWKB(geom,5186)
                           FROM parcel_stage ON CONFLICT DO NOTHING''',(edition,))
            inserted=cur.rowcount
            cur.execute("""SELECT count(*) FROM parcel_stage s LEFT JOIN geo.parcels p ON p.edition=%s AND p.pnu=s.pnu
                           WHERE p.pnu IS NULL OR p.source_shard IS DISTINCT FROM s.shard OR p.source_row IS DISTINCT FROM s.row_no
                              OR p.address IS DISTINCT FROM s.address OR p.area_m2 IS DISTINCT FROM s.area OR p.attributes IS DISTINCT FROM s.attrs
                              OR NOT public.ST_Equals(p.geom,public.ST_GeomFromWKB(s.geom,5186))""",(edition,))
            if cur.fetchone()[0]: raise ValueError('parcel conflict differs from source index')
    return {'source_accepted':count,'inserted':inserted,'index_excluded':json.loads(report)['exclusions'],'edition':edition,'last_index_id':last_id}


def ingest_buildings(conn, index_path, archives, limit_per_region, after_ids=None, end_id=None):
    if limit_per_region <= 0: raise ValueError('limit must be positive')
    after_ids=after_ids or {}
    if any(int(v)<0 for v in after_ids.values()):raise ValueError('cursor must be nonnegative')
    if end_id is not None and end_id<0:raise ValueError('end ID must be nonnegative')
    with closing(read_index(index_path)) as sq, conn.transaction(), conn.cursor() as cur:
        meta=dict(sq.execute('SELECT key,value FROM metadata'))
        if meta['schema']!='al_d010_v1' or meta['complete']!='true': raise ValueError('expected complete validated building index')
        editions={}
        for archive in archives:
            archive = Path(archive)
            edition = archive.stem
            match = re.fullmatch(r'AL_D010_([0-9]{2})_[0-9]{8}', edition, re.IGNORECASE)
            if not match:
                raise ValueError('invalid building archive name')
            region = match[1]
            if region in editions:
                raise ValueError('multiple building archives for the same region')
            sid,digest=snapshot(cur,'ald010:'+region,archive,metadata={'edition':edition,'source_index':'al_d010_v1'})
            cur.execute('INSERT INTO geo.building_editions VALUES (%s,%s,%s,5186,%s) ON CONFLICT DO NOTHING',(edition,sid,digest,Jsonb({'region':region})))
            cur.execute('SELECT source_sha256 FROM geo.building_editions WHERE edition=%s',(edition,))
            if cur.fetchone()[0]!=digest:raise ValueError('building edition already bound to another archive')
            editions[region]=edition
        cur.execute('CREATE TEMP TABLE building_stage (edition text,shard text,row_no bigint,source_id text,pnu text,attrs jsonb,geom jsonb) ON COMMIT DROP')
        count=0;region_counts=dict.fromkeys(editions, 0);last_ids={r:after_ids.get(r,0) for r in editions}
        with cur.copy('COPY building_stage FROM STDIN') as copy:
            for index_id,feature in sq.execute('SELECT id,feature FROM buildings WHERE id>? AND id<=? ORDER BY id',(min(last_ids.values()),end_id if end_id is not None else 9223372036854775807)):
                data=json.loads(feature);props=data['properties'];shard,ordinal=props['building_id'].rsplit(':',1);region=shard.split('_')[2]
                if region not in editions or region_counts[region]>=limit_per_region or index_id<=after_ids.get(region,0):continue
                pnu=props.get('pnu');pnu=pnu if isinstance(pnu,str) and len(pnu)==19 and pnu.isascii() and pnu.isdigit() else None
                copy.write_row((editions[region],shard,int(ordinal),props.get('source_id'),pnu,Jsonb(props),Jsonb(data['geometry'])))
                count+=1;region_counts[region]+=1;last_ids[region]=index_id
                if all(region_counts[r]>=limit_per_region for r in editions):break
        cur.execute('''INSERT INTO geo.buildings SELECT edition,shard,row_no,source_id,pnu,attrs,
                       public.ST_Transform(public.ST_SetSRID(public.ST_GeomFromGeoJSON(geom),4326),5186)
                       FROM building_stage ON CONFLICT DO NOTHING''')
        inserted=cur.rowcount
        cur.execute('''SELECT count(*) FROM building_stage s LEFT JOIN geo.buildings b
                       ON b.edition=s.edition AND b.source_shard=s.shard AND b.source_row=s.row_no
                       WHERE b.source_shard IS NULL OR b.source_id IS DISTINCT FROM s.source_id OR b.pnu IS DISTINCT FROM s.pnu
                          OR b.attributes IS DISTINCT FROM s.attrs OR NOT public.ST_Equals(b.geom,
                          public.ST_Transform(public.ST_SetSRID(public.ST_GeomFromGeoJSON(s.geom),4326),5186))''')
        if cur.fetchone()[0]:raise ValueError('building conflict differs from source index')
    return {'source_accepted':count,'inserted':inserted,'index_excluded':int(meta['invalid_count']),'regions':region_counts,'last_index_ids':last_ids}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dsn-env',default='SOURCE_GEO_POSTGRES_DSN')
    sub=p.add_subparsers(dest='command',required=True)
    sm=sub.add_parser('small');sm.add_argument('--membership-csv');sm.add_argument('--notices-csv');sm.add_argument('--boundary-project');sm.add_argument('--boundary-file',action='append',default=[])
    cat=sub.add_parser('catalog');cat.add_argument('file',type=Path);cat.add_argument('--manifest',type=Path,required=True)
    review=sub.add_parser('redevelopment', help='Import reviewed redevelopment evidence')
    review.add_argument('--reviewed-packet', type=Path, help='Use an independently reviewed JSON packet instead of the retained P33 seed')
    pa=sub.add_parser('parcels');pa.add_argument('--index',required=True);pa.add_argument('--archive',required=True);pa.add_argument('--limit',type=int,required=True);pa.add_argument('--after-id',type=int,default=0)
    bu=sub.add_parser('buildings');bu.add_argument('--index',required=True);bu.add_argument('--archive',action='append',required=True);bu.add_argument('--limit-per-region',type=int,required=True);bu.add_argument('--after-seoul-id',type=int,default=0);bu.add_argument('--after-gyeonggi-id',type=int,default=0);bu.add_argument('--end-id',type=int)
    args=p.parse_args();import os
    # 이 CLI는 보존된 검토 자료(파일)를 읽어 DB를 채우는 적재 도구이지 운영 조회가 아니므로 파일 읽기를 명시한다(#247: 서버 기본 모드는 postgres).
    os.environ.setdefault('URF_SOURCE_GEO_MODE','file')
    dsn=os.environ.get(args.dsn_env)
    if not dsn: p.error('DSN environment variable is not set')
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT current_database()');db=cur.fetchone()[0]
            if db!='source_geo':raise ValueError('refusing connection outside source_geo')
        conn.commit()
        if args.command=='small':result=insert_small(conn,args.membership_csv,args.notices_csv,args.boundary_project,args.boundary_file)
        elif args.command=='catalog':result=ingest_catalog(conn,args.file,json.loads(args.manifest.read_bytes()))
        elif args.command=='redevelopment':
            from .redevelopment_ingest import ingest, ingest_packet
            result=ingest_packet(conn,args.reviewed_packet) if args.reviewed_packet else ingest(conn)
        elif args.command=='parcels':result=ingest_parcels(conn,args.index,args.archive,args.limit,args.after_id)
        else:result=ingest_buildings(conn,args.index,args.archive,args.limit_per_region,{'11':args.after_seoul_id,'41':args.after_gyeonggi_id},args.end_id)
        print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__': main()
