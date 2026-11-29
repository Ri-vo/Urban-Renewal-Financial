"""R10-A holdout v3 제외 목록(접수번호·회사). 기존 exclusion_list*.json 은 건드리지 않고 exclusion_list_v3.json 에 쓴다.
새 원문 폴더(r10a_h3_raw)에 목록 JSON 이 생기기 전에 만든다(후보가 스스로를 제외하지 않도록). 그래서 r10a_h3_raw 는 보지 않는다.

접수번호 제외(합집합, 보수적으로 넓게)
1. 두 번째 판 규칙 전부(a_exclusion_v2.collect_receipts: 앞 작업 manifest·정답표·원문 캐시 파일명, 첫 판 R10-A 공시, r10a_raw, 메인 세션 5건).
2. 저장소 experiments/ 아래 모든 .json·.csv·.md·.py 안의 14자리 접수번호(20 으로 시작). holdout 등록부 전부(r10-a v1·v2, r10-b2,
   r10-c1~c4, r15), 제외 목록, 개발·holdout 정답(expected_holdout_v2.csv 포함), source_manifest*.csv(dev round4 포함)가 들어간다.
3. CrossReview 폴더 아래 모든 파일·폴더 이름의 접수번호(원문 캐시 6곳, work, 다른 작업 사본의 _data·_fetched 등). r10a_h3_raw·이 작업 사본 제외.
4. 원문 폴더 requests_log.jsonl 안 document 요청의 접수번호(받았다가 지운 것까지).
회사 제외(두 번째 판과 같이 회사 단위로도 미사용)
- a_exclusion_v2.collect_companies(모든 원문 폴더 list_*.json 의 회사 코드·이름, 모든 source_manifest.csv 의 회사 이름)
- + experiments/ 아래 모든 source_manifest*.csv 의 corp_code·corp_name, 모든 holdout_registry*.json 의 corp_code·filer.

  py -3.14 -I -X utf8 a_exclusion_v3.py
"""
import csv
import glob
import hashlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_exclusion_v2  # noqa: E402
from a_fetch import BASE_DIR, ALL_RAWS  # noqa: E402

RCEPT = re.compile(r'(?<!\d)(20\d{12})(?!\d)')
OUT = HERE / 'exclusion_list_v3.json'
SKIP_DIRS = {'r10a_h3_raw', HERE.parents[1].name}


def collect_receipts():
    data = {k: set(v) for k, v in a_exclusion_v2.collect_receipts().items()}
    for p in sorted(HERE.parent.rglob('*')):
        if p.is_file() and p.suffix in ('.json', '.csv', '.md', '.py') and p.name != OUT.name:
            for r in RCEPT.findall(p.read_text(encoding='utf-8', errors='ignore')):
                data.setdefault(r, set()).add('repo:' + p.relative_to(HERE.parent).as_posix().split('/')[0])
    for root, dirs, files in os.walk(BASE_DIR):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and d != '.git']
        for name in dirs + files:
            for r in RCEPT.findall(name):
                data.setdefault(r, set()).add('name:' + Path(root).relative_to(BASE_DIR).as_posix().split('/')[0])
    for raw in ALL_RAWS:
        log = raw / 'requests_log.jsonl'
        if log.exists():
            for line in log.read_text(encoding='utf-8').splitlines():
                if 'document' in line:
                    for r in RCEPT.findall(line):
                        data.setdefault(r, set()).add('reqlog:' + raw.name)
    return {k: sorted(v) for k, v in sorted(data.items())}


def collect_companies():
    codes, names = a_exclusion_v2.collect_companies()
    codes = {k: set(v) for k, v in codes.items()}
    names = {k: set(v) for k, v in names.items()}
    for f in sorted(glob.glob(str(HERE.parent / '*' / 'source_manifest*.csv'))):
        with open(f, encoding='utf-8', newline='') as fh:
            for row in csv.DictReader(fh):
                tag = Path(f).parent.name + '/' + Path(f).name
                if (row.get('corp_code') or '').strip():
                    codes.setdefault(row['corp_code'].strip(), set()).add(tag)
                if (row.get('corp_name') or '').strip():
                    names.setdefault(row['corp_name'].strip(), set()).add(tag)
    for f in sorted(glob.glob(str(HERE.parent / '*' / 'holdout_registry*.json'))):
        reg = json.loads(Path(f).read_text(encoding='utf-8'))
        tag = Path(f).parent.name + '/' + Path(f).name
        for row in reg.get('filings', []):
            if row.get('corp_code'):
                codes.setdefault(str(row['corp_code']), set()).add(tag)
            for k in ('filer', 'corp_name'):
                if (row.get(k) or '').strip():
                    names.setdefault(row[k].strip(), set()).add(tag)
    return ({k: sorted(v) for k, v in sorted(codes.items())}, {k: sorted(v) for k, v in sorted(names.items())})


def build():
    assert not (BASE_DIR / 'r10a_h3_raw').exists() or not list((BASE_DIR / 'r10a_h3_raw').glob('list_*.json')), \
        '새 폴더에 목록 JSON 이 이미 있다. 제외 목록은 등록 전에만 만든다.'
    receipts = collect_receipts()
    codes, names = collect_companies()
    listing = '\n'.join(receipts)
    out = {'schema': 'r10-a-exclusion-3', 'base': __doc__.split('  py ')[0].strip(), 'count': len(receipts),
           'sha256_of_sorted_list': hashlib.sha256(listing.encode('utf-8')).hexdigest(), 'receipts': receipts,
           'excluded_corp_codes': codes, 'excluded_corp_names': names}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return out


if __name__ == '__main__':
    res = build()
    print(res['count'], len(res['excluded_corp_codes']), len(res['excluded_corp_names']), res['sha256_of_sorted_list'])
