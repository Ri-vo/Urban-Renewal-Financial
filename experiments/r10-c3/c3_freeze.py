"""동결 단계 기록기: py -3.14 -I -X utf8 c3_freeze.py <freeze_log.json> <step> <what> <file> ... (CRLF→LF 정규화 SHA256)."""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


if __name__ == '__main__':
    log_path, step, what, files = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4:]
    log = json.loads(log_path.read_text(encoding='utf-8')) if log_path.exists() else {
        'note': '동결 순서 기록. 각 단계의 SHA256(CRLF→LF 정규화)과 기록 시각(KST, 로컬). 시험이 현재 파일과 대조한다.', 'steps': []}
    log['steps'].append({'step': step, 'what': what, 'files': {(Path(f).name if Path(f).parent.name in ('', '.') or Path(f).resolve().parent == log_path.resolve().parent else Path(f).resolve().parent.name + '/' + Path(f).name): digest(f) for f in files},
                         'at': datetime.now().isoformat(timespec='seconds')})
    log_path.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(log['steps'][-1], ensure_ascii=False))
