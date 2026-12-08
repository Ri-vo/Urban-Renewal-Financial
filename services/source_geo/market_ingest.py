"""Ingest the retained P32 replay or an independently reviewed MOLIT trade capture."""
import argparse
import csv
import importlib
import json
import os
import re
import time
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from psycopg.conninfo import conninfo_to_dict

from services.market_intelligence.market import normalize_transaction, reb_address_lot
from services.market_intelligence.supply import normalize_notice, normalize_model, month, units
from services.market_intelligence.competition import capture_rows, normalize_general, normalize_special
from services.source_geo.ingest import file_hash, snapshot
from services.source_geo.market_transaction_source import reviewed_transactions
from services.source_geo.run_batches import probe_disk

def j(value):
    return Jsonb(value,dumps=lambda x:json.dumps(x,ensure_ascii=False,default=str,separators=(',',':')))


def csv_rows(path,encoding):
    with Path(path).open(encoding=encoding,newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or len(reader.fieldnames)!=len(set(reader.fieldnames)):raise ValueError('invalid CSV header')
        for i,row in enumerate(reader,1):
            if None in row or any(v is None for v in row.values()):raise ValueError(f'CSV row width mismatch at {i}')
            yield i,row


def retained_manifest(folder):
    path=Path(folder)/'manifest.json';manifest=json.loads(path.read_text(encoding='utf8'))
    groups=manifest['groups'];pages=[];seen=set()
    if manifest.get('source')!='15126468' or len(groups)!=432:raise ValueError('transaction capture scope mismatch')
    xml_replay = importlib.import_module('experiments.p32-v-a-market.spatial_replay')
    for group in groups:
        pair=(group['district'],group['month'])
        if pair in seen or not group.get('complete'):raise ValueError('duplicate or incomplete district-month')
        seen.add(pair);total=0;reported=None
        for number,page in enumerate(group['pages'],1):
            params=page['params'];name=page['saved_path']
            if Path(name).name!=name or params.get('LAWD_CD')!=pair[0] or params.get('DEAL_YMD')!=pair[1] or params.get('pageNo')!=str(number):raise ValueError('transaction page identity mismatch')
            if page['outcome']!='success' or page['http_status']!=200 or page['service_code']!='000':raise ValueError('transaction page failed')
            payload=Path(folder)/name
            if file_hash(payload)!=page['saved_sha256'] or page['saved_sha256']!=page['response_sha256']:raise ValueError('transaction page hash mismatch')
            rows=xml_replay.xml_rows(payload)
            if len(rows)!=page['record_count']:raise ValueError('transaction page record count mismatch')
            if reported is not None and reported!=page['total_count']:raise ValueError('transaction page totals conflict')
            reported=page['total_count'];total+=len(rows)
            pages.append((pair[0],pair[1],number,page,payload,rows))
        if reported is None or total!=reported:raise ValueError('transaction group incomplete')
    if len(pages)!=451 or sum(len(p[5]) for p in pages)!=75703:raise ValueError('transaction capture count mismatch')
    return manifest,pages


def normalize_transaction_row(raw):
    normalized=normalize_transaction(raw)
    has_cancel='cdealType' in raw and 'cdealDay' in raw
    cancel=(raw.get('cdealType','') not in ('','-') or raw.get('cdealDay','') not in ('','-')) if has_cancel else None
    district=raw.get('sggCd') or None
    year_text=raw.get('buildYear','');year=int(year_text) if year_text.isascii() and year_text.isdigit() else None
    if normalized:
        return normalized['transaction_complex_id'],normalized['date'],normalized['area'],normalized['price_krw'],cancel,'observed',district,year
    return raw.get('aptSeq') or None,None,None,None,cancel,'observed_unusable',district,year


def notice_values(raw):
    mapped={'HOUSE_MANAGE_NO':raw['주택관리번호'].strip(),'PBLANC_NO':raw['공고번호'].strip(),
            'TOT_SUPLY_HSHLDCO':raw['공급규모'],'RCRIT_PBLANC_DE':raw['모집공고일'],
            'RCEPT_BGNDE':raw['청약접수시작일'],'RCEPT_ENDDE':raw['청약접수종료일']}
    norm=normalize_notice(mapped,follow_up=False)
    if norm['key'] is None:raise ValueError('notice provider key missing')
    return norm


def model_values(raw):
    mapped={'HOUSE_MANAGE_NO':raw['주택관리번호'].strip(),'PBLANC_NO':raw['공고번호'].strip(),
            'MODEL_NO':raw['모델번호'].strip(),'HOUSE_TY':raw['주택형'],
            'SUPLY_HSHLDCO':raw['일반공급세대수'],'SPSPLY_HSHLDCO':raw['특별공급세대수'],
            'SUPLY_AR':raw['주택공급면적'],'LTTOT_TOP_AMOUNT':raw['공급금액_분양최고금액']}
    norm=normalize_model(mapped)
    if norm['key'] is None:raise ValueError('housing model provider key missing')
    if norm['exclusive_m2'] is not None and norm['exclusive_m2']<=0:norm['exclusive_m2']=None
    return norm


def dart_summaries(path):
    rows=[]
    for line in Path(path).read_text(encoding='utf8').splitlines():
        if not line.startswith('|'):continue
        cells=[x.strip() for x in line.strip().strip('|').split('|')]
        if len(cells)!=10:continue
        match=re.search(r'^(.+?)\s*\[([0-9]{14})\]\(',cells[0])
        if not match or not re.fullmatch(r'[0-9a-f]{64}',cells[2]):continue
        rows.append({'issuer':match[1].strip(),'receipt_no':match[2],'document_kind':cells[1],
                     'xml_sha256':cells[2],'reported_amount':cells[3],'document_amount_note':cells[4],
                     'parser_result':cells[5],'vat_source':cells[6],'vat_parser':cells[7],
                     'participation_note':cells[8],'evidence_note':cells[9],
                     'evidence_type':'prior_parser_validation_summary','original_xml_available':False})
    if len(rows)!=16 or len({r['receipt_no'] for r in rows})!=16:raise ValueError('expected 16 unique OpenDART summary records')
    return rows


TABLES={
 'transactions':('market.apartment_transactions',('snapshot_id','page_key','row_ordinal','apt_seq','contract_date','exclusive_area_m2','price_krw','cancelled','status','attributes','district_code','build_year','correction_state'),('snapshot_id','page_key','row_ordinal')),
 'complexes':('market.apartment_complexes',('snapshot_id','provider','complex_id','complex_name','pnu','status','attributes'),('snapshot_id','provider','complex_id')),
 'notices':('market.sale_announcements',('snapshot_id','house_manage_no','pblanc_no','announcement_date','status','attributes'),('snapshot_id','house_manage_no','pblanc_no')),
 'models':('market.housing_models',('snapshot_id','house_manage_no','pblanc_no','model_no','exclusive_area_m2','status','attributes'),('snapshot_id','house_manage_no','pblanc_no','model_no')),
 'competition':('market.subscription_competition',('snapshot_id','house_manage_no','pblanc_no','record_key','model_no','supply_kind','rank_code','residence_code','status','attributes'),('snapshot_id','house_manage_no','pblanc_no','record_key')),
 'occupancy':('market.occupancy_records',('snapshot_id','source_row','complex_name','planned_month','status','attributes'),('snapshot_id','source_row')),
 'unsold':('market.regional_unsold',('snapshot_id','source_key','province','district','reference_month','unsold_units','status','attributes'),('snapshot_id','source_key')),
 'dart_summaries':('evidence.contract_disclosures',('snapshot_id','record_key','receipt_no','issuer','project_name','publication_date','status','attributes'),('snapshot_id','record_key')),
 'page_evidence':('evidence.source_records',('snapshot_id','record_key','source_identifier','status','payload'),('snapshot_id','record_key')),
}


def write_batch(conn,kind,records):
    table,columns,keys=TABLES[kind]; schema,name=table.split('.')
    ids=[sql.Identifier(x) for x in columns]
    target=sql.Identifier(schema,name);stage=sql.Identifier('market_stage')
    with conn.transaction(),conn.cursor() as cur:
        cur.execute(sql.SQL('CREATE TEMP TABLE {} (LIKE {} INCLUDING DEFAULTS) ON COMMIT DROP').format(stage,target))
        with cur.copy(sql.SQL('COPY {} ({}) FROM STDIN').format(stage,sql.SQL(',').join(ids))) as cp:
            for record in records:cp.write_row(record)
        cur.execute(sql.SQL('INSERT INTO {} ({}) SELECT {} FROM {} ON CONFLICT DO NOTHING').format(target,sql.SQL(',').join(ids),sql.SQL(',').join(ids),stage));inserted=cur.rowcount
        join=sql.SQL(' AND ').join(sql.SQL('s.{} = t.{}').format(sql.Identifier(k),sql.Identifier(k)) for k in keys)
        different=sql.SQL(' OR ').join(sql.SQL('s.{} IS DISTINCT FROM t.{}').format(c,c) for c in ids)
        cur.execute(sql.SQL('SELECT count(*) FROM {} s LEFT JOIN {} t ON {} WHERE t.{} IS NULL OR {}').format(stage,target,join,sql.Identifier(keys[0]),different))
        if cur.fetchone()[0]:raise ValueError(f'{kind}: existing row differs from source')
    return inserted


def csv_manifest(folder,name):
    path=Path(folder)/'manifest.json';entries=json.loads(path.read_text(encoding='utf8'))
    item=next((x for x in entries if x.get('file')==name),None)
    if not item:raise ValueError('source file missing from manifest')
    file=Path(folder)/name
    if file_hash(file)!=item['sha256']:raise ValueError('source file hash mismatch')
    return file,item


def dataset_sources(args):
    base=Path(args.market_capture);supply=Path(args.supply_capture);sources={}
    def attempt(kind,builder):
        try:sources[kind]=builder()
        except FileNotFoundError as e:sources[kind]={'file':None,'missing':str(e.filename)}
        except Exception as e:sources[kind]={'file':None,'error':type(e).__name__+': '+str(e)}
    def tx():
        manifest,pages=retained_manifest(base/'detail-housing-final')
        return {'file':base/'detail-housing-final'/'manifest.json','source':'molit:15126468:detail-capture','acquired':manifest['completed_utc'],'meta':{'groups':432,'pages':451},'pages':pages}
    def complexes():
        reb=base/'reb-complexes.csv';meta=json.loads((base/'reb-complexes.manifest.json').read_text(encoding='utf8'))['csv']['getAptInfo']
        if file_hash(reb)!=meta['sha256']:raise ValueError('REB complex hash mismatch')
        return {'file':reb,'source':'reb:15106861','reference':'2026-08-31','meta':meta}
    def captured(name,provider,reference=None):
        file,meta=csv_manifest(supply,name)
        return {'file':file,'source':provider,'reference':reference,'acquired':meta['retrieved_utc'],'meta':meta}
    def competition():
        file=Path(args.competition);data=json.loads(file.read_text(encoding='utf8'))
        expected={'gocheok_general':28,'gocheok_special':7,'choryang_general':16,'choryang_special':4,'absent_general':0,'absent_special':0,'gocheok_general_residence':14}
        if set(data)!=set(expected):raise ValueError('competition capture scope mismatch')
        for label,capture in data.items():
            state,rows=capture_rows(capture)
            if state=='unavailable' or len(rows)!=expected[label]:raise ValueError('competition capture incomplete')
        return {'file':file,'source':'applyhome:15098905:competition-capture','meta':{'labels':list(data)},'data':data}
    def unsold():
        _,meta=csv_manifest(supply,'unsold.xlsx');file=base/'unsold.json';data=json.loads(file.read_text(encoding='utf8'))
        if any((v.get('provenance') or {}).get('sha256')!=meta['sha256'] for v in data.values()):raise ValueError('unsold workbook hash provenance mismatch')
        return {'file':file,'source':'molit:unsold:selected','reference':None,'acquired':meta['retrieved_utc'],'meta':{'reference_month':'2026-09','workbook_sha256':meta['sha256'],'workbook_source':meta['metadata'],'derived_selection':True},'data':data}
    attempt('transactions',tx);attempt('complexes',complexes)
    attempt('notices',lambda:captured('notices.csv','applyhome:15101046'))
    attempt('models',lambda:captured('types.csv','applyhome:15101047'))
    attempt('competition',competition)
    attempt('occupancy',lambda:captured('occupancy.csv','reb:15111714:occupancy','2026-06-30'))
    attempt('unsold',unsold)
    sources['dart_summaries']={'file':Path(args.dart_summary) if args.dart_summary else None,'source':'opendart:parser-validation-summary','meta':{'original_xml_available':False}}
    return sources


def generated(kind,source,sid):
    if kind=='transactions':
        for district,contract_month,page,page_meta,_,rows in source['pages']:
            key=f'{district}:{contract_month}:{page}'
            for ordinal,raw in enumerate(rows,1):
                apt,when,area,price,cancel,status,district_code,year=normalize_transaction_row(raw)
                yield (sid,key,ordinal,apt,when,area,price,cancel,status,j({'raw':raw,'correction_state':'unknown'}),district_code,year,'unknown')
    elif kind=='complexes':
        for _,raw in csv_rows(source['file'],'cp949'):
            complex_id=raw['단지고유번호'].strip();pnu=raw['필지고유번호'].strip();pnu=pnu if re.fullmatch(r'[0-9]{19}',pnu) else None
            if not complex_id:raise ValueError('REB complex ID missing')
            name=next((raw[k].strip() for k in ('단지명_공시가격','단지명_건축물대장','단지명_도로명주소') if raw[k].strip()),None)
            yield (sid,'REB',complex_id,name,pnu,'observed',j({'raw':raw,'address_adjusted_pnu_candidate':reb_address_lot(pnu,raw['주소']) if pnu else None}))
    elif kind=='notices':
        for _,raw in csv_rows(source['file'],'cp949'):
            n=notice_values(raw);yield (sid,*n['key'],n['published_date'],'observed',j(raw))
    elif kind=='models':
        for _,raw in csv_rows(source['file'],'cp949'):
            n=model_values(raw);yield (sid,*n['key'],n['exclusive_m2'],'observed',j({'raw':raw,'normalized':n}))
    elif kind=='competition':
        for label,capture in source['data'].items():
            kind_name='special' if 'special' in label else 'general'
            for page in capture['pages']:
                for i,raw in enumerate(page['rows'],1):
                    n=normalize_special(raw) if kind_name=='special' else normalize_general(raw)
                    if n['key'] is None:raise ValueError('competition source key missing')
                    page_key=f"{label}:{page['requested_page']}:{i}"
                    yield (sid,str(raw['HOUSE_MANAGE_NO']),str(raw['PBLANC_NO']),page_key,
                           raw.get('MODEL_NO') or None,kind_name,str(raw['SUBSCRPT_RANK_CODE']) if raw.get('SUBSCRPT_RANK_CODE') is not None else None,
                           raw.get('RESIDE_SECD') or None,'observed',j({'raw':raw,'normalized':n,'capture':label,'response_sha256':page['sha256'],'retrieved_at':page['retrieved_utc']}))
    elif kind=='occupancy':
        for i,raw in csv_rows(source['file'],'utf-8-sig'):
            m=month(raw['입주예정월']);yield (sid,i,raw['아파트명'].strip() or None,(m+'-01') if m else None,'observed',j(raw))
    elif kind=='unsold':
        for key,raw in sorted(source['data'].items()):
            m=month(raw.get('reference_month'));count=units(raw.get('unsold_units'))
            yield (sid,key,raw.get('province'),raw.get('district'),(m+'-01') if m else None,count,'observed',j(raw))
    elif kind=='dart_summaries':
        for raw in dart_summaries(source['file']):
            yield (sid,raw['receipt_no'],raw['receipt_no'],raw['issuer'],None,None,'derived_report_only',j(raw))
    elif kind=='page_evidence':
        for district,contract_month,page,meta,_,rows in source['pages']:
            key=f'{district}:{contract_month}:{page}'
            safe={'district':district,'contract_month':contract_month,'page':page,'row_count':len(rows),'total_count':meta['total_count'],
                  'response_sha256':meta['response_sha256'],'retrieved_at':meta['retrieved_at'],'endpoint':meta['endpoint'],'outcome':meta['outcome']}
            yield (sid,'page:'+key,key,'observed',j(safe))


def count_snapshot(conn,kind,sid):
    table=sql.Identifier(*TABLES[kind][0].split('.'))
    with conn.cursor() as cur:
        cur.execute(sql.SQL('SELECT count(*) FROM {} WHERE snapshot_id=%s').format(table),(sid,));return cur.fetchone()[0]


def run_dataset(conn,kind,source,sid,checkpoint,checkpoint_path,batch_size,probe,minimum,replay=False):
    digest=file_hash(source['file']);identity={'dataset':kind,'snapshot_id':sid,'input_sha256':digest,'replay':replay}
    if source.get('sha256', digest) != digest:
        raise ValueError('reviewed transaction manifest changed')
    state=checkpoint.get(kind)
    if state and state['identity']!=identity:raise ValueError(f'{kind}: checkpoint identity mismatch')
    if state:
        offset=state['offset'];inserted=state['inserted'];baseline=state['baseline'];expected=state['db_count']
        if count_snapshot(conn,kind,sid)!=expected:raise ValueError(f'{kind}: checkpoint and DB count differ')
    else:
        offset=inserted=0;baseline=count_snapshot(conn,kind,sid)
    rows=[];seen=0;started=time.monotonic()
    def flush():
        nonlocal inserted,offset,rows
        if probe:probe_disk(probe,minimum)
        new=write_batch(conn,kind,rows);inserted+=new;offset+=len(rows);rows=[]
        db_count=count_snapshot(conn,kind,sid)
        if db_count!=baseline+inserted:raise ValueError(f'{kind}: inserted count mismatch')
        checkpoint[kind]={'identity':identity,'offset':offset,'inserted':inserted,'baseline':baseline,'db_count':db_count}
        write_checkpoint(checkpoint_path,checkpoint)
        print(json.dumps({'dataset':kind,'processed':offset,'inserted':inserted,'previously_present':baseline},ensure_ascii=False),flush=True)
    for row in generated(kind,source,sid):
        seen+=1
        if seen<=offset:continue
        rows.append(row)
        if len(rows)>=batch_size:flush()
    if rows:flush()
    if seen!=offset:raise ValueError(f'{kind}: checkpoint exceeds source')
    return {'source_rows':seen,'previously_present':baseline,'newly_inserted':inserted,'accepted':count_snapshot(conn,kind,sid),
            'elapsed_seconds':round(time.monotonic()-started,2),'snapshot_id':sid}


def write_checkpoint(path,datasets):
    temporary=path.with_name(path.name+'.tmp')
    with temporary.open('w',encoding='utf8') as f:
        json.dump({'version':1,'datasets':datasets},f,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(temporary,path)


def read_checkpoint(path):
    if not path.exists():return {}
    value=json.loads(path.read_text(encoding='utf8'))
    if value.get('version')!=1 or not isinstance(value.get('datasets'),dict):raise ValueError('invalid market checkpoint')
    return value['datasets']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    entries = p.add_mutually_exclusive_group(required=True)
    entries.add_argument('--market-capture', help='retained DB-L4 research replay')
    entries.add_argument('--transaction-manifest', type=Path, help='new retained MOLIT detail XML capture')
    p.add_argument('--transaction-scope', type=Path, help='independently reviewed source, units, manifest hash and periods')
    p.add_argument('--supply-capture');p.add_argument('--competition');p.add_argument('--dart-summary')
    p.add_argument('--checkpoint',required=True);p.add_argument('--report',required=True);p.add_argument('--dsn-env',default='SOURCE_GEO_POSTGRES_DSN');p.add_argument('--batch-size',type=int,default=10000);p.add_argument('--disk-probe-argv-json');p.add_argument('--minimum-free-bytes',type=int,default=4000000000);p.add_argument('--replay',action='store_true');p.add_argument('--preflight',action='store_true')
    a=p.parse_args()
    if a.batch_size<1:p.error('batch size must be positive')
    if a.transaction_manifest:
        if not a.transaction_scope or any((a.supply_capture, a.competition, a.dart_summary)):
            p.error('--transaction-manifest requires --transaction-scope and excludes replay inputs')
        try:
            source = reviewed_transactions(a.transaction_manifest, a.transaction_scope)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, SyntaxError) as error:
            p.error(f'invalid reviewed transaction input: {error}')
        sources = {'transactions': source}
        if a.preflight:
            print(json.dumps({'transactions': {'source_rows': source['meta']['rows'], 'sha256': source['sha256'],
                                              'page_evidence_rows': source['meta']['pages'],
                                              'district_months': source['meta']['district_months']}}, ensure_ascii=False))
            return
    else:
        if not (a.supply_capture and a.competition) or a.transaction_scope:
            p.error('--market-capture requires --supply-capture and --competition and excludes --transaction-scope')
        sources = dataset_sources(a)
    probe=json.loads(a.disk_probe_argv_json) if a.disk_probe_argv_json else None
    if a.preflight:
        summary={}
        for kind,source in sources.items():
            if source['file'] is None or not source['file'].is_file():summary[kind]={'status':'invalid' if source.get('error') else 'missing','reason':source.get('error') or source.get('missing')};continue
            try:
                count=0;keys=set();duplicates=0
                for row in generated(kind,source,'preflight'):
                    count+=1
                    if kind in ('complexes','notices','models'):
                        key=row[1:3] if kind in ('complexes','notices') else row[1:4]
                        if key in keys:duplicates+=1
                        keys.add(key)
                summary[kind]={'source_rows':count,'duplicate_keys':duplicates,'sha256':file_hash(source['file'])}
            except (OSError,ValueError,KeyError) as error:summary[kind]={'status':'invalid','reason':str(error)}
        print(json.dumps(summary,ensure_ascii=False));return
    if not os.environ.get(a.dsn_env):p.error('DSN environment variable is not set')
    checkpoint_path=Path(a.checkpoint);checkpoint=read_checkpoint(checkpoint_path)
    password=conninfo_to_dict(os.environ[a.dsn_env]).get('password') or ''
    report={'datasets':{},'failures':{},'replay':a.replay}
    with psycopg.connect(os.environ[a.dsn_env],autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            if cur.fetchone()[0]!='source_geo':raise ValueError('refusing connection outside source_geo')
        for kind,source in sources.items():
            if source['file'] is None or not source['file'].is_file():
                if source.get('error'):report['failures'][kind]=source['error']
                else:report['datasets'][kind]={'status':'missing','path':source.get('missing')}
                continue
            try:
                with conn.transaction(),conn.cursor() as cur:
                    sid,digest=snapshot(cur,source['source'],source['file'],reference_date=source.get('reference'),acquired_at=source.get('acquired'),metadata=source.get('meta'))
                    if source.get('sha256', digest) != digest:
                        raise ValueError('reviewed transaction manifest changed')
                report['datasets'][kind]=run_dataset(conn,kind,source,sid,checkpoint,checkpoint_path,a.batch_size,probe,a.minimum_free_bytes,a.replay)
                if kind=='transactions':
                    report['datasets']['page_evidence']=run_dataset(conn,'page_evidence',source,sid,checkpoint,checkpoint_path,a.batch_size,probe,a.minimum_free_bytes,a.replay)
            except Exception as error:
                message=str(error).splitlines()[0] if str(error) else type(error).__name__
                report['failures'][kind]=message.replace(password,'[REDACTED]') if password else message
                print(json.dumps({'dataset':kind,'status':'failed','reason':report['failures'][kind]},ensure_ascii=False),flush=True)
                if report['failures'][kind].startswith('disk '):report['global_stop']='disk monitoring or capacity';break
    Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report,ensure_ascii=False),flush=True)
    if report['failures']:raise SystemExit(1)


if __name__=='__main__':main()
