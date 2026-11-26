"""holdout 채점. 처음 한 번은 `--first` 로 holdout_first_run.json 을 쓰고(이미 있으면 거부), 그 뒤에는 재실행 결과가
첫 실행과 같은지만 확인한다. 파서·채점 코드 해시는 freeze_log 4단계에 고정돼 있다.

  py -3.14 -I -X utf8 a_holdout_run.py --first   # 1회만
  py -3.14 -I -X utf8 a_holdout_run.py           # 재현 확인
"""
import hashlib
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_eval  # noqa: E402
import a_meta  # noqa: E402
import a_parse  # noqa: E402
import a_source  # noqa: E402

FIRST = HERE / 'holdout_first_run.json'
CODE = ['a_grid.py', 'a_parse.py', 'a_eval.py', 'a_source.py', 'a_meta.py']


def digest(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def run():
    rows = a_eval.read_rows(HERE / 'expected_holdout.csv')
    by_src = defaultdict(list)
    for r in rows:
        by_src[r['source_file']].append(r)
    per_doc, results, spur, parsed_meta = {}, [], {}, {}
    for src, rs in sorted(by_src.items()):
        meta = a_meta.doc_meta(rs[0]['doc_id'])
        parsed, sha, _ = a_source.load(src)
        out = a_parse.parse_document(parsed, as_of=meta['as_of'], families=a_parse.families_for(meta['report_nm']))
        res = a_eval.score_document(rs, out)
        for x in res:
            x['source_file'] = src
        results.extend(res)
        per_doc[src] = a_eval.summarize(res)
        spur[src] = a_eval.spurious(rs, out)
        parsed_meta[src] = {'zip_sha256': sha, 'records': len(out['records']),
                            'auto_use': sum(1 for x in out['records'] if x['auto_use']),
                            'tables_seen': out['tables_seen'], 'r12_filtered': out['r12_filtered'],
                            'unparsed': len(out['unparsed'])}
    return {'summary': a_eval.summarize(results), 'per_doc': per_doc, 'spurious': spur, 'parsed': parsed_meta,
            'results': results}


if __name__ == '__main__':
    res = run()
    code = {f: digest(HERE / f) for f in CODE}
    if '--first' in sys.argv:
        if FIRST.exists():
            sys.exit('holdout_first_run.json 이 이미 있다. 첫 실행은 한 번뿐이다.')
        res.update({'run_at': datetime.now().isoformat(timespec='seconds'), 'code_sha256': code,
                    'expected_sha256': digest(HERE / 'expected_holdout.csv')})
        FIRST.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print('FIRST RUN', json.dumps(res['summary'], ensure_ascii=False))
    else:
        first = json.loads(FIRST.read_text(encoding='utf-8'))
        same = first['summary'] == res['summary'] and first['results'] == json.loads(json.dumps(res['results'], ensure_ascii=False))
        print('reproduced' if same else 'DIFFERENT', json.dumps(res['summary'], ensure_ascii=False))
        print('code unchanged since first run:', first['code_sha256'] == code)
