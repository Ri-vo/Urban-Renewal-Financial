"""원문 → 줄 목록(결정적). R10-B1 doc_text.to_lines 를 재사용한다.

source_file 은 zip 안 파일명(예 '20260317000824.xml', 앞 14자리=접수번호) 또는 KIND 판본 파일명('kind_<접수번호>.htm').
원문은 저장소 밖 캐시(r10c34_raw → r10c_raw → r10b2_raw → r10b1_raw)에서만 읽는다.
"""
import hashlib
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / 'r10-b1'))
sys.path.insert(0, str(HERE))
from doc_text import to_lines  # noqa: E402  (R10-B1)
from c3_fetch import C34_RAW, READONLY_RAWS, locate_doc  # noqa: E402


def decode(raw):
    for enc in ('utf-8', 'euc-kr', 'cp949'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError('undecodable')


def _kind_path(name):
    for raw in [C34_RAW, *READONLY_RAWS]:
        if (raw / name).exists():
            return raw / name
    raise FileNotFoundError(name)


def load_lines(source_file):
    """→ (줄 목록, 원문 파일 SHA256, 원문 경로)."""
    if source_file.startswith('kind_'):
        path = _kind_path(source_file)
        raw = path.read_bytes()
        return to_lines(decode(raw)), hashlib.sha256(raw).hexdigest(), path
    zpath = locate_doc(source_file[:14])
    if zpath is None:
        raise FileNotFoundError(f'doc_{source_file[:14]}.zip')
    with zipfile.ZipFile(zpath) as zf:
        raw = zf.read(source_file)
    return to_lines(decode(raw)), hashlib.sha256(zpath.read_bytes()).hexdigest(), zpath
