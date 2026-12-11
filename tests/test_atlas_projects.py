from types import SimpleNamespace
from contextlib import contextmanager
from unittest.mock import patch

from domain.site_parcel_membership import Fact
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.atlas_projects import anchors, catalog_address, project_locations, query, unique_bindings
from services.source_geo.redevelopment_seed import CATALOG_EDITION
from services.source_geo.edition_refs import EditionRef

PARCEL_REFS = {'11': EditionRef('parcel', '11', 'AL_D002_11_20261108')}


def evidence(site_id, pnu, *, identity='success', overlap='success', schedule='untested', legacy=False):
    return SimpleNamespace(site_id=site_id, pnu=pnu, pnu_identity=Fact(identity, 'fixture'),
                           reference_overlap=Fact(overlap, 'fixture'),
                           official_schedule=Fact(schedule, 'fixture'), legacy_candidate=legacy, source_version='r8:fixture', provenance=())


def test_markers_require_exact_catalog_identity_and_usable_parcel_evidence():
    guwol = CATALOG_EDITION + ':1481'
    gocheok = evidence('seoul:OA-22856:1081', '1153010600101480001', overlap='untested', legacy=True)
    rows = [
        gocheok, gocheok,
        evidence(guwol, '2820010100100010001', overlap='failure', schedule='success'),
        evidence(guwol, '2820010100100020001', identity='failure'),
        evidence(guwol, '2820010100100030001', overlap='failure'),
        evidence('other-edition:1481', '2820010100100040001'),
    ]
    bindings = {'seoul:OA-22856:1081': CATALOG_EDITION + ':806'}
    assert anchors(SimpleNamespace(evidence=lambda: rows), CATALOG_EDITION, bindings) == [
        (806, '1153010600101480001'), (1481, '2820010100100010001'),
    ]


def test_ambiguous_reviewed_identity_is_not_selected():
    assert unique_bindings([('site-a', 'catalog-a'), ('site-a', 'catalog-b'),
                            ('site-b', 'catalog-c'), ('site-c', 'catalog-c'),
                            ('site-d', 'catalog-d')]) == {'site-d': 'catalog-d'}


def test_project_markers_use_reviewed_database_binding_and_catalog_snapshot():
    pnu = '1153010600101480001'
    site = 'seoul:OA-22856:1081'
    catalog_id = CATALOG_EDITION + ':806'
    class Db:
        def execute(self, sql, args=()):
            if 'site_identity_links' in sql:
                rows = [(site, catalog_id)]
            elif 'catalog.redevelopment_projects' in sql:
                rows = [(806, {'시도': '서울특별시', '시군구': '구로구', '구역명칭': '고척제4'})]
            elif 'geo.parcels' in sql:
                assert list(args[0]) == [806]
                assert list(args[1]) == [pnu]
                assert list(args[2]) == ['AL_D002_11_20261108']
                rows = [(806, args[2][0], pnu, '{"type":"Point","coordinates":[126.85,37.5]}')]
            else:
                rows = []
            return SimpleNamespace(fetchall=lambda: rows)
    @contextmanager
    def connection():
        yield Db()
    repository = SimpleNamespace(mode='recorded', evidence=lambda: [evidence(site, pnu, legacy=True)])
    digest = CATALOG_EDITION.rsplit(':', 1)[1]
    source = {'sha256': digest}
    record = {'source_row': 806, 'catalog_id': catalog_id}
    with patch('services.review_ui.atlas_projects.database_mode', return_value=True), \
            patch('services.review_ui.atlas_projects.recorded_membership', return_value=SimpleNamespace(repository=repository)), \
            patch('services.review_ui.atlas_projects.connection', connection), \
            patch('services.review_ui.atlas_projects.parcel_refs', return_value=PARCEL_REFS), \
            patch('services.review_ui.atlas_projects.catalog_snapshot', return_value=([{'file': 'seoul.xlsx'}], source, CATALOG_EDITION, {})), \
            patch('services.review_ui.atlas_projects.address_projection', return_value={}), \
            patch('services.review_ui.atlas_projects.catalog_record', return_value=record):
        result = query()
    assert result['projects'][0]['site_id'] == site
    assert result['projects'][0]['position'] == [126.85, 37.5]
    assert result['projects'][0]['location']['kind'] == 'reference'


def test_file_mode_reports_unavailable_without_loading_illustrative_locations():
    with patch('services.review_ui.atlas_projects.database_mode', return_value=False):
        assert query() == {'state': 'unavailable', 'projects': [], 'boundaries': []}


def test_lot_name_requires_explicit_lot_expression():
    def address(name):
        return catalog_address({'시도': '서울특별시', '시군구': '종로구', '구역명칭': name})
    assert address('종로1가45번지일대') == '서울특별시 종로구 종로1가 45'
    assert address('종로1가4구역') is None
    assert address('산지동 산 1-2 일원') == '서울특별시 종로구 산지동 산1-2'


def test_address_markers_survive_missing_r8_and_skip_ambiguous_parcels():
    edition = 'AL_D002_11_20261108'
    pnu = '1111010100100010000'
    point = '{"type":"Point","coordinates":[126.85,37.5]}'
    class Db:
        def execute(self, sql, params=()):
            if 'site_identity_links' in sql:
                return SimpleNamespace(fetchall=lambda: [])
            assert 'reverse(address)' in sql and 'LIMIT 2' in sql
            assert params[0] == [806, 807]
            return SimpleNamespace(fetchall=lambda: [
                (806, edition, pnu, point),
                (807, edition, pnu, point),
                (807, edition, '1111010100100010001', point),
            ])
    address = '서울특별시 종로구 수송동 1'
    projection = {806: [address, '1', 'sheet', 1], 807: [address, '2', 'sheet', 2]}
    rows = [(806, {'시도': '서울특별시'}), (807, {'시도': '서울특별시'})]
    workbook = {'sha256': 'a'*64, 'url': 'https://example.com', 'reference_date': '2026-06-30'}
    with patch('services.review_ui.atlas_projects.address_projection', return_value=projection), \
            patch('services.review_ui.atlas_projects.parcel_refs', return_value=PARCEL_REFS):
        points, bindings, linked = project_locations(Db(), rows, {}, workbook, CATALOG_EDITION, None)
    assert set(points) == {806}
    assert points[806][1]['kind'] == 'representative'
    assert points[806][1]['parcel_edition'] == edition
    assert not bindings and not linked


def test_unified_catalog_merges_sources_deduplicates_active_aliases_and_searches_both_names():
    from services.review_ui.source_geo_postgres import catalog

    nat_sha = '1' * 64
    reg_sha = '2' * 64
    nat_edition = f'molit:15160169:{nat_sha}'
    reg_edition = f'urf:regional-catalog:{reg_sha}'
    old_nat_edition = f'molit:15160169:{"9" * 64}'

    nat_source = {
        'file': 'molit.csv', 'url': 'https://example.com/molit.csv', 'sha256': nat_sha,
        'reference_date': '2026-06-30', 'retrieved_at': '2026-07-01T00:00:00Z',
        'encoding': 'utf-8', 'record_count': 2,
    }
    reg_source = {
        'file': 'regional.jsonl', 'url': None, 'sha256': reg_sha,
        'reference_date': None, 'retrieved_at': None,
        'encoding': 'utf-8', 'edition_id': reg_edition, 'source_id': 'urf:regional-catalog',
        'record_count': 3,
        'aliases': {
            '2': {'status': 'confirmed_identity_only', 'catalog_id': f'{nat_edition}:2', 'evidence': {}},
            # Historical edition alias must NOT be excluded when active national edition changed.
            '3': {'status': 'confirmed_identity_only', 'catalog_id': f'{old_nat_edition}:99', 'evidence': {}},
        },
    }
    nat_rows = {
        2: {'시도': '서울특별시', '시군구': '구로구', '구역명칭': '전국고척4', '현 사업추진단계': '시행인가', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': '100'},
        3: {'시도': '부산광역시', '시군구': '해운대구', '구역명칭': '전국전용', '현 사업추진단계': '조합설립', '사업유형': '재건축', '사업시행자': '', '공급 예정 세대수': '-'},
    }
    reg_rows = {
        2: {'시도': '서울특별시', '시군구': '구로구', '구역명칭': '지역고척별칭', '현 사업추진단계': '시행인가', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': ''},
        3: {'시도': '광주광역시', '시군구': '동구', '구역명칭': '구판별칭유지', '현 사업추진단계': '추진위', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': ''},
        4: {'시도': '전라남도', '시군구': '순천시', '구역명칭': '지역전용', '현 사업추진단계': '정비구역', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': ''},
    }
    reg_payloads = {
        f'regional:{row}': {
            'record_id': f'reg-{row}',
            'source': {'source_name': 'test', 'edition': 'ed1', 'source_url': None, 'source_record': str(row), 'reference_date': '2026-06-30'},
            'address': {'raw': '광주', 'normalized_lot': None, 'location': {'status': 'unlocated', 'location': None}},
        }
        for row in reg_rows
    }

    class FakeDb:
        def execute(self, sql, args=()):
            if 'SET TRANSACTION' in sql:
                return SimpleNamespace(fetchall=lambda: [])
            if 'SELECT source_row FROM catalog.redevelopment_projects' in sql:
                return SimpleNamespace(fetchall=lambda: [(r,) for r in args[1] if r in nat_rows])
            if 'SELECT count(*)' in sql:
                has_q = 'strpos' in sql
                excluded = set(args[2])
                q_str = args[3].lower() if has_q else None
                cnt = 0
                for r, raw in nat_rows.items():
                    if not q_str or q_str in raw['구역명칭'].lower() or (r == 2 and q_str in reg_rows[2]['구역명칭'].lower()):
                        cnt += 1
                for r, raw in reg_rows.items():
                    if r not in excluded and (not q_str or q_str in raw['구역명칭'].lower()):
                        cnt += 1
                return SimpleNamespace(fetchone=lambda: (cnt,))
            if 'SELECT p.snapshot_id, p.source_row, p.attributes' in sql:
                has_q = 'strpos' in sql
                excluded = set(args[2])
                q_str = args[3].lower() if has_q else None
                limit, offset = args[-2], args[-1]
                out = []
                for r, raw in sorted(nat_rows.items()):
                    if not q_str or q_str in raw['구역명칭'].lower() or (r == 2 and q_str in reg_rows[2]['구역명칭'].lower()):
                        out.append((nat_edition, r, raw))
                for r, raw in sorted(reg_rows.items()):
                    if r not in excluded and (not q_str or q_str in raw['구역명칭'].lower()):
                        out.append((reg_edition, r, raw))
                if 'ORDER BY CASE WHEN' in sql:
                    located = set(zip(args[-4], args[-3]))
                    out.sort(key=lambda item: ((item[0], item[1]) not in located, item[1], item[0]))
                return SimpleNamespace(fetchall=lambda: out[offset:offset + limit])
            if 'evidence.source_records' in sql:
                return SimpleNamespace(fetchall=lambda: [(k, reg_payloads[k]) for k in args[1]])
            raise AssertionError(f'Unexpected SQL: {sql}')

    @contextmanager
    def fake_conn():
        yield FakeDb()

    def fake_snapshot(db, *, selection=None, regional=False):
        if regional:
            return [], reg_source, reg_edition, {}
        return [], nat_source, nat_edition, {}

    with patch('services.review_ui.source_geo_postgres.connection', fake_conn), \
            patch('services.review_ui.source_geo_postgres.catalog_snapshot', fake_snapshot):
        res_all = catalog('page=1&page_size=2')
        assert res_all['total'] == 4  # 2 national + 2 non-excluded regional (row 2 excluded, row 3 preserved!)
        assert res_all['editions'] == [nat_edition, reg_edition]
        assert len(res_all['sources']) == 2
        assert [r['catalog_id'] for r in res_all['records']] == [f'{nat_edition}:2', f'{nat_edition}:3']
        assert res_all['records'][0]['regional_catalog_id'] == f'{reg_edition}:2'

        # Page 2 with pinned edition combination returns the remaining 2 regional records.
        res_p2 = catalog(f'page=2&page_size=2&edition={nat_edition},{reg_edition}')
        assert [r['catalog_id'] for r in res_p2['records']] == [f'{reg_edition}:3', f'{reg_edition}:4']

        # Location priority must be applied across both editions before LIMIT/OFFSET.
        located = {f'{nat_edition}:2', f'{reg_edition}:4'}
        with patch('services.review_ui.atlas_projects.located_catalog_ids', return_value=(located, True)) as locations:
            first = catalog('location_priority=1&page_size=2')
            assert locations.call_count == 1
            second = catalog(f'location_priority=1&page=2&page_size=2&edition={nat_edition},{reg_edition}')
            assert [r['catalog_id'] for r in first['records']] == [f'{nat_edition}:2', f'{reg_edition}:4']
            assert [r['location_state'] for r in first['records']] == ['located', 'located']
            assert [r['catalog_id'] for r in second['records']] == [f'{nat_edition}:3', f'{reg_edition}:3']
            assert [r['location_state'] for r in second['records']] == ['unlocated', 'unlocated']
            filtered = catalog('location_priority=1&q=지역고척별칭')
            assert [r['catalog_id'] for r in filtered['records']] == [f'{nat_edition}:2']
            where, args = locations.call_args.kwargs['candidate_filter']
            assert 'EXISTS' in where and '지역고척별칭' in args
        with patch('services.review_ui.atlas_projects.located_catalog_ids', return_value=(located, False)):
            partial = catalog('location_priority=1&page=2&page_size=2')
            assert [r['location_state'] for r in partial['records']] == ['unknown', 'unknown']

        # Search by regional alias name returns canonical national record once.
        res_reg_name = catalog('q=지역고척별칭')
        assert res_reg_name['total'] == 1
        assert res_reg_name['records'][0]['catalog_id'] == f'{nat_edition}:2'
        assert res_reg_name['records'][0]['regional_catalog_id'] == f'{reg_edition}:2'

        # Search by national name also returns canonical national record once.
        res_nat_name = catalog('q=전국고척4')
        assert res_nat_name['total'] == 1
        assert res_nat_name['records'][0]['catalog_id'] == f'{nat_edition}:2'


def test_unified_map_preserves_national_location_and_falls_back_to_regional_keeping_site_id():
    nat_sha = '1' * 64
    reg_sha = '2' * 64
    nat_edition = f'molit:15160169:{nat_sha}'
    reg_edition = f'urf:regional-catalog:{reg_sha}'

    nat_source = {'file': 'molit.csv', 'url': 'https://example.com/molit.csv', 'sha256': nat_sha,
                  'reference_date': '2026-06-30', 'retrieved_at': '2026-07-01T00:00:00Z', 'encoding': 'utf-8', 'record_count': 2}
    reg_source = {'file': 'regional.jsonl', 'url': None, 'sha256': reg_sha,
                  'reference_date': None, 'retrieved_at': None, 'encoding': 'utf-8',
                  'edition_id': reg_edition, 'source_id': 'urf:regional-catalog', 'record_count': 2,
                  'aliases': {
                      '2': {'status': 'confirmed_identity_only', 'catalog_id': f'{nat_edition}:2', 'evidence': {}},
                      '3': {'status': 'confirmed_identity_only', 'catalog_id': f'{nat_edition}:3', 'evidence': {}},
                  }}
    nat_rows = [(2, {'시도': '서울특별시', '시군구': '구로구', '구역명칭': '국가지점있음', '현 사업추진단계': '시행', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': '1'}),
                (3, {'시도': '서울특별시', '시군구': '구로구', '구역명칭': '국가지점없음', '현 사업추진단계': '시행', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': '1'})]
    reg_rows = [
        (2, {'시도': '서울특별시', '시군구': '구로구', '구역명칭': '지역2'}, {
            'record_id': 'r2', 'source': {'source_name': 's', 'edition': 'e', 'source_url': None, 'source_record': '2', 'reference_date': '2026-06-30'},
            'address': {'raw': 'addr2', 'normalized_lot': None, 'location': {'status': 'confirmed_representative', 'location': {'pnu': '1153010600101480002', 'point': [126.9, 37.6]}}},
        }),
        (3, {'시도': '서울특별시', '시군구': '구로구', '구역명칭': '지역3'}, {
            'record_id': 'r3', 'source': {'source_name': 's', 'edition': 'e', 'source_url': None, 'source_record': '3', 'reference_date': '2026-06-30'},
            'address': {'raw': 'addr3', 'normalized_lot': None, 'location': {'status': 'confirmed_representative', 'location': {'pnu': '1153010600101480003', 'point': [126.86, 37.51]}}},
        }),
    ]

    class FakeDb:
        def execute(self, sql, args=()):
            if 'SET TRANSACTION' in sql:
                return SimpleNamespace(fetchall=lambda: [])
            if 'ORDER BY source_row' in sql:
                return SimpleNamespace(fetchall=lambda: nat_rows)
            if 'SELECT source_row FROM catalog.redevelopment_projects' in sql:
                return SimpleNamespace(fetchall=lambda: [(2,), (3,)])
            if 'evidence.source_records' in sql:
                return SimpleNamespace(fetchall=lambda: reg_rows)
            return SimpleNamespace(fetchall=lambda: [])

    @contextmanager
    def fake_conn():
        yield FakeDb()

    def fake_snapshot(db, *, selection=None, regional=False):
        if regional:
            return [], reg_source, reg_edition, {}
        return [{'file': 'seoul.xlsx'}], nat_source, nat_edition, {}

    nat_points = {2: ('{"type":"Point","coordinates":[126.85,37.5]}', {
        'kind': 'reference', 'basis': 'recorded_parcel', 'pnu': '1153010600101480001',
        'parcel_edition': 'AL_D002_11_20261108', 'source_edition': 'r8:fixture',
        'source_url': None, 'source_record': 'site-2', 'reference_date': None, 'address': None,
    })}
    bindings = {'site-2': f'{nat_edition}:2', 'site-3': f'{nat_edition}:3'}

    with patch('services.review_ui.atlas_projects.database_mode', return_value=True), \
            patch('services.review_ui.atlas_projects.recorded_membership', side_effect=InventoryUnavailable('no_r8')), \
            patch('services.review_ui.atlas_projects.connection', fake_conn), \
            patch('services.review_ui.atlas_projects.catalog_snapshot', fake_snapshot), \
            patch('services.review_ui.atlas_projects.project_locations', return_value=(nat_points, bindings, [])), \
            patch('services.review_ui.atlas_projects.boundaries', return_value=[]):
        res = query()

    assert res['catalog_editions'] == [nat_edition, reg_edition]
    by_id = {item['record']['catalog_id']: item for item in res['projects']}
    assert set(by_id) == {f'{nat_edition}:2', f'{nat_edition}:3'}
    # Row 2 keeps national reference location + site_id + regional_catalog_id
    assert by_id[f'{nat_edition}:2']['location']['basis'] == 'recorded_parcel'
    assert by_id[f'{nat_edition}:2']['site_id'] == 'site-2'
    assert by_id[f'{nat_edition}:2']['record']['regional_catalog_id'] == f'{reg_edition}:2'
    # Row 3 falls back to regional representative location while preserving site_id and canonical ID
    assert by_id[f'{nat_edition}:3']['location']['basis'] == 'regional_representative_parcel'
    assert by_id[f'{nat_edition}:3']['site_id'] == 'site-3'
    assert by_id[f'{nat_edition}:3']['record']['regional_catalog_id'] == f'{reg_edition}:3'


def test_many_to_one_aliases_preserve_all_regional_ids_and_search_without_duplicates():
    from services.review_ui.source_geo_postgres import catalog

    nat_sha = '3' * 64
    reg_sha = '4' * 64
    nat_edition = f'molit:15160169:{nat_sha}'
    reg_edition = f'urf:regional-catalog:{reg_sha}'

    nat_source = {
        'file': 'molit.csv', 'url': 'https://example.com/molit.csv', 'sha256': nat_sha,
        'reference_date': '2026-06-30', 'retrieved_at': '2026-07-01T00:00:00Z',
        'encoding': 'utf-8', 'record_count': 1,
    }
    reg_source = {
        'file': 'regional.jsonl', 'url': None, 'sha256': reg_sha,
        'reference_date': None, 'retrieved_at': None,
        'encoding': 'utf-8', 'edition_id': reg_edition, 'source_id': 'urf:regional-catalog',
        'record_count': 2,
        'aliases': {
            '2': {'status': 'confirmed_identity_only', 'catalog_id': f'{nat_edition}:2', 'evidence': {}},
            '3': {'status': 'confirmed_identity_only', 'catalog_id': f'{nat_edition}:2', 'evidence': {}},
        },
    }
    nat_rows = {2: {'시도': '서울특별시', '시군구': '중구', '구역명칭': '신당제10', '현 사업추진단계': '시행', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': '10'}}
    reg_rows = {
        2: {'시도': '서울특별시', '시군구': '중구', '구역명칭': '신당10별칭A', '현 사업추진단계': '시행', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': ''},
        3: {'시도': '서울특별시', '시군구': '중구', '구역명칭': '신당10별칭B', '현 사업추진단계': '시행', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': ''},
    }

    class FakeDb:
        def execute(self, sql, args=()):
            if 'SET TRANSACTION' in sql:
                return SimpleNamespace(fetchall=lambda: [])
            if 'SELECT source_row FROM catalog.redevelopment_projects' in sql:
                return SimpleNamespace(fetchall=lambda: [(r,) for r in args[1] if r in nat_rows])
            if 'SELECT count(*)' in sql:
                excluded = set(args[2])
                q_str = args[3].lower() if 'EXISTS' in sql else None
                cnt = 0
                for r, raw in nat_rows.items():
                    if not q_str or q_str in raw['구역명칭'].lower() or any(q_str in reg_rows[rr]['구역명칭'].lower() for rr in reg_rows):
                        cnt += 1
                for r, raw in reg_rows.items():
                    if r not in excluded:
                        cnt += 1
                return SimpleNamespace(fetchone=lambda: (cnt,))
            if 'SELECT p.snapshot_id, p.source_row, p.attributes' in sql:
                return SimpleNamespace(fetchall=lambda: [(nat_edition, 2, nat_rows[2])])
            raise AssertionError(f'Unexpected SQL: {sql}')

    @contextmanager
    def fake_conn():
        yield FakeDb()

    def fake_snapshot(db, *, selection=None, regional=False):
        return ([], reg_source, reg_edition, {}) if regional else ([], nat_source, nat_edition, {})

    with patch('services.review_ui.source_geo_postgres.connection', fake_conn), \
            patch('services.review_ui.source_geo_postgres.catalog_snapshot', fake_snapshot):
        res = catalog('q=신당10별칭B')
        assert res['total'] == 1
        assert len(res['records']) == 1
        assert res['records'][0]['catalog_id'] == f'{nat_edition}:2'
        assert res['records'][0]['regional_catalog_id'] == f'{reg_edition}:2'
        assert res['records'][0]['regional_catalog_ids'] == [f'{reg_edition}:2', f'{reg_edition}:3']


def test_many_to_one_skips_unlocated_first_alias_and_selects_subsequent_valid_location():
    nat_sha = '5' * 64
    reg_sha = '6' * 64
    nat_edition = f'molit:15160169:{nat_sha}'
    reg_edition = f'urf:regional-catalog:{reg_sha}'

    nat_source = {'file': 'molit.csv', 'url': 'https://example.com/molit.csv', 'sha256': nat_sha,
                  'reference_date': '2026-06-30', 'retrieved_at': '2026-07-01T00:00:00Z', 'encoding': 'utf-8', 'record_count': 1}
    reg_source = {'file': 'regional.jsonl', 'url': None, 'sha256': reg_sha,
                  'reference_date': None, 'retrieved_at': None, 'encoding': 'utf-8',
                  'edition_id': reg_edition, 'source_id': 'urf:regional-catalog', 'record_count': 2,
                  'aliases': {
                      '2': {'status': 'confirmed_identity_only', 'catalog_id': f'{nat_edition}:2', 'evidence': {}},
                      '3': {'status': 'confirmed_identity_only', 'catalog_id': f'{nat_edition}:2', 'evidence': {}},
                  }}
    nat_rows = [(2, {'시도': '서울특별시', '시군구': '중구', '구역명칭': '신당제10', '현 사업추진단계': '시행', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': '10'})]
    reg_rows = [
        (2, {'시도': '서울특별시', '시군구': '중구', '구역명칭': '신당10무위치'}, {
            'record_id': 'r2', 'source': {'source_name': 's', 'edition': 'e', 'source_url': None, 'source_record': '2', 'reference_date': '2026-06-30'},
            'address': {'raw': 'addr2', 'normalized_lot': None, 'location': {'status': 'unlocated', 'location': None}},
        }),
        (3, {'시도': '서울특별시', '시군구': '중구', '구역명칭': '신당10유위치'}, {
            'record_id': 'r3', 'source': {'source_name': 's', 'edition': 'e', 'source_url': None, 'source_record': '3', 'reference_date': '2026-06-30'},
            'address': {'raw': 'addr3', 'normalized_lot': None, 'location': {'status': 'confirmed_representative', 'location': {'pnu': '1114010100100010000', 'point': [127.01, 37.56]}}},
        }),
    ]

    class FakeDb:
        def execute(self, sql, args=()):
            if 'SET TRANSACTION' in sql:
                return SimpleNamespace(fetchall=lambda: [])
            if 'ORDER BY source_row' in sql:
                return SimpleNamespace(fetchall=lambda: nat_rows)
            if 'SELECT source_row FROM catalog.redevelopment_projects' in sql:
                return SimpleNamespace(fetchall=lambda: [(2,)])
            if 'evidence.source_records' in sql:
                return SimpleNamespace(fetchall=lambda: reg_rows)
            return SimpleNamespace(fetchall=lambda: [])

    @contextmanager
    def fake_conn():
        yield FakeDb()

    def fake_snapshot(db, *, selection=None, regional=False):
        return ([], reg_source, reg_edition, {}) if regional else ([{'file': 'seoul.xlsx'}], nat_source, nat_edition, {})

    bindings = {'site-nat-2': f'{nat_edition}:2'}
    with patch('services.review_ui.atlas_projects.database_mode', return_value=True), \
            patch('services.review_ui.atlas_projects.recorded_membership', side_effect=InventoryUnavailable('no_r8')), \
            patch('services.review_ui.atlas_projects.connection', fake_conn), \
            patch('services.review_ui.atlas_projects.catalog_snapshot', fake_snapshot), \
            patch('services.review_ui.atlas_projects.project_locations', return_value=({}, bindings, [])), \
            patch('services.review_ui.atlas_projects.boundaries', return_value=[]):
        res = query()

    assert len(res['projects']) == 1
    proj = res['projects'][0]
    assert proj['record']['catalog_id'] == f'{nat_edition}:2'
    assert proj['record']['regional_catalog_ids'] == [f'{reg_edition}:2', f'{reg_edition}:3']
    assert proj['site_id'] == 'site-nat-2'
    assert proj['location']['pnu'] == '1114010100100010000'
    assert proj['location']['source_record'] == '3'


def test_catalog_location_review_filters_and_check_ids_membership():
    from services.review_ui.source_geo_postgres import catalog

    nat_sha = '7' * 64
    nat_edition = f'molit:15160169:{nat_sha}'
    nat_source = {'file': 'molit.csv', 'url': 'https://example.com/molit.csv', 'sha256': nat_sha,
                  'reference_date': '2026-06-30', 'retrieved_at': '2026-07-01T00:00:00Z', 'encoding': 'utf-8', 'record_count': 2}
    nat_rows = {
        2: {'시도': '서울특별시', '시군구': '구로구', '구역명칭': '고척4', '현 사업추진단계': '시행', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': '10'},
        3: {'시도': '서울특별시', '시군구': '종로구', '구역명칭': '종로1', '현 사업추진단계': '추진', '사업유형': '재개발', '사업시행자': '', '공급 예정 세대수': '20'},
    }
    located_set = {f'{nat_edition}:2'}

    class FakeDb:
        def execute(self, sql, args=()):
            if 'SET TRANSACTION' in sql:
                return SimpleNamespace(fetchall=lambda: [])
            # Determine matching rows based on location/review predicates in SQL
            matched = sorted(nat_rows)
            if 'NOT ((p.snapshot_id,p.source_row) IN' in sql:
                if f'{nat_edition}:2' in located_set and 'FALSE' not in sql:
                    excluded = {row for snap, row in zip(args[1], args[2]) if snap == nat_edition}
                    matched = [r for r in matched if r not in excluded]
            elif '(p.snapshot_id,p.source_row) IN' in sql:
                allowed = {row for snap, row in zip(args[1], args[2]) if snap == nat_edition}
                matched = [r for r in matched if r in allowed]
            if ' AND FALSE' in sql:
                matched = []
            if 'SELECT count(*)' in sql:
                return SimpleNamespace(fetchone=lambda: (len(matched),))
            if 'SELECT p.snapshot_id,p.source_row FROM catalog.redevelopment_projects' in sql:
                return SimpleNamespace(fetchall=lambda: [(nat_edition, r) for r in matched])
            if 'SELECT p.snapshot_id, p.source_row, p.attributes' in sql:
                if 'p.snapshot_id,p.source_row) IN' in sql:
                    assert 'ORDER BY CASE WHEN' not in sql
                return SimpleNamespace(fetchall=lambda: [(nat_edition, r, nat_rows[r]) for r in matched])
            raise AssertionError(f'Unexpected SQL: {sql}')

    @contextmanager
    def fake_conn():
        yield FakeDb()

    def fake_snapshot(db, *, selection=None, regional=False):
        if regional:
            raise InventoryUnavailable('no_reg')
        return [], nat_source, nat_edition, {}

    with patch('services.review_ui.source_geo_postgres.connection', fake_conn), \
            patch('services.review_ui.source_geo_postgres.catalog_snapshot', fake_snapshot), \
            patch('services.review_ui.atlas_projects.located_catalog_ids', return_value=(located_set, True)):
        r_loc = catalog(f'location_priority=1&location=located&check_ids={nat_edition}:2,{nat_edition}:3')
        assert r_loc['total'] == 1
        assert [r['catalog_id'] for r in r_loc['records']] == [f'{nat_edition}:2']
        assert r_loc['records'][0]['location_state'] == 'located'
        assert r_loc['matched_check_ids'] == [f'{nat_edition}:2']

        r_unloc = catalog('location=unlocated')
        assert r_unloc['total'] == 1
        assert [r['catalog_id'] for r in r_unloc['records']] == [f'{nat_edition}:3']
        assert r_unloc['records'][0]['location_state'] == 'unlocated'

        # Unknown returns 0 when usable_location is True
        r_unk = catalog('location=unknown')
        assert r_unk['total'] == 0

        # Review unavailable returns 0 catalog records
        r_rev_unavail = catalog('review=unavailable')
        assert r_rev_unavail['total'] == 0

        # Oversized check_ids (>100) is explicitly rejected with invalid_catalog_query
        oversized = ','.join(f'{nat_edition}:{i}' for i in range(2, 103))
        try:
            catalog(f'check_ids={oversized}')
            raise AssertionError('Expected invalid_catalog_query')
        except ValueError as exc:
            assert str(exc) == 'invalid_catalog_query'

    # Incomplete location evidence classifies non-located as unknown, NEVER unlocated
    with patch('services.review_ui.source_geo_postgres.connection', fake_conn), \
            patch('services.review_ui.source_geo_postgres.catalog_snapshot', fake_snapshot), \
            patch('services.review_ui.atlas_projects.located_catalog_ids', return_value=(located_set, False)):
        assert catalog('location=unlocated')['total'] == 0
        r_unk_incomplete = catalog('location=unknown')
        assert r_unk_incomplete['total'] == 1
        assert r_unk_incomplete['records'][0]['location_state'] == 'unknown'


def test_location_priority_preserves_regional_alias_locations_when_national_evidence_fails():
    from services.review_ui.atlas_projects import located_catalog_ids

    nat = 'molit:15160169:' + '1' * 64
    reg = 'urf:regional-catalog:' + '2' * 64

    class FakeDb:
        def execute(self, sql, args=()):
            if 'SELECT source_row,attributes' in sql:
                return SimpleNamespace(fetchall=lambda: [(2, {}), (3, {})])
            if 'JOIN evidence.source_records' in sql:
                return SimpleNamespace(fetchall=lambda: [(4,), (5,)])
            raise AssertionError(f'Unexpected SQL: {sql}')

    with patch('services.review_ui.atlas_projects.recorded_membership', side_effect=InventoryUnavailable('membership')), \
            patch('services.review_ui.atlas_projects.project_locations', side_effect=InventoryUnavailable('location')):
        ids, usable = located_catalog_ids(
            FakeDb(), nat, {}, [], reg_snapshot=reg, nat_to_regs={2: [3, 4]}, reg_to_nat={3: 2, 4: 2},
        )
    assert ids == {f'{nat}:2', f'{reg}:5'}
    assert not usable


def test_location_priority_scopes_national_location_work_to_matching_candidates():
    from services.review_ui.atlas_projects import located_catalog_ids

    nat = 'molit:15160169:' + '1' * 64
    candidate = ('p.snapshot_id=%s AND btrim(p.district)=%s', (nat, '구로구'))

    class FakeDb:
        def execute(self, sql, args=()):
            assert 'btrim(p.district)=%s' in sql
            assert args == (nat, nat, '구로구')
            return SimpleNamespace(fetchall=lambda: [(2, {})])

    with patch('services.review_ui.atlas_projects.recorded_membership') as membership, \
            patch('services.review_ui.atlas_projects.project_locations', return_value=({2: None}, {}, [])) as locations:
        ids, usable = located_catalog_ids(FakeDb(), nat, {}, [{'file': 'seoul.xlsx'}], candidate_filter=candidate)
        assert locations.call_args.args[1] == [(2, {})]
        assert locations.call_args.kwargs['restrict_rows'] is True
    assert ids == {f'{nat}:2'}
    assert usable
