"""Bind a supplemental ApplyHome API capture to a retained notice-file edition."""
from datetime import date
from hashlib import sha256
import json
import re

from psycopg.types.json import Jsonb

from services.market_intelligence.applyhome import NOTICE, eq
from services.market_intelligence.competition import capture_rows
from services.market_intelligence.supply import normalize_notice

from .ingest import snapshot

SOURCE = 'urf:applyhome-supply-bundle'
FILE_SOURCE = 'applyhome:15101046'


def _read(db, artifact):
    packet = json.loads(artifact)
    if set(packet) != {'file_edition', 'api_capture'}:
        raise ValueError('invalid_supply_bundle')
    base = packet['file_edition']
    found = db.execute("""SELECT sha256 FROM evidence.source_snapshots
        WHERE snapshot_id=%s AND source_id=%s AND status='observed'""", (base, FILE_SOURCE)).fetchone()
    if not found or base != f'{FILE_SOURCE}:{found[0]}':
        raise ValueError('invalid_supply_file_edition')
    capture = packet['api_capture']
    state, rows = capture_rows(capture)
    if state != 'observed' or capture['endpoint'] != NOTICE or len(rows) != 1 or len(capture['pages']) != 1:
        raise ValueError('invalid_supply_api_capture')
    page = capture['pages'][0]
    raw, = rows
    notice = normalize_notice(raw, follow_up=False)
    if not notice['key'] or not notice['published_date']:
        raise ValueError('invalid_supply_api_notice')
    house, announcement = notice['key']
    if (capture['filters'] != (eq('HOUSE_MANAGE_NO', house) | eq('PBLANC_NO', announcement))
            or page['page'] != 1 or page['currentCount'] != 1 or page['http_status'] != 200
            or page['status'] != 'observed' or not re.fullmatch('[0-9a-f]{64}', page['sha256'])
            or not raw.get('HOUSE_NM') or not raw.get('HSSPLY_ADRES')):
        raise ValueError('invalid_supply_api_capture')
    if db.execute("""SELECT 1 FROM market.sale_announcements
        WHERE snapshot_id=%s AND house_manage_no=%s AND pblanc_no=%s""",
        (base, house, announcement)).fetchone():
        raise ValueError('supply_supplement_already_in_file')
    attrs = {'주택명': raw['HOUSE_NM'], '공급위치': raw['HSSPLY_ADRES'],
             '공급규모': str(raw['TOT_SUPLY_HSHLDCO']), 'api_raw': raw,
             'api_provenance': {'endpoint': NOTICE, 'sha256': page['sha256'], 'acquired_at': page['retrieved_utc']}}
    return base, (house, announcement, date.fromisoformat(notice['published_date']), 'observed', attrs)


def ingest(db, path):
    with db.transaction(), db.cursor() as cursor:
        artifact = path.read_bytes()
        base, row = _read(db, artifact)
        sid, _ = snapshot(cursor, SOURCE, path)
        cursor.execute("""INSERT INTO evidence.source_records VALUES (%s,'document',%s,'observed',%s)
            ON CONFLICT DO NOTHING""", (sid, SOURCE, Jsonb({'text': artifact.decode('utf8')})))
        cursor.execute("""INSERT INTO market.sale_announcements SELECT %s,house_manage_no,pblanc_no,
            announcement_date,status,attributes FROM market.sale_announcements WHERE snapshot_id=%s
            ON CONFLICT DO NOTHING""", (sid, base))
        cursor.execute("""INSERT INTO market.sale_announcements VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT DO NOTHING""", (sid, *row[:-1], Jsonb(row[-1])))
        validate(db, sid, sha256(artifact).hexdigest())
    return sid


def validate(db, sid, digest):
    from .edition_refs import read_verified_document

    base, supplement = _read(db, read_verified_document(db, source_id=SOURCE, sha256=digest))
    columns = 'house_manage_no,pblanc_no,announcement_date,status,attributes'
    # Attributes are JSON objects, so compare keyed rows without hashing the values.
    rows = db.execute(f'SELECT {columns} FROM market.sale_announcements WHERE snapshot_id=%s', (base,)).fetchall()
    expected_rows = {(row[0], row[1]): row for row in (*rows, supplement)}
    actual = db.execute(f'SELECT {columns} FROM market.sale_announcements WHERE snapshot_id=%s', (sid,)).fetchall()
    if not rows or {(row[0], row[1]): row for row in actual} != expected_rows:
        raise ValueError('supply_bundle_records_mismatch')
