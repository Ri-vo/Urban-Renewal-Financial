"""Resolve project-bound regulatory references from retained Atlas inventories."""
from datetime import date
from os import environ

from domain.korean_identifiers import canonical_text, validate_pnu
from services.data_adapter.service import digest
from services.source_geo.edition_refs import Active, EditionError, resolve_planning_edition
from services.source_geo.site_identity import JURISDICTION_ALIASES, LEGAL_PROVINCE_CODES

from .atlas_parcels import InventoryUnavailable
from .project_spatial_evidence import project_spatial_evidence
from .source_geo_postgres import connection, database_mode, parcel_refs


def regulatory_binding(source):
    project = source['project_review']
    site, = source['records']
    catalog_id = project.get('catalog_id') or ''
    return {
        'catalog_id': catalog_id, 'catalog_edition': catalog_id.rpartition(':')[0],
        'site_id': site['site_id'], 'site_version': site['version'],
        'source_version': source.get('source_version'), 'source_snapshot': source.get('snapshot_id'),
        'official_project_id': None if project.get('identity_conflict') else project.get('official_project_id'),
    }


def checked_regulatory_evidence(source):
    """Return verified supplemental content and a diagnostic for the selected B1 source."""
    project = source.get('project_review') or {}
    if 'regulatory_evidence' not in project:
        return {}, 'missing'
    packet = project['regulatory_evidence']
    binding = packet.get('binding') if isinstance(packet, dict) else None
    if not isinstance(binding, dict):
        return {}, 'binding_missing'
    expected = regulatory_binding(source)
    for key, value in expected.items():
        if key not in binding or binding[key] != value or (key != 'official_project_id' and not value):
            return {}, key + '_mismatch'
    evidence = {key: value for key, value in packet.items() if key != 'binding'}
    if binding.get('evidence_digest') != digest(evidence):
        return {}, 'evidence_digest_mismatch'
    return evidence, 'verified'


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


def _parcel_references(project, location):
    identification = project['identification']
    parcels = []
    if validate_pnu(location.get('pnu')):
        parcels.append(dict(location, status='spatial_reference'))
    for row in identification['relationships']:
        if row['dataset'] != 'r8:membership' or row['status'] not in ('verified', 'supported'):
            continue
        trace = row['provenance'] or {}
        if validate_pnu(trace.get('pnu')) and (trace.get('official_schedule') or {}).get('status') == 'success':
            parcels.append(dict(pnu=trace['pnu'], status='partial', basis='official_schedule_entry',
                                source_edition=row['edition'], source_record=row['record_id'], provenance=trace))
    return parcels


def _planning_status(row):
    return {'partial': 'partial', 'ok': 'spatial_reference', 'no_result': 'no_match',
            'unavailable': 'unavailable'}[row['state']]


def _empty_planning(status, reason, **scope):
    from .atlas_planning import LAYERS

    return [dict(layer=layer, status=status, reason=reason, coverage='unknown', matches=[],
                 **scope) for layer in LAYERS]


def _schedule_planning(scope, references, *, status='missing', reason='schedule_parcel_geometry_missing'):
    from .atlas_planning import parcel_intersections

    pnu, edition = scope['pnu'], scope.get('parcel_edition')
    fields = dict(scope='partial_schedule_parcel', pnu=pnu, parcel_edition=edition,
                  references=references, project_coverage='partial')
    if edition:
        try:
            rows = parcel_intersections(None, pnu, edition)
        except InventoryUnavailable as error:
            if str(error) != 'parcel_selection_stale':
                status, reason = 'unavailable', str(error)
        else:
            for row in rows:
                row['matches'] = [match for match in row['matches'] if match.get('relation') != 'touching']
                if row['state'] == 'ok' and not row['matches']:
                    row['state'] = 'no_result'
                row.update(status=_planning_status(row), **fields)
            return rows
    return _empty_planning(status, reason, **fields)


def _project_planning(spatial, parcels, identification_state):
    location = spatial.get('location') or {}
    planning = []
    for row in spatial.get('planning', ()):
        scope = row['scope']
        reference = dict(location, scope=scope)
        if scope == 'reference_boundary':
            boundary = spatial['boundary']
            reference = dict(boundary, scope=scope, source_edition=boundary.get('source_version'),
                             source_record=boundary.get('boundary_id'))
        planning.append(dict(row, status=_planning_status(row), references=[reference],
                             project_coverage='partial'))
    scheduled = {}
    for row in parcels:
        if row.get('basis') == 'official_schedule_entry':
            refs = scheduled.setdefault(row['pnu'], [])
            reference = row | {'scope': 'partial_schedule_parcel'}
            if reference not in refs:
                refs.append(reference)
    schedule_rows = []
    if scheduled:
        try:
            with connection() as db:
                editions = parcel_refs(db)
        except InventoryUnavailable:
            editions = None
        for pnu, references in sorted(scheduled.items()):
            scope = {'scope': 'partial_schedule_parcel', 'pnu': pnu}
            ref = editions.get(pnu[:2]) if editions is not None else None
            if ref is None:
                status, reason = (('unavailable', 'parcel_inventory_unavailable') if editions is None else
                                  ('missing', 'schedule_parcel_geometry_missing'))
                schedule_rows.extend(_schedule_planning(scope, references, status=status, reason=reason))
                continue
            spatial_ref = scope | {'parcel_edition': ref.edition_id, 'parcel_source_snapshot': ref.source_snapshot_id,
                                   'parcel_sha256': ref.sha256}
            bound_refs = [reference | spatial_ref for reference in references]
            equivalent = [row for row in planning if row['scope'] == 'reference_parcel'
                          and row['state'] != 'unavailable'
                          and (row.get('pnu'), row.get('parcel_edition')) == (pnu, ref.edition_id)]
            if equivalent:
                for row in equivalent:
                    row['references'].extend(bound_refs)
            else:
                schedule_rows.extend(_schedule_planning(spatial_ref, bound_refs))
    if planning or schedule_rows:
        return planning + schedule_rows
    unavailable = spatial.get('state') not in ('ready', 'location_unavailable') or identification_state != 'ready'
    return _empty_planning(
        'unavailable' if unavailable else 'missing',
        'project_spatial_unavailable' if unavailable else 'location_missing',
        scope=None, references=[], project_coverage='unknown',
    )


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


def spatial_regulatory_evidence(project, *, spatial=None):
    """References are scoped to a catalog row and never attest business extent."""
    if project.get('identity_conflict'):
        return dict(status='conflicting', reason='project_identity_conflict')
    identification = project['identification']
    retained_location = identification.get('location') or {}
    if not database_mode():
        return dict(status='unavailable', reason='source_geo_not_configured',
                    parcels=_parcel_references(project, retained_location))
    catalog_id = project['catalog_id']
    if (not spatial or spatial.get('catalog_id') != catalog_id
            or spatial.get('catalog_edition') != catalog_id.rpartition(':')[0]):
        spatial = project_spatial_evidence(catalog_id, include_quantities=False)
    location = spatial.get('location') or retained_location
    parcels = _parcel_references(project, location)
    # Only the retained identification proof can corroborate a PNU-derived legal code.
    jurisdiction_location = dict(location)
    if location is not retained_location:
        same_parcel = all(location.get(key) == retained_location.get(key)
                          for key in ('pnu', 'parcel_edition', 'coordinates'))
        jurisdiction_location['parcel_sha256'] = retained_location.get('parcel_sha256') if same_parcel else None
    return dict(status='resolved', jurisdiction=_jurisdiction(project, jurisdiction_location, parcels), parcels=parcels,
                parcel_status='partial' if parcels else ('missing' if identification['state'] == 'ready' else 'unavailable'),
                planning=_project_planning(spatial, parcels, identification['state']), building_registry=_building_registry(parcels))
