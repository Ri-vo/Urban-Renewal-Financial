"""동결 단계 기록기(R10-C1 c1_freeze.py와 같은 형식): 파일 SHA256(CRLF→LF 정규화)과 시각을 freeze_log.json에 덧붙인다.

  py -3.14 -I -X utf8 r15_freeze.py <단계 설명> <파일> [<파일> ...]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-c1'))
from c1_freeze import append, sha  # noqa: E402,F401

HERE = Path(__file__).resolve().parent

if __name__ == '__main__':
    print(append(HERE, sys.argv[1], sys.argv[2:]))
