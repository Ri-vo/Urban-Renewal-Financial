"""holdout v2 원문 → 전사용 줄 파일(B1 doc_text.to_lines, 1부터 번호). 규칙 작성자(메인)는 내용을 출력하지 않는다(파일 이름·줄 수만).

  py -3.14 -I -X utf8 a_holdout_v2_prep.py
"""
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'r10-b1'))
import doc_text  # noqa: E402
from a_fetch import A_RAW, locate_doc  # noqa: E402
from a_source import decode  # noqa: E402

OUT = A_RAW / 'holdout_v2_lines'


def main():
    OUT.mkdir(exist_ok=True)
    reg = json.loads((HERE / 'holdout_registry_v2.json').read_text(encoding='utf-8'))
    for f in reg['filings']:
        if not f['rcept_no']:
            continue
        with zipfile.ZipFile(locate_doc(f['rcept_no'])) as zf:
            for name in zf.namelist():
                lines = doc_text.to_lines(decode(zf.read(name)))
                (OUT / (name + '.lines.txt')).write_text(
                    '\n'.join(f'L{i}\t{t}' for i, t in enumerate(lines, 1)) + '\n', encoding='utf-8')
                print(f['holdout_id'], name, len(lines))


if __name__ == '__main__':
    main()
