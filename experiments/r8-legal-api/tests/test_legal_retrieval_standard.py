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

    def test_same_edition_different_capture_hash(self):
        row = next(r for r in legal._fixture_rows() if r['law_id']=='L08' and r['article_id']=='119')
        recaptured = row | {'raw_response_sha256':'a'*64, 'coverage':'full_body_capture'}
        with patch.object(legal,'_fixture_rows',return_value=[row,recaptured]), \
             patch.object(legal,'_xml_rows',return_value=[]):
            result = self.query(['area_definition'])
            hits = [r for r in result['evidence'] if r['law_id']=='L08']
            self.assertEqual(len(hits),1)
            self.assertEqual(hits[0]['coverage'],'full_body_capture')
        with patch.object(legal,'_fixture_rows',return_value=[row,recaptured | {'text':'different'}]), \
             patch.object(legal,'_xml_rows',return_value=[]):
            result = self.query(['area_definition'])
            self.assertTrue(any(m.get('reason')=='conflicting_retained_article' for m in result['missing']))
            self.assertFalse(any(r['law_id']=='L08' for r in result['evidence']))

    def test_municipal_text_is_reference_only(self):
        source = dict(contract_version='ax-legal-municipal-text-1', law_id='L16',
            document_type='plan', jurisdiction='서울특별시', version_id='test-version',
            effective_date='2026-01-01', document_id='test-document', title='test plan',
            retrieved_at='2026-01-02', source_url='https://news.seoul.go.kr/example',
            format='pdf', raw_sha256='a'*64,
            segments=[dict(index=1,text=''),dict(index=2,text='용적률 완화')])
        rows, info = legal._municipal_rows('L16','test-version','2026-01-01',source,'b'*64)
        self.assertEqual(rows[0]['locator'],'PDF page 2')
        self.assertIsNone(rows[0]['text_xml'])
        self.assertEqual(rows[0]['status'],'reference_only')
        self.assertFalse(rows[0]['activation_enabled'])
        self.assertEqual(info['segments_with_text'],1)
        self.assertEqual(info['segments_total'],2)
        self.assertEqual(legal._manifest(rows,[info])[15]['full_text_status'],'retained_text_extract')

    def test_source_failure_distinct_from_empty(self):
        with patch.object(legal,'_fixture_rows',side_effect=ValueError('digest mismatch')), \
             patch.object(legal,'_xml_rows',side_effect=ValueError('digest mismatch')):
            result=self.query(['development_scale'])
        self.assertEqual(result['status'],'source_unavailable')
        self.assertEqual(result['source_state']['retained_fixture'],'unavailable_or_integrity_failure')


if __name__=='__main__':
    unittest.main()
