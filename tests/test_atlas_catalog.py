import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from services.review_ui import atlas_catalog as catalog


class CatalogTest(unittest.TestCase):
    def test_snapshot_pagination_and_provenance(self):
        pages = [catalog.search(f'page={page}&page_size=100') for page in range(1, 17)]
        records = [row for page in pages for row in page['records']]
        self.assertEqual(len(records), 1566)
        self.assertEqual(len({r['catalog_id'] for r in records}), 1566)
        self.assertTrue(all(r['pnu'] is None and r['geometry'] is None and r['coordinates'] is None and r['legal_verdict'] == 'needs_expert' for r in records))
        self.assertEqual(pages[0]['source']['sha256'], '0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6')
        self.assertEqual(sum(r['households'] is None for r in records), 68)
        self.assertEqual(sum(r['households'] == 0 for r in records), 364)
        self.assertEqual(sum(r['verification'] == 'confirmed_identity_only' for r in records), 7)
        self.assertEqual(sum(r['verification'] == 'ambiguous' for r in records), 4)
        names = [r['raw_fields']['구역명칭'] for r in records]
        self.assertLess(len(set(names)), len(records))

    def test_search_and_filters(self):
        from urllib.parse import urlencode
        row = catalog.search('page_size=1')['records'][0]['raw_fields']
        for key, value in [('q', row['구역명칭']), ('q', row['시군구']), ('province', row['시도']), ('city', row['시군구']), ('type', row['사업유형']), ('stage', row['현 사업추진단계'])]:
            result = catalog.search(urlencode({key: value}))
            self.assertGreater(result['total'], 0, key)
        self.assertEqual(catalog.search(urlencode({'q':'not-a-real-catalog-name'}))['state'], 'empty')

    def test_http_unavailable_is_explicit(self):
        from services.review_ui.server import Handler
        from types import SimpleNamespace
        handler = Handler.__new__(Handler)
        handler.server = SimpleNamespace()  # do_GET이 server의 인증 진입 설정을 읽는다
        handler.path = '/api/atlas/catalog'
        handler.check_origin = lambda: None
        handler.respond = lambda status, body: (status, body)
        # 파일 모드(DB 미설정)에서는 CSV로 대신 답하지 않고 명시적으로 자료 불가를 돌려준다(#247).
        with patch.dict('os.environ', {'URF_SOURCE_GEO_MODE': 'file'}):
            self.assertEqual(handler.do_GET(), (503, {'error': 'catalog_unavailable'}))
            handler.path = '/api/atlas/catalog?bad'
            self.assertEqual(handler.do_GET(), (503, {'error': 'catalog_unavailable'}))
        # PostgreSQL 모드의 DB 오류·잘못된 질의는 기존 계약대로 구분한다.
        with patch.dict('os.environ', {'URF_SOURCE_GEO_MODE': 'postgres'}):
            with patch('services.review_ui.source_geo_postgres.catalog', side_effect=ValueError('invalid_catalog_query')):
                self.assertEqual(handler.do_GET(), (400, {'error': 'invalid_catalog_query'}))
            handler.path = '/api/atlas/catalog'
            with patch('services.review_ui.source_geo_postgres.catalog', side_effect=OSError('db down')):
                self.assertEqual(handler.do_GET(), (503, {'error': 'catalog_unavailable'}))

    def test_stale_invalid_and_integrity(self):
        self.assertEqual(catalog.search('', today=date(2028, 1, 1))['state'], 'stale')
        for query in ['page=0', 'page_size=101', 'page=x', 'foo=x', 'q=a&q=b', 'bad']:
            with self.subTest(query=query), self.assertRaises(ValueError):
                catalog.search(query)
        read_bytes = Path.read_bytes

        def corrupt_catalog(path):
            raw = read_bytes(path)
            return raw + b'\n' if path == catalog.ROOT / 'raw/molit.csv' else raw

        with patch.object(Path, 'read_bytes', corrupt_catalog):
            with self.assertRaisesRegex(ValueError, 'integrity'):
                catalog.search('')
        self.assertEqual(len(catalog.search('page_size=1')['records']), 1)

    def test_reuses_parsed_snapshot_without_sharing_response_fields(self):
        catalog._parse_snapshot.cache_clear()
        with patch.object(catalog.R6, 'parse', wraps=catalog.R6.parse) as parse:
            first = catalog.search('page_size=1')['records'][0]
            original_fields = first['raw_fields'].copy()
            first['raw_fields'].clear()
            second = catalog.search('page_size=1')['records'][0]
            self.assertEqual(second['raw_fields'], original_fields)
            self.assertEqual(parse.call_count, 1)

    def test_stage_groups_normalization_and_multi_filter(self):
        from urllib.parse import urlencode
        base = catalog.search('include_filters=1&page_size=1')
        groups = base['filter_options'].get('stage_groups')
        self.assertIsInstance(groups, list)
        group_ids = [item['id'] for item in groups]
        group_labels = {item['id']: item['label'] for item in groups}
        self.assertIn('project_approval', group_ids)
        self.assertIn('under_construction', group_ids)
        self.assertIn('trustee_or_public', group_ids)
        self.assertEqual(group_labels.get('association'), '조합설립 단계')
        self.assertEqual(group_labels.get('project_approval'), '사업시행 단계')

        row = base['records'][0]['raw_fields']
        by_type = catalog.search(urlencode({'q': row['사업유형'], 'page_size': '1'}))
        self.assertGreater(by_type['total'], 0)
        combined_region = f"{row['시도'].strip()} {row['시군구'].strip()}".strip()
        by_region = catalog.search(urlencode({'q': combined_region, 'page_size': '1'}))
        self.assertGreater(by_region['total'], 0)

        self.assertEqual(catalog.normalize_stage_group('01 예정구역'), 'before_designation')
        self.assertEqual(catalog.normalize_stage_group('02 정비구역'), 'zone_designated')
        self.assertEqual(catalog.normalize_stage_group('조합설립인가'), 'association')
        self.assertEqual(catalog.normalize_stage_group('05 사업시행'), 'project_approval')
        self.assertEqual(catalog.normalize_stage_group('관리처분인가'), 'management_disposal')
        self.assertEqual(catalog.normalize_stage_group('07 착공'), 'under_construction')
        self.assertEqual(catalog.normalize_stage_group('준공인가'), 'completed')
        self.assertEqual(catalog.normalize_stage_group('신탁방식 사업시행자 지정'), 'trustee_or_public')
        self.assertEqual(catalog.normalize_stage_group('기타'), 'other')

        permit = catalog.search(urlencode({'stage_groups': 'project_approval', 'page_size': '100'}))
        construction = catalog.search(urlencode({'stage_groups': 'under_construction', 'page_size': '100'}))
        combined = catalog.search(urlencode({'stage_groups': 'project_approval,under_construction', 'page_size': '100'}))
        self.assertEqual(combined['total'], permit['total'] + construction['total'])
        for rec in combined['records']:
            raw = rec['raw_fields']
            self.assertIn(catalog.normalize_stage_group(raw['현 사업추진단계']), {'project_approval', 'under_construction'})

        with self.assertRaises(ValueError):
            catalog.search('stage_groups=not_a_group')

    def test_type_groups_and_household_display_vs_evidence(self):
        from urllib.parse import urlencode
        recon = catalog.search('type_groups=reconstruction&page_size=20')
        recon_apt = catalog.search(urlencode({'type': '3)재건축(공동주택)', 'page_size': '1'}))
        recon_det = catalog.search(urlencode({'type': '4)재건축(단독주택)', 'page_size': '1'}))
        self.assertEqual(recon['total'], recon_apt['total'] + recon_det['total'])
        self.assertGreater(recon['total'], 0)
        for rec in recon['records']:
            self.assertEqual(catalog.normalize_project_type_group(rec['raw_fields']['사업유형']), 'reconstruction')

        redev = catalog.search('type_groups=redevelopment&page_size=20')
        redev_h = catalog.search(urlencode({'type': '1)재개발(주택정비)', 'page_size': '1'}))
        redev_u = catalog.search(urlencode({'type': '2)재개발(도시정비)', 'page_size': '1'}))
        self.assertEqual(redev['total'], redev_h['total'] + redev_u['total'])
        self.assertGreater(redev['total'], 0)

        with self.assertRaises(ValueError):
            catalog.search('type_groups=not_a_type_group')

        # Raw zero households remain 0 in legacy display field while excluded from positive evidence eligibility.
        all_rows = [r for page in range(1, 17) for r in catalog.search(f'page={page}&page_size=100')['records']]
        zero_rows = [r for r in all_rows if r['households'] == 0]
        self.assertEqual(len(zero_rows), 364)
        self.assertTrue(all(r['household_evidence']['status'] == 'missing' and r['household_evidence']['value'] is None
                            for r in zero_rows))
        positive_only = catalog.search('min_households=0&page_size=100')
        self.assertEqual(positive_only['total'], 1566 - 68 - 364)
        self.assertTrue(all(r['household_evidence']['status'] == 'observed' and r['household_evidence']['value'] > 0
                            for r in positive_only['records']))

if __name__ == '__main__':
    unittest.main()
