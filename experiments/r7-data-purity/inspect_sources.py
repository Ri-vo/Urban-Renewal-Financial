"""Local inspection helpers, not the offline acceptance oracle."""
import csv
import hashlib
import json
import subprocess
from pathlib import Path

from bs4 import BeautifulSoup
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
R6 = '87561cf7dbebc865b361fb82c56c8fdc9ea639ae'


def main():
    for file in ['molit.csv']:
        body = subprocess.check_output(['git', 'show', f'{R6}:experiments/r6-nationwide-catalog/raw/{file}'])
        assert hashlib.sha256(body).hexdigest() == '0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6'
        (ROOT / 'raw' / file).write_bytes(body)
    rows = list(csv.DictReader((ROOT / 'raw/molit.csv').read_text(encoding='cp949').splitlines()))
    for row in [26, 762, 1558]:
        print(row, rows[row - 2])  # CSV physical line, including header (R6 convention).
    for f in (ROOT / 'raw').glob('*.html'):
        soup = BeautifulSoup(f.read_bytes().decode('euc-kr'), 'html.parser')
        print(f.name, [(x.get('src'), x.get('alt')) for x in soup.find_all('img') if any(k in str(x).lower() for k in ['nuri', 'kogl', '공공누리'])])
    pdf = PdfReader(ROOT / 'local/yeongtong-2.pdf')
    text = '\n'.join(p.extract_text() for p in pdf.pages)
    (ROOT / 'local/yeongtong-map.txt').write_text(text, encoding='utf-8')
    print('PDF pages:', len(pdf.pages), 'text chars:', len(text), 'preview:', text[:3000])


if __name__ == '__main__':
    main()
