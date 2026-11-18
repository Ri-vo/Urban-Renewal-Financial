import hashlib
import json
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import Mock, patch

from services.data_adapter.designated import HERE, collect, law_rows, pf_row
from services.data_adapter.service import DataService

FIXTURES = Path('experiments/r8-legal-api/fixtures')
NOTICE = {'house_manage_no': '001', 'pblanc_no': '002'}


class DesignatedTests(unittest.TestCase):
    def test_recorded_sources(self):
        for capture, target, doc, version, day, area, articles in [
            ('seoul', 'ordin', '2000719', '2149501', '2026-07-13', '서울특별시', ['004400', '004800']),
            ('planning_decree', 'eflaw', '009419', '288857', '2026-09-18', '대한민국', ['84', '85']),
        ]:
            with self.subTest(capture=capture):
                stem = capture + '_a_body'
                meta = json.loads((FIXTURES / (stem + '.provenance.json')).read_text())
                raw = (FIXTURES / (stem + '.xml')).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), meta['excerpt_sha256'])
                spec = dict(target=target, document_id=doc, version_id=version,
                            effective_date=day, jurisdiction=area, articles=articles)
                observed = datetime.fromisoformat(meta['retrieved_at'])
                rows = law_rows(raw, spec, observed)
                self.assertEqual([row[:4] for row in rows],
                                 [(doc, version, a, date.fromisoformat(day)) for a in articles])
                for row in rows:
                    self.assertTrue('조문내용' in row[4] or '조내용' in row[4])
                    self.assertEqual(row[-2:], (observed, 'observed'))
                for change in [dict(document_id='wrong'), dict(effective_date='2000-01-01'),
                               dict(articles=['missing'])]:
                    with self.assertRaises(ValueError):
                        law_rows(raw, {**spec, **change}, observed)

    def test_pf_missing_and_identity(self):
        payload = {'matchCount': 1, 'data': [{'HOUSE_MANAGE_NO': '001', 'PBLANC_NO': '002'}]}
        self.assertEqual(pf_row(payload, NOTICE, None)[:5], ('001', '002', None, None, None))
        with self.assertRaises(ValueError):
            pf_row(payload, {**NOTICE, 'pblanc_no': '009'}, None)
        with self.assertRaises(ValueError):
            pf_row({**payload, 'matchCount': 2}, NOTICE, None)

    @patch.dict('os.environ', DATA_GO_SERVICE_KEY='test')
    @patch('services.data_adapter.designated.requests.get')
    def test_pf_filtered_request(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {'matchCount': 1, 'data': [
            {'HOUSE_MANAGE_NO': '001', 'PBLANC_NO': '002', 'RCRIT_PBLANC_DE': '2026-10-01'}]}
        self.assertEqual(collect('pf', NOTICE)[0][4], date(2026, 10, 1))
        self.assertEqual(get.call_args.kwargs['params']['cond[PBLANC_NO::EQ]'], '002')

    @patch.dict('os.environ', {'law_open_api': 'fake-law', 'data_go_api': 'fake-pf'}, clear=True)
    @patch('services.data_adapter.designated.requests.get')
    def test_team_key_names(self, get):
        targets = json.loads((HERE / 'designated_targets.json').read_text())
        get.return_value.status_code = 200
        get.return_value.content = (FIXTURES / 'seoul_a_body.xml').read_bytes()
        collect('law', targets['law'][0])
        self.assertEqual(get.call_args.kwargs['params']['OC'], 'fake-law')
        get.return_value.json.return_value = {'matchCount': 1, 'data': [
            {'HOUSE_MANAGE_NO': '001', 'PBLANC_NO': '002'}]}
        collect('pf', NOTICE)
        self.assertEqual(get.call_args.kwargs['params']['serviceKey'], 'fake-pf')

    def test_backend_key_binding_and_empty(self):
        conn = Mock()
        conn.execute.return_value.fetchone.return_value = None
        self.assertIsNone(DataService().designated_record(conn, 'pf', ['001', '002']))
        self.assertEqual(conn.execute.call_args.args[1], ['001', '002'])
        with self.assertRaises(ValueError):
            DataService().designated_record(conn, 'law', ['missing'])

    def test_designated_sample_keys(self):
        targets = json.loads((HERE / 'designated_targets.json').read_text())
        self.assertEqual(len(targets['law']), 1)
        spec = targets['law'][0]
        raw = (FIXTURES / 'seoul_a_body.xml').read_bytes()
        rows = law_rows(raw, spec, '2026-11-06T15:43:45+00:00')
        self.assertEqual([r[:3] for r in rows], [('2000719', '2149501', '004400')])
        self.assertEqual(targets['pf'], [
            {'house_manage_no': '2022000846', 'pblanc_no': '2022000846'}])
