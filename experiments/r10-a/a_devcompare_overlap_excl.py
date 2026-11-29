"""R10-A 개발 비교에서 다른 실험(R10-B1·B2·C1~C4·R15)의 holdout 등록부에 있는 접수번호를 뺀 점수(11-29).

왜: 같은 공시가 R10-A의 개발 정답이면서 R10-C1~C4의 holdout이어서 '독립 holdout 재사용 금지'와 맞는지
책임자 확인이 필요했다. 사용자가 A안(정답표·동결 파일은 그대로, 점수에서만 제외하고 공개)으로 정했다.
이 스크립트는 a_devcompare_v3의 계산을 그대로 쓰고 제외 목록만 넓힌다. 기존 파일은 고치지 않는다.

실행: py -3.14 -I -X utf8 a_devcompare_overlap_excl.py [--json out.json]
원문 폴더는 CROSSREVIEW_DIR 환경변수(r10a_raw 등이 있는 폴더)로 지정한다.
"""
import argparse
import glob
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a_devcompare_v3 as base  # noqa: E402

OTHER_REGISTRIES = sorted(
    p for pat in ('r10-b*/holdout_registry*.json', 'r10-c*/holdout_registry*.json', 'r15/holdout_registry*.json')
    for p in glob.glob(str(HERE.parent / pat)))


def other_experiment_holdouts():
    found = {}
    for p in OTHER_REGISTRIES:
        text = Path(p).read_text(encoding='utf-8')
        for receipt in set(re.findall(r'20\d{12}', text)):
            found.setdefault(receipt, set()).add(Path(p).parent.name)
    return found


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--json', type=Path)
    args = cli.parse_args()
    overlap_map = other_experiment_holdouts()
    original = base.excluded_receipts

    # 1) 제외 전 개발 비교에 실제로 쓰이는 접수번호(= 겹침 후보)를 구한다.
    base.excluded_receipts = original
    used = set()
    for f in base.PARTS['dev1']:
        used.update(r['doc_id'] for r in base.a_eval_v2.read_rows(HERE / f))
    overlap = {r: sorted(overlap_map[r]) for r in sorted(used & set(overlap_map))}

    before = base.compare('dev1')
    # 2) 제외 목록에 다른 실험 holdout을 더해 다시 계산한다.
    base.excluded_receipts = lambda: original() | set(overlap_map)
    after = base.compare('dev1')
    base.excluded_receipts = original

    out = {'overlap_in_dev1': overlap,
           'before': {k: {x: s[x] for x in base.KEYS + ('accuracy',)} for k, s in before['total'].items()},
           'after_excluding_overlap': {k: {x: s[x] for x in base.KEYS + ('accuracy',)} for k, s in after['total'].items()},
           'v2_to_v3_after': after['v2_to_v3']}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if args.json:
        args.json.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
