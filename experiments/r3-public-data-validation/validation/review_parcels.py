"""Controlled two-layer lookup over the exact original nine PNU candidates."""
import argparse
import json
import os
import sys
from pathlib import Path
from xml.sax.saxutils import escape
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import ROOT,dump
from config.env import load_credentials
from acquisition.http import capture


def main():
    p=argparse.ArgumentParser();p.add_argument('--env-file',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--prefix',action='store_true')
    args=p.parse_args();load_credentials(args.env_file)
    raw=args.output/'data/raw';raw.mkdir(parents=True,exist_ok=True)
    manifest=args.output/'reports'/('parcel_prefix_manifest.json' if args.prefix else 'parcel_manifest.json')
    if manifest.exists():raise SystemExit('preserve prior observation')
    pnus=sorted({r['pnu'] for r in json.loads((ROOT/'data/processed/building_dong_observed_sample.json').read_text(encoding='utf8'))['records'] if r['pnu']})
    entries=[]
    if args.prefix:
        audit=json.loads((ROOT/'reports/localhost-20261105/pnu_lookup_audit.json').read_text(encoding='utf8'))
        for prefix in sorted({a['candidate_pnu'][:15] for a in audit if a['exact_match_count']==0}):
            filter_xml='<ogc:Filter xmlns:ogc="http://www.opengis.net/ogc"><ogc:PropertyIsLike wildCard="*" singleChar="?" escapeChar="!"><ogc:PropertyName>pnu</ogc:PropertyName><ogc:Literal>'+prefix+'*</ogc:Literal></ogc:PropertyIsLike></ogc:Filter>'
            params={'service':'WFS','request':'GetFeature','version':'1.1.0','typeName':'lp_pa_cbnd_bubun','outputFormat':'application/json','srsName':'EPSG:4326','maxFeatures':'100','filter':filter_xml,'domain':'http://localhost','key':os.environ['VWORLD_API_KEY']}
            e=capture('prefix-'+prefix,'https://api.vworld.kr/req/wfs',params,'features',raw/('prefix-'+prefix+'.json'),(params['key'],))
            e['pnu_prefix']=prefix;entries.append(e);dump(manifest,entries)
            print(prefix,e['outcome'],e.get('record_count'),e.get('total_count'),flush=True)
        return
    for candidate in pnus:
        for layer in ('lp_pa_cbnd_bubun','lp_pa_cbnd_bonbun'):
            filter_xml='<ogc:Filter xmlns:ogc="http://www.opengis.net/ogc"><ogc:PropertyIsEqualTo><ogc:PropertyName>pnu</ogc:PropertyName><ogc:Literal>'+escape(candidate)+'</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter>'
            params={'service':'WFS','request':'GetFeature','version':'1.1.0','typeName':layer,'outputFormat':'application/json','srsName':'EPSG:4326','maxFeatures':'10','filter':filter_xml,'domain':'http://localhost','key':os.environ['VWORLD_API_KEY']}
            e=capture(candidate+'-'+layer,'https://api.vworld.kr/req/wfs',params,'features',raw/(candidate+'-'+layer+'.json'),(params['key'],))
            e.update(candidate_pnu=candidate,layer=layer);entries.append(e);dump(manifest,entries)
            print(candidate,layer,e['outcome'],e.get('record_count'),flush=True)


if __name__=='__main__':main()
