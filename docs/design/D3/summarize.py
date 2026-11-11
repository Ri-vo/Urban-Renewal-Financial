"""Aggregate redacted task observations; an empty sheet has no success rate."""
import csv,json,sys
from collections import defaultdict
VALID={'success','partial','failure','not_run','unjudgeable_artifact_defect'}
def summarize(rows):
    groups=defaultdict(lambda:dict(success=0,partial=0,failure=0,not_run=0,unjudgeable_artifact_defect=0,assisted=0))
    for row in rows:
        if not any(row.values()):continue
        outcome=row['result']
        if outcome not in VALID:raise ValueError('invalid result')
        if not row.get('participant_id') or not row.get('task_id') or not row.get('artifact_commit'):
            raise ValueError('participant/task/artifact required')
        group=groups[row['task_id']]
        if row.get('help_given','').strip().lower() not in ('','none','false','0') and outcome=='success':
            group['assisted']+=1
        else:group[outcome]+=1
    result={}
    for key,g in groups.items():
        n=g['success']+g['partial']+g['failure']
        result[key]={**g,'valid_unaided_observations':n,'success_rate':g['success']/n if n else None}
    return dict(tasks=result,observed_rows=sum(sum(g.values()) for g in groups.values()),success_rate=None if not groups else 'per-task only')
if __name__=='__main__':
    with open(sys.argv[1],newline='') as f:print(json.dumps(summarize(csv.DictReader(f)),ensure_ascii=False,indent=2))
