"""Resolve project-bound regulatory references from retained Atlas inventories."""
from datetime import date
from os import environ

from domain.korean_identifiers import canonical_text, validate_pnu
from services.source_geo.edition_refs import Active, EditionError, resolve_planning_edition
from services.source_geo.site_identity import JURISDICTION_ALIASES, LEGAL_PROVINCE_CODES

from .atlas_parcels import InventoryUnavailable
from .source_geo_postgres import connection, database_mode, parcel_refs


def _jurisdiction(project, location, parcels):
    fields = project['basic_information']['fields']
    province = canonical_text(fields.get('시도'))
    region = LEGAL_PROVINCE_CODES.get(JURISDICTION_ALIASES.get(province, province))
    district = canonical_text(fields.get('시군구'))
    catalog = {key: project['basic_information'][key] for key in ('catalog_edition', 'source_url', 'reference_date')}
    result = dict(status='missing', code=None, legal_code=None, catalog=catalog, province=province, district=district)
    if not region or not district:
        return result | {'reason': 'catalog_jurisdiction_incomplete'}
    canonical_province = JURISDICTION_ALIASES.get(province, province)
    province_names = [canonical_province, *(alias for alias, name in JURISDICTION_ALIASES.items()
                                            if name == canonical_province and alias != canonical_province)]
    try:
        x, y = location.get('coordinates') or (None, None)
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            edition = environ.get('ATLAS_ADMIN_BOUNDARY_EDITION') or resolve_planning_edition(
                db, selection=Active()).boundary_edition
            rows = db.execute("""SELECT b.code,b.name,e.edition,e.source_url,e.reference_date,e.source_sha256,
                    e.classification, CASE WHEN b.name=%s THEN public.ST_Covers(b.geom,public.ST_Transform(
                        public.ST_SetSRID(public.ST_MakePoint(%s,%s),4326),5186)) END
                FROM geo.administrative_boundaries b JOIN geo.administrative_editions e USING(edition)
                JOIN geo.administrative_boundaries p ON p.edition=b.edition AND p.level='sido'
                    AND p.code=left(b.code,length(p.code))
                WHERE b.edition=%s AND b.level='sigungu' AND NOT e.synthetic AND p.name=ANY(%s)
                ORDER BY b.code""", (district, x, y, edition, province_names)).fetchall()
            edition_exists = bool(rows) or db.execute(
                'SELECT EXISTS(SELECT 1 FROM geo.administrative_editions WHERE edition=%s AND NOT synthetic)',
                (edition,)).fetchone()[0]
    except (InventoryUnavailable, EditionError):
        return result | {'status': 'unavailable', 'reason': 'administrative_source_unavailable'}
    matches = [row for row in rows if row[1] == district]
    if not matches:
        return result | {'status': 'missing' if edition_exists else 'unavailable',
                         'reason': ('district_code_unresolved' if rows else 'outside_administrative_footprint'
                                    if edition_exists else 'administrative_edition_unavailable')}
    sources = [dict(code=code, name=name, edition=edition, source_url=url, reference_date=day.isoformat(),
                    source_sha256=sha, classification=classification, covers_reference=covers)
               for code, name, edition, url, day, sha, classification, covers in matches]
    if len(sources) != 1:
        return result | {'status': 'conflicting', 'sources': sources, 'reason': 'jurisdiction_records_disagree'}
    admin, = sources
    pnu_codes = {parcel['pnu'][:5] for parcel in parcels}
    # Atlas administrative and PNU code systems differ. Corroborate the legal
    # prefix with the exact parcel and its point in the named district.
    pnu = validate_pnu(location.get('pnu'))
    legal_code = admin['code'] if admin['classification'] == 'legal' and len(admin['code']) == 5 else None
    if legal_code is None and pnu and admin['covers_reference'] and location.get('parcel_sha256'):
        legal_code = pnu[:5]
    if (admin['covers_reference'] is False or len(pnu_codes) > 1
            or any(not code.startswith(region) or (legal_code and code != legal_code) for code in pnu_codes)):
        return result | {'status': 'conflicting', 'sources': sources, 'reason': 'jurisdiction_records_disagree'}
    return result | {'status': 'confirmed', 'code': admin['code'], 'legal_code': legal_code, 'sources': sources,
                     'scope': 'catalog_administrative_jurisdiction',
                     'reason': None if legal_code else 'legal_district_code_unresolved'}


def _parcel_references(project):
    identification = project['identification']
    location = identification.get('location') or {}
    regional = project.get('regional_evidence') or {}
    if not location and regional.get('catalog_id') == project['catalog_id']:
        candidate = regional.get('address', {}).get('location') or {}
        point = candidate.get('location') or {}
        if point:
            location = dict(regional['source'], pnu=point.get('pnu'), coordinates=point['point'],
                            kind='representative', basis='regional_representative_parcel',
                            source_edition=regional['source']['edition'], location_method=candidate.get('method'),
                            location_status=candidate.get('status'))
    parcels = []
    if validate_pnu(location.get('pnu')):
        parcels.append(dict(location, status='spatial_reference'))
    for row in identification['relationships']:
        if row['dataset'] != 'r8:membership' or row['status'] not in ('verified', 'supported'):
            continue
        trace = row['provenance'] or {}
        if validate_pnu(trace.get('pnu')) and trace.get('official_schedule', {}).get('status') == 'success':
            parcels.append(dict(pnu=trace['pnu'], status='partial', basis='official_schedule_entry',
                                source_edition=row['edition'], source_record=row['record_id'], provenance=trace))
    return location, parcels


def _planning(location, status='missing', reason='location_missing'):
    from .atlas_planning import LAYERS, parcel_intersections

    if not (location.get('coordinates') or (location.get('pnu') and location.get('parcel_edition'))):
        return [dict(layer=layer, status=status, reason=reason, matches=[]) for layer in LAYERS]
    try:
        pnu, edition = location.get('pnu'), location.get('parcel_edition')
        geometry = {'type': 'Point', 'coordinates': location.get('coordinates')}
        results = parcel_intersections(geometry, pnu, edition) if pnu and edition else parcel_intersections(geometry)
    except InventoryUnavailable as error:
        return [dict(layer=layer, status='unavailable', reason=str(error), matches=[]) for layer in LAYERS]
    for row in results:
        row['status'] = {'partial': 'partial', 'ok': 'spatial_reference', 'no_result': 'no_match'}[row['state']]
        row['scope'] = location.get('scope') or ('reference_parcel' if pnu and edition else 'reference_point')
        row['pnu'] = pnu
        row['parcel_edition'] = edition
    return results


def _project_planning(location, parcels, identification_state):
    if location:
        return _planning(location)
    scheduled = sorted({row['pnu'] for row in parcels if row['basis'] == 'official_schedule_entry'})
    if scheduled:
        try:
            with connection() as db:
                editions = parcel_refs(db)
        except InventoryUnavailable:
            return _planning({}, 'unavailable', 'parcel_inventory_unavailable')
        results = [layer for pnu in scheduled if pnu[:2] in editions
                   for layer in _planning(dict(pnu=pnu, parcel_edition=editions[pnu[:2]].edition_id,
                                               scope='partial_schedule_parcel'))]
        return results or _planning({}, 'missing', 'schedule_parcel_geometry_missing')
    if identification_state != 'ready':
        return _planning({}, 'unavailable', 'project_identification_unavailable')
    return _planning({})


def _building_registry(parcels):
    from .buildinghub_acquisition import recorded, recorded_observation

    pnus = sorted({row['pnu'] for row in parcels})
    if not pnus:
        return dict(status='missing', reason='parcel_identifier_missing', records=[])
    rows, state = recorded(pnus)
    records = [recorded_observation(row, row['operation'], date.today()) for row in rows]
    status = ('partial' if records else 'missing') if state == 'available' else state
    if state == 'truncated':
        status = 'partial'
    return dict(status=status, source_state=state, scope='retained_parcel_records', records=records)


def spatial_regulatory_evidence(project):
    """References are scoped to a catalog row and never attest business extent."""
    if project.get('identity_conflict'):
        return dict(status='conflicting', reason='project_identity_conflict')
    location, parcels = _parcel_references(project)
    if not database_mode():
        return dict(status='unavailable', reason='source_geo_not_configured', parcels=parcels)
    identification_state = project['identification']['state']
    return dict(status='resolved', jurisdiction=_jurisdiction(project, location, parcels), parcels=parcels,
                parcel_status='partial' if parcels else ('missing' if identification_state == 'ready' else 'unavailable'),
                planning=_project_planning(location, parcels, identification_state), building_registry=_building_registry(parcels))
