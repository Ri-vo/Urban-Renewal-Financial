"""holdout v3 원문 → 전사용 줄 파일(B1 doc_text.to_lines, 1부터 번호). a_holdout_v2_prep.py 와 같고 폴더만 다르다.
출력은 파일 이름·줄 수만(내용은 출력하지 않는다).

  py -3.14 -I -X utf8 a_holdout_v3_prep.py
"""
import json
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'r10-b1'))
from a_h3_env import LINES  # noqa: E402
import doc_text  # noqa: E402
from a_fetch import locate_doc  # noqa: E402
from a_source import decode  # noqa: E402


def main():
    LINES.mkdir(exist_ok=True)
    reg = json.loads((HERE / 'holdout_registry_v3.json').read_text(encoding='utf-8'))
    for f in reg['filings']:
        if not f['rcept_no']:
            continue
        with zipfile.ZipFile(locate_doc(f['rcept_no'])) as zf:
            for name in zf.namelist():
                lines = doc_text.to_lines(decode(zf.read(name)))
                (LINES / (name + '.lines.txt')).write_text(
                    '\n'.join(f'L{i}\t{t}' for i, t in enumerate(lines, 1)) + '\n', encoding='utf-8')
                print(f['holdout_id'], name, len(lines))


if __name__ == '__main__':
    main()
