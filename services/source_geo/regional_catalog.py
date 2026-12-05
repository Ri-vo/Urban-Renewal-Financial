"""Package A catalog projection over the existing catalog and evidence stores."""
import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

from psycopg.types.json import Jsonb

from domain.korean_identifiers import validate_pnu

SOURCE_ID = 'urf:regional-catalog'
SCOPE = 'catalog:regional'
EDITION_PATTERN = r'(?:molit:15160169|urf:regional-catalog):[0-9a-f]{64}'
ARTIFACT = Path(__file__).resolve().parents[2] / 'experiments/regional-catalog-trials/package-bc-normalization/outputs/regional-records.jsonl'


def entries(body):
    records = [json.loads(line) for line in body.splitlines()]
    if not records or len({row['record_id'] for row in records}) != len(records):
        raise ValueError('regional_catalog_identity_mismatch')
    for record in records:
        evidence = record['address']['location']
        position = evidence['location']
        if position is None:
            continue
        longitude, latitude = position['point']
        if (evidence['status'] != 'confirmed_representative' or not validate_pnu(position['pnu'])
                or not 124 <= longitude <= 132 or not 32 <= latitude <= 40):
            raise ValueError('invalid_regional_representative_point')
    return records


def catalog_fields(record):
    identity, development = record['identity'], record['development']
    return dict(zip(
        ('시도', '시군구', '구역명칭', '현 사업추진단계', '사업유형', '사업시행자', '공급 예정 세대수'),
        (identity['province'], identity['district'], identity['project_name'] or '',
         development['stage_raw'] or '', development['type_raw'] or '', '', ''),
        strict=True,
    ))


def reviewed_aliases(db, records):
    """Only pinned workbook identities that already have national review evidence."""
    from services.review_ui.atlas_catalog import R6, _source_catalog
    from .redevelopment_seed import REVIEWED_SEEDS

    manifest, national_source, national_rows = _source_catalog()
    national_edition = 'molit:15160169:' + national_source['sha256']
    national = {item['source_row']: item['raw'] for item in national_rows}
    reviews = R6.load_review_registry(national_rows, manifest=manifest)
    workbook_hash = next(item['sha256'] for item in manifest if item['file'] == 'seoul.xlsx')
    wanted = {}
    for ordinal, review in reviews.items():
        evidence = review['evidence']
        if review['status'] == 'confirmed_identity_only' and evidence['source_sha256'] == workbook_hash:
            match = re.search(r'CODE (\d+) / workbook row (\d+)', evidence['locator'])
            if match:
                wanted[match[1]] = (ordinal, match[2], evidence)
    for key, (_, _, district, code, official) in REVIEWED_SEEDS.items():
        ordinal = int(key.rsplit(':', 1)[1])
        if key.startswith(national_edition + ':') and national[ordinal]['시군구'] == district:
            wanted[code] = (ordinal, None, {'official_project_id': official, 'basis': 'retained_reviewed_seed'})
    codes = Counter(row['identity']['source_project_id'] for row in records
                    if row['source']['source_sha256'] == workbook_hash)
    aliases = {}
    stored = dict(db.execute('SELECT source_row,attributes FROM catalog.redevelopment_projects WHERE snapshot_id=%s',
                             (national_edition,)).fetchall())
    for ordinal, row in enumerate(records, 2):
        code = row['identity']['source_project_id']
        if row['source']['source_sha256'] != workbook_hash or code not in wanted or codes[code] != 1:
            continue
        national_row, workbook_row, evidence = wanted[code]
        if stored.get(national_row) != national[national_row]:
            raise ValueError('regional_alias_requires_pinned_national_catalog')
        if (workbook_row is not None and row['source']['source_record'] != workbook_row
                or row['identity']['district'] != national[national_row]['시군구']):
            raise ValueError('regional_alias_source_mismatch')
        aliases[str(ordinal)] = {'status': 'confirmed_identity_only', 'catalog_id': f'{national_edition}:{national_row}', 'evidence': evidence}
    return aliases


def ingest_regional_catalog(db, path=ARTIFACT, *, expected_sha256):
    """Import and validate an inactive catalog edition and its normalized evidence."""
    from .edition_validation import validate_dataset
    from .ingest import snapshot

    body = path.read_bytes()
    records = entries(body)
    if sha256(body).hexdigest() != expected_sha256:
        raise ValueError('regional_catalog_artifact_mismatch')
    if any(record.get('normalization_version') != 'regional-normalization-v1' for record in records):
        raise ValueError('unsupported_normalized_project_packet')
    with db.transaction(), db.cursor() as cursor:
        db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (SCOPE + '-edition-management',))
        aliases = reviewed_aliases(db, records)
        edition, _ = snapshot(cursor, SOURCE_ID, path, metadata={
            'file': path.name, 'encoding': 'utf-8',
            'url': None, 'aliases': aliases,
        })
        if edition != f'{SOURCE_ID}:{expected_sha256}':
            raise ValueError('regional_catalog_artifact_mismatch')
        rows = [(i, catalog_fields(record)) for i, record in enumerate(records, 2)]
        cursor.executemany("""INSERT INTO catalog.redevelopment_projects
            (snapshot_id,source_row,province,district,project_name,stage,project_type,status,attributes)
            VALUES (%s,%s,%s,%s,%s,%s,%s,'unverified',%s) ON CONFLICT DO NOTHING""",
            [(edition, ordinal, *list(fields.values())[:5], Jsonb(fields)) for ordinal, fields in rows])
        inserted = cursor.rowcount
        # The edition validator checks every catalog row and its evidence before commit.
        cursor.executemany("""INSERT INTO evidence.source_records
            (snapshot_id,record_key,source_identifier,status,payload)
            VALUES (%s,%s,%s,'observed',%s) ON CONFLICT DO NOTHING""",
            [(edition, f'regional:{ordinal}', record['record_id'], Jsonb(record))
             for ordinal, record in enumerate(records, 2)])
        report = validate_dataset(db, SCOPE, edition, path)
        return dict(edition=edition, inserted=inserted, **report)


def validate_regional_catalog(db, edition, body, metadata):
    records = entries(body)
    stored = db.execute("""SELECT p.source_row,p.attributes,p.province,p.district,p.project_name,p.stage,p.project_type,
        p.planned_households,p.status,e.source_identifier,e.status,e.payload
        FROM catalog.redevelopment_projects p LEFT JOIN evidence.source_records e
          ON e.snapshot_id=p.snapshot_id AND e.record_key='regional:' || p.source_row::text
        WHERE p.snapshot_id=%s ORDER BY p.source_row""", (edition,)).fetchall()
    if len(stored) != len(records) or metadata.get('aliases') != reviewed_aliases(db, records):
        raise ValueError('regional_catalog_record_count_or_alias_mismatch')
    for ordinal, (row, record) in enumerate(zip(stored, records, strict=True), 2):
        fields = catalog_fields(record)
        if row != (ordinal, fields, *list(fields.values())[:5], None, 'unverified', record['record_id'], 'observed', record):
            raise ValueError('regional_catalog_row_mismatch')
    return {'count': len(records), 'representative_points': sum(
        record['address']['location']['location'] is not None for record in records),
        'confirmed_aliases': len(metadata['aliases']), 'calculation_inputs': 0}


def read_regional_evidence(db, catalog_id):
    """Read a normalized record by exact edition and row, including suppressed aliases."""
    from .edition_refs import Exact, scoped_editions

    edition, _, ordinal = catalog_id.rpartition(':')
    if not re.fullmatch(r'urf:regional-catalog:[0-9a-f]{64}:[1-9][0-9]{0,8}', catalog_id):
        raise ValueError('invalid_regional_catalog_id')
    selected = scoped_editions(db, (SCOPE,), selection=Exact(edition)).get(SCOPE)
    if not selected or selected[1] != SOURCE_ID:
        return None
    row = db.execute("""SELECT r.payload,r.source_identifier,p.attributes
        FROM catalog.redevelopment_projects p JOIN evidence.source_records r
          ON r.snapshot_id=p.snapshot_id AND r.record_key='regional:' || p.source_row::text
        WHERE p.snapshot_id=%s AND p.source_row=%s AND r.status='observed'""",
        (edition, int(ordinal))).fetchone()
    if not row:
        return None
    record, key, fields = row
    if key != record['record_id'] or fields != catalog_fields(record):
        raise ValueError('regional_catalog_row_mismatch')
    alias = selected[2]['aliases'].get(ordinal)
    return dict(record=record, canonical_catalog_id=alias['catalog_id'] if alias else catalog_id,
                identity_relationship=alias or {'status': 'unresolved'}, calculation_inputs={})

def main():
    import argparse
    import os
    from pathlib import Path
    import psycopg

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifact', type=Path)
    parser.add_argument('--sha256', required=True)
    args = parser.parse_args()
    with psycopg.connect(os.environ['SOURCE_GEO_POSTGRES_DSN']) as db:
        print(json.dumps(ingest_regional_catalog(db, args.artifact, expected_sha256=args.sha256)))


if __name__ == '__main__':
    main()
