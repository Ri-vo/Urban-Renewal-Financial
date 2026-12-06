"""DB-L5-A equivalence with retained source packets and simulated SQL rows."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from unittest.mock import patch

import pytest

from services.review_ui import atlas_catalog, evidence_packets as packets, source_geo_postgres as pg
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.legal_history import _buildinghub
from services.source_geo.ingest_l5a import PACKETS, R6_ROOT
from services.data_adapter.service import DataService


class Result:
    def __init__(self, rows): self.rows = rows
    def fetchone(self): return self.rows[0] if self.rows else None
    def fetchall(self): return self.rows


class EvidenceDB:
    def __init__(self):
        self.documents = {':'.join(identity): {'text': path.read_bytes().decode('utf8')}
                          for identity, path in PACKETS}
        self.manifest = json.loads((R6_ROOT / 'source_manifest.json').read_bytes())
        self.registry = json.loads((R6_ROOT / 'review_evidence.json').read_bytes())
        self.records, _ = atlas_catalog.R6.parse((R6_ROOT / 'raw/molit.csv').read_bytes())
        self.current = json.loads(self.documents[':'.join(packets.HUB_CURRENT)]['text'])
        self.rows = [(r['operation'], r['record_id'], r.get('pnu'), 'observed',
                      {'record': r, 'page_response_sha256': p['response_sha256'], 'retrieved_at': p['retrieved_at']})
                     for p in self.current['pages'] for r in p['records']]

    def execute(self, sql, args):
        if 'JOIN evidence.source_records' in sql:
            sid, = args
            source = sid.rsplit(':', 1)[0]
            payload = self.documents.get(sid)
            return Result([(sid[len(source)+1:], payload, 'observed', source, 'observed', source)] if payload else [])
        if 'SELECT snapshot_id,source_id,sha256 FROM evidence.source_snapshots' in sql:
            ids, = args
            rows = []
            for entry in self.manifest:
                source_id = 'molit:15160169' if entry['file'] == 'molit.csv' else 'r6:source:' + entry['file']
                sid = source_id + ':' + entry['sha256']
                if sid in ids:
                    rows.append((sid, source_id, entry['sha256']))
            return Result(rows)
        if 'SELECT sha256 FROM evidence.source_snapshots' in sql:
            sid, source = args
            for entry in self.manifest:
                source_id = 'molit:15160169' if entry['file'] == 'molit.csv' else 'r6:source:' + entry['file']
                if source_id == source and sid == source_id + ':' + entry['sha256']:
                    return Result([(entry['sha256'],)])
            return Result([])
        if 'FROM evidence.building_registry' in sql:
            return Result(self.rows)
        if 'source_row,attributes' in sql and 'ANY' in sql:
            return Result([(r['source_row'], r['raw']) for r in self.records if r['source_row'] in args[1]])
        if 'FROM catalog.redevelopment_projects' in sql:
            records = self.records
            if 'SELECT DISTINCT province,district,project_type,stage' in sql:
                fields = atlas_catalog.R6.FIELDS
                return Result(list({tuple(r['raw'][fields[i]] for i in (0, 1, 4, 3)) for r in records}))
            vals = list(args[1:])
            if 'strpos(lower' in sql:
                q = vals.pop(0); vals = vals[2:]
                records = [r for r in records if any(q in r['raw'][k].casefold() for k in atlas_catalog.R6.FIELDS[:3])]
            for col, field in [('province','시도'), ('district','시군구'), ('project_type','사업유형'), ('stage','현 사업추진단계')]:
                if 'btrim('+col+')' in sql:
                    val = vals.pop(0); records = [r for r in records if r['raw'][field].strip() == val]
            if 'count(*)' in sql:
                return Result([(len(records),)])
            size, offset = vals
            return Result([(r['source_row'], r['raw']) for r in records[offset:offset+size]])
        raise AssertionError(sql)


@pytest.fixture
def database(monkeypatch):
    db = EvidenceDB()
    @contextmanager
    def connect(): yield db
    monkeypatch.setattr(pg, 'connection', connect)
    monkeypatch.setattr(packets, 'connection', connect)
    return db


@pytest.mark.parametrize('query', ['', 'page=2&page_size=7', 'province=서울특별시&page_size=100',
                                    'q=고척', 'stage=없는단계', 'page=999'])
def test_r6_db_matches_file(database, query):
    assert pg.catalog(query) == atlas_catalog.search(query)


def test_catalog_filter_options_offer_the_entire_snapshot_even_for_empty_results(database):
    first = atlas_catalog.search('include_filters=1&page_size=1')
    empty = pg.catalog('include_filters=1&q=no-such-catalog-project')
    assert first == pg.catalog('include_filters=1&page_size=1')
    assert empty['total'] == 0
    assert empty['filter_options'] == first['filter_options']
    options = first['filter_options']
    assert len(options['provinces']) > 1
    assert len(options['cities']) > len(options['provinces'])
    assert all(item['province'] in options['provinces'] or item['province'] == ''
               for item in options['cities'])
    for search in (atlas_catalog.search, pg.catalog):
        with pytest.raises(ValueError, match='invalid_catalog_query'):
            search('include_filters=bad')


def test_r6_missing_or_tampered_review_fails_closed(database):
    database.documents[':'.join(packets.R6_REVIEW)] = {'text': '{}'}
    with pytest.raises(InventoryUnavailable): pg.catalog('')


def test_buildinghub_packets_match_and_observation_corruption_fails(database, monkeypatch):
    notice = {'observations': {'gross_floor_area_m2': '147239.5269', 'building_footprint_m2': '6758.6927'},
              'authority': 'test', 'official_url': 'https://example.org', 'sha256': '0' * 64,
              'pdf_page': 4, 'section': '6', 'publication_date': '2025-08-14'}
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    expected = _buildinghub(notice)
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    assert _buildinghub(notice) == expected
    database.rows.pop()
    assert _buildinghub(notice)['reconciliation']['reason'] == 'missing_capture'


def test_recorded_buildings_db_matches_file_and_failure_is_explicit(database, monkeypatch):
    adapter = DataService(now='2026-11-06T00:00:00+00:00')
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    expected = adapter.query('buildings', mode='recorded')
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    assert adapter.query('buildings', mode='recorded') == expected
    del database.documents[':'.join(packets.R3_BODY)]
    failed = adapter.query('buildings', mode='recorded')
    assert failed['state'] == 'source_failure' and failed['records'] is None


class MemoryWriter:
    """SQL-shaped test double for repeatability and conflict checks, not PostgreSQL."""
    def __init__(self):
        self.snapshots, self.documents, self.registry_rows = {}, {}, {}
        self.records, _ = atlas_catalog.R6.parse((R6_ROOT / 'raw/molit.csv').read_bytes())
    def transaction(self): return self
    def cursor(self): return self
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def execute(self, sql, args=()):
        if 'INSERT INTO evidence.source_snapshots' in sql:
            sid, source, digest, *_ = args
            self.snapshots.setdefault(sid, (source, digest))
            return Result([])
        if 'INSERT INTO evidence.source_records' in sql:
            sid, source, wrapped = args
            self.documents.setdefault(sid, (source, 'observed', wrapped.obj))
            return Result([])
        if 's.source_id,s.sha256' in sql:
            sid, = args
            return Result([(*self.snapshots[sid], *self.documents[sid])] if sid in self.documents else [])
        if 'SELECT source_id,sha256' in sql:
            return Result([self.snapshots[args[0]]] if args[0] in self.snapshots else [])
        if 'SELECT source_row,attributes FROM catalog.redevelopment_projects' in sql:
            return Result([(r['source_row'], r['raw']) for r in self.records])
        if 'INSERT INTO evidence.building_registry' in sql:
            sid, operation, record_id, pnu, payload = args
            self.registry_rows.setdefault((sid,operation,record_id), (pnu,'observed',payload.obj))
            return Result([])
        if 'SELECT operation,record_id,pnu,status,attributes' in sql:
            return Result([(op,rid,*v) for (sid,op,rid),v in self.registry_rows.items() if sid == args[0]])
        raise AssertionError(sql)


def test_migration_is_repeatable_and_refuses_conflicting_data():
    from services.source_geo.ingest_l5a import ingest
    db = MemoryWriter()
    first = ingest(db)
    assert first == {'catalog_records': 1566, 'reviewed_records': 11, 'buildinghub_records': 56, 'packets': 6}
    assert ingest(db) == first
    key = next(iter(db.registry_rows))
    db.registry_rows[key] = ('0000000000000000000', 'observed', {})
    with pytest.raises(ValueError, match='observations conflict'):
        ingest(db)


@pytest.mark.parametrize("index,value", [(2, 'stale'), (3, 'wrong-source'), (4, 'invalid'), (5, 'wrong-source')])
def test_packet_rejects_invalid_record_metadata(database, index, value):
    original = database.execute
    def altered(sql, args):
        result = original(sql, args)
        if 'JOIN evidence.source_records' in sql and result.rows:
            row = list(result.rows[0])
            row[index] = value
            return Result([tuple(row)])
        return result
    database.execute = altered
    with pytest.raises(InventoryUnavailable, match='source_geo_evidence_mismatch'):
        packets.packet(database, packets.R6_MANIFEST)
