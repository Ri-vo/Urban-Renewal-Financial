"""Synthetic software checks only, not participant observations."""
import unittest
from summarize import summarize

def row(person='SYNTHETIC-TEST-1', **changes):
    return dict(dict(participant_id=person,task_id='T3',artifact_commit='test-only-v1',result='success',help_given='none'),**changes)

class AggregationTests(unittest.TestCase):
    def test_empty(self):
        r=summarize([]);self.assertEqual(r['observed_rows'],0);self.assertIsNone(r['success_rate']);self.assertEqual(r['groups'],[])
    def test_blank(self):self.assertEqual(summarize([{'result':' '}])['recorded_rows'],0)
    def test_denominator(self):
        r=summarize([row(),row('SYNTHETIC-TEST-2',result='failure')])['groups'][0];self.assertEqual(r['success_rate'],.5);self.assertEqual(r['valid_unaided_observations'],2)
    def test_not_run(self):
        r=summarize([row(result='not_run')]);self.assertEqual(r['recorded_rows'],1);self.assertEqual(r['observed_rows'],0);self.assertEqual(r['observed_participants'],0);self.assertIsNone(r['groups'][0]['success_rate'])
    def test_helped(self):
        for outcome in ('success','partial','failure'):
            with self.subTest(outcome=outcome):
                r=summarize([row(result=outcome,help_given='hint')])['groups'][0];self.assertEqual(r['counts']['assisted'],1);self.assertEqual(r['valid_unaided_observations'],0);self.assertIsNone(r['success_rate'])
    def test_versions(self):
        r=summarize([row(),row(artifact_commit='test-only-v2',result='failure')]);self.assertEqual([x['success_rate'] for x in r['groups']],[1,0]);self.assertIsNone(r['success_rate'])
    def test_retest(self):self.assertEqual(len(summarize([row(),row(round_id='retest')])['groups']),2)
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'duplicate'):summarize([row(),row()])
    def test_unjudgeable(self):
        r=summarize([row(result='unjudgeable_artifact_defect')]);self.assertEqual(r['observed_rows'],1);self.assertEqual(r['groups'][0]['valid_unaided_observations'],0)
    def test_invalid(self):
        for change in ({'result':'PASS'},{'participant_id':''},{'artifact_commit':''},{'task_id':''}):
            with self.subTest(change=change),self.assertRaises(ValueError):summarize([{**row(),**change}])
    def test_duration(self):
        for d in ('-1','nan','inf','bad'):
            with self.subTest(d=d),self.assertRaises(ValueError):summarize([row(duration_seconds=d)])
    def test_no_duration_for_not_run(self):
        with self.assertRaises(ValueError):summarize([row(result='not_run',duration_seconds='2')])
    def test_zero_time(self):self.assertEqual(summarize([row(duration_seconds='0')])['observed_rows'],1)

if __name__=='__main__':unittest.main(verbosity=2)
