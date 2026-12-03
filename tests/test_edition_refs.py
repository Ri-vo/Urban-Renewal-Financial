import hashlib
from contextlib import contextmanager
from datetime import datetime, timezone

import pytest

from services.source_geo.edition_refs import (Active, Exact, EditionInvalid, EditionMissing,
    IntegrityFailure, check_pinned_geo_editions, read_verified_document, resolve_planning_edition)


class Result:
    def __init__(self, rows): self.rows = rows
    def fetchone(self): return self.rows[0] if self.rows else None
    def fetchall(self): return self.rows


def test_planning_selection_and_errors():
    acquired = datetime(2026, 1, 1, tzinfo=timezone.utc)
    class DB:
        def execute(self, sql, args=()):
            if 'planning_active_edition' in sql:
                return Result([('old', acquired, 'region')])
            if args == ('old',): return Result([('old', acquired, 'region', True)])
            if args == ('invalid',): return Result([('invalid', acquired, 'region', False)])
            return Result([])
    db = DB()
    assert resolve_planning_edition(db, selection=Active()) == resolve_planning_edition(db, selection=Exact('old'))
    with pytest.raises(EditionMissing): resolve_planning_edition(db, selection=Exact('missing'))
    with pytest.raises(EditionInvalid): resolve_planning_edition(db, selection=Exact('invalid'))
    with pytest.raises(EditionInvalid): resolve_planning_edition(db, selection=Exact(''))


def test_document_and_geo_integrity():
    raw = '과거 자료\r\n'.encode('utf8')
    sha = hashlib.sha256(raw).hexdigest()
    class DB:
        def __init__(self): self.row = (sha, {'text': raw.decode('utf8')}, 'observed', 'src', 'observed', 'src')
        def execute(self, sql, args):
            if 'source_records' in sql: return Result([self.row] if self.row else [])
            return Result([('parcel', sha)])
    db = DB()
    assert read_verified_document(db, source_id='src', sha256=sha) == raw
    check_pinned_geo_editions(db, layer='parcel', expected={'parcel': sha})
    with pytest.raises(IntegrityFailure): check_pinned_geo_editions(db, layer='building', expected={'parcel': 'wrong'})
    with pytest.raises(EditionInvalid): check_pinned_geo_editions(db, layer='invalid', expected={})
    db.row = (sha, {'text': 'altered'}, 'observed', 'src', 'observed', 'src')
    with pytest.raises(IntegrityFailure): read_verified_document(db, source_id='src', sha256=sha)
    db.row = None
    with pytest.raises(EditionMissing): read_verified_document(db, source_id='src', sha256=sha)


def test_r6_metadata_batched_and_missing(monkeypatch):
    from services.review_ui import evidence_packets as packets
    from services.review_ui.atlas_parcels import InventoryUnavailable
    manifest = [{'file': 'molit.csv', 'sha256': 'a'}, {'file': 'seoul.csv', 'sha256': 'b'}]
    registry = {'reviews': [{'evidence': {'source_file': 'seoul.csv'}}]}
    monkeypatch.setattr(packets, 'packet', lambda db, identity: manifest if identity == packets.R6_MANIFEST else registry)
    class DB:
        calls = 0
        def execute(self, sql, params):
            self.calls += 1
            assert params == (['molit:15160169:a', 'r6:source:seoul.csv:b'],)
            return Result(self.rows)
    db = DB(); db.rows = [('molit:15160169:a', 'molit:15160169', 'a'), ('r6:source:seoul.csv:b', 'r6:source:seoul.csv', 'b')]
    assert packets.r6_packets(db)[2] == {'molit.csv': 'a', 'seoul.csv': 'b'}
    assert db.calls == 1
    db.rows.pop()
    with pytest.raises(InventoryUnavailable, match='evidence_missing'): packets.r6_packets(db)


def test_isolated_postgis_activation_and_repeatable_read():
    import os
    from pathlib import Path
    from contextlib import contextmanager
    from unittest.mock import patch
    import psycopg
    from psycopg.types.json import Jsonb
    from services.source_geo.planning_editions import activate, rollback
    from services.review_ui import planning_postgres

    dsn = os.environ.get('URF_EDITION_TEST_DSN')
    if not dsn:
        pytest.skip('requires a disposable PostGIS database named urf_edition_test')
    with psycopg.connect(dsn, autocommit=True) as setup:
        assert setup.execute('SELECT current_database()').fetchone()[0] == 'urf_edition_test'
        assert setup.execute("SELECT to_regclass('geo.planning_active_edition')").fetchone()[0] is None
        setup.execute('CREATE EXTENSION IF NOT EXISTS postgis')
        if not setup.execute("SELECT 1 FROM pg_roles WHERE rolname='peak_source_geo_reader'").fetchone():
            setup.execute('CREATE ROLE peak_source_geo_reader')
        root = Path(__file__).resolve().parents[1] / 'services/source_geo/migrations'
        for version in ('0001_source_geo.sql', '0002_market_planning_contract.sql',
                        '0005_administrative_boundaries.sql', '0006_planning_activation.sql'):
            setup.execute((root / version).read_text(encoding='utf8'))
        for name, digest_value in [('edition-a', 'a' * 64), ('edition-b', 'b' * 64), ('unapproved', 'c' * 64)]:
            setup.execute("""INSERT INTO evidence.source_snapshots
                (snapshot_id,source_id,sha256,status,metadata) VALUES (%s,%s,%s,'observed',%s)""",
                (name, 'vworld:planning:' + name, digest_value, Jsonb({'boundary_edition': 'admin-1'})))
        for name in ('edition-a', 'edition-b'):
            setup.execute('INSERT INTO geo.planning_validated_editions(snapshot_id,validation) VALUES (%s,%s)', (name, Jsonb({})))
        setup.execute("""INSERT INTO geo.administrative_editions VALUES
            ('admin-1','administrative','https://example.test','fixture','2025-01-01',%s,'{}',true)""", ('d' * 64,))
        setup.execute("""INSERT INTO geo.administrative_boundaries VALUES ('admin-1','sido','11','fixture',
            public.ST_Transform(public.ST_MakeEnvelope(126,37,128,38,4326),5186))""")
        setup.execute("""INSERT INTO geo.planning_zones VALUES ('edition-a','zone-a',NULL,NULL,'vworld_spatial_unverified',%s,
            public.ST_Transform(public.ST_MakeEnvelope(126.8,37.4,127.1,37.7,4326),5186))""",
            (Jsonb({'layer': 'LT_C_UQ111', 'properties': {'uname': 'fixture'}}),))
        activate(setup, 'edition-a')
        with pytest.raises(ValueError, match='not_validated'): activate(setup, 'unapproved')
        with pytest.raises(EditionInvalid): resolve_planning_edition(setup, selection=Exact('unapproved'))
        with pytest.raises(EditionMissing): resolve_planning_edition(setup, selection=Exact('missing'))
        with psycopg.connect(dsn) as reader:
            reader.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            assert resolve_planning_edition(reader, selection=Active()).edition_id == 'edition-a'
            activate(setup, 'edition-b')
            assert resolve_planning_edition(reader, selection=Active()).edition_id == 'edition-a'
            assert resolve_planning_edition(setup, selection=Active()).edition_id == 'edition-b'
            assert resolve_planning_edition(reader, selection=Exact('edition-a')).edition_id == 'edition-a'
        assert rollback(setup) == 'edition-a'
        assert resolve_planning_edition(setup, selection=Active()).edition_id == 'edition-a'
        @contextmanager
        def connection():
            with psycopg.connect(dsn) as db:
                yield db
        with patch.object(planning_postgres, 'connection', connection):
            result = planning_postgres.query(['LT_C_UQ111'], geometry={
                'type': 'Polygon', 'coordinates': [[[126.9,37.5],[127,37.5],[127,37.6],[126.9,37.6],[126.9,37.5]]]})[0]
        assert result['dataset_edition'] == 'edition-a'
        assert result['features'][0]['properties']['label'] == 'fixture'
        setup.execute("INSERT INTO geo.parcel_editions VALUES ('parcel-a','edition-a',%s,5186,'{}')", ('e' * 64,))
        setup.execute("INSERT INTO geo.building_editions VALUES ('building-a','edition-a',%s,5186,'{}')", ('f' * 64,))
        check_pinned_geo_editions(setup, layer='parcel', expected={'parcel-a': 'e' * 64})
        check_pinned_geo_editions(setup, layer='building', expected={'building-a': 'f' * 64})
        with pytest.raises(IntegrityFailure):
            check_pinned_geo_editions(setup, layer='building', expected={'building-a': 'e' * 64})

        setup.execute((root / '0007_pf_evidence.sql').read_text(encoding='utf8'))
        setup.execute((root / '0008_dataset_activation.sql').read_text(encoding='utf8'))
        assert setup.execute("""SELECT snapshot_id,previous_snapshot_id
            FROM geo.planning_active_edition WHERE singleton""").fetchall() == [('edition-a', 'edition-b')]
        setup.execute("""INSERT INTO geo.planning_validated_editions(scope,snapshot_id,validation)
            VALUES ('catalog','unapproved','{}')""")
        activate(setup, 'unapproved', scope='catalog')

        # The pre-upgrade command and Review query still target only Planning.
        setup.execute("""INSERT INTO geo.planning_active_edition(singleton,snapshot_id) VALUES (true,'edition-b')
            ON CONFLICT (singleton) DO UPDATE SET previous_snapshot_id=geo.planning_active_edition.snapshot_id,
            snapshot_id=excluded.snapshot_id""")
        assert resolve_planning_edition(setup, selection=Active()).edition_id == 'edition-b'
        setup.execute("""UPDATE geo.planning_active_edition SET snapshot_id=previous_snapshot_id,
            previous_snapshot_id=snapshot_id WHERE singleton""")
        assert resolve_planning_edition(setup, selection=Active()).edition_id == 'edition-a'
        assert setup.execute("""SELECT snapshot_id FROM geo.planning_active_edition
            WHERE scope='catalog'""").fetchone() == ('unapproved',)
        activate(setup, 'edition-b')
        assert rollback(setup) == 'edition-a'


def test_database_errors_propagate():
    class DB:
        def execute(self, *args):
            raise ConnectionError('connection failed')
    with pytest.raises(ConnectionError):
        resolve_planning_edition(DB(), selection=Active())
    with pytest.raises(ConnectionError):
        read_verified_document(DB(), source_id='source', sha256='a' * 64)
