"""Bounded alternative source checks; same PNU population, no guessed replacement keys."""
import argparse
import json
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import ROOT,dump
from config.env import load_credentials
from acquisition.http import capture


def main():
    p=argparse.ArgumentParser();p.add_argument('--env-file',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();load_credentials(args.env_file);raw=args.output/'data/raw'
    manifest=args.output/'reports/alternative_manifest.json'
    if manifest.exists():raise SystemExit('preserve observation')
    key=os.environ['VWORLD_API_KEY'];entries=[]
    params={'service':'WFS','request':'DescribeFeatureType','version':'1.1.0','typeName':'lp_pa_cbnd_bonbun','domain':'http://localhost','key':key}
    entries.append(capture('bonbun-schema','https://api.vworld.kr/req/wfs',params,'schema',raw/'bonbun-schema.xml',(key,)))
    sample=json.loads((ROOT/'reports/localhost-20261105/pnu_lookup_audit.json').read_text(encoding='utf8'))
    # All six missing PNUs plus one previously matched control.
    candidates=[s['candidate_pnu'] for s in sample if not s['exact_match_count']]+[sample[0]['candidate_pnu']]
    for candidate in candidates:
        params={'service':'data','request':'GetFeature','version':'2.0','data':'LP_PA_CBND_BUBUN','format':'json','crs':'EPSG:4326','attrFilter':'pnu:=:'+candidate,'size':'10','page':'1','domain':'http://localhost','key':key}
        e=capture('data-'+candidate,'https://api.vworld.kr/req/data',params,'features',raw/('data-'+candidate+'.json'),(key,));e['candidate_pnu']=candidate
        entries.append(e);dump(manifest,entries)
        print(candidate,e['outcome'],e.get('record_count'),e.get('service_code'),flush=True)
    dump(manifest,entries)


if __name__=='__main__':main()
