"""Explicit bounded live collection; never run in CI. Output is outside the repository."""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/r3-public-data-validation'))
from config.env import load_credentials
from acquisition.http import capture
from validation.review_market import ENDPOINT, items_from_body

REGIONS = {'gocheok4': '11530', 'sindang10': '11140', 'cheolsan': '41210',
           'yeouido': '11560', 'busan_junggu_holdout': '26110'}
MONTHS = [f'{y}{m:02}' for y, m in ([(2024, m) for m in (11, 12)] +
          [(2025, m) for m in range(1, 13)] + [(2026, m) for m in range(1, 11)])]

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--env-file', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    load_credentials(a.env_file)
    key = os.environ['DATA_GO_KR_SERVICE_KEY']
    manifest = []
    for case, district in REGIONS.items():
        for month in MONTHS:
            count = 0
            total = None
            for page in range(1, 21):
                name = f'{case}-{month}-{page}.xml'
                params = dict(LAWD_CD=district, DEAL_YMD=month, numOfRows='1000', pageNo=str(page), serviceKey=key)
                e = capture(name, ENDPOINT, params, 'rest', a.output / name, (key,))
                manifest.append(e)
                (a.output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
                if e['outcome'] not in ('success', 'empty'):
                    print(f'STOP {case} {month}: {e["outcome"]} {e.get("service_code")}', flush=True)
                    return 1
                if total is not None and total != e['total_count']:
                    print(f'STOP changing total {case} {month}', flush=True)
                    return 1
                total = e['total_count']
                count += len(items_from_body((a.output / name).read_bytes()))
                if count == total:
                    break
                if count > total:
                    print(f'STOP inconsistent count {case} {month}', flush=True)
                    return 1
            else:
                print(f'STOP page limit {case} {month}', flush=True)
                return 1
        print(f'{case} complete', flush=True)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
