"""Edition-bound Atlas navigation points and retained boundary metadata."""
from hashlib import sha256
import json
from pathlib import Path
import re

from domain.korean_identifiers import canonical_text, legacy_lot_address
from services.source_geo.site_identity import reviewed_bindings

from .atlas_parcels import InventoryUnavailable, address_key
from .r8_membership import PROJECTION, PROJECTION_SHA, R8, REPORTS, checked_json, recorded_membership
from .source_geo_postgres import (
    _active_aliases,
    _parse_catalog_edition,
    catalog_record,
    catalog_snapshot,
    connection,
    database_mode,
    parcel_refs,
)

ADDRESS_PROJECTION = Path(__file__).with_name('data') / 'r6_atlas_addresses.json'
ADDRESS_DIGEST = 'bb9a58c53bcd41bc92e82a728aa28a8ad878487207b965668d3727d24fe6be17'
ADDRESS_SOURCE = 'seoul.xlsx'
POINT = 'public.ST_AsGeoJSON(public.ST_Transform(public.ST_PointOnSurface(parcel.geom),4326), 7)'

ADDRESS_SQL = f"""
    SELECT input.ordinal, parcel.edition, parcel.pnu, {POINT}
    FROM unnest(%s::integer[], %s::text[], %s::text[], %s::text[])
        AS input(ordinal, edition, reversed_address, lot_kind)
    CROSS JOIN LATERAL (
        SELECT edition,pnu,geom FROM geo.parcels
        WHERE edition=input.edition AND reverse(address)=input.reversed_address
          AND substring(pnu,11,1)=input.lot_kind
        LIMIT 2
    ) parcel
"""
PARCEL_SQL = f"""
    SELECT DISTINCT ON (input.ordinal) input.ordinal, parcel.edition, parcel.pnu, {POINT}
    FROM unnest(%s::integer[], %s::text[], %s::text[]) AS input(ordinal,pnu,edition)
    JOIN geo.parcels parcel ON parcel.pnu=input.pnu AND parcel.edition=input.edition
    WHERE NOT public.ST_IsEmpty(parcel.geom)
    ORDER BY input.ordinal, input.pnu, parcel.edition
"""


def unique_bindings(rows):
    sites, catalogs = {}, {}
    for site, catalog_id in rows:
        sites.setdefault(site, set()).add(catalog_id)
        catalogs.setdefault(catalog_id, set()).add(site)
    return {site: next(iter(values)) for site, values in sites.items()
            if len(values) == 1 and len(catalogs[next(iter(values))]) == 1}


def row_number(catalog_id, edition):
    prefix, _, number = catalog_id.rpartition(':')
    return int(number) if prefix == edition and number.isascii() and number.isdecimal() else None


def anchors(repository, catalog_edition, registered_catalog_ids):
    """Use exact evidence links only. A parcel point represents a recorded vicinity."""
    linked = set()
    for row in repository.evidence():
        if row.pnu_identity.status != 'success':
            continue
        if row.official_schedule.status != 'success' and row.reference_overlap.status != 'success' and not row.legacy_candidate:
            continue
        ordinal = row_number(registered_catalog_ids.get(row.site_id, row.site_id), catalog_edition)
        if ordinal is not None:
            linked.add((ordinal, row.pnu))
    return sorted(linked)


def address_projection(catalog_source, source):
    raw = ADDRESS_PROJECTION.read_bytes().replace(b'\r\n', b'\n')
    if sha256(raw).hexdigest() != ADDRESS_DIGEST:
        raise InventoryUnavailable('atlas_address_projection_mismatch')
    document = json.loads(raw)
    if document['catalog_sha256'] != catalog_source['sha256'] or document['source_sha256'] != source['sha256']:
        raise InventoryUnavailable('atlas_address_edition_mismatch')
    return {int(ordinal): value for ordinal, value in document['locations'].items()}


def catalog_address(raw):
    """Use only a complete lot expression in the catalog name as a vicinity signal."""
    province, district, name = (canonical_text(raw[key]) for key in ('시도', '시군구', '구역명칭'))
    if not province or not district or not name:
        return None
    match = re.fullmatch(r'([가-힣0-9]+[동읍면리가])\s*((?:산\s*)?[0-9]+(?:\s*-\s*[0-9]+)?)(?:\s*번지(?:\s*일[대원])?|\s*일[대원])', name)
    return legacy_lot_address(f'{province} {district} {match[1]} {match[2]}') if match else None


def address_signals(rows, projection, workbook, catalog_source, snapshot, parcel_regions):
    from domain.gwangju_jeonnam import alternate_address
    from services.source_geo.site_identity import JURISDICTION_ALIASES, LEGAL_PROVINCE_CODES

    result = {}
    for ordinal, raw in rows:
        province = canonical_text(raw['시도'])
        region = LEGAL_PROVINCE_CODES.get(JURISDICTION_ALIASES.get(province, province))
        if ordinal in projection:
            address, _, sheet, workbook_row = projection[ordinal]
            source = dict(source_edition=f"r6:source:seoul.xlsx:{workbook['sha256']}",
                          source_url=workbook['url'], reference_date=workbook['reference_date'],
                          source_sha256=workbook['sha256'], retrieved_at=workbook.get('retrieved_at'),
                          source_record=f'{sheet}:{workbook_row}', address=address,
                          basis='seoul_workbook_address')
        else:
            address = catalog_address(raw)
            if address is None:
                continue
            source = dict(source_edition=snapshot, source_url=catalog_source['url'],
                          reference_date=catalog_source['reference_date'], source_record=str(ordinal),
                          source_sha256=catalog_source['sha256'], retrieved_at=catalog_source.get('retrieved_at'),
                          address=address, basis='catalog_lot_expression')
        if region not in parcel_regions:
            alternate = alternate_address(address)
            if not alternate:
                continue
            region = LEGAL_PROVINCE_CODES.get(alternate.split(' ', 1)[0])
            if region not in parcel_regions:
                continue
            address = alternate
        key, kind = address_key(address)
        result[ordinal] = (parcel_regions[region], key[::-1], kind, source)
    return result


def boundaries(db, snapshot, location_bindings):
    """Expose source metadata for retained reference observations without delivering archived geometry."""
    holdouts = checked_json(R8 / 'holdouts.json', REPORTS['holdouts.json'])
    projection = checked_json(PROJECTION, PROJECTION_SHA)
    if row_number(projection['catalog_id'], snapshot) is None:
        return []
    cases = {case['id']: case['catalog_row'] for case in holdouts['cases'] if case.get('catalog_row')}
    guwol_row = row_number(projection['catalog_id'], snapshot)
    if guwol_row is not None:
        cases['guwol'] = guwol_row
    for case in holdouts['cases']:
        # The historical regression probe is keyed by provider identity rather than catalog row.
        sites = {site for site, pnu in location_bindings if pnu == case['pnu']}
        if len(sites) == 1:
            site, = sites
            cases.setdefault(case['id'], site)
    records = db.execute("""
        SELECT s.source_id,s.snapshot_id,r.reference_key
        FROM geo.spatial_references r JOIN evidence.source_snapshots s USING(snapshot_id)
        WHERE s.status='observed' AND r.status='reference_unverified'
          AND s.source_id LIKE 'r8-d:boundary:%%' AND r.geom IS NOT NULL
          AND NOT public.ST_IsEmpty(r.geom)
        ORDER BY s.snapshot_id,r.reference_key
    """).fetchall()
    return [dict(catalog_id=f'{snapshot}:{cases[source_id.rsplit(":", 1)[1]]}', kind='reference',
                 source_edition=edition, source_record=key)
            for source_id, edition, key in records if source_id.rsplit(':', 1)[1] in cases]


def project_locations(db, rows, catalog_source, workbook, snapshot, membership, *, editions=None, restrict_rows=False):
    if membership is not None and membership.mode != 'recorded':
        membership = None
    editions = parcel_refs(db) if editions is None else editions
    parcel_regions = {region: ref.edition_id for region, ref in editions.items()}
    projection = address_projection(catalog_source, workbook) if workbook else {}
    signals = address_signals(rows, projection, workbook, catalog_source, snapshot, parcel_regions)
    bindings = unique_bindings(reviewed_bindings(db, snapshot))
    # Workbook identity is a location-only crosswalk. Keep official identity and membership separate.
    location_bindings = {f'seoul:OA-22856:{item[1]}': f'{snapshot}:{ordinal}' for ordinal, item in projection.items()}
    location_bindings.update(bindings)
    linked = anchors(membership, snapshot, location_bindings) if membership is not None else []
    if restrict_rows:
        ordinals = {ordinal for ordinal, _ in rows}
        linked = [(ordinal, pnu) for ordinal, pnu in linked if ordinal in ordinals]
    points = {}
    if signals:
        params = list(map(list, zip(*[(ordinal, *signal[:3]) for ordinal, signal in signals.items()])))
        ambiguous = set()
        for ordinal, edition, pnu, point in db.execute(ADDRESS_SQL, params).fetchall():
            if ordinal in points:
                ambiguous.add(ordinal)
            points[ordinal] = (point, dict(signals[ordinal][3], kind='representative', parcel_edition=edition, pnu=pnu))
        points = {ordinal: value for ordinal, value in points.items()
                  if ordinal not in ambiguous and value[0] is not None and json.loads(value[0])['coordinates']}
    supported = [(ordinal, pnu, parcel_regions[pnu[:2]])
                 for ordinal, pnu in linked if pnu[:2] in parcel_regions]
    if supported:
        params = list(map(list, zip(*supported)))
        facts = {(row_number(location_bindings.get(row.site_id, row.site_id), snapshot), row.pnu): row
                 for row in membership.evidence()}
        for ordinal, edition, pnu, point in db.execute(PARCEL_SQL, params).fetchall():
            fact = facts[ordinal, pnu]
            reference = next((item for item in fact.provenance if item.kind in (
                'recorded_parcel_response', 'recorded_reference_response') and item.url), None)
            retrieved = reference.version if reference and 'T' in reference.version else None
            points[ordinal] = (point, dict(kind='reference', basis='recorded_parcel', pnu=pnu, parcel_edition=edition,
                source_edition=fact.source_version, source_url=next((item.url for item in fact.provenance if item.url), None),
                source_document_url=reference.url if reference else None,
                source_sha256=reference.sha256 if reference else None, retrieved_at=retrieved,
                reference_date=None, source_record=fact.site_id, address=None))
    return points, bindings, linked


def _regional_location(regional):
    evidence = regional['address']['location']
    location = evidence['location']
    if not location:
        return None
    origin = regional['source']
    return location['point'], dict(
        kind='representative', basis='regional_representative_parcel', pnu=location['pnu'],
        parcel_edition=None, source_edition=origin['edition'], source_url=origin['source_url'],
        source_record=origin['source_record'], reference_date=origin['reference_date'],
        address=regional['address']['normalized_lot'] or regional['address']['raw'],
    )


def regional_projects(db, edition):
    from services.source_geo.edition_refs import Active, Exact

    selection = Active() if edition == 'regional' else Exact(edition)
    _, source, snapshot, reviews = catalog_snapshot(db, selection=selection, regional=True)
    aliases = source['aliases']
    national_rows = {}
    if aliases:
        national_id = next(iter(aliases.values()))['catalog_id'].rpartition(':')[0]
        _, national_source, _, national_reviews = catalog_snapshot(db, selection=Exact(national_id))
        national_rows = dict(db.execute("""SELECT source_row,attributes FROM catalog.redevelopment_projects
            WHERE snapshot_id=%s AND source_row=ANY(%s)""",
            (national_id, [int(alias['catalog_id'].rpartition(':')[2]) for alias in aliases.values()])).fetchall())
    rows = db.execute("""SELECT p.source_row,p.attributes,r.payload
        FROM catalog.redevelopment_projects p JOIN evidence.source_records r
          ON r.snapshot_id=p.snapshot_id AND r.record_key='regional:' || p.source_row::text
        WHERE p.snapshot_id=%s AND r.status='observed' ORDER BY p.source_row""", (snapshot,)).fetchall()
    if len(rows) != source['record_count']:
        raise InventoryUnavailable('catalog_snapshot_mismatch')
    projects = []
    for ordinal, raw, regional in rows:
        loc = _regional_location(regional)
        if not loc:
            continue
        point, location = loc
        alias = aliases.get(str(ordinal))
        if alias:
            target = int(alias['catalog_id'].rpartition(':')[2])
            record = catalog_record(target, national_rows[target], national_source, national_reviews)
            record['regional_catalog_id'] = f'{snapshot}:{ordinal}'
        else:
            record = catalog_record(ordinal, raw, source, reviews, regional)
        projects.append(dict(record=record, position=point, site_id=None, location=location))
    return dict(state='ok', projects=projects, boundaries=[], catalog_edition=snapshot,
                coverage=dict(catalog_rows=len(rows), located_rows=len(projects), displayed_rows=len(projects)))


def query(edition=None):
    if not database_mode():
        return {'state': 'unavailable', 'projects': [], 'boundaries': []}
    try:
        mode, sel1, sel2 = _parse_catalog_edition(edition)
    except ValueError:
        raise ValueError('invalid_catalog_query') from None
    if mode == 'single_regional':
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            return regional_projects(db, edition)
    state = 'ok'
    try:
        repository = recorded_membership().repository
    except InventoryUnavailable:
        # R8 is independent of usable address evidence.
        repository = None
        state = 'partial'
    reg_source = reg_snapshot = None
    reg_reviews = {}
    reg_rows = []
    with connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        manifest, source, snapshot, reviews = catalog_snapshot(
            db, selection=sel1 if mode in ('single_national', 'pinned_unified') else None)
        rows = db.execute('SELECT source_row,attributes FROM catalog.redevelopment_projects WHERE snapshot_id=%s ORDER BY source_row',
                          (snapshot,)).fetchall()
        workbook = next((item for item in manifest if item['file'] == ADDRESS_SOURCE), None)
        if workbook is None:
            state = 'partial'
        points, bindings, linked = project_locations(db, rows, source, workbook, snapshot, repository)
        if mode in ('unified', 'pinned_unified'):
            try:
                _, reg_source, reg_snapshot, reg_reviews = catalog_snapshot(db, selection=sel2, regional=True)
                if reg_snapshot == snapshot or 'edition_id' not in reg_source:
                    reg_source = reg_snapshot = None
                    reg_reviews = {}
            except InventoryUnavailable:
                if mode == 'pinned_unified':
                    raise
            if reg_snapshot:
                reg_to_nat, nat_to_regs = _active_aliases(db, snapshot, reg_source)
                reg_rows = db.execute("""SELECT p.source_row,p.attributes,r.payload
                    FROM catalog.redevelopment_projects p JOIN evidence.source_records r
                      ON r.snapshot_id=p.snapshot_id AND r.record_key='regional:' || p.source_row::text
                    WHERE p.snapshot_id=%s AND r.status='observed' ORDER BY p.source_row""", (reg_snapshot,)).fetchall()
                if len(reg_rows) != reg_source['record_count']:
                    raise InventoryUnavailable('catalog_snapshot_mismatch')
            else:
                reg_to_nat, nat_to_regs = {}, {}
        else:
            reg_to_nat, nat_to_regs = {}, {}
    try:
        with connection() as db:
            boundary_metadata = boundaries(db, snapshot, linked)
    except (InventoryUnavailable, OSError, ValueError):
        state = 'partial'
        boundary_metadata = []
    registered_sites = {catalog_id: site for site, catalog_id in bindings.items()}
    reg_by_ordinal = {ordinal: (raw, payload) for ordinal, raw, payload in reg_rows}
    projects = []
    for ordinal, raw in rows:
        if ordinal in points:
            point, location = points[ordinal]
            position = json.loads(point)['coordinates']
        elif ordinal in nat_to_regs:
            loc = next(
                (item for reg_row in nat_to_regs[ordinal]
                 if (item := _regional_location(reg_by_ordinal[reg_row][1])) is not None),
                None,
            )
            if not loc:
                continue
            position, location = loc
        else:
            continue
        record = catalog_record(ordinal, raw, source, reviews)
        if ordinal in nat_to_regs:
            linked_ids = [f'{reg_snapshot}:{reg_row}' for reg_row in nat_to_regs[ordinal]]
            record['regional_catalog_id'] = linked_ids[0]
            record['regional_catalog_ids'] = linked_ids
        projects.append(dict(record=record, position=position,
                             location=location, site_id=registered_sites.get(record['catalog_id'])))
    for ordinal, raw, reg_payload in reg_rows:
        if ordinal in reg_to_nat:
            continue
        loc = _regional_location(reg_payload)
        if not loc:
            continue
        position, location = loc
        record = catalog_record(ordinal, raw, reg_source, reg_reviews, reg_payload)
        projects.append(dict(record=record, position=position,
                             location=location, site_id=registered_sites.get(record['catalog_id'])))
    total_catalog_rows = len(rows) + (len(reg_rows) - len(reg_to_nat) if reg_snapshot else 0)
    if len(projects) > 5000:
        state = 'partial'
    editions = [snapshot, reg_snapshot] if reg_snapshot else [snapshot]
    result = dict(state=state, projects=projects[:5000], boundaries=boundary_metadata,
                  catalog_edition=','.join(editions),
                  coverage=dict(catalog_rows=total_catalog_rows, located_rows=len(projects), displayed_rows=min(len(projects), 5000)))
    if mode in ('unified', 'pinned_unified'):
        result['catalog_editions'] = editions
    return result


def located_catalog_ids(db, nat_snapshot, nat_source, manifest, *, reg_snapshot=None, nat_to_regs=None, reg_to_nat=None,
                        candidate_filter=None):
    """Return (located_catalog_ids, usable_location) for backend location filtering."""
    usable = True
    try:
        repository = recorded_membership().repository
    except InventoryUnavailable:
        repository = None
        usable = False
    workbook = next((item for item in manifest if item['file'] == ADDRESS_SOURCE), None)
    if workbook is None:
        usable = False
    if candidate_filter is None:
        nat_rows = db.execute(
            'SELECT source_row,attributes FROM catalog.redevelopment_projects WHERE snapshot_id=%s ORDER BY source_row',
            (nat_snapshot,),
        ).fetchall()
    else:
        # The caller supplies only its parameterized, pre-location catalog predicates.
        where, args = candidate_filter
        nat_rows = db.execute(
            f'SELECT p.source_row,p.attributes FROM catalog.redevelopment_projects p '
            f'WHERE p.snapshot_id=%s AND ({where}) ORDER BY p.source_row',
            (nat_snapshot, *args),
        ).fetchall()
    try:
        if not nat_rows:
            points = {}
        elif candidate_filter is None:
            points, _, _ = project_locations(db, nat_rows, nat_source, workbook, nat_snapshot, repository)
        else:
            points, _, _ = project_locations(db, nat_rows, nat_source, workbook, nat_snapshot, repository,
                                             restrict_rows=True)
    except (InventoryUnavailable, OSError, ValueError):
        # Location evidence can be unavailable independently of the catalog.
        # Preserve confirmed regional locations and classify missing results conservatively.
        points = {}
        usable = False
    located = {f'{nat_snapshot}:{ordinal}' for ordinal in points}
    if reg_snapshot:
        reg_located = {
            row for row, in db.execute(
                """SELECT p.source_row
                   FROM catalog.redevelopment_projects p
                   JOIN evidence.source_records r
                     ON r.snapshot_id=p.snapshot_id AND r.record_key='regional:' || p.source_row::text
                   WHERE p.snapshot_id=%s AND r.status='observed'
                     AND r.payload->'address'->'location'->'location' IS NOT NULL
                     AND jsonb_typeof(r.payload->'address'->'location'->'location')='object'""",
                (reg_snapshot,),
            ).fetchall()
        }
        for nat_ordinal, reg_rows in (nat_to_regs or {}).items():
            if nat_ordinal not in points and any(r in reg_located for r in reg_rows):
                located.add(f'{nat_snapshot}:{nat_ordinal}')
        for reg_ordinal in reg_located:
            if reg_ordinal not in (reg_to_nat or {}):
                located.add(f'{reg_snapshot}:{reg_ordinal}')
    if len(located) > 5000:
        usable = False
    return located, usable
