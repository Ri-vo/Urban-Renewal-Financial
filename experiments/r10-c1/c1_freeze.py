"""동결 단계 기록기: 파일 SHA256(CRLF→LF 정규화)과 시각을 freeze_log.json 에 덧붙인다.

  py -3.14 -I -X utf8 c1_freeze.py <폴더> <단계 설명> <파일> [<파일> ...]
"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def append(folder, what, files):
    folder = Path(folder)
    log_path = folder / 'freeze_log.json'
    log = json.loads(log_path.read_text(encoding='utf-8')) if log_path.exists() else {
        'note': '동결 순서 기록. 각 단계의 SHA256(CRLF→LF 정규화)과 기록 시각(KST, 로컬). 시험이 현재 파일과 대조한다.',
        'steps': []}
    log['steps'].append({'step': len(log['steps']) + 1, 'what': what,
                         'files': {f: sha(folder / f) for f in files},
                         'at': datetime.now().isoformat(timespec='seconds')})
    log_path.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding='utf-8')
    return log['steps'][-1]


if __name__ == '__main__':
    print(append(sys.argv[1], sys.argv[2], sys.argv[3:]))
