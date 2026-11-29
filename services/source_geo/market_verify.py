"""Read-only DB-L4 reconciliation and P32 aggregation comparison."""
import argparse
import json
import os
from decimal import Decimal
from pathlib import Path

import psycopg
from psycopg import sql
from services.market_intelligence.market import normalize_transaction, summary
from services.market_intelligence.competition import capture_rows, normalize_general
from services.source_geo.ingest import file_hash
from services.source_geo.market_ingest import TABLES,dataset_sources,generated


def verify(conn,args):
    sources=dataset_sources(args);result={'datasets':{},'aggregation':{},'storage_bytes':{}}
    with conn.cursor() as cur:
        for kind,source in sources.items():
            if source['file'] is None or not source['file'].is_file():
                result['datasets'][kind]={'status':'invalid' if source.get('error') else 'missing','reason':source.get('missing') or source.get('error')};continue
            sid=source['source']+':'+file_hash(source['file'])
            expected=sum(1 for _ in generated(kind,source,sid))
            table=sql.Identifier(*TABLES[kind][0].split('.'))
            cur.execute(sql.SQL('SELECT count(*) FROM {} WHERE snapshot_id=%s').format(table),(sid,));actual=cur.fetchone()[0]
            cur.execute('SELECT sha256,reference_date,acquired_at FROM evidence.source_snapshots WHERE snapshot_id=%s',(sid,));snap=cur.fetchone()
            if actual!=expected or snap is None or snap[0]!=file_hash(source['file']):raise ValueError(kind+': source-to-DB reconciliation mismatch')
            result['datasets'][kind]={'source':expected,'database':actual,'snapshot_sha256':snap[0],'reference_date':snap[1],'acquired_at':snap[2]}
            if kind=='transactions':
                expected_pages={f'{d}:{m}:{p}':meta['response_sha256'] for d,m,p,meta,_,_ in source['pages']}
                cur.execute("SELECT source_identifier,payload->>'response_sha256' FROM evidence.source_records WHERE snapshot_id=%s AND status='observed'",(sid,))
                if dict(cur.fetchall())!=expected_pages:raise ValueError('transaction page provenance mismatch')
                result['datasets']['transaction_pages']={'source':len(expected_pages),'database':len(expected_pages),'district_months':len({(d,m) for d,m,_,_,_,_ in source['pages']})}
                cur.execute("SELECT status,count(*),count(*) FILTER(WHERE cancelled IS TRUE),count(*) FILTER(WHERE cancelled IS NULL),count(*) FILTER(WHERE correction_state='unknown') FROM market.apartment_transactions WHERE snapshot_id=%s GROUP BY status ORDER BY status",(sid,))
                result['datasets'][kind]['states']=cur.fetchall()
        if sources['transactions'].get('file') and sources['transactions']['file'].is_file():
            source=sources['transactions'];sid=source['source']+':'+file_hash(source['file']);samples=[]
            for district,contract_month,page,meta,path,raw_rows in source['pages']:
                if (district,contract_month)!=('11530','202610'):continue
                for raw in raw_rows:
                    n=normalize_transaction(raw)
                    if n and not n['cancelled'] and 'cdealType' in raw and 'cdealDay' in raw:samples.append(n)
            reference=summary(samples,by_verified_complex=False)
            cur.execute("""SELECT count(*),count(DISTINCT apt_seq),
                     percentile_cont(.25) WITHIN GROUP (ORDER BY (price_krw/exclusive_area_m2)::double precision),
                     percentile_cont(.50) WITHIN GROUP (ORDER BY (price_krw/exclusive_area_m2)::double precision),
                     percentile_cont(.75) WITHIN GROUP (ORDER BY (price_krw/exclusive_area_m2)::double precision)
                     FROM market.apartment_transactions WHERE snapshot_id=%s AND page_key LIKE '11530:202610:%%'
                       AND status='observed' AND cancelled IS FALSE""",(sid,))
            count,complexes,q1,median,q3=cur.fetchone();observed={'transaction_count':count,'complex_count':complexes,
                'transaction_weighted_krw_per_exclusive_m2':{'q1':round(q1),'median':round(median),'q3':round(q3)}}
            if count!=reference['transaction_count'] or complexes!=reference['complex_count'] or any(abs(observed['transaction_weighted_krw_per_exclusive_m2'][k]-reference['transaction_weighted_krw_per_exclusive_m2'][k])>1 for k in ('q1','median','q3')):raise ValueError('P32 transaction aggregation mismatch')
            result['aggregation']['guro_202610']={'db':observed,'p32_reference':{k:reference[k] for k in observed}}
        if sources['competition'].get('file') and sources['competition']['file'].is_file():
            comp=sources['competition'];csid=comp['source']+':'+file_hash(comp['file']);expected_count=expected_apps=0
            for label in ('gocheok_general','choryang_general'):
                _,rows=capture_rows(comp['data'][label]);normalized=[normalize_general(row) for row in rows];expected_count+=len(normalized);expected_apps+=sum(row['applications'] or 0 for row in normalized)
            cur.execute("""SELECT count(*),sum((attributes->'normalized'->>'applications')::integer) FROM market.subscription_competition
                        WHERE snapshot_id=%s AND attributes->>'capture' IN ('gocheok_general','choryang_general')""",(csid,));comp_actual=cur.fetchone()
            if comp_actual!=(expected_count,expected_apps):raise ValueError('P32 competition aggregation mismatch')
            result['aggregation']['competition_full_general']={'rows':comp_actual[0],'applications':comp_actual[1]}
        if sources['occupancy'].get('file') and sources['occupancy']['file'].is_file():
            occ=sources['occupancy'];osid=occ['source']+':'+file_hash(occ['file']);cur.execute('SELECT count(*) FILTER(WHERE planned_month IS NULL) FROM market.occupancy_records WHERE snapshot_id=%s',(osid,));result['datasets']['occupancy']['unknown_months']=cur.fetchone()[0]
        if sources['unsold'].get('file') and sources['unsold']['file'].is_file():
            unsold=sources['unsold'];usid=unsold['source']+':'+file_hash(unsold['file']);cur.execute('SELECT count(*) FILTER(WHERE unsold_units=0),count(*) FILTER(WHERE unsold_units IS NULL) FROM market.regional_unsold WHERE snapshot_id=%s',(usid,));result['datasets']['unsold']['zero_and_null']=cur.fetchone()
        for table in ('apartment_transactions','apartment_complexes','sale_announcements','housing_models','subscription_competition','occupancy_records','regional_unsold'):
            cur.execute('SELECT pg_table_size(%s::regclass),pg_indexes_size(%s::regclass),pg_total_relation_size(%s::regclass)',(f'market.{table}',)*3);result['storage_bytes'][table]=cur.fetchone()
        cur.execute('SELECT pg_database_size(current_database())');result['database_bytes']=cur.fetchone()[0]
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--market-capture',required=True);p.add_argument('--supply-capture',required=True);p.add_argument('--competition',required=True);p.add_argument('--dart-summary');p.add_argument('--report',required=True);p.add_argument('--dsn-env',default='SOURCE_GEO_POSTGRES_DSN');a=p.parse_args()
    if not os.environ.get(a.dsn_env):p.error('DSN environment variable is not set')
    with psycopg.connect(os.environ[a.dsn_env],autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT current_database()')
            if cur.fetchone()[0]!='source_geo':raise ValueError('refusing connection outside source_geo')
        result=verify(conn,a)
    Path(a.report).write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf8')
    print(json.dumps(result,ensure_ascii=False,default=str))


if __name__=='__main__':main()
