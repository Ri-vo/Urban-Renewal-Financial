"""Bounded public official-source capture for the five frozen holdouts.

HTML is private; only status/hash, source URLs and attachment locators are exported.
No contacts or requests to people are sent. Source inspection is not legal validation.
"""
import argparse
import json
from pathlib import Path
import re
import time
from urllib.parse import urlparse
import requests
from measure import HERE, ROOT, now, digest, dump, load

SOURCES = [
    (1481,'https://renewal.incheon.go.kr/ires/program/0000-0011-0025/program/business/search.do?page=3'),
    (447,'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=584672'),
    (1443,'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=617384'),
    (691,'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=517790'),
    (1317,'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=618059'),
    (691,'https://www.busan.go.kr/news/gosiboard/view?dataNo=107464'),
    (1317,'https://cleanup.seoul.go.kr/assc/scrin-bbs/execute.do?cafeId=650900001379Z39'),
    (None,'https://www.vworld.kr/dtna/dtna_apiSvcFc_s001.do?apiNum=106'),
    (None,'https://www.vworld.kr/dtna/dtna_apiSvcFc_s001.do?apiNum=51'),
]


def capture(private):
    private.mkdir(parents=True,exist_ok=True)
    manifest_path=private/'sources.json'
    manifest=load(manifest_path) if manifest_path.exists() else []
    for row,url in SOURCES:
        if any(x['url']==url for x in manifest): continue
        entry={'source_row':row,'url':url,'endpoint':url,'method':'GET','requested_at':now()}
        try:
            response=requests.get(url,timeout=(10,30),allow_redirects=False)
            body=response.content
            name=digest(url.encode())[:20]+'.html'
            (private/name).write_bytes(body)
            text=body.decode('utf8' if 'vworld' in url or 'renewal' in url or 'cleanup' in url else 'euc-kr',errors='replace')
            locators=sorted(set(re.findall(r'[^\r\n<>]{0,140}(?:fileDown|FileDown|\.pdf|\.jpg|\.hwp)[^\r\n<>]{0,200}',text,re.I)))
            # Do not export raw HTML or hidden state; only download function locators.
            locators=[x.strip() for x in locators if 'Down' in x or '.pdf' in x or '.jpg' in x]
            entry.update(http_status=response.status_code,bytes=len(body),sha256=digest(body),
                         content_type=response.headers.get('Content-Type'),private_path=name,
                         attachment_locators=locators[:30],outcome='retrieved' if response.status_code==200 else 'http_failure')
        except requests.RequestException as exc:
            entry.update(outcome='transport_error',error_type=type(exc).__name__)
        entry['retrieved_at']=now()
        manifest.append(entry)
        dump(manifest_path,manifest)
        dump(HERE/'reports/official_source_manifest.json',manifest)
        print(row, urlparse(url).hostname, entry.get('http_status'), flush=True)
        time.sleep(1)


def attachments(private):
    """At most five selected official originals, one actual retry each on HTTP failure."""
    sources=load(private/'sources.json')
    path=private/'attachments.json'
    events=load(path) if path.exists() else []
    for row in (1443,691,1317):
        source=next(x for x in sources if x['source_row']==row and 'eum.go.kr' in x['url'])
        text=(private/source['private_path']).read_bytes().decode('euc-kr')
        files=re.findall(r"download\('/web/FileDownload.do', '([^']+)'\)",text)
        selected=[x for x in files if x.lower().endswith('.pdf')][:1]
        selected += [x for x in files if '정비구역' in x and x.lower().endswith('.jpg')][:1]
        seq=source['url'].split('seq=')[1]
        for filename in selected:
            for attempt in range(2):
                prior=[e for e in events if e['params']['file']==filename]
                if len(prior)>attempt:
                    if prior[attempt].get('http_status')==200: break
                    continue
                params={'file':filename,'gosi':'Y','seq':seq,'mobile_yn':''}
                entry={'source_row':row,'endpoint':'https://www.eum.go.kr/web/FileDownload.do',
                       'method':'POST','params':params,'attempt':attempt,'requested_at':now()}
                try:
                    response=requests.post(entry['endpoint'],data=params,timeout=(10,30),allow_redirects=False)
                    body=response.content
                    name='attachment-'+digest(filename.encode())[:20]+'-'+str(attempt)
                    (private/name).write_bytes(body)
                    entry.update(http_status=response.status_code,bytes=len(body),sha256=digest(body),
                                 content_type=response.headers.get('Content-Type'),private_path=name,
                                 outcome='retrieved' if response.status_code==200 else 'http_failure')
                except requests.RequestException as exc:
                    entry.update(outcome='transport_error',error_type=type(exc).__name__)
                entry['retrieved_at']=now()
                events.append(entry)
                dump(path,events); dump(HERE/'reports/attachment_attempts.json',events)
                print(row,attempt,entry.get('http_status'),flush=True)
                time.sleep(1)
                if entry.get('http_status')==200: break


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--live',action='store_true')
    p.add_argument('--attachments',action='store_true')
    p.add_argument('--private-dir',type=Path,default=ROOT/'.test-tmp/r8-c/official')
    a=p.parse_args()
    if not a.live: p.error('requires --live')
    if a.attachments: attachments(a.private_dir)
    else: capture(a.private_dir)
