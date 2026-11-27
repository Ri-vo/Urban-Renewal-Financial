import unittest
from rules import editions, identity


class RulesTest(unittest.TestCase):
    def test_identity_requires_same_official_namespace(self):
        self.assertEqual(identity({'house': '1'}, {'house': '1'}), 'matched')
        self.assertEqual(identity({'house': '1'}, {'house': '2'}), 'conflict')
        self.assertEqual(identity({'house': '1'}, {'project': '1'}), 'unverified')
        self.assertEqual(identity({}, {'house': '1'}), 'unverified')

    def test_duplicates_and_changed_schedule(self):
        a = {'house_id': '1', 'notice_id': '2', 'date': '2025-01-01', 'units': 10}
        self.assertEqual(editions([a, a.copy()]), 'duplicate')
        self.assertEqual(editions([a, dict(a, date='2025-02-01')]), 'conflict')
        self.assertEqual(editions([a, dict(a, units=9)]), 'conflict')
        self.assertEqual(editions([a, dict(a, notice_id='3')]), 'distinct_editions')
        self.assertEqual(editions([dict(a, notice_id=None)]), 'unverified')


if __name__ == '__main__':
    unittest.main()
