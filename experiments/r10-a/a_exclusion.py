"""앞 작업(R10-B1·B2·B·C1~C4·C·R15)이 쓴 접수번호 → R10-A 제외 목록(holdout 후보에서 뺀다).

모으는 곳
1. 각 작업의 source_manifest.csv·expected_values.csv 안의 14자리 접수번호(20으로 시작) 전부.
2. 원문 캐시 폴더(r10b1·r10b2·r10c·r10c34·r15)의 파일 이름(doc_*.zip, kind_*.htm, *.lines.txt, *.status.txt).
   manifest에 없는 캐시 문서도 '앞 작업이 열었을 수 있는 공시'로 본다(보수적).
r10a_raw(이번 작업 폴더)는 넣지 않는다. 결과는 exclusion_list.json(접수번호 정렬 목록과 SHA256).

  py -3.14 -I -X utf8 a_exclusion.py
"""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from a_fetch import READONLY_RAWS  # noqa: E402
TASKS = ['r10-b1', 'r10-b2', 'r10-b', 'r10-c1', 'r10-c2', 'r10-c3', 'r10-c4', 'r10-c', 'r15']
RCEPT = re.compile(r'(?<!\d)(20\d{12})(?!\d)')
CACHE_NAME = re.compile(r'^(?:doc_|kind_)?(20\d{12})')


def collect():
    by_rcept = {}
    for task in TASKS:
        for name in ('source_manifest.csv', 'expected_values.csv'):
            path = HERE.parent / task / name
            if not path.exists():
                continue
            for r in RCEPT.findall(path.read_text(encoding='utf-8')):
                by_rcept.setdefault(r, set()).add(f'{task}/{name}')
    for raw in READONLY_RAWS:
        if not raw.exists():
            continue
        for f in raw.iterdir():
            m = CACHE_NAME.match(f.name)
            if m and not f.name.startswith('list_'):
                by_rcept.setdefault(m.group(1), set()).add(f'cache:{raw.name}')
    return {k: sorted(v) for k, v in sorted(by_rcept.items())}


def build():
    data = collect()
    listing = '\n'.join(data)
    out = {'schema': 'r10-a-exclusion-1', 'tasks': TASKS, 'cache_folders': [r.name for r in READONLY_RAWS],
           'count': len(data), 'sha256_of_sorted_list': hashlib.sha256(listing.encode('utf-8')).hexdigest(),
           'receipts': data}
    (HERE / 'exclusion_list.json').write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return out


if __name__ == '__main__':
    res = build()
    print(res['count'], res['sha256_of_sorted_list'])
