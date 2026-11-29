"""holdout v2 채점(v2 파서·채점기). 처음 한 번은 `--first` 로 holdout_v2_first_run.json 을 쓰고(이미 있으면 거부),
그 뒤에는 재실행 결과가 첫 실행과 같은지만 확인한다. 코드 해시는 freeze_log_v2.json 7단계에 고정한다.

- 공시 하나에서 파서 예외가 나면 그 공시 정답 행은 모두 parse_error 로 센다(a_criteria_v2 runner.parse_error). 고쳐서 다시 돌리지 않는다.
- `--dry-h1` : 첫 판 holdout(이제 dev, expected_holdout.csv)으로 같은 실행기를 돌려 보기만 한다(파일을 쓰지 않음).

  py -3.14 -I -X utf8 a_holdout_v2_run.py --dry-h1
  py -3.14 -I -X utf8 a_holdout_v2_run.py --first   # 1회만
  py -3.14 -I -X utf8 a_holdout_v2_run.py           # 재현 확인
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
import a_eval_v2 as a_eval  # noqa: E402
import a_meta  # noqa: E402
import a_parse_v2 as a_parse  # noqa: E402
import a_source  # noqa: E402

FIRST = HERE / 'holdout_v2_first_run.json'
EXPECTED = HERE / 'expected_holdout_v2.csv'
CODE = ['a_grid.py', 'a_parse_v2.py', 'a_eval_v2.py', 'a_source.py', 'a_meta.py', 'a_holdout_v2_run.py']


def digest(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def summarize(results):
    s = a_eval.summarize([r for r in results if r['status'] != 'parse_error'])
    s['parse_error'] = sum(1 for r in results if r['status'] == 'parse_error')
    s['n'] += s['parse_error']
    s['accuracy'] = round(s['ok'] / s['n'], 4) if s['n'] else 'not_measured'
    return s


def run(expected_path=EXPECTED):
    rows = a_eval.read_rows(expected_path)
    by_src = defaultdict(list)
    for r in rows:
        by_src[r['source_file']].append(r)
    per_doc, results, spur, parsed_meta = {}, [], {}, {}
    for src, rs in sorted(by_src.items()):
        meta = a_meta.doc_meta(rs[0]['doc_id'])
        try:
            parsed, sha, _ = a_source.load(src)
            out = a_parse.parse_document(parsed, as_of=meta['as_of'], families=a_parse.families_for(meta['report_nm']))
            res = a_eval.score_document(rs, out)
        except Exception as exc:  # noqa: BLE001  (기록만 하고 고치지 않는다)
            res = [{'exp_id': r['exp_id'], 'field': r['field'], 'family': r['family'], 'match_on': r['match_on'],
                    'status': 'parse_error', 'error': type(exc).__name__ + ': ' + str(exc)[:200]} for r in rs]
            parsed_meta[src] = {'error': traceback.format_exc(limit=3)[-600:]}
            for x in res:
                x['source_file'] = src
            results.extend(res)
            per_doc[src] = summarize(res)
            continue
        for x in res:
            x['source_file'] = src
        results.extend(res)
        per_doc[src] = summarize(res)
        spur[src] = a_eval.spurious(rs, out)
        parsed_meta[src] = {'zip_sha256': sha, 'report_nm': meta['report_nm'], 'as_of': meta['as_of'],
                            'records': len(out['records']), 'auto_use': sum(1 for x in out['records'] if x['auto_use']),
                            'tables_seen': out['tables_seen'], 'r12_filtered': out['r12_filtered'],
                            'unparsed': dict(Counter(u['reason'] for u in out['unparsed'])),
                            'cross_table_blocked': out.get('cross_table_blocked'),
                            'block_reasons': dict(Counter(b.split(':')[0] for x in out['records'] for b in (x.get('block') or [])))}
    return {'parser_version': a_parse.PARSER_VERSION, 'summary': summarize(results), 'per_doc': per_doc, 'spurious': spur,
            'parsed': parsed_meta, 'results': results}


if __name__ == '__main__':
    if '--dry-h1' in sys.argv:
        res = run(HERE / 'expected_holdout.csv')
        print('DRY(첫 판 holdout=dev)', json.dumps(res['summary'], ensure_ascii=False))
        sys.exit(0)
    res = run()
    code = {f: digest(HERE / f) for f in CODE}
    if '--first' in sys.argv:
        if FIRST.exists():
            sys.exit('holdout_v2_first_run.json 이 이미 있다. 첫 실행은 한 번뿐이다.')
        res.update({'run_at': datetime.now().isoformat(timespec='seconds'), 'code_sha256': code,
                    'expected_sha256': digest(EXPECTED)})
        FIRST.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print('FIRST RUN', json.dumps(res['summary'], ensure_ascii=False))
    else:
        first = json.loads(FIRST.read_text(encoding='utf-8'))
        same = first['summary'] == res['summary'] and first['results'] == json.loads(json.dumps(res['results'], ensure_ascii=False))
        print('reproduced' if same else 'DIFFERENT', json.dumps(res['summary'], ensure_ascii=False))
        print('code unchanged since first run:', first['code_sha256'] == code)
