"""Focused #426 regressions using the existing retained source material."""
import unittest
from unittest.mock import patch

from services.review_ui import legal_retrieval as legal


def source(province='서울특별시', project_type='재건축'):
    return {
        'source_version':'source-v1','snapshot_id':'snapshot-v1',
        'records':[{'site_id':'site-1','version':'site-v1'}],
        'project_review':{
            'catalog_id':'catalog:edition:1',
            'catalog_context':{'project_type':project_type},
            'basic_information':{'fields':{'시도':province}},
        },
    }


class LegalRetrievalTests(unittest.TestCase):
    def query(self, topics, *, day='2026-12-11', project=None, site='site-1'):
        with patch.object(legal,'database_mode',return_value=False):
            return legal.retrieve(project or source(),site_id=site,
                                  reference_date=day,review_topics=topics)

    def test_real_retained_sources_and_branch(self):
        result=self.query(['area_definition','development_scale'])
        self.assertEqual(result['status'],'partial')
        hits=[r for r in result['evidence'] if r['topic']=='area_definition' and r['law_id']=='L08']
        self.assertEqual([(r['article_id'],r['method']) for r in hits],[('119','direct')])
        self.assertIn('면적',hits[0]['text'])
        self.assertEqual(hits[0]['status'],'reference_only')
        self.assertIsNone(result['current_legal_threshold'])
        self.assertFalse(result['activation_enabled'])
        self.assertEqual(result['legal_outcome'],'needs_expert')
        self.assertEqual(len(result['manifest']),17)
        self.assertTrue(all(r['full_text_status']=='not_available' for r in result['manifest']))
        planning=[r for r in result['evidence'] if r['law_id']=='L02' and r['method']=='direct']
        self.assertTrue(planning)
        self.assertEqual({r['version_id'] for r in planning},{'288857'})

    def test_scope_and_future_edition(self):
        for project,site in ((source('경기도'),'site-1'),(source(project_type='도심 공공재개발'),'site-1'),
                             (source(),'other-site')):
            with patch.object(legal,'_fixture_rows') as load:
                result=self.query(['development_scale'],project=project,site=site)
                self.assertEqual(result['status'],'unsupported_scope')
                load.assert_not_called()
        result=self.query(['area_definition'],day='2026-01-01')
        self.assertFalse(result['evidence'])
        self.assertEqual(result['status'],'no_retained_match')

    def test_housing_mix_missing_and_fallback_not_exact(self):
        result=self.query(['housing_mix'])
        self.assertTrue(any(m['law_id']=='L13' for m in result['missing']))
        self.assertTrue(any(m.get('article_ids')==['10'] for m in result['missing']))
        self.assertTrue(all(r['article_id']!='10' for r in result['evidence'] if r['law_id']=='L04'))
        self.assertTrue(all(r['method']=='bm25_reference_candidate' for r in result['evidence']))
        self.assertIsNone(result['current_legal_threshold'])

    def test_source_failure_distinct_from_empty(self):
        with patch.object(legal,'_fixture_rows',side_effect=ValueError('digest mismatch')), \
             patch.object(legal,'_xml_rows',side_effect=ValueError('digest mismatch')):
            result=self.query(['development_scale'])
        self.assertEqual(result['status'],'source_unavailable')
        self.assertEqual(result['source_state']['retained_fixture'],'unavailable_or_integrity_failure')


if __name__=='__main__':
    unittest.main()
