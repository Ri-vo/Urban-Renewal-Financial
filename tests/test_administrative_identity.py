from copy import deepcopy
import unittest
from services.data_adapter.service import read_json
from services.review_ui.administrative_identity import population, resolve, reconcile
from services.review_ui.legal_history import HUB_CURRENT


class IdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = [p for p in read_json(HUB_CURRENT)['pages'] if p['operation'] == 'housing_building']
        cls.parent = '1018100016747'

    def test_observed_population_and_exact_areas(self):
        result = population(self.pages, 'housing_building', self.parent)
        self.assertEqual(len(result['building_ids']), 29)
        self.assertEqual(result['totals']['archArea'], '6820.3287')
        self.assertEqual(result['totals']['totArea'], '147256.7401')
        self.assertEqual(result['totals']['vlRatEstmTotArea'], '90848.5408')
        links = resolve('530900000056X73', self.parent, '2025-134', [])
        item = reconcile(result, links, 'totArea', '147240.4031', 'official-notice')
        self.assertEqual(item['difference'], '16.3370')
        self.assertEqual(item['eligibility'], 'provisional')

    def test_partial_duplicate_and_parent_conflict(self):
        self.assertIsNone(population(self.pages[:1], 'housing_building', self.parent)['totals'])
        duplicated = deepcopy(self.pages)
        duplicated[1]['records'][0]['record_id'] = duplicated[0]['records'][0]['record_id']
        self.assertIsNone(population(duplicated, 'housing_building', self.parent)['totals'])
        self.assertEqual(population(self.pages, 'housing_building', 'other')['reason'], 'parent_not_found')

    def test_numeric_agreement_does_not_establish_version(self):
        data = population(self.pages, 'housing_building', self.parent)
        links = resolve('p', self.parent, 'n', [])
        result = reconcile(data, links, 'archArea', '6820.3287', 'notice')
        self.assertEqual(result['numeric'], 'agreement')
        self.assertEqual(result['eligibility'], 'provisional')
        self.assertEqual(links['approval_version'], 'unresolved')

    def test_explicit_links_and_conflicting_dates(self):
        base = dict(project_id='p', parent_id=self.parent, notice_id='n', verified=True,
                    source='authority', locator='page 4')
        edges = [dict(base, kind=kind, approval_date='2020-01-01')
                 for kind in ('project_approval', 'project_scope', 'approval_version')]
        relation = resolve('p', self.parent, 'n', edges)
        self.assertEqual(relation['scope'], 'unresolved')
        self.assertEqual(relation['approval_version'], 'unresolved')
        data = population(self.pages, 'housing_building', self.parent)
        self.assertEqual(reconcile(data, relation, 'totArea', '1', 'notice')['eligibility'],
                         'provisional')



if __name__ == '__main__':
    unittest.main()
