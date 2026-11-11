"""Synthetic aggregation checks, never participant evidence."""
from summarize import summarize
assert summarize([])=={'tasks':{},'observed_rows':0,'success_rate':None}
base=dict(participant_id='SYNTHETIC-TEST',task_id='T3',artifact_commit='test-only',result='success',help_given='none')
result=summarize([base,{**base,'result':'failure'}])['tasks']['T3']
assert result['success_rate']==.5 and result['valid_unaided_observations']==2
assert summarize([{**base,'help_given':'hint'}])['tasks']['T3']['success_rate'] is None
assert summarize([{**base,'result':'not_run'}])['tasks']['T3']['success_rate'] is None
try:summarize([{**base,'artifact_commit':''}]);raise AssertionError('invalid row accepted')
except ValueError:pass
print('5 synthetic aggregation checks PASS; no participants observed')
