"""원문 zip → 줄 목록. R10-B1 doc_text.to_lines(결정적)를 재사용한다.

원문 위치(locator)는 '<zip 안 파일명>#L<줄번호>'. 원문은 저장소 밖 캐시(r10c_raw → r10b2_raw → r10b1_raw)에서만 읽는다.

  py -3.14 -I -X utf8 c1_text.py dump <rcept_no> ...   # 열람용 <파일>.lines.txt 를 r10c_raw 에 쓴다
"""
import hashlib
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-b1'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_text import to_lines  # noqa: E402  (R10-B1)
from c1_fetch import C_RAW, locate_doc  # noqa: E402


def decode(raw):
    for enc in ('utf-8', 'euc-kr', 'cp949'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError('undecodable')


def members(rcept_no):
    zpath = locate_doc(rcept_no)
    if zpath is None:
        raise FileNotFoundError(f'doc_{rcept_no}.zip')
    with zipfile.ZipFile(zpath) as zf:
        return sorted(zf.namelist())


def load_lines(source_file):
    """source_file 은 zip 안 파일명(예 '20260331000251.xml'). 접수번호는 앞 14자리."""
    rcept_no = source_file[:14]
    zpath = locate_doc(rcept_no)
    if zpath is None:
        raise FileNotFoundError(f'doc_{rcept_no}.zip')
    with zipfile.ZipFile(zpath) as zf:
        raw = zf.read(source_file)
    return to_lines(decode(raw)), hashlib.sha256(zpath.read_bytes()).hexdigest(), zpath


if __name__ == '__main__':
    if sys.argv[1] == 'dump':
        for rcept in sys.argv[2:]:
            for name in members(rcept):
                lines, digest, zpath = load_lines(name)
                out = C_RAW / f'{name}.lines.txt'
                out.write_text('\n'.join(f'{i}\t{t}' for i, t in enumerate(lines, 1)), encoding='utf-8')
                print(name, len(lines), digest[:12], zpath.parent.name)
