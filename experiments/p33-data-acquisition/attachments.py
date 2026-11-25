"""Follow the public attachment form for the identified Sindang tender."""
import argparse
import json
from pathlib import Path

from bs4 import BeautifulSoup

from acquire import CLEAN, HERE, run


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--raw', type=Path, required=True)
    a = p.parse_args()
    log = HERE / 'acquisition_log.json'
    rows = json.loads(log.read_text(encoding='utf8'))
    page = BeautifulSoup((a.raw / 'sindang_bid.bin').read_bytes(), 'html.parser')
    form = page.find('form', id='form')
    params = {i['name']: i.get('value', '') for i in form.find_all('input', attrs={'name': True})}
    base = CLEAN + '/service/opendata/transfer-atchmnFl/'
    name = 'sindang_bid_attachments'
    rows.append(run((name, base + 'ajaxAtchmnFlList.do', params, None), a.raw, ()))
    f = a.raw / (name + '.bin')
    if rows[-1].get('format') == 'json' and f.exists():
        files = json.loads(f.read_bytes()).get('attachList') or []
        rows[-1]['count'] = len(files)
        for number, item in enumerate(files, 1):
            params = {'filePath': item['FILE_PATH'], 'fileName': item['FILE_ID'], 'saveAs': item['FILE_NM']}
            rows.append(run((f'sindang_bid_attachment_{number}', base + 'fileDownLoad.do', params, None), a.raw, ()))
    log.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
