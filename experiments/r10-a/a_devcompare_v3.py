"""개발용 v1·v2·v3 파서 비교(결정적, 오프라인). holdout 성능이 아니다.

정답 묶음 dev1 = expected_dev_import.csv + expected_dev_manual.csv (첫 판 dev).
두 판 holdout 은 접수번호만 읽어 원문 열람 대상에서 제외한다.
원문은 CROSSREVIEW_DIR(없으면 저장소 `_data/`)의 *_raw 폴더에서 읽는다. 원문이 없으면 missing_source 로 센다.

세 파서를 같은 채점기(a_eval_v2)로 채점해 파서 차이만 본다. v3 는 a_eval_v3(정확한 줄 대응)로도 따로 채점한다.

  py -3.14 -I -X utf8 a_devcompare_v3.py [--raw-diff] [--json out.json] [--diff N]
"""
import argparse
import json
import os
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
_DATA = HERE.parents[1] / '_data'
if 'CROSSREVIEW_DIR' not in os.environ and _DATA.is_dir():
    os.environ['CROSSREVIEW_DIR'] = str(_DATA)
sys.path.insert(0, str(HERE))
import a_eval_v2  # noqa: E402
import a_eval_v3  # noqa: E402
import a_fetch  # noqa: E402
import a_meta  # noqa: E402
import a_parse  # noqa: E402
import a_parse_v2  # noqa: E402
import a_parse_v3  # noqa: E402
import a_source  # noqa: E402

PARTS = {'dev1': ['expected_dev_import.csv', 'expected_dev_manual.csv']}
PARSERS = {'v1': a_parse, 'v2': a_parse_v2, 'v3': a_parse_v3}
KEYS = ('n', 'ok', 'blocked', 'wrong_auto', 'wrong_blocked', 'row_not_found')


def _raw_root():
    env = os.environ.get('CROSSREVIEW_DIR')
    if env:
        return Path(env)
    return _DATA if _DATA.is_dir() else a_fetch.BASE_DIR


def _sync_raw_root():
    root = _raw_root()
    new_raws = [root / n for n in ('r10a_raw', 'r10c34_raw', 'r10c_raw', 'r10b2_raw', 'r10b1_raw', 'r15_raw')]
    if a_fetch.ALL_RAWS != new_raws:
        a_fetch.BASE_DIR = root
        a_fetch.A_RAW = new_raws[0]
        a_fetch.READONLY_RAWS[:] = new_raws[1:]
        a_fetch.ALL_RAWS[:] = new_raws
        a_source.load.cache_clear()
        a_meta.list_index.cache_clear()
    return root


def excluded_receipts():
    return {
        row['rcept_no']
        for name in ('holdout_registry.json', 'holdout_registry_v2.json')
        for row in json.loads((HERE / name).read_text(encoding='utf-8'))['filings']
        if row.get('rcept_no')
    }


def summarize(results):
    s = a_eval_v2.summarize([r for r in results if r['status'] not in ('parse_error', 'missing_source')])
    for k in ('parse_error', 'missing_source'):
        s[k] = sum(1 for r in results if r['status'] == k)
        s['n'] += s[k]
    s['accuracy'] = round(s['ok'] / s['n'], 4) if s['n'] else 'not_measured'
    return s


def _fail(rows, status, src, err=''):
    return [{'exp_id': r['exp_id'], 'field': r['field'], 'family': r['family'], 'match_on': r['match_on'],
             'status': status, 'error': err, 'source_file': src} for r in rows]


def run_part(part):
    _sync_raw_root()
    excluded = excluded_receipts()
    rows = []
    for f in PARTS[part]:
        rows.extend(r for r in a_eval_v2.read_rows(HERE / f) if r['doc_id'] not in excluded)
    by_src = defaultdict(list)
    for r in rows:
        by_src[r['source_file']].append(r)
    results = {k: [] for k in ('v1', 'v2', 'v3', 'v3_exact')}
    for src, rs in sorted(by_src.items()):
        if all(r['family'] == 'C_single_disclosure' for r in rs):
            for k in results:
                results[k].extend(_fail(rs, 'unsupported_family', src))
            continue
        try:
            parsed, _, _ = a_source.load(src)
            meta = a_meta.doc_meta(rs[0]['doc_id'])
        except (FileNotFoundError, KeyError, OSError, zipfile.BadZipFile) as exc:
            for k in results:
                results[k].extend(_fail(rs, 'missing_source', src, type(exc).__name__))
            continue
        for name, mod in PARSERS.items():
            try:
                out = mod.parse_document(parsed, as_of=meta['as_of'], families=('A', 'B'))
            except (ValueError, KeyError, IndexError) as exc:
                err = type(exc).__name__ + ': ' + str(exc)[:200]
                results[name].extend(_fail(rs, 'parse_error', src, err))
                if name == 'v3':
                    results['v3_exact'].extend(_fail(rs, 'parse_error', src, err))
                continue
            scorers = [(name, a_eval_v2.score_document)] + ([('v3_exact', a_eval_v3.score_document)] if name == 'v3' else [])
            for key, scorer in scorers:
                res = scorer(rs, out)
                for x in res:
                    x['source_file'] = src
                results[key].extend(res)
    return results


def per(results, key):
    g = defaultdict(list)
    for r in results:
        g[r[key]].append(r)
    return {k: summarize(v) for k, v in sorted(g.items())}


def status_changes(a, b):
    """같은 정답 행에서 상태가 바뀐 것: (from, to) 개수와 행 목록."""
    bm = {(r['source_file'], r['exp_id']): r for r in b}
    moves, rows = Counter(), []
    for r in a:
        o = bm.get((r['source_file'], r['exp_id']))
        if o is None or o['status'] == r['status']:
            continue
        moves[r['status'], o['status']] += 1
        rows.append({'source_file': r['source_file'], 'exp_id': r['exp_id'], 'field': r['field'], 'match_on': r['match_on'],
                     'from': r['status'], 'to': o['status'], 'got_from': r.get('got'), 'got_to': o.get('got'),
                     'expected': o.get('expected', r.get('expected')), 'line_to': o.get('line'), 'block_to': o.get('block')})
    return {f'{x}->{y}': n for (x, y), n in sorted(moves.items())}, rows


def compare(part):
    res = run_part(part)
    out = {'part': part, 'files': PARTS[part], 'total': {k: summarize(v) for k, v in res.items()},
           'per_doc': {k: per(v, 'source_file') for k, v in res.items()},
           'per_field': {k: per(v, 'field') for k, v in res.items()}}
    out['v2_to_v3'], out['v2_to_v3_rows'] = status_changes(res['v2'], res['v3'])
    out['v1_to_v2'], _ = status_changes(res['v1'], res['v2'])
    out['v3_to_v3_exact'], _ = status_changes(res['v3'], res['v3_exact'])
    return out


def _rkey(rec):
    return rec['family'], rec.get('table'), rec.get('line'), rec.get('column'), rec.get('period')


def _index_records(recs):
    counts = Counter()
    out = {}
    for r in recs:
        base = _rkey(r)
        idx = counts[base]
        counts[base] += 1
        out[(base, idx)] = r
    return out


def record_diff(before, after):
    """정답이 없는 레코드는 같은 (계열, 표, 줄, 열, 기간)끼리만 값을 비교한다."""
    left = _index_records(before)
    right = _index_records(after)
    d = {'only_before': len(left.keys() - right.keys()), 'only_after': len(right.keys() - left.keys()),
         'auto_to_blocked': [], 'blocked_to_auto': [], 'value_changes': Counter()}
    for k in sorted(left.keys() & right.keys(), key=repr):
        base = k[0]
        a, b = left[k], right[k]
        if a['auto_use'] != b['auto_use']:
            d['auto_to_blocked' if a['auto_use'] else 'blocked_to_auto'].append(
                {'table': base[1], 'line': base[2], 'column': base[3],
                 'block_before': a.get('block'), 'block_after': b.get('block')})
        if a['auto_use'] and b['auto_use']:
            for f in set(a['values']) | set(b['values']):
                if f not in a['values'] or f not in b['values'] or a['values'][f] != b['values'][f]:
                    d['value_changes'][f'{f}:{"gone" if f not in b["values"] else "new" if f not in a["values"] else "changed"}'] += 1
    d['value_changes'] = dict(sorted(d['value_changes'].items()))
    return d


def raw_docs(folder='r10a_raw'):
    base = _raw_root() / folder
    excluded = excluded_receipts()
    for z in sorted(base.glob('doc_*.zip')):
        receipt = z.stem.removeprefix('doc_')
        if receipt in excluded:
            continue
        with zipfile.ZipFile(z) as zf:
            for m in sorted(zf.namelist()):
                if m.startswith(receipt) and m.lower().endswith('.xml'):
                    yield m


def diff_raw(folder='r10a_raw'):
    _sync_raw_root()
    out = []
    for src in raw_docs(folder):
        parsed, _, _ = a_source.load(src)
        meta = a_meta.doc_meta(src[:14])
        records = {k: mod.parse_document(parsed, as_of=meta['as_of'],
                                         families=mod.families_for(meta['report_nm']))['records']
                   for k, mod in PARSERS.items()}
        out.append({'source_file': src, 'report': meta['report_nm'],
                    'totals': {k: {'n': len(v), 'auto': sum(r['auto_use'] for r in v)} for k, v in records.items()},
                    'v1_to_v2': record_diff(records['v1'], records['v2']),
                    'v2_to_v3': record_diff(records['v2'], records['v3'])})
    return out


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--raw-diff', action='store_true')
    cli.add_argument('--part', choices=PARTS, default='dev1')
    cli.add_argument('--json', type=Path)
    cli.add_argument('--diff', type=int, default=0)
    args = cli.parse_args()
    if args.raw_diff:
        res = diff_raw()
        for d in res:
            print(json.dumps(d, ensure_ascii=False))
        if args.json:
            args.json.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
        sys.exit(0)
    o = compare(args.part)
    for k, s in o['total'].items():
        print(args.part, 'TOTAL', k, json.dumps({x: s[x] for x in KEYS + ('parse_error', 'missing_source', 'accuracy')}))
    print(args.part, 'v2->v3', json.dumps(o['v2_to_v3']))
    for r in o['v2_to_v3_rows'][:args.diff]:
        print('  ', json.dumps(r, ensure_ascii=False))
    if args.json:
        args.json.write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding='utf-8')
