"""Bounded public attachment probes; responses remain local pending usage review."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urljoin

import requests

ROOT = Path(__file__).resolve().parent


def main():
    results = []
    for case, indexes in [('gaepo', [0]), ('yeongtong', [0, 1, 2]), ('sajik', [0, 13])]:
        links = json.loads((ROOT / 'local' / f'{case}_attachments.json').read_text(encoding='utf-8'))
        for index in indexes:
            link = links[index]
            handler = link['handler']
            match = re.search(r"download\('([^']+)', '([^']+)'\)", handler)
            url = urljoin('https://www.eum.go.kr', match[1] if match else handler)
            params = {'file': match[2]} if match else None
            item = {'case': case, 'label': link['label'], 'url': url,
                    'method': 'POST' if match else 'GET', 'params': params,
                    'collected_at': datetime.now(timezone.utc).isoformat()}
            try:
                if match:
                    response = requests.post(url, data=urlencode(params, encoding='euc-kr').encode('ascii'),
                                             headers={'Content-Type': 'application/x-www-form-urlencoded'}, timeout=45)
                else:
                    response = requests.get(url, timeout=45)
                body = response.content
                ext = '.pdf' if body.startswith(b'%PDF') else '.hwp' if body.startswith(bytes.fromhex('d0cf11e0')) else '.jpg' if body.startswith(bytes.fromhex('ffd8ff')) else '.html'
                name = f'{case}-{index}{ext}'
                (ROOT / 'local' / name).write_bytes(body)
                item.update(status=response.status_code, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                            content_type=response.headers.get('Content-Type'), local_file=name,
                            acquired_expected_format=ext != '.html')
            except requests.RequestException as exc:
                item.update(status=None, error_type=type(exc).__name__, acquired_expected_format=False)
            results.append(item)
    (ROOT / 'attachment_manifest.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
