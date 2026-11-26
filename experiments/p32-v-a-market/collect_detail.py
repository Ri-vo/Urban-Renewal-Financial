"""Capture MOLIT detail pages for the fixed P32 empirical coverage plan."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.r3_validation.acquisition.http import capture
from tools.r3_validation.config.env import load_credentials

DATA_ID = '15126468'
URL = 'https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev'
KEY = 'MOLIT_APT_TRADE_DETAIL_API_KEY'
DISTRICTS = ('11530', '11140', '41210', '11560', '26170', '11545', '11470',
             '11590', '11170', '11200', '11110', '11440', '26110', '26140', '26230')
MONTHS = tuple(f'{year}{month:02}' for year in (2024, 2025, 2026) for month in range(1, 13)
               if 202411 <= year * 100 + month <= 202610)


def collect_month(folder, district, month, key):
    pages = []
    total = None
    received = 0
    for page in range(1, 21):
        name = f'{district}-{month}-{page}'
        params = {'serviceKey': key, 'LAWD_CD': district, 'DEAL_YMD': month,
                  'numOfRows': '500', 'pageNo': str(page)}
        time.sleep(0.35)
        entry = capture(DATA_ID, URL, params, 'rest', folder / f'{name}.xml', (key,))
        pages.append(entry)
        if entry['outcome'] not in ('success', 'empty'):
            break
        root = ElementTree.parse(folder / entry['saved_path'])
        if (root.findtext('./body/pageNo') != str(page)
                or root.findtext('./body/numOfRows') != '500'):
            break
        reported = entry['total_count']
        if total not in (None, reported) or entry['record_count'] != min(500, reported - received):
            break
        total = reported
        received += entry['record_count']
        if received == total:
            return {'district': district, 'month': month, 'complete': True, 'pages': pages}
    return {'district': district, 'month': month, 'complete': False, 'pages': pages}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--env-file', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--resume', type=Path, help='prior manifest; copy completed pages and retry gaps')
    parser.add_argument('--scope', type=Path, help='reviewed anchor district plan')
    args = parser.parse_args()
    districts = DISTRICTS
    if args.scope:
        scope = json.loads(args.scope.read_text(encoding='utf8'))
        districts = sorted({code for site in scope['sites'].values()
                            for code in site['required_districts_by_radius_m']['1500']})
    load_credentials(args.env_file, additional_service_keys=(KEY,))
    key = os.environ.get(KEY)
    if not key:
        parser.error('MOLIT detail credential missing')
    args.output.mkdir(parents=True, exist_ok=False)
    prior = {}
    if args.resume:
        prior = {(g['district'], g['month']): g for g in
                 json.loads((args.resume / 'manifest.json').read_text(encoding='utf8'))['groups']
                 if g['complete']}
    groups = []
    circuit_reason = None
    for district in districts:
        for month in MONTHS:
            group = prior.get((district, month))
            if group is not None:
                for page in group['pages']:
                    name = page['saved_path']
                    (args.output / name).write_bytes((args.resume / name).read_bytes())
            elif circuit_reason:
                group = {'district': district, 'month': month, 'complete': False, 'pages': [],
                         'reason': circuit_reason}
            else:
                group = collect_month(args.output, district, month, key)
                status = group['pages'][-1].get('http_status')
                if status == 429:
                    circuit_reason = 'rate_limit_circuit_open'
                elif status in (401, 403):
                    circuit_reason = 'authorization_circuit_open'
            groups.append(group)
    manifest = {'source': DATA_ID, 'completed_utc': datetime.now(timezone.utc).isoformat(),
                'groups': groups}
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
    print(f"{sum(g['complete'] for g in groups)}/{len(groups)} complete district months")


if __name__ == '__main__':
    main()
