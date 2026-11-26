"""dev 공시만 파싱·채점(규칙 개발용, 결정적). holdout 정답·원문은 읽지 않는다.

  py -3.14 -I -X utf8 a_devrun.py [--show N]
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_eval  # noqa: E402
import a_meta  # noqa: E402
import a_parse  # noqa: E402
import a_source  # noqa: E402

DEV_FILES = ['expected_dev_import.csv', 'expected_dev_manual.csv']


def dev_rows():
    rows = []
    for f in DEV_FILES:
        rows.extend(a_eval.read_rows(HERE / f))
    return rows


def run_dev():
    by_src = defaultdict(list)
    for r in dev_rows():
        by_src[r['source_file']].append(r)
    results, per_doc, parsed_docs = [], {}, {}
    for src, rows in sorted(by_src.items()):
        meta = a_meta.doc_meta(rows[0]['doc_id'])
        if all(r['family'] == 'C_single_disclosure' for r in rows):
            res = a_eval.score_document(rows, {'records': []})
        else:
            parsed, _, _ = a_source.load(src)
            out = a_parse.parse_document(parsed, as_of=meta['as_of'])
            parsed_docs[src] = out
            res = a_eval.score_document(rows, out)
        for x in res:
            x['source_file'] = src
        results.extend(res)
        per_doc[src] = a_eval.summarize(res)
    return results, per_doc, parsed_docs


if __name__ == '__main__':
    show = int(sys.argv[sys.argv.index('--show') + 1]) if '--show' in sys.argv else 0
    results, per_doc, _ = run_dev()
    for src, s in per_doc.items():
        print(src, json.dumps(s, ensure_ascii=False))
    print('TOTAL', json.dumps(a_eval.summarize(results), ensure_ascii=False))
    bad = [r for r in results if r['status'] not in ('ok', 'unsupported_family')]
    for r in bad[:show]:
        print(json.dumps(r, ensure_ascii=False)[:300])
