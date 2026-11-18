"""Exact 15126469 service, bounded pagination, source-preserving transaction aggregate."""
import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import dump
from config.env import load_credentials
from acquisition.http import capture
from processing.normalize import aggregate_market

ENDPOINT='https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade'


def items_from_body(body):
    root=ET.fromstring(body)
    return [{c.tag.split('}')[-1]:(c.text or '').strip() for c in item} for item in root.iter('item')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--env-file',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();load_credentials(args.env_file)
    raw=args.output/'data/raw';raw.mkdir(parents=True,exist_ok=True)
    manifest=args.output/'reports/market_manifest.json'
    if manifest.exists():raise SystemExit('preserve prior observation')
    entries=[];items=[];reported=None;complete=False
    for page in range(1,21):
        params={'LAWD_CD':'11530','DEAL_YMD':'202606','numOfRows':'100','pageNo':str(page),'serviceKey':os.environ['DATA_GO_KR_SERVICE_KEY']}
        e=capture('15126469-market-page-'+str(page),ENDPOINT,params,'rest',raw/('market-'+str(page)+'.xml'),(params['serviceKey'],))
        entries.append(e);dump(manifest,entries)
        print({k:e.get(k) for k in ('source','http_status','service_code','outcome','record_count','total_count','message')},flush=True)
        if e['outcome'] not in ('success','empty'):break
        rows=items_from_body((raw/e['saved_path']).read_bytes())
        if reported is not None and e['total_count']!=reported:
            e['consistency_error']='totalCount_changed_during_pagination';break
        reported=e['total_count'];items.extend(rows)
        if len(items)>=reported:
            complete=len(items)==reported;break
        if not rows:break
    aggregate=aggregate_market(items,'11530','202606') if reported is not None else None
    dump(manifest,entries)
    dump(args.output/'reports/market_result.json',{'data_id':'15126469','service':'RTMSDataSvcAptTrade','endpoint':ENDPOINT,
         'region':'11530','period':'202606','reported_total':reported,'retrieved_items':len(items) if reported is not None else None,
         'pagination_complete':complete,'aggregate':aggregate,'records':items,
         'source_reference_date':None,'note':'district-month resale transactions; not new-sale price or site revenue; no identity-based dedup without transaction identifier'})


if __name__=='__main__':main()
