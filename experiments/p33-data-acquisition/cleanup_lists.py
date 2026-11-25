"""Fetch published category links only, without a user session."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from acquire import HERE, run


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--raw', type=Path, required=True)
    a = p.parse_args()
    crosswalk = json.loads((HERE / 'site_crosswalk.json').read_text(encoding='utf8'))
    jobs = {}
    for site, record in crosswalk['sites'].items():
        for category in record['categories']:
            if not category['listing']:
                continue
            url = urlsplit(category['listing'])
            if url.scheme != 'https' or url.netloc != 'cleanup.seoul.go.kr':
                raise ValueError('unexpected category link')
            args = dict(parse_qsl(url.query))
            ident = site + '_category_' + args['othbcIemSn']
            jobs[ident] = (ident, url._replace(query='').geturl(), args, None)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda job: run(job, a.raw, ()), jobs.values()))
    log = HERE / 'acquisition_log.json'
    old = json.loads(log.read_text(encoding='utf8'))
    log.write_text(json.dumps(old + rows, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
