"""holdout v3 실행기(11-29). 공식 수치 = v3 파서(a_parse_v3) + a_eval_v3 채점, 주 분모(v2 필드 집합). 참고로 v1·v2 파서와 a_eval_v2 채점도 같은
정답으로 함께 돌린다(a_criteria_v3.json denominators_v3). 파서·채점기는 고치지 않는다(freeze_log_v3.json 10단계 해시).

- `--first` : 한 번만. holdout_v3_first_run.json 을 쓴다(이미 있으면 거부). 결과를 보고 아무것도 고치지 않는다.
- 인자 없음  : 다시 돌려 첫 실행과 같은지(reproduced)와 코드 해시가 같은지만 확인한다(파일을 쓰지 않는다).
- `--dry-v2` : 실행기 점검. v2 파서 + a_eval_v2 + expected_holdout_v2.csv 로 돌려 v2 첫 실행 요약과 같은지 본다(파일을 쓰지 않는다).
- 공시 하나에서 파서 예외가 나면 그 공시 정답 행은 모두 parse_error(분자 밖). 정답 0행 공시도 파서는 돌려 자동 사용 레코드 수만 센다.

  py -3.14 -I -X utf8 a_holdout_v3_run.py --dry-v2
  py -3.14 -I -X utf8 a_holdout_v3_run.py --first   # 1회만
  py -3.14 -I -X utf8 a_holdout_v3_run.py           # 재현 확인
"""
import hashlib
import json
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_h3_env  # noqa: E402,F401  (새 원문 폴더 배선을 a_meta·a_source 보다 먼저)
import a_eval_v2  # noqa: E402
import a_eval_v3  # noqa: E402
import a_meta  # noqa: E402
import a_parse  # noqa: E402
import a_parse_v2  # noqa: E402
import a_parse_v3  # noqa: E402
import a_source  # noqa: E402

FIRST = HERE / 'holdout_v3_first_run.json'
EXPECTED = HERE / 'expected_holdout_v3.csv'
REG = HERE / 'holdout_registry_v3.json'
PARSERS = {'v3': a_parse_v3, 'v2': a_parse_v2, 'v1': a_parse}
SCORERS = {'eval_v3': a_eval_v3, 'eval_v2': a_eval_v2}
OFFICIAL = ('v3', 'eval_v3')
MAIN = {'A_guarantor_pf': {'borrower', 'enhancement', 'guarantee_limit', 'guaranteed_amount', 'loan_balance', 'loan_period',
                           'abs_maturity', 'loan_type', 'completion_amount', 'lender_type'},
        'B_borrower_loans': {'lender', 'outstanding_current', 'outstanding_prior', 'interest_rate'}}
CODE = ['a_parse_v3.py', 'a_eval_v3.py', 'a_eval_v2.py', 'a_parse_v2.py', 'a_parse.py', 'a_grid.py', 'a_source.py', 'a_meta.py',
        'a_fetch.py', 'a_h3_env.py', 'a_holdout_v3_run.py', '../r10-b1/doc_text.py', '../r10-b1/dart_fetch.py']
STATUSES = ('ok', 'blocked', 'wrong_auto', 'wrong_blocked', 'row_not_found', 'parse_error')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def tally(results):
    c = Counter(r['status'] for r in results if r['status'] != 'unsupported_family')
    n = sum(c.values())
    out = {k: c.get(k, 0) for k in STATUSES}
    out['n'] = n
    out['other'] = n - sum(out[k] for k in STATUSES)
    out['accuracy'] = round(out['ok'] / n, 4) if n else 'not_measured'
    return out


def breakdown(results, rows_by_id):
    """사전 등록 분해(a_criteria_v3 pre_registered_breakdowns)."""
    by = lambda key: {k: tally(v) for k, v in sorted(_group(results, key).items())}  # noqa: E731
    per_doc = by(lambda r: r['doc_id'])
    accs = [s['accuracy'] for s in per_doc.values() if s['n']]
    biggest = max(per_doc, key=lambda d: per_doc[d]['n']) if per_doc else None
    nonempty = [r for r in results if rows_by_id[r['exp_id']]['value'].strip()]
    return {'total': tally(results), 'per_doc': per_doc, 'per_field': by(lambda r: r['field']),
            'per_family': by(lambda r: r['family']),
            'per_doc_simple_mean': round(sum(accs) / len(accs), 4) if accs else 'not_measured',
            'largest_doc': biggest,
            'excluding_largest_doc': tally([r for r in results if r['doc_id'] != biggest]) if biggest else None,
            'empty_answer_rows': len(results) - len(nonempty), 'excluding_empty_answers': tally(nonempty)}


def _group(results, key):
    g = defaultdict(list)
    for r in results:
        g[key(r)].append(r)
    return g


def run_parser(mod, src, meta):
    parsed, sha, _ = a_source.load(src)
    return mod.parse_document(parsed, as_of=meta['as_of'], families=mod.families_for(meta['report_nm'])), sha


def run(expected_path=EXPECTED, parsers=PARSERS, scorers=SCORERS, registry=REG):
    rows = a_eval_v2.read_rows(expected_path)
    rows_by_id = {r['exp_id']: r for r in rows}
    by_src = defaultdict(list)
    for r in rows:
        by_src[r['source_file']].append(r)
    reg = json.loads(registry.read_text(encoding='utf-8')) if registry else {'filings': []}
    sources = dict.fromkeys(sorted(by_src))
    for f in reg['filings']:
        if f.get('rcept_no'):
            for m in a_source.members(f['rcept_no']):
                sources.setdefault(m)
    combos, parsed_meta = {}, {}
    for pname, mod in parsers.items():
        per_scorer = {s: [] for s in scorers}
        spur, pmeta = {}, {}
        for src in sorted(sources):
            rs = by_src.get(src, [])
            doc = src[:14]
            meta = a_meta.doc_meta(doc)
            try:
                out, sha = run_parser(mod, src, meta)
            except Exception as exc:  # noqa: BLE001  (기록만, 고치지 않는다)
                err = type(exc).__name__ + ': ' + str(exc)[:200]
                for s in scorers:
                    per_scorer[s].extend({'exp_id': r['exp_id'], 'doc_id': doc, 'source_file': src, 'field': r['field'],
                                          'family': r['family'], 'match_on': r['match_on'], 'status': 'parse_error',
                                          'error': err} for r in rs)
                pmeta[src] = {'error': traceback.format_exc(limit=3)[-600:]}
                continue
            for s, smod in scorers.items():
                res = smod.score_document(rs, out)
                for x, r in zip(res, rs):
                    assert x['exp_id'] == r['exp_id']
                    x.update({'doc_id': doc, 'source_file': src})
                per_scorer[s].extend(res)
            spur[src] = a_eval_v2.spurious(rs, out)
            recs = out['records']
            pmeta[src] = {'zip_sha256': sha, 'corp_name': meta['corp_name'], 'report_nm': meta['report_nm'],
                          'as_of': meta['as_of'], 'answer_rows': len(rs), 'records': len(recs),
                          'auto_use': sum(1 for x in recs if x['auto_use']),
                          'auto_use_current_A': sum(1 for x in recs if x['auto_use'] and x['family'] == 'A_guarantor_pf'
                                                    and x.get('period') == 'current'),
                          'tables_seen': out.get('tables_seen'), 'r12_filtered': out.get('r12_filtered'),
                          'unparsed': dict(Counter(u['reason'] for u in out.get('unparsed', []))),
                          'cross_table_blocked': out.get('cross_table_blocked'),
                          'block_reasons': dict(Counter(b.split(':')[0] for x in recs for b in (x.get('block') or [])))}
        parsed_meta[pname] = {'parser_version': mod.PARSER_VERSION, 'docs': pmeta, 'spurious': spur}
        for s, res in per_scorer.items():
            main = [r for r in res if r['field'] in MAIN.get(r['family'], ())]
            extra = [r for r in res if r['field'] not in MAIN.get(r['family'], ())]
            combos[f'{pname}+{s}'] = {'main': breakdown(main, rows_by_id), 'v3_only': breakdown(extra, rows_by_id),
                                      'all_rows': tally(res), 'results': res}
    return {'official': '+'.join(OFFICIAL), 'denominator': 'main = v2 필드 집합 정답 행', 'combos': combos,
            'parsed': parsed_meta}


def summary_of(res):
    return {k: {'main': v['main']['total'], 'v3_only': v['v3_only']['total']} for k, v in res['combos'].items()}


if __name__ == '__main__':
    if '--dry-v2' in sys.argv:
        res = run(HERE / 'expected_holdout_v2.csv', parsers={'v2': a_parse_v2}, scorers={'eval_v2': a_eval_v2},
                  registry=None)
        mine = res['combos']['v2+eval_v2']['all_rows']
        first = json.loads((HERE / 'holdout_v2_first_run.json').read_text(encoding='utf-8'))['summary']
        same = all(mine[k] == first[k] for k in ('n', 'ok', 'blocked', 'wrong_auto', 'wrong_blocked', 'row_not_found'))
        print('DRY v2 runner check', 'same_as_v2_first_run' if same else 'DIFFERENT', json.dumps(mine, ensure_ascii=False))
        sys.exit(0 if same else 1)
    code = {f: digest(HERE / f) for f in CODE}
    if '--first' in sys.argv:
        if FIRST.exists():
            sys.exit('holdout_v3_first_run.json 이 이미 있다. 첫 실행은 한 번뿐이다.')
        res = run()
        res.update({'run_at': datetime.now().isoformat(timespec='seconds'), 'code_sha256': code,
                    'expected_sha256': digest(EXPECTED), 'registry_sha256': digest(REG)})
        FIRST.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print('FIRST RUN', json.dumps(summary_of(res), ensure_ascii=False))
    else:
        first = json.loads(FIRST.read_text(encoding='utf-8'))
        res = run()
        same = json.loads(json.dumps(res['combos'], ensure_ascii=False)) == first['combos']
        print('reproduced' if same else 'DIFFERENT', json.dumps(summary_of(res), ensure_ascii=False))
        print('code unchanged since first run:', first['code_sha256'] == code)
