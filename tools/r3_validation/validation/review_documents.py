"""Download official notices and the alternate official gazette, preserving failures."""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import dump


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--gazette',action='store_true')
    args=parser.parse_args();root=args.output;raw=root/'data/raw';raw.mkdir(parents=True,exist_ok=True);records=[]
    if (root/'reports/document_manifest.json').exists():raise SystemExit('preserve previous observation; use new output')
    def save(name,url,method='GET',data=None):
        start=datetime.now(timezone.utc).isoformat()
        response=requests.request(method,url,data=data,timeout=(10,60))
        saved=response.text.encode('utf8') if name.endswith('.html') else response.content
        path=raw/name;path.write_bytes(saved)
        records.append({'name':name,'url':url,'method':method,'params':data,'requested_at':start,'http_status':response.status_code,'bytes':len(response.content),'sha256':hashlib.sha256(response.content).hexdigest(),'saved_sha256':hashlib.sha256(saved).hexdigest(),'content_type':response.headers.get('Content-Type'),'pdf_signature_valid':response.content.startswith(b'%PDF') if name.endswith('.pdf') else None})
        dump(root/'reports/document_manifest.json',records)
        print(name,response.status_code,len(response.content),flush=True)
        return response
    pages={'eum2014':'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=332359',
           'eum2018':'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=36117',
           'guro2025':'https://www.guro.go.kr/www/selectBbsNttGosiView.do?bbsNo=663&key=1791&nttNo=47668',
           'guro202':'https://www.guro.go.kr/www/contents.do?key=2591',
           'seoul3480':'https://event.seoul.go.kr/seoulsibo/detailview.do?cn_seq=MTQ3MjI%3D&tr_code=snews&tr_code=tcontents'}
    for name,url in pages.items():
        response=save(name+'.html',url)
    for name in ('eum2014','eum2018'):
        soup=BeautifulSoup((raw/(name+'.html')).read_text(encoding='utf8'),'html.parser')
        link=next(a['href'] for a in soup.find_all('a',href=True) if 'download(' in a['href'] and '.pdf' in a['href'].lower())
        url,file=re.search(r"download\('([^']+)', '([^']+)'\)",link).groups()
        save(name+'.pdf',urljoin('https://www.eum.go.kr',url),'POST',{'file':file})
    soup=BeautifulSoup((raw/'guro2025.html').read_text(encoding='utf8'),'html.parser')
    url=next(a['href'] for a in soup.find_all('a',href=True) if 'FileDown.jsp' in a['href'] and '고척제4' in a['href'])
    save('guro2025.hwp',url)
    if args.gazette:
        soup=BeautifulSoup((raw/'seoul3480.html').read_text(encoding='utf8'),'html.parser')
        url=next(a['href'].split('#')[0] for a in soup.find_all('a',href=True) if '2018-275' in a.get_text())
        response=save('seoul3480.pdf',url)
        if response.status_code==200 and response.content.startswith(b'%PDF'):
            import pypdfium2
            pdf=pypdfium2.PdfDocument(raw/'seoul3480.pdf')
            page=pdf[89];bitmap=page.render(scale=1.2)
            bitmap.to_pil().save(raw/'seoul3480-90.png')
            bitmap.close();page.close();pdf.close()
    dump(root/'reports/document_manifest.json',records)


if __name__=='__main__':main()
