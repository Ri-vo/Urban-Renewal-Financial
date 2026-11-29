"""Import pinned R6 review and BuildingHUB captures into existing evidence tables.

Run with a separately authorized writer: python -m services.source_geo.ingest_l5a
The DSN is read from SOURCE_GEO_POSTGRES_DSN and never printed.
"""
import importlib
import json
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from services.review_ui.evidence_packets import R6_MANIFEST, R6_REVIEW, HUB_BASELINE, HUB_CURRENT, R3_MANIFEST, R3_BODY
from services.source_geo.ingest import ROOT, file_hash, snapshot

R6_ROOT = ROOT / 'experiments/r6-nationwide-catalog'
PACKETS = ((R6_MANIFEST, R6_ROOT / 'source_manifest.json'),
           (R6_REVIEW, R6_ROOT / 'review_evidence.json'),
           (HUB_BASELINE, ROOT / 'experiments/r8-legal-api/reports/buildinghub_evidence.json'),
           (HUB_CURRENT, ROOT / 'services/review_ui/data/gocheok4_buildinghub_20261122.json'),
           (R3_MANIFEST, ROOT / 'services/data_adapter/_r3/reports/quoted-20261105/raw_manifest.json'),
           (R3_BODY, ROOT / 'services/data_adapter/_r3/data/samples/quoted-building-gocheok-dong.txt'))


def insert_packet(cur, identity, path):
    source_id, expected = identity
    if file_hash(path) != expected:
        raise ValueError('pinned packet hash mismatch')
    # Decode bytes directly so newlines are retained for the hash check at read time.
    text = path.read_bytes().decode('utf8')
    sid, _ = snapshot(cur, source_id, path)
    payload = {'text': text}
    cur.execute('''INSERT INTO evidence.source_records(snapshot_id,record_key,source_identifier,status,payload)
                   VALUES (%s,'document',%s,'observed',%s) ON CONFLICT DO NOTHING''',
                (sid, source_id, Jsonb(payload)))
    row = cur.execute('''SELECT s.source_id,s.sha256,r.source_identifier,r.status,r.payload
                         FROM evidence.source_snapshots s JOIN evidence.source_records r USING(snapshot_id)
                         WHERE s.snapshot_id=%s AND r.record_key='document' ''', (sid,)).fetchone()
    if row != (source_id, expected, source_id, 'observed', payload):
        raise ValueError('existing packet conflicts with pinned source')


def ingest(conn):
    manifest = json.loads((R6_ROOT / 'source_manifest.json').read_bytes())
    registry = json.loads((R6_ROOT / 'review_evidence.json').read_bytes())
    validator = importlib.import_module('experiments.r6-nationwide-catalog.validate')
    raw = (R6_ROOT / 'raw/molit.csv').read_bytes()
    records, failures = validator.parse(raw)
    if failures or len(records) != 1566:
        raise ValueError('invalid R6 source')
    validator.load_review_registry(records, registry=registry, manifest=manifest)
    with conn.transaction():
        with conn.cursor() as cur:
            for identity, path in PACKETS:
                insert_packet(cur, identity, path)
            names = {'molit.csv'} | {e['evidence']['source_file'] for e in registry['reviews']}
            for source in manifest:
                name = source['file']
                if name not in names:
                    continue
                path = R6_ROOT / 'raw' / name
                if file_hash(path) != source['sha256']:
                    raise ValueError('R6 reviewed source hash mismatch')
                source_id = 'molit:15160169' if name == 'molit.csv' else 'r6:source:' + name
                sid, _ = snapshot(cur, source_id, path, reference_date=source['reference_date'],
                                  acquired_at=source['retrieved_at'], metadata=source)
                row = cur.execute('SELECT source_id,sha256 FROM evidence.source_snapshots WHERE snapshot_id=%s', (sid,)).fetchone()
                if row != (source_id, source['sha256']):
                    raise ValueError('R6 source snapshot conflict')
            catalog_sid = 'molit:15160169:' + registry['snapshot_sha256']
            existing = cur.execute('SELECT source_row,attributes FROM catalog.redevelopment_projects WHERE snapshot_id=%s', (catalog_sid,)).fetchall()
            if {n: raw for n, raw in existing} != {r['source_row']: r['raw'] for r in records}:
                raise ValueError('R6 database catalog differs from source')
            current = json.loads((ROOT / 'services/review_ui/data/gocheok4_buildinghub_20261122.json').read_bytes())
            sid = ':'.join(HUB_CURRENT)
            expected = {}
            for page in current['pages']:
                for item in page['records']:
                    key = (item['operation'], item['record_id'])
                    if key in expected:
                        raise ValueError('duplicate BuildingHUB record identity')
                    attrs = {'record': item, 'page_response_sha256': page['response_sha256'], 'retrieved_at': page['retrieved_at']}
                    expected[key] = (item.get('pnu'), 'observed', attrs)
                    cur.execute('''INSERT INTO evidence.building_registry(snapshot_id,operation,record_id,pnu,status,attributes)
                                   VALUES (%s,%s,%s,%s,'observed',%s) ON CONFLICT DO NOTHING''',
                                (sid, *key, item.get('pnu'), Jsonb(attrs)))
            rows = cur.execute('SELECT operation,record_id,pnu,status,attributes FROM evidence.building_registry WHERE snapshot_id=%s', (sid,)).fetchall()
            if {(op, rid): (pnu, status, attrs) for op, rid, pnu, status, attrs in rows} != expected:
                raise ValueError('BuildingHUB observations conflict with capture')
    return {'catalog_records': len(records), 'reviewed_records': len(registry['reviews']),
            'buildinghub_records': len(expected), 'packets': len(PACKETS)}


def main():
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        raise SystemExit('SOURCE_GEO_POSTGRES_DSN is not configured')
    with psycopg.connect(dsn) as conn:
        if conn.execute('SELECT current_database()').fetchone()[0] != 'source_geo':
            raise ValueError('refusing connection outside source_geo')
        conn.commit()
        print(json.dumps(ingest(conn)))


if __name__ == '__main__':
    main()
