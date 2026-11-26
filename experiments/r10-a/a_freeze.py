"""동결 단계 기록기(R10-C3 c3_freeze.py 방식): CRLF→LF 정규화 SHA256과 기록 시각(KST 로컬)을 freeze_log.json 에 덧붙인다.

  py -3.14 -I -X utf8 a_freeze.py <step> <what> <file> ...
"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = HERE / 'freeze_log.json'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def add_step(step, what, files, notes=None):
    log = json.loads(LOG.read_text(encoding='utf-8')) if LOG.exists() else {
        'note': '동결 순서 기록. 각 단계의 SHA256(CRLF→LF 정규화)과 기록 시각(KST, 로컬). 시험이 현재 파일과 대조한다(마지막으로 고정한 해시).',
        'steps': []}
    entry = {'step': step, 'what': what,
             'files': {str(Path(f).resolve().relative_to(HERE)).replace('\\', '/'): digest(f) for f in files},
             'at': datetime.now().isoformat(timespec='seconds')}
    if notes:
        entry['notes'] = notes
    log['steps'].append(entry)
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return entry


if __name__ == '__main__':
    print(json.dumps(add_step(int(sys.argv[1]), sys.argv[2], sys.argv[3:]), ensure_ascii=False))
