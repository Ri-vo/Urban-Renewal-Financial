from types import SimpleNamespace
from contextlib import contextmanager
from unittest.mock import patch

from domain.site_parcel_membership import Fact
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
