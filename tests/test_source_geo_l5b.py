"""DB-mode regressions for pinned R8 and planning evidence."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path

import pytest

from services.data_adapter.service import DataService
from services.review_ui import evidence_packets, r8_membership, source_geo_postgres
from services.review_ui.atlas_parcels import InventoryUnavailable, viewport_response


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
    monkeypatch.setattr(evidence_packets, 'packet_batch', lambda db, identities:
                        {identity: packets[identity] for identity in identities})
    monkeypatch.setattr(r8_membership, 'R8', Path('missing-r8'))
    monkeypatch.setattr(r8_membership, 'PROJECTION', Path('missing-r8/projection'))
    service = r8_membership.recorded_membership()
    assert len(service.lookup()['relationships']) == len(expected) == 40
    assert all(x['official_membership']['status'] != 'success' for x in service.lookup()['relationships'])


def test_packet_batch_validates_all_documents_in_one_query():
    packets = [json.dumps({'report': idx}) for idx in range(7)]
    identities = [(f'report:{idx}', hashlib.sha256(text.encode()).hexdigest())
                  for idx, text in enumerate(packets)]
    rows = [(f'{source}:{digest}', digest, {'text': text}, 'observed', source, 'observed', source)
            for (source, digest), text in zip(identities, packets)]

    class DB:
        calls = 0

        def execute(self, sql, args):
            self.calls += 1
            assert 's.snapshot_id=ANY(%s)' in sql
            assert args == ([row[0] for row in rows],)
            return self

        def fetchall(self):
            return rows

    db = DB()
    assert evidence_packets.packet_batch(db, identities) == dict(zip(identities, map(json.loads, packets)))
    assert db.calls == 1
    rows[-1][2]['text'] = '{}'
    with pytest.raises(InventoryUnavailable, match='evidence_mismatch'):
        evidence_packets.packet_batch(db, identities)


def test_viewport_retains_geometry_during_membership_failure():
    geometry = {'type': 'Polygon', 'coordinates': []}

    class Inventory:
        def viewport(self, bounds, limit):
            return ([{'geometry': geometry, 'properties': {'pnu': '1153010600101480001'}}],
                    'unknown', [])

    def unavailable():
        raise InventoryUnavailable('source_geo_evidence_missing')

    status, reply = viewport_response(Inventory(), (126.8, 37.4, 126.9, 37.5), 20, unavailable)
    assert status == 200
    assert reply['state'] == 'ok'
    assert reply['membership_state'] == 'unavailable'
    assert reply['features'][0]['geometry'] == geometry
    assert reply['features'][0]['properties']['site_id'] is None
    assert reply['features'][0]['properties']['membership']['state'] == 'unavailable'


def test_missing_database_evidence_never_reads_files(monkeypatch):
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.delenv('URF_SOURCE_GEO_POSTGRES_DSN', raising=False)
    with pytest.raises(InventoryUnavailable):
        r8_membership.recorded_membership()
    for source in ('zones', 'land_use'):
        result = DataService(now='2026-11-06T00:00:00+00:00').query(source, mode='recorded')
        assert result['state'] == 'source_failure'
        assert 'database_evidence_unavailable' in result['issues']
