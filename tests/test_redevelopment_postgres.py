"""Transactional verification against a seeded, isolated PostgreSQL database."""
import json
import os

import pytest

from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.source_geo_postgres import _read_project
from services.source_geo.redevelopment_ingest import fact, ingest, ingest_packet
from services.source_geo.redevelopment_seed import CATALOG_EDITION

DSN = os.environ.get('URF_REDEVELOPMENT_TEST_DSN')
pytestmark = pytest.mark.skipif(not DSN, reason='requires isolated, seeded PostgreSQL')


def test_repeated_ingestion_and_exact_identity(tmp_path):
    import psycopg
    from psycopg.types.json import Jsonb

    with psycopg.connect(DSN) as db, db.transaction(force_rollback=True):
        first = ingest(db)
        stable = """SELECT s.snapshot_id,r.record_key,r.xmin::text FROM evidence.source_snapshots s
            JOIN evidence.source_records r USING(snapshot_id) WHERE s.source_id='redevelopment:review'
            ORDER BY s.snapshot_id,r.record_key"""
        rows = db.execute(stable).fetchall()
        assert ingest(db) == first
        assert db.execute(stable).fetchall() == rows
        snapshot = CATALOG_EDITION
        original_id = snapshot + ':806'
        original, original_evidence = _read_project(db, original_id, snapshot, 806)
        assert original_evidence['binding']['official_project_id'] == '530900000056X73'
        # Same name and jurisdiction, separate source row and project IDs.
        ordinal = 99999
        catalog_id = f'{snapshot}:{ordinal}'
        raw = original['raw_fields']
        db.execute('''INSERT INTO catalog.redevelopment_projects(snapshot_id,source_row,project_name,status,attributes)
            VALUES (%s,%s,%s,'unverified',%s)''', (snapshot, ordinal, raw['구역명칭'], Jsonb(raw)))
        assert _read_project(db, catalog_id, snapshot, ordinal)[1] is None
        new_fact = fact('development_plan', 'Test-only plan', '1', '㎡', document='test-edition', reference=None,
                        url='https://example.test/project', sha=None, scope='Synthetic single-record test', kind='approved_plan')
        packet = tmp_path / 'reviewed.json'
        packet.write_text(json.dumps(dict(catalog={'catalog_id': catalog_id, 'raw_fields': raw}, site_id='test:site',
            binding={'official_project_id': 'test:official'}, fields={}, observations=[new_fact, new_fact],
            notices=[], disclosures=[])), encoding='utf8')
        with db.transaction(force_rollback=True):
            db.execute('INSERT INTO catalog.site_identity_links VALUES (%s,%s,%s,%s,%s)',
                       (snapshot, 'test:site', catalog_id, 'candidate', Jsonb({})))
            with pytest.raises(ValueError, match='project_catalog_identity_conflict'):
                ingest_packet(db, packet)
        ingest_packet(db, packet)
        _, loaded = _read_project(db, catalog_id, snapshot, ordinal)
        assert loaded['binding']['official_project_id'] == 'test:official'
        assert loaded['observations'] == [new_fact]
        assert loaded['notices'] == []
        assert _read_project(db, original_id, snapshot, 806)[1] == original_evidence

        # An issuer correction can leave every monetary observation unchanged.
        reviewed = json.loads(packet.read_text(encoding='utf8'))
        disclosure = ['test-contract', None, 'Original issuer', '2025-01-01', 'observed', {}, [new_fact]]
        reviewed['disclosures'].append(disclosure)
        packet.write_text(json.dumps(reviewed), encoding='utf8')
        original_contract = ingest_packet(db, packet)
        disclosure[2] = 'Corrected issuer'
        packet.write_text(json.dumps(reviewed), encoding='utf8')
        corrected = ingest_packet(db, packet)
        assert corrected['edition'] != original_contract['edition']
        assert ingest_packet(db, packet) == corrected
        assert db.execute('''SELECT issuer FROM evidence.contract_disclosures WHERE snapshot_id=%s''',
                          (corrected['edition'],)).fetchone() == ('Corrected issuer',)
        assert _read_project(db, catalog_id, snapshot, ordinal)[1]['observations'] == [new_fact, new_fact]

        db.execute("UPDATE evidence.source_records SET source_identifier='wrong' WHERE snapshot_id=%s AND record_key LIKE 'observation:%%'",
                   (corrected['edition'],))
        with pytest.raises(InventoryUnavailable, match='source_geo_evidence_mismatch'):
            _read_project(db, catalog_id, snapshot, ordinal)
