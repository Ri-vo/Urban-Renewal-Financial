"""Acquire follow-up disclosure/index evidence using authenticated corporate directory."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from urllib.parse import quote

from dotenv import dotenv_values
from acquire import CAFES, CLEAN, DART, ROOT, run
import sys
sys.path.insert(0, str(ROOT))
from services.review_ui.opendart import _unzip
import xml.etree.ElementTree as ET


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--env-file', type=Path, required=True)
    p.add_argument('--raw', type=Path, required=True)
    p.add_argument('--log', type=Path, required=True)
    a = p.parse_args()
    config = dotenv_values(a.env_file, interpolate=False)
    os.environ.setdefault('DART_API_KEY', config.get('DART_API_KEY', ''))
    secrets = {v for v in [*config.values(), os.environ['DART_API_KEY']] if v and len(v) >= 8}
    dart = ('crtfc_key', 'DART_API_KEY')
    rows = []
    def batch(jobs):
        with ThreadPoolExecutor(max_workers=6) as pool:
            rows.extend(pool.map(lambda job: run(job, a.raw, secrets), jobs))
    official = 'https://www.prugio.com/hb/2025/gocheok/assets/pdf/'
    batch([('remaining_pdf', official + quote('2025910101 고척 푸르지오 힐스테이트 무순위 입주자모집공고문.pdf'), {}, None),
           ('junggu_alt', 'https://www.junggu.seoul.kr/content.do', {'cid': '1250232008', 'cmsid': '15761', 'mode': 'view'}, None),
           ('seoul_api_catalog', 'https://data.seoul.go.kr/dataList/OA-22856/A/1/datasetView.do', {}, None),
           ('sindang_district_pdf', 'https://www.junggu.seoul.kr/html/assets/reborn_city/download/file.pdf', {}, None),
           *[(site + suffix, CLEAN + path, {'cafeId': cafe, **params}, None)
             for site, cafe in CAFES.items()
             for suffix, path, params in [
                 ('_public_docs', '/service/opendata/othbcDocSumry/lscr.do', {'publicManage': 102}),
                 ('_public_category', '/service/opendata/othbcDocInput/othbcIemLscrOpen.do',
                  {'operSeCode': 102, 'largeCategoryIemSn': 0, 'othbcIemSn': 0}),
                 ('_progress', '/cafe/mastr-cleanup-bsnsSumry/execute.do', {'div': 'sumry', 'stepSeCode': 103}),
             ]]])
    root = ET.fromstring(_unzip((a.raw / 'dart_corp.bin').read_bytes(), 64_000_000))
    companies = {}
    for company, ticker in [('daewoo', '047040'), ('gs', '006360')]:
        code, = [x.findtext('corp_code') for x in root.findall('list') if x.findtext('stock_code', '').strip() == ticker]
        companies[company] = code
    profile = a.raw / 'hyundai_profile_00349927.bin'
    if profile.exists() and json.loads(profile.read_bytes()).get('hm_url') == 'www.hec.co.kr':
        companies = {'hyundai_engineering': '00349927'}
    windows = {}
    for company, code in companies.items():
        for year in range(2018 if company != 'gs' else 2023, 2027):
            windows[f'dart_{company}_{year}'] = dict(corp_code=code, bgn_de=f'{year}0101',
                     end_de=f'{year}1231' if year < 2026 else '20261125', page_no=1, page_count=100, last_reprt_at='N')
    batch([(ident + '_1', DART + 'list.json', params, dart) for ident, params in windows.items()])
    pages = []
    for ident, params in windows.items():
        f = a.raw / (ident + '_1.bin')
        if f.exists():
            payload = json.loads(f.read_bytes())
            pages.extend((f'{ident}_{page}', DART + 'list.json', dict(params, page_no=page), dart)
                         for page in range(2, int(payload.get('total_page', 0)) + 1))
    batch(pages)
    existing = json.loads(a.log.read_text(encoding='utf8'))
    by_id = {row['id']: row for row in existing + rows}
    a.log.write_text(json.dumps(list(by_id.values()), ensure_ascii=False, indent=2) + '\n', encoding='utf8')


if __name__ == '__main__':
    main()
