"""Retain reviewed redevelopment observations without calling providers."""
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from psycopg.types.json import Jsonb

from services.data_adapter.service import digest
from .redevelopment_seed import ROOT, RESEARCH, REVIEWED_SEEDS, matrix_rows, retained, reviewed_file, reviewed_seed

CROSSWALK = 'fdd5eb7ed6dcbe2951a290192d296ec636aa96ade7129c3ba562311c2989d54c'
TARGETED = '5e2142958345e44c3a3d86c4e72c01111099948f2fa5f89f55d1471174141417'
KIND = 'kind:contractor_disclosures:ba345756f963361fe8a4266824064980004b1a242e5774672137806574231eca'
UNITS = {'m2': '㎡', 'KRW': '원', 'KRW/pyeong': '원/평', 'units': '세대', 'percent': '%'}
ASSOCIATION_FIELDS = {'수입': ('association_revenue', '조합 수입'), '지출': ('association_expenditure', '조합 사업비'),
                      '종전자산': ('pre_development_valuation', '종전자산 평가총액')}


def fact(field, label, value, unit, *, document, reference, url, sha, scope, kind, **details):
    return dict(field=field, label=label, value=value, unit=unit, document_id=document, edition=document,
                reference_date=reference, source_url=url, source_sha256=sha, scope=scope, kind=kind,
                verification='derived' if kind == 'derived' else 'reviewed', **details)


def matrix_fact(row, field, kind, label=None, **details):
    return fact(field, label or row['original_label'], row['normalized_value'], UNITS.get(row['unit'], row['unit']),
                document=row['document_id'], reference=row['publication_date'] or None, url=row['source_url'],
                sha=row['source_sha256'], scope=row['coverage_scope'], kind=kind, locator=row['locator'],
                observed_at=row['acquired_utc'], original_value=row['source_value'], original_unit=row['unit'], limitation=row['missing_or_conflict'], **details)


def notice_summary(number, day, url, sha, authority, status, *, observations=None, published_on=None):
    return dict(document_id=number, edition=number, reference_date=day, source_url=url, source_sha256=sha,
                authority=authority, status=status, observations=observations or {}, published_on=published_on)


def development_facts(key, matrix, anchor, legal, spatial, targeted):
    observations = []
    approval_ids = ({'구로구 2024-161': '구로구'} if key == 'gocheok4' else
                    {'서울시고시 2023-250': '서울특별시', '중구 2026-21': '서울특별시 중구'})
    notices = {}
    for row in matrix:
        doc = row['document_id']
        if doc not in approval_ids:
            continue
        label = row['original_label']
        day = '2024-08-26' if doc == '구로구 2024-161' else row['publication_date']
        notices[doc] = notice_summary(doc, day, row['source_url'], row['source_sha256'], approval_ids[doc], 'original_obtained', published_on=row['publication_date'])
        if label in ASSOCIATION_FIELDS:
            field, display = ASSOCIATION_FIELDS[label]
            item = matrix_fact(row, field, 'approved_estimate', display, published_on=row['publication_date'])
        else:
            item = matrix_fact(row, 'development_plan', 'approved_plan',
                               '분양 지정 (조합원 포함)' if label == '분양' else None, published_on=row['publication_date'])
        item['reference_date'] = day
        observations.append(item)
    for label, field in [('사업 유형', 'project_type'), ('사업 단계', 'development_stage'), ('기존 세대수', 'pre_development_buildings')]:
        value = anchor[{'project_type': 'project_type', 'development_stage': 'stage',
                        'pre_development_buildings': 'existing_households'}[field]]
        if value is not None:
            observations.append(fact(field, label, value, '세대' if field == 'pre_development_buildings' else '',
                document='OA-22856', reference=anchor['reference_date'], url=anchor['download'], sha=anchor['sha256'],
                scope='서울시 추진현황 판본의 기록', kind='observed', locator=f"{anchor['sheet']} row {anchor['source_row']}"))
    if not legal:
        for row in matrix:
            if row['document_id'] == 'S6_design':
                observations.append(matrix_fact(row, 'post_development_buildings', 'published_plan',
                    '시공자 모집 당시 계획 연면적', limitation_detail='2026년 변경 계획의 건축연면적 미확인'))
        return observations, sorted(notices.values(), key=lambda item: item['document_id'])
    history = legal.get('history', {})
    for event in history.get('events', []):
        if event['id'] in ('2023-130', '2025-1242'):
            notices[event['id']] = notice_summary(event['id'], event['date'], event['official_url'], None,
                '구로구', 'contents_unavailable', published_on=event['date'])
    for row in history.get('notices', legal['notices']):
        notices[row['number']] = notice_summary(row['number'], row['publication_date'], row['official_url'], row['sha256'],
                                               row['authority'], 'original_obtained', observations=row['observations'], published_on=row['publication_date'])
    meta = legal['change_record']
    notices[meta['number']] = notice_summary(meta['number'], meta['record_date'], meta['official_url'], meta['metadata_sha256'],
                                             meta['authority'], 'contents_unavailable')
    approved = reviewed_file(ROOT / 'services/review_ui/data/gocheok4_approved_plan_20250814.json')
    latest = notices[approved['notice_number']]
    for name, label, unit in [('building_footprint_m2', '건축면적', '㎡'), ('gross_floor_area_m2', '총연면적', '㎡'),
                              ('maximum_height_m', '최고 높이', 'm'), ('buildings', '계획 주동 수', '동'),
                              ('basement_floors', '지하층수', '층'), ('aboveground_floors', '지상층수', '층')]:
        observations.append(fact('post_development_buildings', label, approved['site'][name], unit, document=latest['document_id'],
            reference=latest['reference_date'], url=latest['source_url'], sha=latest['source_sha256'],
            scope='해당 사업시행변경인가의 건축계획', kind='approved_plan'))
    hub = history.get('buildinghub', {}).get('identity_verification', {}).get('population', {})
    provenance = hub.get('provenance') or []
    if hub.get('totals') and provenance:
        first = provenance[0]
        observations.append(fact('post_development_buildings', '건축 인허가 조회 연면적 (대표 필지 관련)',
            hub['totals']['totArea'], '㎡', document=hub['parent_id'], reference=first['retrieved_at'][:10],
            url=first['source_id'], sha=None, kind='observed',
            scope='BuildingHUB 인허가 조회 범위 · 준공 실측 아님',
            limitation='공식 사업구역 및 고시 판본과의 동일성 미확인',
            source_refs=[dict(document_id=f"{hub['parent_id']} · 조회 {row['page']}", url=row['source_id'],
                              sha256=row['snapshot']) for row in provenance]))
    for item in spatial:
        if item['unit'] == '세대':
            observations.append(fact('development_plan', item['label'], item['value'], item['unit'],
                document='2025000164', reference=item['date'], url=item['url'], sha=item['sha256'],
                scope='최초 입주자모집공고의 공급 내역', kind='published_plan'))
    for item in matrix:
        if item['document_id'] == '32086338/F0000107999160':
            classification = 'prior' if item['original_label'] == '기존 공사비' else 'amendment'
            observations.append(matrix_fact(item, 'construction_cost_amendment', 'contract_amendment',
                published_on=item['publication_date'], decision_date=targeted['amendment']['resolution'],
                classification=classification,
                vat_basis='unknown', limitation_detail='공사비 산정면적과 총 도급액 대응 미확인')
                | {'reference_date': targeted['amendment']['executed']})
    return observations, sorted(notices.values(), key=lambda item: item['document_id'])


def initial_disclosures(matrix, originals, parsed_gs):
    contract = originals['original_contract']
    receipt_ids = ('20251223800423', '20251223800465', '20251223800488')
    evidence_rows = {row['document_id']: row for row in matrix if row['original_label'] == '계약금액'}
    shares = contract['shares']
    total = contract['total_ex_vat']
    amounts = [int(evidence_rows[receipt]['normalized_value']) for receipt in receipt_ids]
    if (parsed_gs['receipt_no'] != receipt_ids[0] or parsed_gs['vat_basis'] != 'excluded'
            or parsed_gs['classification'] != 'initial' or parsed_gs['contract_date'] != contract['date']
            or int(parsed_gs['attributable_amount_krw']) != amounts[0]
            or sum(shares) != 100 or amounts[0] + amounts[1] != total
            or any(amount * 100 != total * share for amount, share in zip(amounts[:2], shares, strict=True))
            or amounts[1] != amounts[2] or not contract['parent_receipt_is_duplicate']):
        raise ValueError('reviewed_contract_reconciliation_failed')
    results = []
    for (receipt, issuer, share) in zip(receipt_ids[:2], ('GS건설', 'HDC현대산업개발'), shares, strict=True):
        row = evidence_rows[receipt]
        item = matrix_fact(row, 'construction_contract', 'initial_contract', f'{issuer} 지분 계약액',
                           vat_basis='excluded', participation_pct=share, classification='contractor_attributable',
                           limitation_detail='최초 공시 범위 · 정정 및 후속 변경 미확인')
        attrs = dict(disclosed_amount_krw=row['normalized_value'], attributable_amount_krw=row['normalized_value'],
                     total_amount_krw=None, participation_ratio=str(share / 100), vat_basis='excluded', classification='initial',
                     signed_contract_status='missing_evidence', contract_date=contract['date'],
                     document_status='disclosure_available', source_sha256=row['source_sha256'], public_disclosure_url=row['source_url'])
        if issuer == 'HDC현대산업개발':
            attrs['duplicate_corroboration'] = evidence_rows[receipt_ids[2]]
        results.append((receipt, receipt, issuer, row['publication_date'], 'disclosure_available', attrs, [item]))
    refs = [evidence_rows[receipt] for receipt in receipt_ids[:2]]
    aggregate = fact('construction_contract', '최초 공시 컨소시엄 총액', total, '원',
        document=' + '.join(receipt_ids[:2]), reference=contract['date'], url=refs[0]['source_url'], sha=None,
        scope='동일 조합 및 공사 개요의 GS·HDC 업체 지분 합계', kind='derived', vat_basis='excluded',
        classification='initial_consortium_total', limitation='서명본 및 후속 변경 미확인',
        source_refs=[dict(document_id=row['document_id'], url=row['source_url'], sha256=row['source_sha256']) for row in refs])
    results.append(('initial-consortium', None, None, contract['date'], 'derived', {}, [aggregate]))
    return results


def backlog_disclosures(db):
    """Use the DB-L2 observations for the explicitly reviewed issuer and source edition."""
    rows = db.execute('''SELECT record_key,issuer,publication_date,attributes FROM evidence.contract_disclosures
        WHERE snapshot_id=%s AND record_key=ANY(%s) ORDER BY record_key''', (KIND, ['S06', 'S07', 'S08'])).fetchall()
    if len(rows) != 3:
        raise ValueError('reviewed_kind_rows_missing_run_source_geo_small_ingest')
    for key, issuer, published, row in rows:
        values = [fact('contractor_backlog', label, row[name], '원', document=key,
                       reference=row['reference_date'], url=row['source_url'], sha=None,
                       kind='order_backlog', scope='대우건설 수주상황 · 시공사 보고 범위',
                       limitation='사업 전체 계약액과 조합 실제 지급액 미확인',
                       source_snapshot=KIND, published_on=published.isoformat())
                  for name, label in [('basic_contract_krw', '수주상황 기본도급액'),
                                      ('completed_construction_amount_krw', '수주상황 완성공사액'),
                                      ('remaining_contract_krw', '수주상황 계약잔액')] if row.get(name) is not None]
        yield ('kind:' + key, None, issuer, published, row['status'], row, values)


def store_project(db, row, site_id, binding, fields, observations, notices, disclosures, *, reviewed_packet=False, normalized=None):
    """Store a reviewed edition atomically. Call inside a writer transaction."""
    catalog_id = row['catalog_id']
    if normalized is not None:
        from .regional_catalog import SOURCE_ID, catalog_fields

        snapshot, _, ordinal = catalog_id.rpartition(':')
        current = db.execute("""SELECT p.attributes FROM catalog.redevelopment_projects p
            JOIN evidence.source_snapshots s USING(snapshot_id)
            WHERE p.snapshot_id=%s AND p.source_row=%s AND s.source_id=%s AND s.status='observed'
            FOR UPDATE OF p""", (snapshot, int(ordinal), SOURCE_ID)).fetchone()
        if not current or current[0] != row['raw_fields'] or current[0] != catalog_fields(normalized):
            raise ValueError('project_catalog_binding_changed')
        if normalized.get('normalization_version') != 'regional-normalization-v1':
            raise ValueError('unsupported_normalized_project_packet')
        key = 'regional:' + ordinal
        db.execute("""INSERT INTO evidence.source_records
            (snapshot_id,record_key,source_identifier,status,payload)
            VALUES (%s,%s,%s,'observed',%s) ON CONFLICT DO NOTHING""",
                   (snapshot, key, normalized['record_id'], Jsonb(normalized)))
        if db.execute("""SELECT source_identifier,status,payload FROM evidence.source_records
            WHERE snapshot_id=%s AND record_key=%s""", (snapshot, key)).fetchone() != (
                normalized['record_id'], 'observed', normalized):
            raise ValueError('regional_evidence_edition_changed')
        return dict(edition=snapshot, observations=len(normalized['fields']), calculation_inputs={})
    official = binding['official_project_id']
    if not site_id or not official or fields.get('site', {}).get('site_id', site_id) != site_id:
        raise ValueError('project_catalog_binding_changed')
    receipt_ids = [item[1] for item in disclosures if item[1] is not None]
    if len(receipt_ids) != len(set(receipt_ids)):
        raise ValueError('duplicate_project_disclosure_receipt')
    catalog_snapshot, _, ordinal = catalog_id.rpartition(':')
    # Serialize competing reviewed imports for this catalog row.
    current = db.execute('''SELECT attributes FROM catalog.redevelopment_projects
        WHERE snapshot_id=%s AND source_row=%s FOR UPDATE''', (catalog_snapshot, int(ordinal))).fetchone()
    if not current or current[0] != row['raw_fields']:
        raise ValueError('project_catalog_binding_changed')
    links = db.execute("""SELECT site_key, attributes->>'official_project_id', relation_status
        FROM catalog.site_identity_links WHERE snapshot_id=%s AND source_key=%s
          AND (relation_status='reviewed_project_identity' OR site_key=%s)""",
                       (catalog_snapshot, catalog_id, site_id)).fetchall()
    if links and links != [(site_id, official, 'reviewed_project_identity')]:
        raise ValueError('project_catalog_identity_conflict')
    if 'development_plan_inputs' in fields:
        if not reviewed_packet or not links:
            raise ValueError('calculation_inputs_require_existing_reviewed_identity')
        fields = dict(fields, development_plan_inputs=checked_plan_inputs(
            fields['development_plan_inputs'], observations, official))
    if len({item[0] for item in disclosures}) != len(disclosures):
        raise ValueError('duplicate_project_disclosure_key')
    # The underlying amount may be corroborated by multiple records, but an identical fact is stored once.
    observations = list({digest(item): item for item in observations}.values())
    notices = list({digest(item): item for item in notices}.values())
    disclosures = sorted(disclosures, key=lambda item: item[0])
    contracts = [(key, receipt, issuer, day, status,
                  dict(attrs, official_project_id=official, review_observations=values))
                 for key, receipt, issuer, day, status, attrs, values in disclosures]
    content = dict(official=official, fields=fields, observations=observations, notices=notices,
                   contracts=[item[-1] for item in disclosures])
    metadata = {'catalog_id': catalog_id}
    if reviewed_packet:
        # Keep the original IDs of retained seeds. Reviewed packets must also
        # distinguish corrections to disclosure metadata and catalog bindings.
        content.update(catalog_id=catalog_id, contracts=contracts)
        metadata['digest_contract'] = 'reviewed_packet_v2'
    sha = digest(content)
    snapshot = 'redevelopment:review:' + sha
    db.execute("""INSERT INTO evidence.source_snapshots(snapshot_id,source_id,sha256,status,metadata)
        VALUES (%s,'redevelopment:review',%s,'observed',%s) ON CONFLICT DO NOTHING""",
               (snapshot, sha, Jsonb(metadata)))
    with db.cursor() as cursor:
        records = [('review', fields), *((f'observation:{i:06}', value) for i, value in enumerate(observations))]
        cursor.executemany("""INSERT INTO evidence.source_records(snapshot_id,record_key,source_identifier,status,payload)
            VALUES (%s,%s,%s,'observed',%s) ON CONFLICT DO NOTHING""",
            [(snapshot, key, official, Jsonb(payload)) for key, payload in records])
        cursor.executemany('''INSERT INTO evidence.official_notices VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT DO NOTHING''', [(snapshot, f'{i:06}', notice['authority'], notice['document_id'],
            notice.get('published_on'), notice['status'], Jsonb(dict(official_project_id=official, review_notice=notice)))
            for i, notice in enumerate(notices)])
        cursor.executemany('''INSERT INTO evidence.contract_disclosures VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT DO NOTHING''', [(snapshot, key, receipt, issuer, row['raw_fields']['구역명칭'], day, status,
            Jsonb(attrs)) for key, receipt, issuer, day, status, attrs in contracts])
    link = dict(binding, evidence_snapshot=snapshot, catalog_raw_digest=digest(row['raw_fields']))
    db.execute("""INSERT INTO catalog.site_identity_links VALUES (%s,%s,%s,'reviewed_project_identity',%s)
        ON CONFLICT(snapshot_id,site_key,source_key) DO UPDATE SET attributes=EXCLUDED.attributes
        WHERE site_identity_links.relation_status=EXCLUDED.relation_status
          AND site_identity_links.attributes IS DISTINCT FROM EXCLUDED.attributes""",
               (catalog_snapshot, site_id, catalog_id, Jsonb(link)))
    return dict(observations=len(observations), notices=len(notices), disclosures=len(disclosures), edition=snapshot)



def checked_plan_inputs(requested, observations, official):
    """Keep only explicitly selected approved facts for the bound project."""
    allowed = {'total_units': ('units', 'approved_project_total_supply'),
               'legal_site_area_m2': ('m2', 'approved_legal_site_area'),
               'building_footprint_m2': ('m2', 'approved_building_footprint')}
    if not isinstance(requested, dict) or requested.keys() - allowed.keys():
        raise ValueError('unsupported_development_plan_input')
    inputs = {}
    for key, value in requested.items():
        unit, semantic = allowed[key]
        matching = {digest(row): row for row in observations if row.get('field') == key
                    and row.get('unit') == unit and row.get('semantic') == semantic
                    and row.get('kind') == 'approved_plan' and row.get('verification') == 'reviewed'
                    and row.get('official_project_id') == official and row.get('value') == value
                    and re.fullmatch(r'[0-9a-f]{64}', row.get('source_sha256') or '')
                    and all(row.get(k) for k in ('source_url', 'reference_date', 'edition', 'document_id', 'locator'))}
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            raise ValueError('unverified_development_plan_input') from None
        if (len(matching) != 1 or not number.is_finite() or number <= 0
                or key == 'total_units' and number != number.to_integral_value()):
            raise ValueError('unverified_development_plan_input')
        inputs[key] = value
    return inputs


def ingest_packet(conn, path, *, in_transaction=False):
    """Import an operator-reviewed packet with the same contract as the P33 importer."""
    packet = path if isinstance(path, dict) else json.loads(path.read_text(encoding='utf-8-sig'))
    if set(packet) == {'catalog', 'normalized'}:
        from contextlib import nullcontext

        with (nullcontext() if in_transaction else conn.transaction()):
            return store_project(conn, packet['catalog'], None, {}, {}, [], [], [],
                                 normalized=packet['normalized'])
    if (set(packet) != {'catalog', 'site_id', 'binding', 'fields', 'observations', 'notices', 'disclosures'}
            or set(packet['fields']) - {'site', 'source_version', 'development_plan_inputs'}):
        raise ValueError('invalid_reviewed_project_packet')
    disclosures = [(key, receipt, issuer, date.fromisoformat(day).isoformat() if day is not None else None,
                    status, attrs, values) for key, receipt, issuer, day, status, attrs, values in packet['disclosures']]
    with conn.transaction():
        return store_project(conn, packet['catalog'], packet['site_id'], packet['binding'], packet['fields'],
                             packet['observations'], packet['notices'], disclosures, reviewed_packet=True)


def ingest(conn):
    crosswalk = json.loads(retained(RESEARCH + 'site_crosswalk.json', CROSSWALK))
    targeted = json.loads(retained(RESEARCH + 'site_crosswalk_p0.json', TARGETED))
    evidence = matrix_rows()
    result = {}
    with conn.transaction():
        for catalog_id, (key, _, district, code, official) in REVIEWED_SEEDS.items():
            row, site, source, request, spatial, finance = reviewed_seed(catalog_id)
            identity = crosswalk['sites'][key]
            anchor = identity['oa'][-1]
            page = identity['association_page']
            if anchor['source_code'] != code or anchor['district'] != district or page['params']['cafeId'] != official:
                raise ValueError('project_catalog_binding_changed')
            binding = dict(official_project_id=official, review_key=key, identity_url=page['endpoint'] + '?' + urlencode(page['params']),
                           identity_evidence=page, oa_anchor=anchor)
            legal = source.get('legal_notice_evidence')
            fields = dict(site=site, source_version=source['source_version'], request=request, spatial=spatial,
                          finance=finance, legal_notice_evidence=legal)
            if source.get('published_sale_schedule') is not None:
                fields['published_sale_schedule'] = source['published_sale_schedule']
            matrix = [item for item in evidence if item['site_id'] == key and item['normalized_value']]
            observations, notices = development_facts(key, matrix, anchor, legal, spatial, targeted[key])
            disclosures = (list(backlog_disclosures(conn)) if key == 'gocheok4' else
                           initial_disclosures(matrix, targeted[key], crosswalk['sindang_disclosure']))
            result[key] = store_project(conn, row, site['site_id'], binding, fields, observations, notices, disclosures)
    return result


def ingest_opendart_disclosures(conn, artifact_path):
    """Store parsed OpenDART contract disclosures with provenance, scope, and correction history."""
    from pathlib import Path
    from .ingest import snapshot

    path = Path(artifact_path)
    payload = json.loads(path.read_text(encoding='utf8'))
    records = payload.get('records')
    if not isinstance(records, list) or not records:
        raise ValueError('invalid_opendart_artifact')
    with conn.transaction(), conn.cursor() as cur:
        sid, digest_hex = snapshot(cur, 'opendart:contract-disclosures', path,
                                   metadata={'record_count': len(records)})
        cur.execute(
            """UPDATE evidence.source_snapshots SET status='superseded'
               WHERE source_id='opendart:contract-disclosures' AND snapshot_id<>%s AND status='observed'""",
            (sid,),
        )
        batch = []
        for rec in records:
            rno = rec['receipt_no']
            pub = rec.get('disclosure_date')
            if isinstance(pub, str) and re.fullmatch(r'\d{8}', pub):
                pub = f'{pub[:4]}-{pub[4:6]}-{pub[6:8]}'
            batch.append((
                sid, rno, rno, rec.get('company'), rec.get('project_name'),
                pub, rec.get('document_status', 'disclosure_available'), Jsonb(rec),
            ))
        cur.executemany(
            """INSERT INTO evidence.contract_disclosures
               (snapshot_id, record_key, receipt_no, issuer, project_name, publication_date, status, attributes)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            batch,
        )
        return {'snapshot_id': sid, 'sha256': digest_hex, 'records': len(batch), 'inserted': cur.rowcount}
