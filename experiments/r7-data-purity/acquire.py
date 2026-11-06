"""Explicit live public-source probe; never invoked by CI. No keys or private APIs."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
TARGETS = {'gaepo': '573482', 'yeongtong': '628530', 'sajik': '353910'}


def main():
    (ROOT / 'raw').mkdir(exist_ok=True)
    (ROOT / 'local').mkdir(exist_ok=True)
    session = requests.Session()
    manifest = []
    for case, seq in TARGETS.items():
        url = f'https://www.eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq={seq}'
        r = session.get(url, timeout=45)
        r.raise_for_status()
        body = r.content
        path = f'raw/{case}.html'
        (ROOT / path).write_bytes(body)
        html = body.decode('euc-kr', errors='replace')
        soup = BeautifulSoup(html, 'html.parser')
        manifest.append({'id': case, 'url': url, 'file': path,
                         'status': r.status_code, 'bytes': len(body),
                         'sha256': hashlib.sha256(body).hexdigest(),
                         'collected_at': datetime.now(timezone.utc).isoformat(),
                         'encoding': 'euc-kr', 'kind': 'official_notice_metadata'})
        # Inspect published download handlers, not guessed/private file paths.
        links = []
        for a in soup.find_all('a'):
            handler = str(a.get('onclick', '')) + str(a.get('href', ''))
            if re.search(r'file|download', handler, re.I) and re.search(r'\.(pdf|hwp|jpg)', a.get_text(), re.I):
                links.append({'label': a.get_text(' ', strip=True), 'handler': handler})
        (ROOT / 'local' / f'{case}_attachments.json').write_text(json.dumps(links, ensure_ascii=False, indent=2), encoding='utf-8')
    (ROOT / 'source_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
