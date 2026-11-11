"""Version/round-isolated aggregation of redacted participant observations."""
import csv
import json
import math
import sys
from collections import defaultdict

VALID = {'success', 'partial', 'failure', 'not_run', 'unjudgeable_artifact_defect'}
NO_HELP = {'none', 'no', 'false', '0'}
UNKNOWN_HELP = {'', 'unknown', 'not_recorded', '미기록', '미확인'}


def summarize(rows):
    groups = defaultdict(list)
    seen, participants = set(), set()
    recorded = attempted = 0
    for source in rows:
        if not isinstance(source, dict) or any(not isinstance(key, str) or isinstance(value, (list, dict, tuple, set)) for key, value in source.items()):
            raise ValueError('malformed observation row; check CSV headers and extra columns')
        row = {key: '' if value is None else str(value).strip() for key, value in source.items()}
        if not any(row.values()):
            continue
        if row.get('result') not in VALID:
            raise ValueError('invalid result')
        if any(not row.get(key) for key in ('participant_id', 'task_id', 'artifact_commit')):
            raise ValueError('participant/task/artifact required')
        round_id = row.get('round_id') or 'initial'
        key = (row['artifact_commit'], row['task_id'], round_id)
        identity = (*key, row['participant_id'])
        if identity in seen:
            raise ValueError('duplicate participant/artifact/task/round; use a separate retest round')
        seen.add(identity)
        duration = row.get('duration_seconds')
        if duration:
            try:
                seconds = float(duration)
            except ValueError as error:
                raise ValueError('invalid duration') from error
            if not math.isfinite(seconds) or seconds < 0 or row['result'] == 'not_run':
                raise ValueError('duration must be finite/nonnegative and belong to an attempted task')
        groups[key].append(row)
        recorded += 1
        if row['result'] != 'not_run':
            attempted += 1
            participants.add(row['participant_id'])
    result = []
    for (artifact, task, round_id), items in sorted(groups.items()):
        counts = dict(success=0, partial=0, failure=0, not_run=0,
                      unjudgeable_artifact_defect=0, assisted=0, help_unknown=0)
        assisted = dict(success=0, partial=0, failure=0)
        unknown_help = dict(success=0, partial=0, failure=0)
        for row in items:
            outcome = row['result']
            help_given = row.get('help_given', '').lower()
            if help_given in UNKNOWN_HELP and outcome in unknown_help:
                counts['help_unknown'] += 1
                unknown_help[outcome] += 1
            elif help_given not in NO_HELP and outcome in assisted:
                counts['assisted'] += 1
                assisted[outcome] += 1
            else:
                counts[outcome] += 1
        valid = counts['success'] + counts['partial'] + counts['failure']
        result.append(dict(artifact_commit=artifact, task_id=task, round_id=round_id,
                           recorded_participants=len(items), attempted_participants=sum(r['result'] != 'not_run' for r in items), counts=counts, assisted_outcomes=assisted, unknown_help_outcomes=unknown_help,
                           valid_unaided_observations=valid,
                           success_rate=counts['success'] / valid if valid else None))
    return dict(schema_version=3, groups=result, recorded_rows=recorded,
                observed_rows=attempted, observed_participants=len(participants), success_rate=None,
                rate_policy='per artifact/task/round only; explicit no-help required; assisted, unknown-help and unjudgeable excluded')


if __name__ == '__main__':
    with open(sys.argv[1], newline='', encoding='utf-8-sig') as file:
        print(json.dumps(summarize(csv.DictReader(file)), ensure_ascii=False, indent=2))
