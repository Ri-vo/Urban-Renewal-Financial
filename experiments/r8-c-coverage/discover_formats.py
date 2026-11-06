"""Bounded public format-discovery probes, extending existing R8-C source capture.

DownloadBig is the existing R7 observed Eum alternative. Outcomes do not certify
notice-version linkage. Raw originals remain private; no image tracing occurs here.
"""
import argparse
from pathlib import Path
import posixpath
import re
import time
from urllib.parse import urlencode
import requests
from measure import HERE,ROOT,load,dump,digest,now
from acquisition import read_env,request


def acquire(private):
    private.mkdir(parents=True,exist_ok=True)
    file=private/'manifest.json'
    entries=load(file) if file.exists() else []
    def get(ident,url,params=None,**scope):
        if any(e['id']==ident for e in entries):return
        item={'id':ident,'endpoint':url,'params':params,'requested_at':now(),'method':'GET',**scope}
        try:
            response=requests.get(url,params=params,timeout=(10,45),allow_redirects=False)
            body=response.content
            name=ident+'.bin';(private/name).write_bytes(body)
            item.update(http_status=response.status_code,content_type=response.headers.get('Content-Type'),
                        bytes=len(body),sha256=digest(body),saved_path=name)
        except requests.RequestException as exc:
            item.update(http_status=None,error_type=type(exc).__name__)
        item['retrieved_at']=now();entries.append(item)
        dump(file,entries);dump(HERE/'reports/format_discovery_requests.json',entries)
        print(ident,item.get('http_status'),item.get('bytes'),flush=True)
        time.sleep(1)
    for name,url in [
        ('eum_vector_directory','https://www.eum.go.kr/web/op/sv/svItemDet.jsp?currentPageNo=1&dataCd=004&dataTypeCd=SHP&selectType=subject'),
        ('eum_directory','https://www.eum.go.kr/web/op/sv/svList.jsp'),
        ('incheon_map','https://renewal.incheon.go.kr/ires/html/pop/pop_map.do'),
    ]:
        get(name,url,source_family='official_format_directory',jurisdiction='national' if name.startswith('eum') else '인천광역시')
    attempts=load(HERE/'reports/attachment_attempts.json')
    seen=set()
    for item in attempts:
        filename=item['params']['file']
        if filename in seen:continue
        seen.add(filename)
        directory,basename=posixpath.split(filename)
        # Observed R7 DownloadBig contract uses EUC-KR escaped file/path names.
        params={'isGosi':'Y','filename':basename,'filepath':directory}
        url='https://www.eum.go.kr/web/ac/DownloadBig.jsp?'+urlencode(params,encoding='euc-kr')
        get('alternate-'+str(item['source_row'])+'-'+digest(filename.encode())[:10],url,
            source_family='eum_official_notice',source_row=item['source_row'],declared_filename=basename,
            corrective_experiment='Same official attachment through R7-observed DownloadBig GET; preceding FileDownload POST failures are retained.')


def probe_gml(private,env_file):
    """One existing sampled bbox; not a second national extraction."""
    file=private/'manifest.json';entries=load(file)
    if any(e['id']=='target-GML-example' for e in entries):return
    cp=load(HERE/'reports/sample_request_manifest.json')
    # Last city's known sampled bbox belongs to frozen row1317; reuse its parameters.
    params=next(history[-1]['params'] for history in reversed(list(cp['requests'].values())) if history[-1]['source']=='city')
    params={k:v for k,v in params.items() if k not in ('key','domain')}
    params['output']='GML2'
    entry=request('city',params,'features',private/'target-GML-example.bin',read_env(env_file),enable_live=True)
    entries.append({**entry,'id':'target-GML-example','jurisdiction':'서울특별시','source_row':1317,
                    'source_family':'national_NED_urban_GML','scope':'One previously sampled bbox, target dt_d027/28/29; GML format probe, not national geometry verification.'})
    dump(file,entries);dump(HERE/'reports/format_discovery_requests.json',entries)
    print('target-GML-example',entry.get('http_status'),entry.get('content_type'),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--live',action='store_true')
    p.add_argument('--private-dir',type=Path,default=ROOT/'.test-tmp/r8-c/formats')
    p.add_argument('--probe-gml',action='store_true');p.add_argument('--env-file',type=Path)
    a=p.parse_args()
    if not a.live:p.error('--live required')
    if a.probe_gml:
        if not a.env_file:p.error('--probe-gml requires --env-file')
        probe_gml(a.private_dir,a.env_file)
    else:acquire(a.private_dir)
