from types import SimpleNamespace
from contextlib import contextmanager
from unittest.mock import patch

from domain.site_parcel_membership import Fact
from services.review_ui.atlas_projects import anchors, query, unique_bindings
from services.source_geo.redevelopment_seed import CATALOG_EDITION


def evidence(site_id, pnu, *, identity='success', overlap='success', schedule='untested', legacy=False):
    return SimpleNamespace(site_id=site_id, pnu=pnu, pnu_identity=Fact(identity, 'fixture'),
                           reference_overlap=Fact(overlap, 'fixture'),
                           official_schedule=Fact(schedule, 'fixture'), legacy_candidate=legacy)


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
            else:
                assert list(args[0]) == [806]
                assert list(args[1]) == [pnu]
                rows = [(806, '{"type":"Point","coordinates":[126.85,37.5]}')]
            return SimpleNamespace(fetchall=lambda: rows)
    @contextmanager
    def connection():
        yield Db()
    repository = SimpleNamespace(mode='recorded', evidence=lambda: [evidence(site, pnu, legacy=True)])
    digest = CATALOG_EDITION.rsplit(':', 1)[1]
    reply = {'source': {'sha256': digest}, 'records': [{'source_row': 806, 'catalog_id': catalog_id}]}
    with patch('services.review_ui.atlas_projects.database_mode', return_value=True), \
            patch('services.review_ui.atlas_projects.recorded_membership', return_value=SimpleNamespace(repository=repository)), \
            patch('services.review_ui.atlas_projects.connection', connection), \
            patch('services.review_ui.atlas_projects.editions'), \
            patch('services.review_ui.atlas_projects.r6_packets', return_value=([{'file': 'molit.csv', 'sha256': digest}], {}, {})), \
            patch('services.review_ui.atlas_projects.catalog', return_value=reply):
        result = query()
    assert result['projects'][0]['site_id'] == site
    assert result['projects'][0]['position'] == [126.85, 37.5]


def test_file_mode_reports_unavailable_without_loading_illustrative_locations():
    with patch('services.review_ui.atlas_projects.database_mode', return_value=False):
        assert query() == {'state': 'unavailable', 'projects': []}
