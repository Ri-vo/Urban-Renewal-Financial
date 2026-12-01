from types import SimpleNamespace
from unittest.mock import patch

from domain.site_parcel_membership import Fact
from services.review_ui.atlas_projects import anchors, query
from services.review_ui.project_review import CATALOG_EDITION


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
    assert anchors(SimpleNamespace(evidence=lambda: rows)) == [
        (806, '1153010600101480001'), (1481, '2820010100100010001'),
    ]


def test_file_mode_reports_unavailable_without_loading_illustrative_locations():
    with patch('services.review_ui.atlas_projects.database_mode', return_value=False):
        assert query() == {'state': 'unavailable', 'projects': []}
