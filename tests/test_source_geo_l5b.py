"""DB-mode regressions for pinned R8 and planning evidence."""
from contextlib import contextmanager
from pathlib import Path

import pytest

from services.data_adapter.service import DataService
from services.review_ui import evidence_packets, r8_membership, source_geo_postgres
from services.review_ui.atlas_parcels import InventoryUnavailable


def test_r8_db_evidence_uses_no_runtime_files(monkeypatch):
    root, projection = r8_membership.R8, r8_membership.PROJECTION
    packets = {('r8:membership:' + name, digest): r8_membership.checked_json(root / name, digest)
               for name, digest in r8_membership.REPORTS.items()}
    packets[('r8:membership:projection', r8_membership.PROJECTION_SHA)] = r8_membership.checked_json(
        projection, r8_membership.PROJECTION_SHA)
    expected = r8_membership._recorded_repository(root, projection).evidence()
    @contextmanager
    def connection():
        yield object()
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setattr(source_geo_postgres, 'connection', connection)
    monkeypatch.setattr(evidence_packets, 'packet', lambda db, identity: packets[identity])
    monkeypatch.setattr(r8_membership, 'R8', Path('missing-r8'))
    monkeypatch.setattr(r8_membership, 'PROJECTION', Path('missing-r8/projection'))
    service = r8_membership.recorded_membership()
    assert len(service.lookup()['relationships']) == len(expected) == 40
    assert all(x['official_membership']['status'] != 'success' for x in service.lookup()['relationships'])


def test_missing_database_evidence_never_reads_files(monkeypatch):
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.delenv('URF_SOURCE_GEO_POSTGRES_DSN', raising=False)
    with pytest.raises(InventoryUnavailable):
        r8_membership.recorded_membership()
    for source in ('zones', 'land_use'):
        result = DataService(now='2026-11-06T00:00:00+00:00').query(source, mode='recorded')
        assert result['state'] == 'source_failure'
        assert 'database_evidence_unavailable' in result['issues']
