"""R10-A 산출물 생성기: 원문 캐시(저장소 밖) → observations.json·expected_values.csv·case_matrix.csv·coverage_gap.csv·
validation_results.json·source_manifest.csv. 결정적. 파서·채점(a_parse·a_eval)은 동결본을 그대로 쓴다.

  py -3.14 -I -X utf8 a_pipeline.py
"""
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_devrun  # noqa: E402
import a_eval  # noqa: E402
import a_fetch  # noqa: E402
import a_holdout_run  # noqa: E402
import a_meta  # noqa: E402
import a_parse  # noqa: E402
import a_source  # noqa: E402
from a_slots import SLOTS  # noqa: E402

PF_DETAIL_FIELDS = {'loan_balance', 'loan_balance_prior', 'loan_balance_begin', 'loan_period', 'pf_kind', 'lender_type', 'abs_maturity'}
COMMON = ['site_id', 'borrower_id', 'facility_id', 'loan_type', 'tranche_id', 'as_of_date', 'event_date',
          'commitment_amount', 'outstanding_amount', 'interest_rate', 'maturity_date', 'source_document_id',
          'source_location', 'source_version', 'evidence_status', 'verification_status']
TEN = ['GS건설', '현대건설', '대우건설', 'DL이앤씨', 'IPARK현대산업개발', '태영건설', '코오롱글로벌', '신세계건설', '금호건설', '상지건설']
# 레코드 집계 범위: 회사마다 최신 정기보고서 1건(같은 사업지 분기 반복을 피한다) + 차주 감사보고서
RECORD_DOCS = {
    'dev': ['20261113001461.xml', '20261117000120.xml', '20261113000557.xml', '20261116001348.xml',
            '20260319001104.xml', '20261116001858.xml', '20261113001569.xml',
            '20260331000251_00760.xml', '20260401000309_00760.xml', '20260406003199_00760.xml',
            '20260407000982_00760.xml', '20260408001333_00760.xml', '20260408003071_00760.xml',
            '20260409002263_00760.xml'],
    'holdout': ['20261116001025.xml', '20261113001106.xml', '20261113001082.xml', '20261112000211.xml',
                '20260316001043.xml', '20260414002503_00760.xml', '20260401001650_00760.xml'],
}


def write_csv(path, rows, fields):
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction='ignore', lineterminator='\n')
        w.writeheader()
        for r in rows:
            w.writerow({k: ('' if r.get(k) is None else r.get(k)) for k in fields})


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def _iso_month(period_text):
    """대출기간 끝 'YY.MM' / 'YYYY.MM' → 'YYYY-MM'(derived). 못 읽으면 None."""
    m = re.findall(r"(?:'?(\d{2}|\d{4}))[.\-/](\d{1,2})", period_text or '')
    if not m:
        return None
    y, mo = m[-1]
    y = int(y) + (2000 if len(y) == 2 else 0)
    return f'{y:04d}-{int(mo):02d}' if 1 <= int(mo) <= 12 else None


def _date(text):
    m = re.search(r'(\d{2,4})[.\-/](\d{1,2})[.\-/](\d{1,2})', text or '')
    if not m:
        return None
    y = int(m.group(1)) + (2000 if len(m.group(1)) == 2 else 0)
    return f'{y:04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'


def normalize(rec, src, meta, split):
    """파서 레코드 → 공통 필드 관측값. 약정·잔액·보증을 서로 대체하지 않는다."""
    v, unit = rec['values'], rec.get('unit')
    loc_line = rec.get('line')
    col = f":C{rec['column']}" if rec.get('column') else ''
    o = {k: None for k in COMMON}
    o.update({'split': split, 'family': rec['family'], 'layout': rec.get('layout'), 'filer': meta['corp_name'],
              'source_document_id': meta['rcept_no'], 'source_location': f'{src}#L{loc_line}{col}',
              'source_version': meta['report_nm'], 'as_of_date': meta['as_of'] if rec.get('period', 'current') == 'current' else None,
              'unit': unit, 'auto_use': rec['auto_use'], 'block_reasons': rec.get('block') or [],
              'parser_version': a_parse.PARSER_VERSION})
    if rec['family'] == 'A_guarantor_pf':
        borrower = v.get('borrower')
        o.update({'borrower_id': a_parse.norm_name(borrower), 'borrower_text': borrower,
                  'facility_id': f"{meta['corp_name']}|{a_parse.norm_name(borrower)}|{re.sub(r'[^0-9]', '', v.get('loan_period') or '')}",
                  'loan_type': v.get('loan_type') or v.get('pf_kind'), 'pf_kind': v.get('pf_kind'),
                  'outstanding_amount': a_parse.amount_krw(v.get('loan_balance'), unit),
                  'guarantee_limit_krw': a_parse.amount_krw(v.get('guarantee_limit'), unit),
                  'guaranteed_amount_krw': a_parse.amount_krw(v.get('guaranteed_amount'), unit),
                  'completion_amount_krw': a_parse.amount_krw(v.get('completion_amount'), unit),
                  'enhancement': v.get('enhancement'), 'lender_type': v.get('lender_type'), 'region': v.get('region'),
                  'loan_period_text': v.get('loan_period'), 'maturity_month_derived': _iso_month(v.get('loan_period')),
                  'abs_maturity_text': v.get('abs_maturity'), 'maturity_semantics': rec.get('maturity_semantics'),
                  'total_check': rec.get('total_check'), 'header_rows': rec.get('header_rows'),
                  # PF 세부 표(대출 칸이 있는 표)와 그 밖의 보증 표(채무보증 약정·수분양자 중도금 등)를 가른다
                  'table_kind': 'pf_detail' if PF_DETAIL_FIELDS & set(rec['fields']) else 'guarantee_other'})
        if v.get('loan_maturity'):
            o['maturity_date'] = _date(v.get('loan_maturity'))
        amount_seen = o['outstanding_amount'] is not None
    else:
        o.update({'borrower_id': a_parse.norm_name(meta['corp_name']), 'lender_text': v.get('lender'),
                  'facility_id': f"{meta['corp_name']}|{a_parse.norm_name(v.get('lender'))}|{v.get('tranche') or v.get('kind') or ''}",
                  'loan_type': v.get('kind'), 'tranche_id': v.get('tranche'),
                  'outstanding_amount': a_parse.amount_krw(v.get('outstanding_current'), unit),
                  'outstanding_prior_krw': a_parse.amount_krw(v.get('outstanding_prior'), unit),
                  'interest_rate': v.get('interest_rate'), 'interest_rate_text': v.get('interest_rate_text'),
                  'lender_basis': rec.get('lender_basis')})
        amount_seen = o['outstanding_amount'] is not None
    if not rec['auto_use']:
        o['evidence_status'] = 'unknown'
        o['verification_status'] = 'blocked_fail_closed'
    else:
        o['evidence_status'] = 'observed' if amount_seen else 'unknown'
        o['verification_status'] = 'parser_auto_unverified'
    return o


def collect_records():
    obs, raw_counts, cross = [], {}, {}
    for split, docs in RECORD_DOCS.items():
        for src in docs:
            meta = a_meta.doc_meta(src[:14])
            parsed, _, _ = a_source.load(src)
            out = a_parse.parse_document(parsed, as_of=meta['as_of'], families=a_parse.families_for(meta['report_nm']))
            cur = [r for r in out['records'] if r.get('period', 'current') == 'current']
            raw_counts[src] = {'records_all': len(out['records']), 'records_current': len(cur),
                               'auto_current': sum(1 for r in cur if r['auto_use']), 'r12_filtered': out['r12_filtered'],
                               'unparsed': dict(Counter(u['reason'] for u in out['unparsed'])), 'tables_seen': out['tables_seen']}
            cross[src] = cross_table(cur)
            groups = defaultdict(list)
            for rec in cur:
                o = normalize(rec, src, meta, split)
                groups[o['facility_id'] if rec['family'] == 'A_guarantor_pf' else o['source_location']].append(o)
            for gid, items in groups.items():
                items.sort(key=lambda x: (not x['auto_use'],))
                head = dict(items[0])
                head['duplicate_locations'] = [x['source_location'] for x in items[1:]]
                obs.append(head)
    for i, o in enumerate(obs, 1):
        o['obs_id'] = f'O{i:05d}'
    return obs, raw_counts, cross


def cross_table(cur):
    """같은 공시 안 가로형·세로형 레코드(같은 채무자·대출기간)의 금액 일치(정답 없는 검산)."""
    by = defaultdict(list)
    for r in cur:
        if r['family'] == 'A_guarantor_pf' and r['auto_use']:
            by[(a_parse.norm_name(r['values'].get('borrower')), a_parse.squash(r['values'].get('loan_period')))].append(r)
    agree = disagree = 0
    examples = []
    for k, rs in by.items():
        if len({r['layout'] for r in rs}) < 2:
            continue
        base = next(r for r in rs if r['layout'] == 'transposed')
        for r in rs:
            if r['layout'] != 'row':
                continue
            for f in ('guaranteed_amount', 'loan_balance', 'guarantee_limit'):
                a = a_parse.amount_krw(base['values'].get(f), base['unit'])
                b = a_parse.amount_krw(r['values'].get(f), r['unit'])
                if a is None or b is None:
                    continue
                if a == b:
                    agree += 1
                else:
                    disagree += 1
                    examples.append({'field': f, 'transposed_line': base['field_lines'].get(f), 'row_line': r['line']})
    return {'agree': agree, 'disagree': disagree, 'examples': examples[:5]}


def accuracy_breakdown(results, key):
    out = defaultdict(list)
    for r in results:
        out[key(r)].append(r)
    return {k: a_eval.summarize(v) for k, v in sorted(out.items())}


def error_taxonomy(dev_res, hold_res):
    """분류: 결과(status) × 원인(차단 사유·하위 사유)."""
    def tax(results):
        c = Counter()
        for r in results:
            if r['status'] in ('ok', 'unsupported_family'):
                continue
            cause = ';'.join(r.get('block') or []) or r.get('sub') or ''
            c[f"{r['status']}|{cause}"] += 1
        return dict(c.most_common())
    return {'dev': tax(dev_res), 'holdout': tax(hold_res)}


def holdout_diagnosis():
    """첫 실행 뒤 원문을 열어 본 원인(규칙은 고치지 않았다). 값 대조는 holdout_first_run.json 의 결과 행."""
    return [
        {'doc': '20261113001106(DL이앤씨)', 'status': 'wrong_auto', 'rows': 19, 'field': 'loan_balance',
         'cause': "가로형 표에 '기초 차입금(사채 포함)'·'기말 차입금(사채 포함)' 두 행이 있고 ENG 가 둘 다 Borrowings. 한글 사전에 '기초 차입금' 변형이 없어 둘 다 loan_balance 가 되고, 가로형 경로에는 중복 키 차단이 없어 첫 행(기초)을 썼다. fail-open"},
        {'doc': '20261112000211(금호건설)', 'status': 'wrong_auto', 'rows': 3, 'field': 'loan_balance',
         'cause': "가로형 표 '대출잔액 (전기)'·'대출잔액 (당기)' 두 행. 같은 원인(가로형 중복 키 미차단)으로 전기 행을 썼다. 값이 같은 3열은 우연히 ok. fail-open"},
        {'doc': '20261112000211(금호건설)', 'status': 'wrong_auto', 'rows': 8, 'field': 'abs_maturity',
         'cause': "채점기 결함: 값은 정답과 글자 그대로 같다('기재사항없음'). a_eval.same 이 abs_maturity 를 숫자만 비교해 숫자 없는 같은 글자를 불일치로 센다. 파서 오류 아님"},
        {'doc': '20261113001082(IPARK현대산업개발)', 'status': 'blocked', 'rows': 360, 'field': '전체',
         'cause': "세로형 표에 '조기상환 조항'·'조기상환 대상금액'(당기·전기) 칸이 있어 '조기상환'으로 시작하는 이름이 둘 다 early_redemption → 중복 머리글 차단. 30행 묶음은 합계 검산도 불일치. 값을 내지 않았다(fail-closed, 수율 0)"},
        {'doc': '20261113001106(DL이앤씨)', 'status': 'row_not_found', 'rows': 10, 'field': '전체',
         'cause': "채무자 칸이 '시행자'이고 대출기간 표기가 정답 키와 다르다(정답 키 'row:시행자|'26.09to'27.03'). 대응 레코드를 찾지 못함"},
        {'doc': '20260316001043(신세계건설)', 'status': 'blocked', 'rows': 2, 'field': 'loan_type',
         'cause': "대출 유형 칸이 없고 정답 전사자가 'PF종류' 칸을 loan_type 으로 적었다. 파서는 PF종류를 pf_kind 로 따로 둔다(정의 차이)"},
    ]


def coverage(obs):
    """공통 필드 16개 × 계열: 원천에 값이 1개 이상 나온(=지원) 필드 / 16."""
    out = {}
    for fam in ('A_guarantor_pf', 'B_borrower_loans'):
        rows = [o for o in obs if o['family'] == fam and o['auto_use'] and o.get('table_kind', 'pf_detail') == 'pf_detail']
        sup = [f for f in COMMON if any(o.get(f) not in (None, '', []) for o in rows)]
        out[fam] = {'supported': sup, 'unsupported': [f for f in COMMON if f not in sup],
                    'coverage': f'{len(sup)}/{len(COMMON)}', 'ratio': round(len(sup) / len(COMMON), 4), 'records': len(rows)}
    return out


def request_stats():
    log = a_fetch.A_RAW / 'requests_log.jsonl'
    entries = [json.loads(x) for x in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
    times = [datetime.fromisoformat(e['at']) for e in entries]
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    others = {}
    for raw in a_fetch.READONLY_RAWS:
        lg = raw / 'requests_log.jsonl'
        if lg.exists():
            last = json.loads(lg.read_text(encoding='utf-8').splitlines()[-1])
            others[raw.name] = last.get('at') or last.get('ts_utc')
    prev = max(datetime.fromisoformat(v) for v in others.values()) if others else None
    return {'source_folder': 'r10a_raw', 'requests': len(entries),
            'by_endpoint': {k: sum(1 for e in entries if k in e['url']) for k in ('list.json', 'document.xml', 'kind.krx.co.kr')},
            'kind_requests': 0, 'http_failures': sum(1 for e in entries if e.get('http') != 200 or e.get('error')),
            'dart_status': dict(Counter(str(e.get('dart_status')) for e in entries)),
            'retries': sum(1 for e in entries if e.get('attempt', 1) > 1), 'min_gap_seconds': min(gaps) if gaps else None,
            'gap_rule_violations_5s': sum(1 for g in gaps if g < 5.0),
            'gap_from_other_folders_last_request_seconds': (times[0] - prev).total_seconds() if times and prev else None,
            'other_folders_last_request_utc': others,
            'note': "로그 시각은 초 단위 UTC. 수집기는 여섯 원문 폴더 .last_request 최신 시각에서 5.2초 기다린다. dart_status 013 = 조회 결과 없음(신세계건설 2026-08~11)."}


def manifest(doc_sources, split_of):
    """공시서류(캐시 재사용 포함) + 이번 작업 공시목록 요청."""
    logs = {}
    for raw in a_fetch.ALL_RAWS:
        lg = raw / 'requests_log.jsonl'
        if lg.exists():
            for line in lg.read_text(encoding='utf-8').splitlines():
                e = json.loads(line)
                url = e.get('url', '')
                if 'rcept_no=' in url:
                    logs.setdefault(url.split('rcept_no=')[-1][:14], (e, raw.name))
    rows, seen = [], set()
    for src in doc_sources:
        rc = src[5:19] if src.startswith('kind_') else src[:14]
        if (rc, src.startswith('kind_')) in seen:
            continue
        seen.add((rc, src.startswith('kind_')))
        meta = a_meta.doc_meta(rc)
        path = a_source.raw_path(src)
        entry, folder = logs.get(rc, (None, None))
        vg = a_meta.version_group(rc)
        rows.append({'source_id': f'S{len(rows) + 1:03d}', 'kind': 'kind_html' if src.startswith('kind_') else 'document',
                     'rcept_no': rc, 'corp_name': meta['corp_name'], 'report_nm': meta['report_nm'], 'rcept_dt': meta['rcept_dt'],
                     'public_url': f'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rc}',
                     'api_url_sanitized': None if src.startswith('kind_') else f'https://opendart.fss.or.kr/api/document.xml?rcept_no={rc}',
                     'retrieved_at_utc': (entry or {}).get('at'), 'http_status': (entry or {}).get('http'),
                     'dart_status': (entry or {}).get('dart_status'),
                     'bytes': path.stat().st_size if path else None,
                     'sha256': hashlib.sha256(path.read_bytes()).hexdigest() if path else None,
                     'access_status': 'retrieved' if path else 'missing',
                     'raw_location': ('fetched_this_task:' if folder == 'r10a_raw' else 'cache:') + (path.parent.name if path else ''),
                     'used_in': split_of.get(src, 'dev'),
                     'version_effective': None if vg is None else vg['is_effective'],
                     'version_group': None if vg is None else ';'.join(vg['versions']),
                     'note': 'DART document.xml 실패(앞 작업 기록) → KIND 판본으로 확보' if src.startswith('kind_') else ''})
    log = a_fetch.A_RAW / 'requests_log.jsonl'
    for line in (log.read_text(encoding='utf-8').splitlines() if log.exists() else []):
        e = json.loads(line)
        if 'list.json' not in e['url']:
            continue
        rows.append({'source_id': f'L{sum(1 for r in rows if r["kind"] == "list") + 1:03d}', 'kind': 'list',
                     'api_url_sanitized': e['url'], 'retrieved_at_utc': e['at'], 'http_status': e.get('http'),
                     'dart_status': e.get('dart_status'), 'bytes': e.get('bytes'), 'sha256': e.get('sha256'),
                     'access_status': 'retrieved' if e.get('http') == 200 else 'failed', 'raw_location': 'fetched_this_task:r10a_raw',
                     'used_in': 'holdout_registration', 'note': '013=결과 없음' if e.get('dart_status') == '013' else ''})
    return rows


def slot_matrix(obs):
    rows = []
    for s in SLOTS:
        hits = [o for o in obs if any(k in (o.get('borrower_text') or '') + (o.get('lender_text') or '') + (o.get('filer') or '')
                                      for k in s['keywords'])]
        other = [o for o in hits if o['family'] == 'A_guarantor_pf' and o.get('table_kind') == 'guarantee_other']
        a = [o for o in hits if o['family'] == 'A_guarantor_pf' and o.get('table_kind') == 'pf_detail']
        b = [o for o in hits if o['family'] == 'B_borrower_loans' and any(k in (o.get('filer') or '') for k in s['keywords'])]
        auto = [o for o in a + b if o['auto_use']]
        fields = {f: any(o.get(f) is not None for o in auto) for f in ('outstanding_amount', 'commitment_amount', 'interest_rate', 'maturity_date')}
        fields['guarantee'] = any(o.get('guaranteed_amount_krw') is not None for o in auto)
        rows.append({'slot': s['slot'], 'candidate': s['name'], 'grade': s['grade'], 'identification': s['identification'],
                     'borrower_id': s['borrower'], 'guarantor_or_filer': s['guarantor'], 'identification_basis': s['basis'],
                     'raw_status': s['raw_status'], 'receipts': s['receipts'],
                     'r10a_records': len(a) + len(b), 'r10a_auto_use': len(auto),
                     'other_guarantee_rows': len(other),
                     'r10a_docs': ';'.join(sorted({o['source_document_id'] for o in a + b})),
                     'splits': ';'.join(sorted({o['split'] for o in a + b})),
                     'has_outstanding': fields['outstanding_amount'], 'has_guarantee': fields['guarantee'],
                     'has_commitment': fields['commitment_amount'], 'has_interest_rate': fields['interest_rate'],
                     'has_maturity_date': fields['maturity_date'],
                     'evidence_level': s['level'], 'note': s['note']})
    return rows


def main():
    dev_res, dev_doc, _ = a_devrun.run_dev()
    first = json.loads((HERE / 'holdout_first_run.json').read_text(encoding='utf-8'))
    hold_now = a_holdout_run.run()
    reproduced = first['summary'] == hold_now['summary']
    hold_res = first['results']

    # 정답표 합본
    exp_rows = []
    for f in ('expected_dev_import.csv', 'expected_dev_manual.csv', 'expected_holdout.csv'):
        exp_rows.extend(a_eval.read_rows(HERE / f))
    write_csv(HERE / 'expected_values.csv', exp_rows, a_eval.read_rows(HERE / 'expected_dev_import.csv')[0].keys())

    obs, raw_counts, cross = collect_records()
    write_json(HERE / 'observations.json', {'schema': 'r10-a-observations-1', 'parser_version': a_parse.PARSER_VERSION,
                                             'note': '당기 레코드만. A는 (보증 회사, 채무자, 대출기간)으로 공시 안 중복(연결·별도·II장 표)을 한 줄로 묶고 나머지 위치를 duplicate_locations 에 남긴다. auto_use=false 는 관측값으로 승격하지 않는다(evidence_status=unknown).',
                                             'observations': obs})

    # 기업·공시·레코드 실적
    a_all = [o for o in obs if o['family'] == 'A_guarantor_pf']
    a_obs = [o for o in a_all if o['table_kind'] == 'pf_detail']
    a_other = [o for o in a_all if o['table_kind'] == 'guarantee_other']
    b_obs = [o for o in obs if o['family'] == 'B_borrower_loans']
    auto_obs = [o for o in obs if o['auto_use']]
    companies = sorted({o['filer'] for o in a_obs})
    cross_company = defaultdict(set)
    for o in a_obs:
        if o['auto_use']:
            cross_company[(o['borrower_id'], o['loan_period_text'] and a_parse.squash(o['loan_period_text']))].add(o['filer'])
    shared = sum(1 for v in cross_company.values() if len(v) > 1)

    dev_sources = sorted({r['source_file'] for r in a_devrun.dev_rows()} | set(RECORD_DOCS['dev']))
    hold_sources = RECORD_DOCS['holdout']
    split_of = {s: 'dev' for s in dev_sources}
    split_of.update({s: 'holdout' for s in hold_sources})
    man = manifest(dev_sources + hold_sources + ['kind_20260515004630.htm'], split_of)
    write_csv(HERE / 'source_manifest.csv', man, ['source_id', 'kind', 'rcept_no', 'corp_name', 'report_nm', 'rcept_dt', 'public_url',
                                                 'api_url_sanitized', 'retrieved_at_utc', 'http_status', 'dart_status', 'bytes', 'sha256',
                                                 'access_status', 'raw_location', 'used_in', 'version_effective', 'version_group', 'note'])
    docs = [m for m in man if m['kind'] != 'list']
    acq = {'documents_attempted': len(docs), 'documents_retrieved': sum(1 for m in docs if m['access_status'] == 'retrieved'),
           'opendart_document_retrieved': sum(1 for m in docs if m['kind'] == 'document' and m['access_status'] == 'retrieved'),
           'kind_substitute_after_opendart_failure': sum(1 for m in docs if m['kind'] == 'kind_html'),
           'new_requests_this_task_ok': '7/7 공시서류 + 8/8 공시목록',
           'rate': round(sum(1 for m in docs if m['access_status'] == 'retrieved') / len(docs), 4),
           'fetched_this_task': sum(1 for m in docs if m['raw_location'].startswith('fetched_this_task')),
           'cache_reused': sum(1 for m in docs if m['raw_location'].startswith('cache')),
           'list_requests': sum(1 for m in man if m['kind'] == 'list'),
           'note': '분모 = 이번 작업이 읽은 공시서류(접수번호 1회). KIND 2건(20250317004677·20260515004630)은 앞 작업에서 DART document.xml 이 상태 파일로 실패해 KIND 판본으로 확보한 것.'}
    slots = slot_matrix(obs)
    write_csv(HERE / 'case_matrix.csv', slots, list(slots[0].keys()))
    cov = coverage(obs)
    gaps = coverage_rows(cov, slots)
    write_csv(HERE / 'coverage_gap.csv', gaps, ['scope', 'item', 'status', 'reason', 'next_source'])

    targets = {'companies': {'target': 10, 'actual_in_named_10': sum(1 for c in TEN if c in companies),
                             'with_auto_pf_records': sorted({o['filer'] for o in a_obs if o['auto_use']}),
                             'named_10_with_auto_pf_records': sum(1 for c in TEN if c in {o['filer'] for o in a_obs if o['auto_use']}),
                             'all_filers_parsed': companies},
               'disclosures': {'target': 100, 'actual_documents_read': acq['documents_attempted'],
                               'note': '목표 미달. 숫자를 채우려고 같은 회사의 다른 분기 공시를 늘리지 않았다(같은 사업지 반복 표본 금지).'},
               'records': {'target': 200, 'records_current_raw': sum(v['records_current'] for v in raw_counts.values()),
                           'records_dedup': len(obs), 'records_dedup_pf': len(a_obs) + len(b_obs),
                           'records_dedup_auto_use_pf': sum(1 for o in a_obs + b_obs if o['auto_use']),
                           'records_dedup_auto_use_all_tables': len(auto_obs),
                           'records_dedup_auto_use_A': sum(1 for o in a_obs if o['auto_use']),
                           'records_other_guarantee_tables_auto_use': sum(1 for o in a_other if o['auto_use']),
                           'records_dedup_auto_use_B': sum(1 for o in b_obs if o['auto_use']),
                           'facilities_seen_by_two_guarantors': shared,
                           'note': '원 레코드 = 당기 표 행·열 전부, 중복 제거 = 공시 안 (보증 회사, 채무자, 대출기간) 1회. 서로 다른 보증 회사가 같은 사업장을 적은 경우(공동 시공)는 따로 센다. PF 레코드 = 대출 칸(잔액·기간·PF종류·채권기관·유동화 만기)이 있는 보증 표 + 차주 차입금 표. 대출 칸이 없는 보증 표(채무보증 약정·수분양자 중도금 등)는 따로 센다. 중도금·SOC 행이 PF 표 안에 섞인 경우는 이 기준으로 다 가르지 못한다.'}}

    results = {
        'schema': 'r10-a-validation-1', 'generated_by': 'a_pipeline.py', 'parser_version': a_parse.PARSER_VERSION,
        'freeze_log': json.loads((HERE / 'freeze_log.json').read_text(encoding='utf-8'))['steps'][-1]['at'],
        'api_access_evidence': {'requests': request_stats(), 'key_handling': '실행자 개인 DART_API_KEY(팀 요건 충족 확정, 11-26). 키는 출력·저장·커밋하지 않았다. 로그 URL 은 crtfc_key 제거본.'},
        'acquisition': acq,
        'targets_vs_actual': targets,
        'accuracy': {
            'definition': '필드 정확도 = ok / 독립 정답 필드(실제 공시만). blocked·wrong·row_not_found 는 분자에 넣지 않는다. 합성 표 시험은 분모 밖',
            'dev': {'summary': a_eval.summarize(dev_res), 'by_doc': dev_doc,
                    'by_family': accuracy_breakdown(dev_res, lambda r: r['family']),
                    'excluding_dash_zero_convention': _excl(dev_res),
                    'note': 'dev 는 규칙을 만든 공시라 정확도 주장이 아니다. wrong_auto 25건은 모두 앞 작업 정답의 \'-\'=0 규칙 차이'},
            'holdout_first_run': {'summary': first['summary'], 'by_doc': first['per_doc'],
                                  'by_family': accuracy_breakdown(hold_res, lambda r: r['family']),
                                  'by_field': accuracy_breakdown(hold_res, lambda r: r['field']),
                                  'by_layout': accuracy_breakdown(hold_res, lambda r: r.get('layout') or 'no_record'),
                                  'spurious': first['spurious'], 'run_at': first['run_at'], 'code_sha256': first['code_sha256'],
                                  'reproduced_now': reproduced,
                                  'note': '첫 실행 그대로(고치지 않음). 회사 단위 미사용 5곳 + 차주 2곳'},
            'holdout_diagnosis_after_first_run': holdout_diagnosis(),
            'holdout_annotation': {'comparator_artifact_rows': 8, 'fail_open_rows_parser': 22,
                                   'note': '채점기 결함 8행(같은 글자를 불일치로 셈)을 빼면 파서의 fail-open 은 22행이다. 공식 수치는 첫 실행 620/1022 그대로 둔다. 채점기·파서를 고치면 새 holdout 으로 다시 잰다.'},
        },
        'error_taxonomy': error_taxonomy(dev_res, hold_res),
        'coverage': cov,
        'cross_table_checks': cross,
        'record_counts_by_doc': raw_counts,
        'version_links': {m['rcept_no']: {'effective': m['version_effective'], 'group': m['version_group']} for m in docs},
        'counterexamples': counterexamples(obs),
        'denominators': {'slots': 15, 'companies_named': 10, 'documents': acq['documents_attempted'],
                         'dev_answer_fields': a_eval.summarize(dev_res)['n'], 'holdout_answer_fields': first['summary']['n'],
                         'synthetic_tests': 'tests/test_parser_synthetic.py(분모 밖)', 'common_fields': len(COMMON)},
    }
    write_json(HERE / 'validation_results.json', results)
    print(json.dumps({'dev': results['accuracy']['dev']['summary'], 'holdout': first['summary'], 'reproduced': reproduced,
                      'targets': targets['records'], 'coverage': {k: v['coverage'] for k, v in cov.items()}}, ensure_ascii=False))


def _excl(results):
    kept = [r for r in results if r.get('sub') != 'dash_zero_convention']
    return a_eval.summarize(kept)


def counterexamples(obs):
    """R15 handoff 반례: 부발 2026-09-30 잔액 0 은 observed 0 이고 '상환' 사건으로 올리지 않는다."""
    bubal = [o for o in obs if '빌더스' in (o.get('borrower_text') or '')]
    return {'bubal_zero_balance': [{'location': o['source_location'], 'outstanding_amount': o['outstanding_amount'],
                                    'evidence_status': o['evidence_status'], 'event_date': o['event_date'],
                                    'guaranteed_amount_krw': o.get('guaranteed_amount_krw')} for o in bubal],
            'rule': '잔액 0 → outstanding_amount=0(observed), event_date=null. 상환·소멸 사건은 원문 문장이 있을 때만 별도 기록',
            'unit_typo_K20': 'R15 K20(억 원 표기 = 십억원)은 표 하나로 감지할 수 없다. 표기 단위대로 환산하고 교차 표 검산이 없으면 감지 불가로 둔다(시험 test_unit_typo_not_detectable_from_one_table)'}


def coverage_rows(cov, slots):
    reasons = {
        ('A_guarantor_pf', 'site_id'): ('보증 표에 사업지 식별자가 없다. 채무자·사업지역 문자열만 있다', '정비사업 고시·조합 등록 자료와 결속(R12·사업지 카탈로그)'),
        ('A_guarantor_pf', 'tranche_id'): ('보증 표는 트랜치를 나누지 않는다', '차주 감사보고서(B)·투자설명서'),
        ('A_guarantor_pf', 'event_date'): ('스냅숏 표라 사건 일자가 없다', '수시공시(채무보증 결정·해지)'),
        ('A_guarantor_pf', 'commitment_amount'): ('약정액 칸이 없다. 보증한도·보증금액을 약정으로 쓰지 않는다', '차주 감사보고서·수시공시 채무(차입)금액'),
        ('A_guarantor_pf', 'interest_rate'): ('보증 표에 금리 칸이 없다', '차주 감사보고서(B)'),
        ('A_guarantor_pf', 'maturity_date'): ('대출기간은 월 단위(끝 연월은 maturity_month_derived), 만기일 칸은 대부분 유동화증권 만기다. HL D&I 처럼 대출 만기 칸이 따로 있을 때만 채운다', '차주 감사보고서·수시공시'),
        ('B_borrower_loans', 'site_id'): ('차주(PFV) 단위 공시라 사업지 식별자 칸이 없다', '슬롯 표의 차주-사업지 대응'),
        ('B_borrower_loans', 'commitment_amount'): ('약정(한도) 칸을 일반 규칙으로 읽지 않는다(표마다 위치가 다름)', '차입금 주석의 한도 문구·투자설명서'),
        ('B_borrower_loans', 'maturity_date'): ('만기 칸이 있는 표도 있으나 이번 파서는 읽지 않는다(미구현)', '다음 판 파서'),
        ('B_borrower_loans', 'event_date'): ('스냅숏 표', '자금차입 수시공시'),
    }
    rows = []
    for fam, c in cov.items():
        for f in c['unsupported']:
            reason, nxt = reasons.get((fam, f), ('표에서 값이 나오지 않았다', '확인 필요'))
            rows.append({'scope': fam, 'item': f, 'status': 'unsupported', 'reason': reason, 'next_source': nxt})
    for s in slots:
        if s['r10a_auto_use'] == 0:
            rows.append({'scope': 'slot', 'item': f"{s['slot']} {s['candidate']}", 'status': s['identification'] if s['identification'] != 'identified' else 'no_auto_record',
                         'reason': s['note'], 'next_source': '확인 필요'})
    rows.append({'scope': 'family', 'item': 'C_single_disclosure(수시공시 채무보증 결정)', 'status': 'unsupported',
                 'reason': '키-값 한 장 표. dev 정답 3행은 채점 제외(unsupported_family)', 'next_source': 'D11 opendart.py 의 수시공시 파서 계열로 별도 구현'})
    rows.append({'scope': 'family', 'item': 'HL D&I 2024 세로형 표(채무자 머리글 없음)', 'status': 'unsupported',
                 'reason': "특수관계·채무자가 한 칸('N ㈜빌더스 개발원')이라 채무자를 가를 수 없다. 표를 읽지 않음(fail-closed, dev row_not_found 7)", 'next_source': '같은 회사 KIND 판본 또는 2025년 이후 표준 표'})
    return rows


if __name__ == '__main__':
    main()
