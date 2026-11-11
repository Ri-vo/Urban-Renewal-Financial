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
    def test_unknown_help_is_not_unaided(self):
        for help_given in ('', 'unknown', 'not_recorded', '미기록', '미확인', None):
            for outcome in ('success', 'partial', 'failure'):
                with self.subTest(help_given=help_given, outcome=outcome):
                    r=summarize([row(result=outcome,help_given=help_given)])['groups'][0]
                    self.assertEqual(r['counts']['help_unknown'],1)
                    self.assertEqual(r['unknown_help_outcomes'][outcome],1)
                    self.assertEqual(r['valid_unaided_observations'],0)
                    self.assertIsNone(r['success_rate'])
    def test_missing_help_is_not_unaided(self):
        value=row();del value['help_given']
        self.assertIsNone(summarize([value])['groups'][0]['success_rate'])
    def test_unknown_help_does_not_inflate_mixed_rate(self):
        r=summarize([row(help_given=''),row('SYNTHETIC-TEST-2',result='failure')])['groups'][0]
        self.assertEqual(r['valid_unaided_observations'],1);self.assertEqual(r['success_rate'],0)
    def test_explicit_no_help_aliases(self):
        for value in ('none','no','false','0',0,False):
            with self.subTest(value=value):self.assertEqual(summarize([row(help_given=value)])['groups'][0]['success_rate'],1)
    def test_malformed_csv_extra_column(self):
        with self.assertRaisesRegex(ValueError,'malformed'):summarize([{**row(),None:['extra']}])
    def test_numeric_zero_time_is_not_lost_for_not_run(self):
        with self.assertRaises(ValueError):summarize([row(result='not_run',duration_seconds=0)])

if __name__=='__main__':unittest.main(verbosity=2)
