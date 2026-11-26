"""원문 캐시(저장소 밖)에서 공시 파일을 읽는다. source_file = zip 안 파일명(앞 14자리=접수번호) 또는 'kind_<접수번호>.htm'."""
import hashlib
import sys
import zipfile
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from a_fetch import ALL_RAWS, locate_doc  # noqa: E402
import a_grid  # noqa: E402


def decode(raw):
    for enc in ('utf-8', 'euc-kr', 'cp949'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError('undecodable')


def raw_path(source_file):
    if source_file.startswith('kind_'):
        for raw in ALL_RAWS:
            if (raw / source_file).exists():
                return raw / source_file
        return None
    return locate_doc(source_file[:14])


def members(rcept_no):
    path = locate_doc(rcept_no)
    if path is None:
        return []
    with zipfile.ZipFile(path) as zf:
        return zf.namelist()


@lru_cache(maxsize=8)
def load(source_file):
    """→ (parse 결과 {'lines','tables'}, 원문 파일(zip/htm) SHA256, 경로). 없으면 FileNotFoundError."""
    path = raw_path(source_file)
    if path is None:
        raise FileNotFoundError(source_file)
    if source_file.startswith('kind_'):
        raw = path.read_bytes()
    else:
        with zipfile.ZipFile(path) as zf:
            raw = zf.read(source_file)
    return a_grid.parse(decode(raw)), hashlib.sha256(path.read_bytes()).hexdigest(), path
