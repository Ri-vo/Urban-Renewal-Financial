"""원천 manifest와 요청 통계. 요청 로그(r10c_raw/requests_log.jsonl)와 원문 캐시에서 만든다. 키는 로그에 없다."""
import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path

from c1_fetch import C_RAW, READONLY_RAWS

# 이번 작업이 처음 쓰기 시작한 시각(UTC). 이 뒤의 로그만 C 작업 요청으로 센다.
C_START_UTC = '2026-11-26T05:00:00+00:00'

DOCS = {
    '20261029000433': ('상지건설', '[정정]투자설명서 (2026-10-29)'),
    '20260319001104': ('상지건설', '사업보고서 (2025.12)'),
    '20260513000857': ('상지건설', '분기보고서 (2026.03)'),
    '20261116001914': ('상지건설', '분기보고서 (2026.09)'),
    '20260331000251': ('카일룸도산', '감사보고서 (2025.12)'),
    '20260409002263': ('자양파이브피에프브이', '감사보고서 (2025.12)'),
    '20260406003199': ('자양5구역피에프브이', '감사보고서 (2025.12)'),
    '20260407000982': ('송산산업단지개발', '감사보고서 (2025.12)'),
    '20260401000309': ('양주역세권개발피에프브이', '감사보고서 (2025.12)'),
    '20260408003071': ('빌더스개발원', '감사보고서 (2025.12)'),
    '20260408001333': ('디오로디엔씨', '감사보고서 (2025.12)'),
    '20260323000749': ('에이자기관리부동산투자회사', '[첨부추가]사업보고서 (2025.12)'),
    '20261120000463': ('에이자기관리부동산투자회사', '[기재정정]분기보고서 (2026.09)'),
    '20250814002480': ('에이자기관리부동산투자회사', '반기보고서 (2025.06)'),
    '20260814000770': ('에이자기관리부동산투자회사', '반기보고서 (2026.06)'),
    '20260507800246': ('에이자기관리부동산투자회사', '부동산투자회사자금차입 (2026-05-07)'),
    '20241114002216': ('에이치엘디앤아이한라', '분기보고서 (2024.09)'),
    '20250825800403': ('에이치엘디앤아이한라', '타인에대한채무보증결정 (2025-08-25)'),
    '20261113001569': ('서희건설', '분기보고서 (2026.09)'),
}


def _log():
    path = C_RAW / 'requests_log.jsonl'
    if not path.exists():
        return []
    rows = [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]
    return [r for r in rows if r['at'] >= C_START_UTC]


def request_stats():
    rows = _log()
    times = [datetime.fromisoformat(r['at']) for r in rows]
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    return {'total': len(rows), 'dart': sum(1 for r in rows if 'opendart' in r['url']),
            'kind': sum(1 for r in rows if r.get('source') == 'kind'),
            'list_calls': sum(1 for r in rows if 'list.json' in r['url']),
            'document_calls': sum(1 for r in rows if 'document.xml' in r['url']),
            'failed': sum(1 for r in rows if r.get('error') or r.get('http') != 200),
            'retries': sum(1 for r in rows if r.get('attempt', 1) > 1),
            'dart_status_abnormal': sum(1 for r in rows if r.get('dart_status') not in (None, '000', '013')),
            'min_gap_seconds_log': min(gaps) if gaps else None,
            'gap_rule_violations': sum(1 for g in gaps if g < 5),
            'note': '간격은 로그 시각(1초 단위) 기준 요청 시작~다음 요청 시작. 코드 최소 간격 5.2초(r10b1·r10b2·r10c 스탬프 중 최신 기준).'}


def manifest_rows(cache, owner):
    log = {r['url'].split('rcept_no=')[1]: r for r in _log() if 'rcept_no=' in r['url']}
    rows = []
    for src, (lines, digest, zpath) in sorted(cache.items()):
        rcept = src[:14]
        corp, report = DOCS.get(rcept, ('', ''))
        entry = log.get(rcept)
        rows.append({'kind': 'document', 'rcept_no': rcept, 'member': src, 'corp_name': corp, 'report_nm': report,
                     'public_url': f'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}',
                     'api_url_sanitized': f'https://opendart.fss.or.kr/api/document.xml?rcept_no={rcept}',
                     'retrieved_at_utc': entry['at'] if entry else '', 'http_status': entry['http'] if entry else '',
                     'bytes': zpath.stat().st_size, 'sha256': digest,
                     'access_status': 'fetched_r10c' if entry else 'cache_' + zpath.parent.name,
                     'raw_folder': zpath.parent.name, 'used_by': owner})
    for r in _log():
        if 'list.json' in r['url']:
            rows.append({'kind': 'list', 'rcept_no': '', 'member': '', 'corp_name': '', 'report_nm': 'list.json pblntf_ty=F',
                         'public_url': '', 'api_url_sanitized': r['url'], 'retrieved_at_utc': r['at'],
                         'http_status': r['http'], 'bytes': r.get('bytes', ''), 'sha256': r.get('sha256', ''),
                         'access_status': 'fetched_r10c', 'raw_folder': C_RAW.name, 'used_by': owner})
    return rows


def write_manifest(path, rows):
    fields = ['kind', 'rcept_no', 'member', 'corp_name', 'report_nm', 'public_url', 'api_url_sanitized',
              'retrieved_at_utc', 'http_status', 'bytes', 'sha256', 'access_status', 'raw_folder', 'used_by']
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def sha_zip(rcept):
    for raw in [C_RAW, *READONLY_RAWS]:
        p = raw / f'doc_{rcept}.zip'
        if p.exists():
            return hashlib.sha256(p.read_bytes()).hexdigest()
    return None
