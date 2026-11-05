"""���� ������ ����. �̹� �����ϴ� ������ ����� �ʽ��ϴ�."""
import hashlib
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.candidates = []
        self.current_anchor = None
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        href = a.get('href', '')
        onclick = a.get('onclick', '')
        marker = (href + ' ' + onclick + ' ' + a.get('download', '')).lower()
        if tag == 'a':
            self.current_anchor = {'tag':tag,'href':href,'onclick':onclick,'label':''}
        if any(s in marker for s in ['download', '.pdf', '.hwp', 'fileno', 'filese']):
            self.candidates.append(self.current_anchor if tag=='a' else {'tag':tag,'href':href,'onclick':onclick,'label':''})
    def handle_data(self, data):
        if self.current_anchor is not None:
            self.current_anchor['label'] += data.strip()+' '
    def handle_endtag(self, tag):
        if tag == 'a':
            self.current_anchor = None

def pdf_attachments(source, html):
    parser=Links()
    parser.feed(html.decode('utf-8', errors='replace'))
    parent=urllib.parse.urlparse(source['url'])
    q=urllib.parse.parse_qs(parent.query)
    matches=[]
    for candidate in parser.candidates:
        url=urllib.parse.urljoin(source['url'],candidate['href'])
        parsed=urllib.parse.urlparse(url)
        query=urllib.parse.parse_qs(parsed.query)
        if (parsed.hostname==parent.hostname and parsed.path.endswith('/downloadBbsFile.do')
            and query.get('nttNo')==q.get('nttNo') and query.get('bbsNo')==q.get('bbsNo')
            and '.pdf' in candidate['label'].lower()):
            if url not in matches:
                matches.append(url)
    return parser.candidates,matches

def main():
    sources = json.loads((ROOT/'data/source_downloads.json').read_text(encoding='utf-8'))
    output = ROOT/'raw/source_documents'
    output.mkdir(parents=True, exist_ok=True)
    log = []
    for s in sources:
        p = output/s['filename']
        item = dict(source_id=s['source_id'], url=s['url'], filename=s['filename'], retrieved_at_utc=datetime.now(timezone.utc).isoformat())
        try:
            existed = p.exists()
            if existed:
                data = p.read_bytes()
            else:
                req = urllib.request.Request(s['url'], headers={'User-Agent':'Mozilla/5.0'})
                with urllib.request.urlopen(req, timeout=40) as r:
                    data = r.read()
            if s['expected_type'] == 'pdf' and not data.startswith(b'%PDF-'):
                raise ValueError('not_pdf')
            if not data:
                raise ValueError('empty_document')
            if not existed:
                with p.open('xb') as f:
                    f.write(data)
            item.update(success=True, reused=existed, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            if s['source_id'] == 'S09':
                parser = Links()
                parser.feed(data.decode('utf-8', errors='replace'))
                (output/'S09_attachment_candidates.json').write_text(json.dumps(parser.candidates,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                item['attachment_candidates'] = len(parser.candidates)
            if s.get('follow_pdf_attachments'):
                candidates, matches=pdf_attachments(s,data)
                (output/(s['source_id']+'_attachment_candidates.json')).write_text(json.dumps(candidates,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                item['matching_pdf_attachments']=len(matches)
                for i,url in enumerate(matches,1):
                    filename=s['source_id']+'_attachment_'+str(i)+'.pdf'
                    source_id=s['source_id']+'_PDF_'+str(i)
                    if not any(x['source_id']==source_id for x in sources):
                        sources.append(dict(source_id=source_id,url=url,filename=filename,expected_type='pdf'))
        except Exception as e:
            item.update(success=False, error_type=type(e).__name__)
        log.append(item)
        print(json.dumps({k:v for k,v in item.items() if k not in ('url',)},ensure_ascii=True))
    (output/'download_manifest.json').write_text(json.dumps(log,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

if __name__ == '__main__':
    main()

