"""두 번째 판 동결 기록기. 첫 판 freeze_log.json(1~4단계, 시험이 [1,2,3,4] 로 고정)은 건드리지 않고
freeze_log_v2.json 에 5단계부터 덧붙인다. 해시는 첫 판과 같이 CRLF→LF 정규화 SHA256, 시각은 KST 로컬.

  py -3.14 -I -X utf8 a_freeze_v2.py <step> <what> <file> ... [--note 문장]...
"""
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from a_freeze import digest  # noqa: E402

LOG = HERE / 'freeze_log_v2.json'


def add_step(step, what, files, notes=None):
    log = json.loads(LOG.read_text(encoding='utf-8')) if LOG.exists() else {
        'note': '두 번째 판 동결 순서(5단계부터). 첫 판 1~4단계는 freeze_log.json. 해시는 CRLF→LF 정규화 SHA256, 시각은 KST 로컬. '
                'git 커밋 시각이 순서의 둘째 증거다(단계마다 따로 커밋).',
        'steps': []}
    assert not log['steps'] or step > log['steps'][-1]['step'], 'step must increase'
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
