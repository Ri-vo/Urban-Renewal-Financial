"""공시 메타데이터(회사·보고서명·접수일·기준일)와 판본(정정) 연결. 공시목록 JSON(모든 원문 폴더)과 앞 작업 manifest 에서 읽는다."""
import calendar
import csv
import glob
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from a_fetch import ALL_RAWS  # noqa: E402

PERIOD = re.compile(r'\((\d{4})\.(\d{2})\)')


@lru_cache(maxsize=1)
def list_index():
    """접수번호 → 공시목록 행(회사 코드·이름·보고서명·접수일). 여러 폴더에 있으면 처음 것."""
    idx = {}
    for raw in ALL_RAWS:
        for f in sorted(glob.glob(str(raw / 'list_*.json'))):
            data = json.loads(Path(f).read_text(encoding='utf-8'))
            for row in data.get('list', []):
                row = {k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
                row['list_file'] = raw.name + '/' + Path(f).name
                idx.setdefault(row['rcept_no'], row)
    return idx


@lru_cache(maxsize=1)
def manifest_index():
    """앞 작업 manifest 의 보고서명(목록 JSON 에 없는 공시 보충용)."""
    idx = {}
    for f in sorted(glob.glob(str(HERE.parent / '*' / 'source_manifest.csv'))):
        with open(f, encoding='utf-8', newline='') as fh:
            for row in csv.DictReader(fh):
                rc = row.get('rcept_no')
                if rc and row.get('report_nm') and rc not in idx:
                    idx[rc] = {'corp_name': row.get('corp_name'), 'report_nm': row.get('report_nm').strip(),
                               'origin': Path(f).parent.name + '/source_manifest.csv'}
    return idx


def as_of_from_report(report_nm):
    m = PERIOD.search(report_nm or '')
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    return f'{y:04d}-{mo:02d}-{calendar.monthrange(y, mo)[1]:02d}'


def doc_meta(rcept_no):
    row = list_index().get(rcept_no)
    if row:
        return {'rcept_no': rcept_no, 'corp_code': row.get('corp_code'), 'corp_name': row.get('corp_name'),
                'report_nm': row.get('report_nm'), 'rcept_dt': row.get('rcept_dt'),
                'as_of': as_of_from_report(row.get('report_nm')), 'meta_source': row['list_file']}
    m = manifest_index().get(rcept_no)
    if m:
        return {'rcept_no': rcept_no, 'corp_code': None, 'corp_name': m['corp_name'], 'report_nm': m['report_nm'],
                'rcept_dt': rcept_no[:8], 'as_of': as_of_from_report(m['report_nm']), 'meta_source': m['origin']}
    return {'rcept_no': rcept_no, 'corp_code': None, 'corp_name': None, 'report_nm': None, 'rcept_dt': rcept_no[:8],
            'as_of': None, 'meta_source': None}


def version_group(rcept_no):
    """같은 회사·같은 보고서 종류·같은 기간의 접수번호(접수 순). 마지막이 유효 판본. 목록 JSON 에 없으면 None."""
    row = list_index().get(rcept_no)
    if not row:
        return None
    base = re.sub(r'^\[[^\]]+\]\s*', '', row['report_nm'])
    same = sorted((r for r in list_index().values() if r.get('corp_code') == row.get('corp_code')
                   and re.sub(r'^\[[^\]]+\]\s*', '', r['report_nm']) == base), key=lambda r: (r['rcept_dt'], r['rcept_no']))
    ids = [r['rcept_no'] for r in same]
    return {'base_report': base, 'versions': ids, 'effective': ids[-1], 'is_effective': ids[-1] == rcept_no,
            'is_amendment': row['report_nm'].startswith('['), 'amendment_tag': (re.match(r'^\[([^\]]+)\]', row['report_nm']) or [None, None])[1]}
