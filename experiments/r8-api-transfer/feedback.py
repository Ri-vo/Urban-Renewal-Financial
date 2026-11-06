"""Validate and render the maintained operational register, without network access."""
import json
from pathlib import Path

HERE = Path(__file__).parent
STATUSES = {'NOT_TESTED', 'FAILED', 'BLOCKED', 'RESOLVED'}
REQUIRED = {'id', 'status', 'service', 'endpoint', 'operation', 'timestamp',
            'env_variable', 'request_parameters', 'http_status', 'provider_error_code',
            'response_excerpt', 'reproducibility', 'confirmed_cause', 'hypotheses',
            'fixes_and_retests', 'next_action', 'fallback', 'user_intervention', 'evidence'}


def validate(register):
    ids = set()
    for item in register['entries']:
        if REQUIRED - item.keys() or item['status'] not in STATUSES or item['id'] in ids:
            raise ValueError('invalid feedback entry')
        ids.add(item['id'])
        if item['status'] == 'FAILED' and not item.get('actually_tested'):
            raise ValueError('untested service cannot be failed')
        if item['timestamp'] is None and not item.get('timestamp_limitation'):
            raise ValueError('missing timestamp must be explicitly explained')
        user = item['user_intervention']
        if not isinstance(user['required_now'], bool) or not user.get('exact_request'):
            raise ValueError('explicit user action required')
    return register


def render(register):
    validate(register)
    parts = ['# R8-A Error & Feedback Register',
             'Updated: ' + register['updated_at'], register['status_definitions'],
             '**Current user action:** ' + register['current_user_action'],
             'Historical local failures without instrumented timestamps are explicitly marked. '
             'Recorded API events retain exact UTC timestamps; KST = UTC+09:00. '
             'Repeated occurrences are grouped without discarding their key-variable/request metadata.']
    for item in register['entries']:
        parts.append('## ' + item['id'] + ' — ' + item['status'] + ' — ' + item['title'])
        for key in ('service', 'endpoint', 'operation', 'timestamp', 'env_variable',
                    'request_parameters', 'http_status', 'provider_error_code', 'response_excerpt',
                    'reproducibility', 'confirmed_cause', 'hypotheses', 'fixes_and_retests',
                    'next_action', 'fallback', 'user_intervention', 'evidence',
                    'timestamp_limitation', 'occurrences'):
            if key in item:
                value = item[key]
                text = ('```json\n' + json.dumps(value, ensure_ascii=False, indent=2) + '\n```') if isinstance(value, (dict,list)) else ('Not applicable / unavailable as explained in this entry.' if value is None else str(value))
                parts.append('**' + key + '**\n\n' + text)
    return '\n\n'.join(parts) + '\n'


if __name__ == '__main__':
    register = json.loads((HERE/'reports/error_feedback.json').read_text(encoding='utf8'))
    (HERE/'ERROR_FEEDBACK.md').write_text(render(register), encoding='utf8')
