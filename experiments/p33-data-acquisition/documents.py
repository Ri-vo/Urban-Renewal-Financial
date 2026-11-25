"""Read the public bid attachment links and bounded DART document samples."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re

from bs4 import BeautifulSoup
from dotenv import dotenv_values
from acquire import CLEAN, DART, HERE, PORTAL, load_credentials, run


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--env-file', type=Path, required=True)
    p.add_argument('--raw', type=Path, required=True)
    a = p.parse_args()
    log = HERE / 'acquisition_log.json'
    rows = json.loads(log.read_text(encoding='utf8'))
    local = dotenv_values(a.env_file, interpolate=False)
    load_credentials(a.env_file)
    os.environ.setdefault('DART_API_KEY', local.get('DART_API_KEY', ''))
    os.environ.setdefault('road_add_search_api', local.get('road_add_search_api', ''))
    secrets = {v for v in [*local.values(), os.environ['DART_API_KEY']] if v and len(v) >= 8}
    dart = ('crtfc_key', 'DART_API_KEY')
    jobs = [('sindang_bid', CLEAN + '/cleanup/bidpblanc/vscr.do',
             {'cpage': 342, 'othbcListSn': 918880, 'searchCode': 'SJ'}, None),
            ('sindang_notice', 'https://junggu.seoul.kr/content.do',
             {'cid': 1226109238, 'cmsid': 14232, 'mode': 'view'}, None),
            ('sindang_district_bare', 'https://junggu.seoul.kr/content.do', {'cmsid': 14166}, None)]
    for code in ('01229727', '00349927', '01465666'):
        jobs.append(('hyundai_profile_' + code, DART + 'company.json', {'corp_code': code}, dart))
    filings = {}
    for company in ('gs', 'daewoo'):
        for path in a.raw.glob('dart_' + company + '_*.bin'):
            for entry in json.loads(path.read_bytes()).get('list', []):
                title = entry['report_nm']
                if re.search(r'(사업보고서|반기보고서|분기보고서)', title) and entry['rcept_dt'] >= '20260301':
                    filings[entry['rcept_no']] = entry
    for receipt in sorted(filings):
        jobs.append(('dart_report_' + receipt, DART + 'document.xml', {'rcept_no': receipt}, dart))
    for site, address in [('gocheok4', '구로구 고척동 148-1'), ('sindang10', '중구 신당동 236-100')]:
        jobs.append((site + '_juso', 'https://business.juso.go.kr/addrlink/addrLinkApi.do',
                     dict(keyword=address, currentPage=1, countPerPage=10, resultType='json'),
                     ('confmKey', 'road_add_search_api')))
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda job: run(job, a.raw, secrets), jobs))
    response = a.raw / 'sindang10_juso.bin'
    if response.exists() and any(r['id'] == 'sindang10_juso' and r.get('count') for r in results):
        matches = [x for x in json.loads(response.read_bytes())['results']['juso']
                   if x['jibunAddr'] == '서울특별시 중구 신당동 236-100'
                   and x['roadAddrPart1'] == '서울특별시 중구 다산로33라길 32-7']
        if len(matches) == 1:
            row = matches[0]
            params = dict(sigunguCd=row['admCd'][:5], bjdongCd=row['admCd'][5:],
                          bun=row['lnbrMnnm'].zfill(4), ji=row['lnbrSlno'].zfill(4),
                          platGbCd=row['mtYn'], numOfRows=100, pageNo=1)
            results.append(run(('sindang_buildinghub', PORTAL + 'HsPmsHubService/getHpBasisOulnInfo',
                                params, ('serviceKey', 'DATA_GO_KR_SERVICE_KEY')), a.raw, secrets))
    rows = list({row['id']: row for row in rows + results}.values())
    log.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
