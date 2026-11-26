"""v2 파서를 dev 공시로만 파싱·채점한다(규칙 개발용, 결정적). holdout v2 정답·원문은 읽지 않는다.
dev = 첫 판 dev(앞 작업 손 정답 + R10-A 손 정답) + 첫 판 holdout(첫 실행 뒤 dev 로 전환, 점수는 참고값).

  py -3.14 -I -X utf8 a_devrun_v2.py [--show N] [--part dev1|h1]
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_eval_v2 as a_eval  # noqa: E402
import a_meta  # noqa: E402
import a_parse_v2 as a_parse  # noqa: E402
import a_source  # noqa: E402

PARTS = {'dev1': ['expected_dev_import.csv', 'expected_dev_manual.csv'], 'h1': ['expected_holdout.csv']}


def rows_of(part):
    rows = []
    for f in PARTS[part]:
        rows.extend(a_eval.read_rows(HERE / f))
    return rows


def run_part(part):
    by_src = defaultdict(list)
    for r in rows_of(part):
        by_src[r['source_file']].append(r)
    results, per_doc, parsed_docs = [], {}, {}
    for src, rows in sorted(by_src.items()):
        meta = a_meta.doc_meta(rows[0]['doc_id'])
        if all(r['family'] == 'C_single_disclosure' for r in rows):
            res = a_eval.score_document(rows, {'records': []})
        else:
            parsed, _, _ = a_source.load(src)
            fam = a_parse.families_for(meta['report_nm']) if part == 'h1' else ('A', 'B')
            out = a_parse.parse_document(parsed, as_of=meta['as_of'], families=fam)
            parsed_docs[src] = out
            res = a_eval.score_document(rows, out)
        for x in res:
            x['source_file'] = src
        results.extend(res)
        per_doc[src] = a_eval.summarize(res)
    return results, per_doc, parsed_docs


if __name__ == '__main__':
    show = int(sys.argv[sys.argv.index('--show') + 1]) if '--show' in sys.argv else 0
    parts = [sys.argv[sys.argv.index('--part') + 1]] if '--part' in sys.argv else ['dev1', 'h1']
    for part in parts:
        results, per_doc, _ = run_part(part)
        for src, s in per_doc.items():
            print(part, src, json.dumps({k: s[k] for k in ('n', 'ok', 'blocked', 'wrong_auto', 'row_not_found')}))
        print(part, 'TOTAL', json.dumps(a_eval.summarize(results), ensure_ascii=False))
        bad = [r for r in results if r['status'] not in ('ok', 'unsupported_family')]
        for r in bad[:show]:
            print(json.dumps(r, ensure_ascii=False)[:300])
