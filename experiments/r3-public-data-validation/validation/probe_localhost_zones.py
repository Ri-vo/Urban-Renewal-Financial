"""Query a box derived only from returned parcel geometry, never a guessed site boundary."""
import argparse
import json
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config.env import load_credentials
from acquisition.http import capture
from run import dump
from shapely.geometry import shape


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--env-file',type=Path,required=True)
    parser.add_argument('--parcel-output',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();load_credentials(args.env_file)
    manifests=json.loads((args.parcel_output/'reports/feature_manifest.json').read_text(encoding='utf8'))
    geometries=[]
    for e in manifests:
        if e['outcome']=='success':
            body=json.loads((args.parcel_output/'data/raw'/e['saved_path']).read_text(encoding='utf8'))
            for f in body['features']:
                geometries.append(shape(f['geometry']))
    if not geometries:
        raise SystemExit('No observed parcel geometry; no spatial query')
    bounds=(min(g.bounds[0] for g in geometries),min(g.bounds[1] for g in geometries),max(g.bounds[2] for g in geometries),max(g.bounds[3] for g in geometries))
    if not (120<bounds[0]<bounds[2]<140 and 30<bounds[1]<bounds[3]<45):
        raise SystemExit('Unexpected coordinate axis/range; review CRS')
    raw=args.output/'data/raw';raw.mkdir(parents=True,exist_ok=True)
    manifest=args.output/'reports/raw_manifest.json'
    if manifest.exists():
        raise SystemExit('preserve prior observation')
    entries=[]
    for name,layer in [('zone','LT_C_UQ111'),('land-use','LT_C_LHBLPN')]:
        params={'service':'data','request':'GetFeature','version':'2.0','data':layer,'format':'json','crs':'EPSG:4326',
                'geomFilter':'BOX('+','.join(str(v) for v in bounds)+')','geometry':'true','attribute':'true',
                'size':'100','page':'1','key':os.environ['VWORLD_API_KEY'],'domain':'http://localhost'}
        e=capture(name,'https://api.vworld.kr/req/data',params,'features',raw/(name+'.txt'),(params['key'],))
        e['scope']='bbox of 3 observed Gocheok sample parcels, not Gocheok4 site boundary'
        entries.append(e)
        print({k:e.get(k) for k in ('source','http_status','outcome','service_code','record_count','total_count')},flush=True)
    dump(manifest,entries)


if __name__=='__main__':
    main()
