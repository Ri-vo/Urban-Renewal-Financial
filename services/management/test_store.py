import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.management.store import ManagementError, Store


def registration(proposal='p1'):
    return dict(proposal_id=proposal, site={'id': 'site-1'}, plan_ref='plan-1',
                scenario_ref='scenario-1', source_snapshot={'id': 'snapshot-1'},
                provenance={'source': 'synthetic'}, management_start_date='2026-06-01',
                baseline={'bridge_maturity': '2026-06-30', 'pf_draw': '2026-06-15'})


class ManagementStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'management.sqlite'
        self.store = Store(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_registration_retry_restart_and_same_site_isolation(self):
        first, created = self.store.register(registration())
        self.assertTrue(created)
        retry, created = Store(self.path).register(registration())
        self.assertFalse(created)
        self.assertEqual(first, retry)
        other, _ = self.store.register(registration('p2'))
        self.assertNotEqual(first['id'], other['id'])
        self.assertEqual(len(self.store.listing()), 2)
        with self.assertRaises(ManagementError):
            self.store.register({**registration(), 'plan_ref': 'different'})

    def test_immutable_baseline_revision_and_conflict(self):
        project, _ = self.store.register(registration())
        pid = project['id']
        self.store.revise(pid, {'expected_version': 1, 'snapshot': {'pf_draw': '2026-07-15'}, 'reason': 'forecast'})
        self.assertEqual(self.store.baseline(pid, 1)['snapshot']['pf_draw'], '2026-06-15')
        with self.assertRaises(ManagementError) as caught:
            self.store.revise(pid, {'expected_version': 1, 'snapshot': {}, 'reason': 'stale'})
        self.assertEqual(caught.exception.code, 'version_conflict')
        self.store.revise(pid, {'expected_version': 1, 'snapshot': {'pf_draw': '2026-07-01'}, 'reason': 'approved revision'}, baseline=True)
        self.assertEqual(self.store.baseline(pid, 1)['snapshot']['pf_draw'], '2026-06-15')
        self.assertEqual(self.store.baseline(pid, 2)['snapshot']['pf_draw'], '2026-07-01')
        with self.store.connect() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute('UPDATE baselines SET snapshot=? WHERE project_id=?', ('{}', pid))
        self.assertEqual(len(self.store.history(pid)), 3)


if __name__ == '__main__':
    unittest.main()
