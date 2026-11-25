"""Explicitly re-fetch publisher PDFs and verify the pinned reference facts."""
from io import BytesIO
import hashlib
import json
from pathlib import Path

from pypdf import PdfReader

from acquire import fetch


def verify_pdf(url, sha256, page, required):
    body, status, seconds, _ = fetch(url)
    if not body.startswith(b'%PDF') or hashlib.sha256(body).hexdigest() != sha256:
        raise ValueError('publisher PDF differs from pinned edition: ' + url)
    document = PdfReader(BytesIO(body))
    text = ' '.join(document.pages[page - 1].extract_text().split())
    if not all(value in text for value in required):
        raise ValueError('fixture evidence missing from publisher PDF: ' + url)
    return {'url': url, 'sha256': sha256, 'page': page,
            'http_status': status, 'bytes': len(body), 'seconds': seconds}


def main():
    source = Path(__file__).with_name('reference_cases.json')
    reference = json.loads(source.read_text(encoding='utf-8'))
    choryang = reference['sites']['choryang3']
    checks = [verify_pdf(
        choryang['urls'][-1], choryang['document_sha256'], 1,
        ['총 432세대', '조합원 170세대', '임대 22세대', '보류지 4세대', '일반분양 236세대',
         '2029년 08월', '59 6 6 12 1 4 6 35 24', '42 4 4 8 1 3 4 24 18',
         '35 3 3 6 1 2 3 18 17', '100 10 10 20 3 7 10 60 40'],
    )]
    for edition in reference['lh_daejeon_daedong_2_1bl']['editions']:
        day = edition['contract_start'].replace('-', '.') + '.'
        condition = '중도금없이' if edition['kind'] == 'corrected' else '계약금 1,000만원 정액제'
        checks.append(verify_pdf(edition['url'], edition['sha256'], 1,
                                 [f"잔여세대 {edition['units']}세대", day, condition]))
    print(json.dumps(checks, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
