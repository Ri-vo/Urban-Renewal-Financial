"""Compare a domainless control with the user-registered localhost domain."""
import argparse
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config.env import load_credentials
from acquisition.http import capture
from run import dump


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--env-file',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    load_credentials(args.env_file)
    raw=args.output/'data/raw';raw.mkdir(parents=True,exist_ok=True)
    report=args.output/'reports/raw_manifest.json'
    if report.exists():
        raise SystemExit('preserve prior observation; choose a new output directory')
    key=os.environ['VWORLD_API_KEY']
    common={'service':'WFS','request':'GetCapabilities','version':'1.1.0','key':key}
    jobs=[('wfs-control','https://api.vworld.kr/req/wfs',common,'capabilities'),
          ('wfs-localhost','https://api.vworld.kr/req/wfs',{**common,'domain':'http://localhost'},'capabilities'),
          ('wms-localhost','https://api.vworld.kr/req/wms',{'service':'WMS','request':'GetCapabilities','version':'1.3.0','key':key,'domain':'http://localhost'},'capabilities')]
    for source,layer in [('zone-localhost','LT_C_UQ111'),('land-use-localhost','LT_C_LHBLPN')]:
        jobs.append((source,'https://api.vworld.kr/req/data',{'service':'data','request':'GetFeature','data':layer,'size':'1','format':'json','key':key,'domain':'http://localhost'},'auth_probe'))
    entries=[]
    for source,url,params,kind in jobs:
        entry=capture(source,url,params,kind,raw/(source+'.txt'),(key,))
        entry['transport']='python_requests_registered_domain_parameter'
        entries.append(entry)
        print({k:entry.get(k) for k in ('source','http_status','service_code','outcome','message')},flush=True)
    dump(report,entries)


if __name__=='__main__':
    main()
