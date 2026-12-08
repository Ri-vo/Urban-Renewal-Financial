"""Maintenance validation for the additional scopes in the Planning registry."""
from hashlib import sha256
import json
import re
from urllib.parse import urlsplit

from psycopg.types.json import Jsonb

MARKET_MEMBERS = {
    'transactions': ('molit:15126468:detail-capture', 'apartment_transactions'),
    'complexes': ('reb:15106861', 'apartment_complexes'),
    'supply': ('applyhome:15101046', 'sale_announcements'),
    'housing_models': ('applyhome:15101047', 'housing_models'),
    'competition': ('applyhome:15098905:competition-capture', 'subscription_competition'),
    'occupancy': ('reb:15111714:occupancy', 'occupancy_records'),
}


def _catalog(db, snapshot, artifact, meta):
    from services.review_ui.atlas_catalog import R6
    expected, failures = R6.parse(artifact)
    rows = db.execute("""SELECT source_row,attributes,province,district,project_name,stage,project_type,
        planned_households,status FROM catalog.redevelopment_projects
        WHERE snapshot_id=%s ORDER BY source_row""", (snapshot,)).fetchall()
    if not expected or failures or len(rows) != len(expected):
        raise ValueError('catalog_record_count_mismatch')
    for row, source in zip(rows, expected):
        fields = source['raw']
        households = fields[R6.FIELDS[6]].strip()
        count = None if households in R6.MISSING else int(households)
        if (count is not None and count < 0) or row[-1] not in ('unverified', 'observed') or row[:-1] != (
            source['source_row'], fields, *(fields[key] for key in R6.FIELDS[:5]), count
        ):
            raise ValueError('catalog_source_row_mismatch')
    if meta.get('encoding') != 'cp949' or urlsplit(meta.get('url', '')).scheme != 'https':
        raise ValueError('invalid_catalog_source_metadata')
    return {'count': len(rows)}


def _spatial(db, layer, region, snapshot, source, digest, metadata):
    table = 'parcels' if layer == 'parcel' else 'buildings'
    family = 'ald002' if layer == 'parcel' else 'ald010'
    edition = metadata.get('edition')
    row = db.execute(f"""SELECT edition,source_sha256,source_srid,attributes->>'region'
        FROM geo.{layer}_editions WHERE snapshot_id=%s""", (snapshot,)).fetchall()
    if source != f'{family}:{region}' or not edition or row != [(edition, digest, 5186, region)]:
        raise ValueError('spatial_source_mismatch')
    manifest = metadata.get('validated_import') or {}
    expected = manifest.get('shards')
    if not isinstance(expected, dict) or not expected or any(type(n) is not int or n <= 0 for n in expected.values()):
        raise ValueError('spatial_import_manifest_required')
    rows = db.execute(f"""SELECT source_shard,count(*), count(*) FILTER (WHERE
           (pnu IS NOT NULL AND left(pnu,2)<>%s) OR
           public.ST_IsEmpty(geom) OR NOT public.ST_IsValid(geom) OR public.ST_SRID(geom)<>5186)
        FROM geo.{table} WHERE edition=%s GROUP BY 1""", (region, edition)).fetchall()
    if dict((shard, count) for shard, count, _ in rows) != expected or any(bad for _, _, bad in rows):
        raise ValueError('spatial_import_incomplete_or_invalid')
    if db.execute("""SELECT indisvalid FROM pg_index
        WHERE indexrelid=to_regclass(%s)""", (f'geo.{table}_geom_gist',)).fetchone() != (True,):
        raise ValueError('spatial_index_unavailable')
    return {'edition': edition, 'shards': sorted(expected), 'count': sum(expected.values())}


def _market(db, artifact):
    manifest = json.loads(artifact)
    if (set(manifest) != {'members', 'counts', 'districts', 'district_months'}
            or set(manifest['members']) != set(MARKET_MEMBERS) or set(manifest['counts']) != set(MARKET_MEMBERS)):
        raise ValueError('market_bundle_members_incomplete')
    members = manifest['members']
    transaction_meta = {}
    for kind, (provider, table) in MARKET_MEMBERS.items():
        row = db.execute("""SELECT source_id,sha256,status,metadata FROM evidence.source_snapshots
            WHERE snapshot_id=%s""", (members[kind],)).fetchone()
        if kind == 'supply' and row:
            from . import market_supply
            if row[0] == market_supply.SOURCE:
                provider = market_supply.SOURCE
        if not row or row[0] != provider or row[2] != 'observed' or members[kind] != f'{provider}:{row[1]}':
            raise ValueError('market_member_invalid')
        if kind == 'supply' and provider == market_supply.SOURCE:
            market_supply.validate(db, members[kind], row[1])
        rows, = db.execute(f'SELECT count(*) FROM market.{table} WHERE snapshot_id=%s', (members[kind],)).fetchone()
        if kind == 'transactions' and (row[3] or {}).get('capture_contract') == 'reviewed_transactions':
            transaction_meta = row[3]
        if (type(manifest['counts'][kind]) is not int or rows != manifest['counts'][kind]
                or (rows <= 0 and not (kind == 'transactions' and transaction_meta))):
            raise ValueError('market_member_incomplete')
    if transaction_meta:
        pages, = db.execute("""SELECT count(*) FROM evidence.source_records
            WHERE snapshot_id=%s AND record_key LIKE 'page:%%' AND status='observed'
            AND payload->>'outcome' IN ('success','empty')""", (members['transactions'],)).fetchone()
        if (transaction_meta['pages'] != pages or transaction_meta['rows'] != manifest['counts']['transactions']
                or transaction_meta['district_months'] != manifest['district_months']):
            raise ValueError('reviewed_market_transactions_incomplete')
    periods = db.execute("""SELECT DISTINCT payload->>'district',payload->>'contract_month'
        FROM evidence.source_records WHERE snapshot_id=%s AND record_key LIKE 'page:%%'
        AND status='observed' AND payload->>'outcome' IN ('success','empty')""", (members['transactions'],)).fetchall()
    districts = manifest['districts']
    if (not periods or set(districts) != {code for code, _ in periods}
            or any(not re.fullmatch('[0-9]{5}', code or '') or not re.fullmatch('[0-9]{4}(0[1-9]|1[0-2])', period or '')
                   for code, period in periods)
            or any(not isinstance(name, str) or not name.strip() for name in districts.values())):
        raise ValueError('market_coverage_mismatch')
    actual_months = {code: sorted(period for district, period in periods if district == code) for code in districts}
    if actual_months != manifest['district_months']:
        raise ValueError('market_coverage_mismatch')
    for kind, table in [('housing_models', 'housing_models'), ('competition', 'subscription_competition')]:
        if db.execute(f"""SELECT 1 FROM market.{table} x WHERE x.snapshot_id=%s
            AND NOT EXISTS (SELECT 1 FROM market.sale_announcements a WHERE a.snapshot_id=%s
                AND (a.house_manage_no,a.pblanc_no)=(x.house_manage_no,x.pblanc_no)) LIMIT 1""",
                      (members[kind], members['supply'])).fetchone():
            raise ValueError('market_supply_identity_mismatch')
    return manifest


def validate_dataset(db, scope, snapshot, artifact_path):
    """Certify the immutable input once. Publication is a separate action."""
    from .edition_refs import scoped_registry

    with db.transaction():
        if not scoped_registry(db):
            raise ValueError('scoped_registry_unavailable')
        db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', (scope + '-edition-management',))
        if scope == 'market' and artifact_path:
            from .ingest import snapshot as store_snapshot
            if snapshot != 'urf:market-bundle:' + sha256(artifact_path.read_bytes()).hexdigest():
                raise ValueError('snapshot_artifact_mismatch')
            with db.cursor() as cursor:
                store_snapshot(cursor, 'urf:market-bundle', artifact_path)
        row = db.execute("""SELECT source_id,sha256,reference_date,acquired_at,metadata
            FROM evidence.source_snapshots WHERE snapshot_id=%s AND status='observed' FOR SHARE""", (snapshot,)).fetchone()
        if not row or snapshot != f'{row[0]}:{row[1]}':
            raise ValueError('snapshot_identity_mismatch')
        source, digest, reference, acquired, metadata = row
        if scope == 'catalog' and source == 'molit:15160169' and reference and acquired:
            artifact = artifact_path.read_bytes() if artifact_path else b''
            if sha256(artifact).hexdigest() != digest:
                raise ValueError('snapshot_artifact_mismatch')
            report = _catalog(db, snapshot, artifact, metadata)
        elif scope == 'catalog:regional' and source == 'urf:regional-catalog':
            from .regional_catalog import validate_regional_catalog

            artifact = artifact_path.read_bytes() if artifact_path else b''
            if sha256(artifact).hexdigest() != digest:
                raise ValueError('snapshot_artifact_mismatch')
            report = validate_regional_catalog(db, snapshot, artifact, metadata)
        elif match := re.fullmatch(r'(parcel|building):([0-9]{2})', scope):
            if artifact_path:
                manifest = json.loads(artifact_path.read_bytes())
                if manifest.get('source_sha256') != digest or manifest.get('edition') != metadata.get('edition'):
                    raise ValueError('spatial_import_manifest_mismatch')
                metadata = dict(metadata, validated_import=manifest)
            report = _spatial(db, *match.groups(), snapshot, source, digest, metadata)
        elif scope == 'market' and source == 'urf:market-bundle':
            artifact = artifact_path.read_bytes() if artifact_path else b''
            if sha256(artifact).hexdigest() != digest:
                raise ValueError('snapshot_artifact_mismatch')
            report = _market(db, artifact)
        else:
            raise ValueError('unsupported_edition_scope_or_source')
        db.execute("""INSERT INTO geo.planning_validated_editions(scope,snapshot_id,validation) VALUES (%s,%s,%s)
            ON CONFLICT (snapshot_id) DO NOTHING""", (scope, snapshot, Jsonb(report)))
        if db.execute("""SELECT validation FROM geo.planning_validated_editions
            WHERE scope=%s AND snapshot_id=%s""", (scope, snapshot)).fetchone() != (report,):
            raise ValueError('validated_edition_changed')
        return report
