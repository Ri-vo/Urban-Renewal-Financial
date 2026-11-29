"""holdout v3 동결 기록기(11-29). freeze_log.json(1~4)·freeze_log_v2.json(5~7)은 건드리지 않고 freeze_log_v3.json 에 8단계부터 쓴다.
해시는 앞 판과 같이 CRLF→LF 정규화 SHA256(a_freeze.digest), 시각은 KST 로컬. git 커밋 시각이 둘째 증거다(단계마다 따로 커밋).

  py -3.14 -I -X utf8 a_freeze_v3.py <step> <what> <file> ... [--note 문장]...
"""
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from a_freeze import digest  # noqa: E402

LOG = HERE / 'freeze_log_v3.json'
FIRST_STEP = 8


def add_step(step, what, files, notes=None):
    log = json.loads(LOG.read_text(encoding='utf-8')) if LOG.exists() else {
        'note': 'holdout v3 동결 순서(8단계부터). 1~4단계 freeze_log.json, 5~7단계 freeze_log_v2.json. 해시는 CRLF→LF 정규화 SHA256, '
                '시각은 KST 로컬. git 커밋 시각이 순서의 둘째 증거다(단계마다 따로 커밋).',
        'steps': []}
    assert step >= FIRST_STEP and (not log['steps'] or step > log['steps'][-1]['step']), 'step must increase from 8'
    entry = {'step': step, 'what': what,
             'files': {Path(f).resolve().relative_to(HERE).as_posix(): digest(f) for f in files},
             'at': datetime.now().isoformat(timespec='seconds')}
    if notes:
        entry['notes'] = notes
    log['steps'].append(entry)
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return entry


if __name__ == '__main__':
    args = sys.argv[3:]
    files = [a for i, a in enumerate(args) if a != '--note' and (i == 0 or args[i - 1] != '--note')]
    notes = [args[i + 1] for i, a in enumerate(args) if a == '--note']
    print(json.dumps(add_step(int(sys.argv[1]), sys.argv[2], files, notes), ensure_ascii=False))
