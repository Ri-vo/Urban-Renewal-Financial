"""Bounded source-backed building request; never infer full site parcel membership."""
import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config.env import load_credentials
from acquisition.http import capture
from run import ROOT, dump


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--env-file',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    load_credentials(args.env_file)
    configuration=json.loads((ROOT/'config/building_probe.json').read_text(encoding='utf8'))
    raw=args.output/'data/raw';raw.mkdir(parents=True,exist_ok=True)
    manifest=args.output/'reports/building_probe.json'
    if manifest.exists():
        raise SystemExit('preserve prior observation; choose new output directory')
    params={**configuration['params'],'serviceKey':os.environ['DATA_GO_KR_SERVICE_KEY']}
    entry=capture('building-gocheok-dong','https://apis.data.go.kr/1613000/BldRgstHubService/getBrTitleInfo',params,'rest',raw/'building-gocheok-dong.txt',(params['serviceKey'],))
    dump(manifest,entry)
    if entry['outcome'] in ('success','empty'):
        content=(raw/entry['saved_path']).read_bytes()
        try:
            payload=json.loads(content)
            items=payload.get('response',payload)['body'].get('items') or {}
            items=items.get('item',[]) if isinstance(items,dict) else items
            items=[items] if isinstance(items,dict) else items
        except ValueError:
            items=[{c.tag:c.text for c in item} for item in ET.fromstring(content).iter('item')]
        fields=('mgmBldrgstPk','bldrgstPk','platPlc','newPlatPlc','sigunguCd','bjdongCd','platGbCd','bun','ji','bldNm','mainPurpsCdNm','platArea','archArea','totArea','crtnDay')
        selected=[{k:item.get(k) for k in fields} for item in items]
        dump(args.output/'data/processed/building_dong_sample.json',{'scope':configuration['scope'],'source':entry,'records':selected,'site_join':'not_verified','pnu_population':None})
    print({k:entry.get(k) for k in ('source','http_status','service_code','outcome','record_count','total_count')})


if __name__=='__main__':
    main()
