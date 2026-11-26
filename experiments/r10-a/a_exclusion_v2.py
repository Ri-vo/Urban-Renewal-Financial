"""R10-A 두 번째 판 제외 목록(접수번호·회사). 첫 판 `exclusion_list.json`(1단계 고정)은 건드리지 않고 새 파일에 쓴다.

접수번호 제외(합집합)
1. 첫 판 제외 목록과 같은 규칙(a_exclusion.collect: 앞 작업 manifest·정답표·원문 캐시 파일명).
2. 첫 판 R10-A 가 쓴 공시: r-10a 의 source_manifest.csv·expected_*.csv·holdout_registry.json 안 접수번호.
3. r10a_raw 원문 폴더의 파일 이름 전부(첫 판 holdout 7건과 메인 세션 후속 확인 5건 포함).
4. 메인 세션이 11-26 에 받은 5건(명시): 20230306800845·20230320801125·20230320801149·20230330802013·20260813001577.
회사 제외
- 모든 원문 폴더 list_<corp_code>_*.json 의 회사 코드, 그 목록 행의 회사 코드, 앞 작업·첫 판 manifest 의 회사 이름.

  py -3.14 -I -X utf8 a_exclusion_v2.py
"""
import csv
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_exclusion  # noqa: E402  (collect 만 쓴다. build 는 1단계 고정 파일을 덮으므로 부르지 않는다)
from a_fetch import A_RAW, ALL_RAWS  # noqa: E402

MAIN_SESSION_RECEIPTS = ['20230306800845', '20230320801125', '20230320801149', '20230330802013', '20260813001577']
OUT = HERE / 'exclusion_list_v2.json'


def collect_receipts():
    data = {k: set(v) for k, v in a_exclusion.collect().items()}
    for name in ('source_manifest.csv', 'expected_dev_import.csv', 'expected_dev_manual.csv', 'expected_holdout.csv',
                 'expected_values.csv', 'holdout_registry.json'):
        for r in a_exclusion.RCEPT.findall((HERE / name).read_text(encoding='utf-8')):
            data.setdefault(r, set()).add('r10-a/' + name)
    for f in A_RAW.iterdir():
        m = a_exclusion.CACHE_NAME.match(f.name)
        if m and not f.name.startswith('list_'):
            data.setdefault(m.group(1), set()).add('cache:r10a_raw')
    for sub in A_RAW.glob('holdout_lines/*'):
        m = a_exclusion.CACHE_NAME.match(sub.name)
        if m:
            data.setdefault(m.group(1), set()).add('cache:r10a_raw/holdout_lines')
    for r in MAIN_SESSION_RECEIPTS:
        data.setdefault(r, set()).add('main_session_2026-11-26')
    return {k: sorted(v) for k, v in sorted(data.items())}


def collect_companies():
    codes, names = {}, {}
    for raw in ALL_RAWS:
        for f in sorted(glob.glob(str(raw / 'list_*.json'))):
            m = re.match(r'list_(\d{8})_', Path(f).name)
            if m:
                codes.setdefault(m.group(1), set()).add(raw.name + '/' + Path(f).name)
            for row in json.loads(Path(f).read_text(encoding='utf-8')).get('list', []):
                codes.setdefault(row['corp_code'], set()).add(raw.name + '/' + Path(f).name)
                names.setdefault(row['corp_name'].strip(), set()).add('list')
    for f in sorted(glob.glob(str(HERE.parent / '*' / 'source_manifest.csv'))):
        with open(f, encoding='utf-8', newline='') as fh:
            for row in csv.DictReader(fh):
                if (row.get('corp_name') or '').strip():
                    names.setdefault(row['corp_name'].strip(), set()).add(Path(f).parent.name)
    return ({k: sorted(v) for k, v in sorted(codes.items())}, {k: sorted(v) for k, v in sorted(names.items())})


def build():
    receipts = collect_receipts()
    codes, names = collect_companies()
    listing = '\n'.join(receipts)
    out = {'schema': 'r10-a-exclusion-2', 'base': 'exclusion_list.json(첫 판 1단계) 규칙 + 첫 판 R10-A 공시 + r10a_raw + 메인 세션 5건',
           'main_session_receipts': MAIN_SESSION_RECEIPTS, 'count': len(receipts),
           'sha256_of_sorted_list': hashlib.sha256(listing.encode('utf-8')).hexdigest(), 'receipts': receipts,
           'excluded_corp_codes': codes, 'excluded_corp_names': names}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return out


if __name__ == '__main__':
    res = build()
    print(res['count'], len(res['excluded_corp_codes']), len(res['excluded_corp_names']), res['sha256_of_sorted_list'])
