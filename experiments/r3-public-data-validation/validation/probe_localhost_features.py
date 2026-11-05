"""Describe official layers before bounded feature queries using observed building PNUs."""
import argparse
import json
import os
import sys
from xml.sax.saxutils import escape
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config.env import load_credentials
from acquisition.http import capture
from run import dump, ROOT


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--env-file',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--features',action='store_true')
    args=parser.parse_args();load_credentials(args.env_file)
    raw=args.output/'data/raw';raw.mkdir(parents=True,exist_ok=True)
    manifest=args.output/'reports'/('feature_manifest.json' if args.features else 'schema_manifest.json')
    if manifest.exists():
        raise SystemExit('choose new output')
    entries=[]
    if args.features:
        sample=json.loads((ROOT/'data/processed/building_dong_observed_sample.json').read_text(encoding='utf8'))
        pnus=sorted({r['pnu'] for r in sample['records'] if r['pnu']})
        for parcel_id in pnus:
            filter_xml='<ogc:Filter xmlns:ogc="http://www.opengis.net/ogc"><ogc:PropertyIsEqualTo><ogc:PropertyName>pnu</ogc:PropertyName><ogc:Literal>'+escape(parcel_id)+'</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter>'
            params={'service':'WFS','request':'GetFeature','version':'1.1.0','typeName':'lp_pa_cbnd_bubun',
                    'outputFormat':'application/json','srsName':'EPSG:4326','maxFeatures':'10','filter':filter_xml,
                    'key':os.environ['VWORLD_API_KEY'],'domain':'http://localhost'}
            entry=capture('parcel-'+parcel_id,'https://api.vworld.kr/req/wfs',params,'features',raw/(parcel_id+'.txt'),(params['key'],))
            entry['candidate_pnu']=parcel_id
            entries.append(entry)
            print(entry['source'],entry['outcome'],entry.get('record_count'),entry.get('service_code'),flush=True)
        dump(manifest,entries)
        return
    for layer in ('lp_pa_cbnd_bubun','lt_c_uq111','lt_c_lhblpn'):
        params={'service':'WFS','request':'DescribeFeatureType','version':'1.1.0','typeName':layer,
                'key':os.environ['VWORLD_API_KEY'],'domain':'http://localhost'}
        entry=capture(layer,'https://api.vworld.kr/req/wfs',params,'schema',raw/(layer+'.txt'),(params['key'],))
        entries.append(entry)
        print(layer,entry['http_status'],entry['outcome'],entry.get('service_code'),flush=True)
    dump(manifest,entries)


if __name__=='__main__':
    main()
