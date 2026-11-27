"""원문 → 줄 목록.

- DART 공시(zip 안 xml): R10-C1 c1_text.load_lines(R10-B1 doc_text.to_lines, 결정적)를 그대로 쓴다. 캐시 r10c_raw → r10b2_raw → r10b1_raw.
- 금융위 첨부 PDF: R15_RAW의 PDF를 PyMuPDF로 쪽 순서대로 읽어 줄 목록을 만든다(lines.txt의 줄 번호와 같다).
줄 번호는 1부터 센다. 원문은 저장소 밖에서만 읽는다.
"""
import hashlib
import os
import sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-c1'))
import c1_text  # noqa: E402

R15_RAW = Path(os.environ.get('R15_RAW', r'C:\Users\home\AppData\Local\CrossReview\r15_raw'))


def _pdf_lines(path):
    import pymupdf
    out = []
    with pymupdf.open(path) as doc:
        for page_no, page in enumerate(doc, 1):
            out.extend((page_no, ln) for ln in page.get_text().splitlines())
    return out


@lru_cache(maxsize=None)
def load(source_file):
    """(줄 tuple, 원문 sha256, 원문 경로, 쪽 번호 tuple 또는 None)."""
    if source_file.lower().endswith('.pdf'):
        path = R15_RAW / source_file
        if not path.exists():
            raise FileNotFoundError(str(path))
        pairs = _pdf_lines(path)
        return (tuple(t for _, t in pairs), hashlib.sha256(path.read_bytes()).hexdigest(), path,
                tuple(p for p, _ in pairs))
    lines, digest, zpath = c1_text.load_lines(source_file)
    return tuple(lines), digest, zpath, None


def line(source_file, number):
    return load(source_file)[0][number - 1]


def raw_available():
    try:
        load('20261116001858.xml')
        return True
    except FileNotFoundError:
        return False
