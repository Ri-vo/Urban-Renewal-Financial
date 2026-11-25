"""Follow explicit public attachment links and enumerate dated notice API pages."""
import hashlib
import json
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import re
import requests
from bs4 import BeautifulSoup
from acquire_p0 import HERE, base, public, raw, run, secrets

def post(name, url, params):
    row = dict(id=name, endpoint=url, params=params, acquired_utc=datetime.now(timezone.utc).isoformat())
    try:
        response = requests.post(url, data=params, timeout=(8, 25))
    except requests.RequestException as exc:
        return dict(row, outcome='network_failure', error_type=type(exc).__name__)
    body = response.content
    if not any(secret.encode() in body for secret in secrets):
        (raw / (name+'.bin')).write_bytes(body)
    return dict(row, http=response.status_code, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                format='pdf' if body.startswith(b'%PDF') else 'other')

def app_jobs():
    auth = ('serviceKey','APPLYHOME_API_KEY')
    for op in ('getAPTLttotPblancDetail', 'getRemndrLttotPblancDetail'):
        url = base.rstrip('/')+'/ApplyhomeInfoDetailSvc/v1/'+op
        for page in range(1, 51):
            job = (f'search_{op}_{page}',url,{'page':page,'perPage':100,
                   'cond[RCRIT_PBLANC_DE::GTE]':'2023-06-22',
                   'cond[RCRIT_PBLANC_DE::LTE]':'2026-11-25'},auth)
            row = run(job,raw,secrets)
            yield row
            if row.get('http') != 200 or row.get('count') is None:
                break
            if page * row['perPage'] >= row['matchCount']:
                break

if __name__ == '__main__':
    s4 = (raw/'S4.bin').read_bytes().decode('cp949', errors='replace')
    path, = re.findall(r"download\('/web/FileDownload.do', '([^']+2026-21[^']+\.pdf)'\)", s4)
    guro = BeautifulSoup((raw/'G3.bin').read_bytes(), 'html.parser')
    link = guro.select_one('a.p-attach__link')['href']
    g1 = BeautifulSoup((raw/'G1.bin').read_bytes(), 'html.parser')
    form = g1.find('form',id='form')
    with ThreadPoolExecutor(max_workers=4) as pool:
        s4_task = pool.submit(post,'S4_attachment','https://www.eum.go.kr/web/FileDownload.do',{'file':path,'seq':636884})
        g3_task = pool.submit(run,public('G3_attachment',link),raw,secrets)
        g1_task = pool.submit(post,'G1_attachment_list','https://cleanup.seoul.go.kr/service/opendata/transfer-atchmnFl/ajaxAtchmnFlList.do',
                              {x['name']:x.get('value','') for x in form.find_all('input',attrs={'name':True})})
        rows = list(app_jobs()) + [s4_task.result(),g3_task.result(),g1_task.result()]
    (HERE/'acquisition_p0_links.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
