"""Explicit live acquisition of the four preselected public academic sources."""
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
URLS = {
    'choi_html': 'https://www.ejrea.org/archive/view_article?pid=jrea-11-1-153',
    'choi_pdf': 'https://www.ejrea.org/download/download_pdf?pid=jrea-11-1-153',
    'kdi19189': 'https://www.kdi.re.kr/research/reportView?pub_no=19189',
    'kdi18876': 'https://www.kdi.re.kr/research/reportView?pub_no=18876',
    'kim_pdf': 'https://www.reacademy.org/rboard/data/krea2_new/69_14.pdf',
}


def fetch(name, url):
    item = dict(id=name, url=url, collected_at=datetime.now(timezone.utc).isoformat())
    try:
        r = requests.get(url, timeout=50)
        body = r.content
        ext = '.pdf' if body.startswith(b'%PDF') else '.html'
        path = ROOT / 'local' / (name + ext)
        path.write_bytes(body)
        item.update(status=r.status_code, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                    content_type=r.headers.get('Content-Type'), local_file=path.name,
                    acquired_pdf=ext == '.pdf')
        if ext == '.html':
            soup = BeautifulSoup(body, 'html.parser')
            (ROOT / 'local' / (name + '.txt')).write_text(soup.get_text(' ', strip=True), encoding='utf-8')
    except requests.RequestException as exc:
        item.update(status=None, error_type=type(exc).__name__, acquired_pdf=False)
    return item


def main():
    (ROOT / 'local').mkdir(parents=True, exist_ok=True)
    manifest = ROOT / 'source_manifest.json'
    results = json.loads(manifest.read_text(encoding='utf-8')) if '--attachments' in sys.argv else [fetch(name, url) for name, url in URLS.items()]
    for name in ['kdi19189', 'kdi18876']:
        soup = BeautifulSoup((ROOT / 'local' / (name + '.html')).read_bytes(), 'html.parser')
        candidates = [str(a)[:1200] for a in soup.find_all(['a', 'button', 'iframe'])
                      if any(x in str(a).lower() for x in ['download', '.pdf', 'preview', 'filedown'])]
        print(name, json.dumps(candidates, ensure_ascii=False))
        if '--attachments' in sys.argv:
            handler = next(b['onclick'] for b in soup.find_all('button', onclick=True) if '/file/download?' in b['onclick'])
            relative = re.search(r"location.href='([^']+)'", handler)[1]
            results = [r for r in results if r['id'] != name + '_pdf']
            results.append(fetch(name + '_pdf', urljoin('https://www.kdi.re.kr', relative)))
    manifest.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Manifest saved; full originals local only.')


if __name__ == '__main__':
    main()
