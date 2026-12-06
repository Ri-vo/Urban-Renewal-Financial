"""Read-only API for shared external PF evidence."""
from services.source_geo.site_identity import pf_site_ids

import re
from datetime import date
from urllib.parse import parse_qs, unquote

from .atlas_parcels import InventoryUnavailable
from .identification import project_relationships
from .project_review import CATALOG_ID
from .source_geo_postgres import connection
from .pf_validation import assess

ROUTE = re.compile(r'/api/pf/(?:(sites)/([^/]+)(?:/(facilities|events|candidates))?|(facilities|disclosures)/([^/]+))')
CONFLICT = """EXISTS (
    SELECT 1 FROM pf.observations other
    WHERE other.facility_id=o.facility_id AND other.as_of_date=o.as_of_date
      AND other.field=o.field
      AND (other.payload->>'tranche') IS NOT DISTINCT FROM (o.payload->>'tranche')
      AND (other.payload->>'unit') IS NOT DISTINCT FROM (o.payload->>'unit')
      AND (other.payload->>'field_semantics') IS NOT DISTINCT FROM (o.payload->>'field_semantics')
      AND other.payload->'value' <> 'null'::jsonb AND other.payload->'value' <> o.payload->'value'
)"""
DUPLICATES = """(SELECT count(*) FROM pf.observations other
    WHERE other.observation_id <> o.observation_id AND o.facility_id IS NOT NULL
      AND other.facility_id=o.facility_id AND other.as_of_date=o.as_of_date AND other.field=o.field
      AND (other.payload->>'tranche') IS NOT DISTINCT FROM (o.payload->>'tranche')
      AND (other.payload->>'unit') IS NOT DISTINCT FROM (o.payload->>'unit')
      AND (other.payload->>'field_semantics') IS NOT DISTINCT FROM (o.payload->>'field_semantics')
      AND other.payload->'value' <> 'null'::jsonb AND other.payload->'value'=o.payload->'value')"""
RELATIONSHIPS = """COALESCE((
    SELECT jsonb_agg(to_jsonb(r) || jsonb_build_object(
        'event_date', e.event_date, 'publication_date', rs.metadata->>'publication_date')
        ORDER BY r.relationship_id)
    FROM pf.relationships r
    LEFT JOIN pf.observations ro ON ro.observation_id = r.evidence->>'observation_id'
    LEFT JOIN pf.events e ON e.observation_id = ro.observation_id
    LEFT JOIN evidence.source_snapshots rs ON rs.snapshot_id = ro.snapshot_id
    WHERE r.from_facility = o.facility_id OR r.to_facility = o.facility_id
), '[]'::jsonb)"""
OBSERVATIONS = f"""SELECT jsonb_build_object(
    'observation_id', o.observation_id, 'facility_id', o.facility_id,
    'receipt_no', o.receipt_no, 'metadata', s.metadata, 'snapshot_id', o.snapshot_id, 'source_id', s.source_id,
    'disclosure_url', d.source_url, 'event_date', e.event_date, 'classification', e.classification,
    'conflicting', {CONFLICT}, 'potential_duplicate_count', {DUPLICATES}, 'relationships', {RELATIONSHIPS}, 'superseded', EXISTS (SELECT 1 FROM evidence.source_snapshots newer WHERE newer.source_id LIKE 'pf:%%' AND newer.metadata->>'amendment_receipt_no'=o.receipt_no), 'observation', o.payload,
    'site_links', COALESCE((SELECT jsonb_agg(to_jsonb(l) ORDER BY l.link_id)
        FROM pf.site_links l WHERE l.observation_id=o.observation_id), '[]'::jsonb)
    ) FROM pf.observations o JOIN evidence.source_snapshots s USING(snapshot_id)
      JOIN pf.disclosures d ON d.receipt_no=o.receipt_no
      LEFT JOIN pf.events e ON e.observation_id=o.observation_id"""
SITE = """EXISTS (SELECT 1 FROM pf.site_links l
    WHERE l.observation_id=o.observation_id AND l.site_id=%s AND l.status='verified')"""


def page_rows(db, sql, where, params, order_by, offset, limit):
    result = db.execute(sql + ' WHERE ' + where + ' ORDER BY ' + order_by + ' LIMIT %s OFFSET %s',
                        (*params, limit + 1, offset)).fetchall()
    return [row[0] for row in result[:limit]], offset + limit if len(result) > limit else None


def empty_reason(offset, items, exists=None):
    """Explain an empty page without changing the legacy ``status`` value.

    ``page_exhausted``: a later page (offset > 0) returned nothing; earlier pages stay valid.
    ``no_evidence``: the requested scope holds no observation (for search: no PF observation at all).
    ``no_match``: observations exist but none matches the search conditions.
    """
    if items:
        return None
    if offset:
        return 'page_exhausted'
    return 'no_match' if exists and exists() else 'no_evidence'


def _present(item):
    item['validation'] = assess(item)
    if item.get('conflicting'):
        row = item['observation']
        row['conflicting_value'] = row['value']
        row['value'] = None
        row['verification_status'] = 'conflicting'


def _catalog_pf(identifier):
    catalog_id = identifier.removeprefix('catalog:')
    if not CATALOG_ID.fullmatch(catalog_id):
        return None, {}
    snapshot = project_relationships(catalog_id)
    rows = {(row['record_id'], row['edition']): row for row in snapshot['relationships']
            if row['dataset'].startswith('pf:')}
    return {key: value for key, value in snapshot.items() if key != 'relationships'}, rows


def query(kind, identifier, resource=None, *, offset=0, limit=100, connect=connection):
    identification, linked = (None, {})
    if (kind, resource) == ('sites', 'candidates'):
        identification, linked = _catalog_pf(identifier)
    with connect() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        result = {'status': 'evidence_available', 'absence_implies_no_debt': False,
                  'scope': 'project' if kind == 'sites' else 'reference'}
        if kind == 'sites' and resource == 'candidates':
            # Candidate IDs are stored in evidence, including catalog-only rows
            # without a reviewed site identity. Never promote them to verified.
            sql = OBSERVATIONS
            where = """EXISTS (SELECT 1 FROM pf.site_links l
                WHERE l.observation_id=o.observation_id
                  AND l.status IN ('candidate','ambiguous')
                  AND ((l.evidence->'candidates') ? %s OR l.site_id=%s))"""
            params = (identifier, identifier)
            order_by = 'o.as_of_date DESC NULLS LAST, o.observation_id'
            result['requested_site_id'] = identifier
            if identification is not None:
                result['identification'] = identification
                if identification['state'] == 'ready':
                    # A valid edition-scoped Package E snapshot supersedes the ingest-time
                    # name candidates. Join exact observation and edition keys.
                    where = """(o.observation_id, o.snapshot_id) IN
                        (SELECT * FROM unnest(%s::text[], %s::text[]))"""
                    params = ([key[0] for key in linked], [key[1] for key in linked])
        elif kind == 'sites':
            links = pf_site_ids(db, identifier.removeprefix('catalog:'))
            site = links[0][0] if len(links) == 1 else None
            result.update(site_id=site, requested_site_id=identifier)
            if not site:
                return 200, {**result, 'status': 'unresolved_site_identity', 'items': [], 'next_offset': None}
            where, params = SITE, (site,)
            if resource == 'facilities':
                sql = """SELECT to_jsonb(f) FROM pf.facilities f"""
                where = 'EXISTS (SELECT 1 FROM pf.observations o WHERE o.facility_id=f.facility_id AND ' + SITE + ')'
                order_by = 'f.facility_id'
            elif resource == 'events':
                sql = f"""SELECT to_jsonb(e) || jsonb_build_object(
                    'receipt_no', o.receipt_no, 'facility_id', o.facility_id,
                    'observation', o.payload, 'metadata', s.metadata, 'snapshot_id', o.snapshot_id,
                    'conflicting', {CONFLICT}, 'potential_duplicate_count', {DUPLICATES}, 'relationships', {RELATIONSHIPS}, 'superseded', EXISTS (SELECT 1 FROM evidence.source_snapshots newer
                        WHERE newer.source_id LIKE 'pf:%%' AND newer.metadata->>'amendment_receipt_no'=o.receipt_no),
                    'site_links', COALESCE((SELECT jsonb_agg(to_jsonb(l) ORDER BY l.link_id)
                        FROM pf.site_links l WHERE l.observation_id=o.observation_id), '[]'::jsonb))
                    FROM pf.events e JOIN pf.observations o USING(observation_id)
                    JOIN evidence.source_snapshots s USING(snapshot_id)"""
                order_by = 'e.event_date NULLS LAST, e.event_id'
            else:
                sql, order_by = OBSERVATIONS, 'o.as_of_date DESC NULLS LAST, o.observation_id'
            result['unresolved_observations'] = db.execute("""SELECT count(DISTINCT observation_id)
                FROM pf.site_links WHERE site_id=%s AND status IN ('candidate','ambiguous')""", (site,)).fetchone()[0]
        elif kind == 'facilities':
            info = db.execute('SELECT to_jsonb(f) FROM pf.facilities f WHERE facility_id=%s',
                              (identifier,)).fetchone()
            if not info:
                return 404, {'status': 'facility_not_found'}
            result['facility'] = info[0]
            result['relationships'] = [row[0] for row in db.execute("""SELECT to_jsonb(r)
                FROM pf.relationships r WHERE from_facility=%s OR to_facility=%s
                ORDER BY relationship_id LIMIT 200""", (identifier, identifier)).fetchall()]
            sql, where, params, order_by = OBSERVATIONS, 'o.facility_id=%s', (identifier,), 'o.as_of_date DESC NULLS LAST, o.observation_id'
        else:
            info = db.execute('SELECT to_jsonb(d) FROM pf.disclosures d WHERE receipt_no=%s',
                              (identifier,)).fetchone()
            if not info:
                return 404, {'status': 'disclosure_not_found'}
            result['disclosure'] = info[0]
            result['versions'] = [row[0] for row in db.execute("""SELECT jsonb_build_object(
                'snapshot_id', snapshot_id, 'metadata', metadata, 'sha256', sha256)
                FROM evidence.source_snapshots
                WHERE source_id LIKE 'pf:%%' AND metadata->>'receipt_no'=%s
                ORDER BY snapshot_id LIMIT 200""", (identifier,)).fetchall()]
            result['amended_by'] = [row[0] for row in db.execute("""SELECT DISTINCT metadata->>'receipt_no'
                FROM evidence.source_snapshots WHERE source_id LIKE 'pf:%%'
                AND metadata->>'amendment_receipt_no'=%s AND metadata ? 'receipt_no'
                ORDER BY 1 LIMIT 200""", (identifier,)).fetchall()]
            sql, where, params, order_by = OBSERVATIONS, 'o.receipt_no=%s', (identifier,), 'o.observation_id'
        items, next_offset = page_rows(db, sql, where, params, order_by, offset, limit)
        # Scoped lookups have no user condition beyond their scope, so no extra query is needed.
        result['empty_reason'] = empty_reason(offset, items)
        if not items:
            result['status'] = ('unresolved_site_identity' if result.get('unresolved_observations')
                                else 'no_disclosure_evidence')
        for item in items:
            if 'observation_id' not in item:
                continue
            _present(item)
            relationship = linked.get((item['observation_id'], item['snapshot_id']))
            if relationship:
                item['project_relationship'] = {
                    k: relationship[k] for k in ('status', 'source_status', 'provenance', 'dataset', 'edition')
                }
                if relationship.get('candidate_evidence'):
                    item['project_relationship']['candidate_evidence'] = relationship['candidate_evidence']
                    item['project_relationship']['candidate_count'] = relationship['candidate_count']
            elif kind == 'sites':
                status = 'verified' if resource != 'candidates' else 'candidate'
                if resource == 'candidates' and any(
                    link['status'] == 'ambiguous' and
                    (link['site_id'] == identifier or identifier in (link['evidence'].get('candidates') or []))
                    for link in item['site_links']
                ):
                    status = 'ambiguous'
                item['project_relationship'] = {'status': status}
        return 200, {**result, 'items': items, 'next_offset': next_offset}



def search(filters, *, offset=0, limit=100, connect=connection):
    """Search retained fields; all filters are literal substrings and combined with AND."""
    columns = {
        'project': "COALESCE(o.payload->>'source_site', '')",
        'borrower': "COALESCE(o.payload->>'borrower', '')",
        'contractor': "COALESCE(o.payload->>'filer', '')",
        'facility': "concat_ws(' ', o.payload->>'loan_type', o.payload->>'lender', o.facility_id)",
        'field': "o.field",
        'receipt': "o.receipt_no",
        'institution': "concat_ws(' ', o.payload->>'filer', o.payload->>'lender', o.payload->>'guarantor', s.metadata->>'corp_name')",
        'party': "concat_ws(' ', o.payload->>'filer', o.payload->>'contracting_party', o.payload->>'borrower', o.payload->>'guarantor', o.payload->>'lender')",
    }
    dates = {'observed_from': '>=', 'observed_to': '<='}
    clauses, params = [], []
    for key, value in filters.items():
        if (key not in columns and key not in dates) or not isinstance(value, str) or not value.strip() or len(value) > 100:
            raise ValueError('invalid_pf_query')
        if key in dates:
            parsed_date = date.fromisoformat(value)
            if parsed_date.isoformat() != value:
                raise ValueError('invalid_pf_query')
            clauses.append('o.as_of_date ' + dates[key] + ' %s')
            params.append(parsed_date)
        elif key in ('field', 'receipt'):
            clauses.append(columns[key] + ' = %s')
            params.append(value)
        elif key == 'project':
            clauses.append("""(strpos(lower(COALESCE(o.payload->>'source_site', '')), lower(%s)) > 0
                OR EXISTS (SELECT 1 FROM pf.site_links l,
                    jsonb_array_elements(CASE WHEN jsonb_typeof(l.evidence->'sources') = 'array'
                        THEN l.evidence->'sources' ELSE '[]'::jsonb END) source
                    WHERE l.observation_id=o.observation_id AND
                    strpos(lower(COALESCE(source->>'source_project', '') || ' ' ||
                        COALESCE(source->>'catalog_name', '')), lower(%s)) > 0))""")
            params.extend((value.strip(), value.strip()))
        else:
            clauses.append('strpos(lower(' + columns[key] + '), lower(%s)) > 0')
            params.append(value.strip())
    if (not clauses or ('observed_from' in filters and 'observed_to' in filters
                        and filters['observed_from'] > filters['observed_to'])):
        raise ValueError('invalid_pf_query')
    with connect() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        items, next_offset = page_rows(db, OBSERVATIONS, ' AND '.join(clauses), params,
                                      'o.as_of_date DESC NULLS LAST, o.observation_id', offset, limit)
        for item in items:
            _present(item)
        # Only a first empty page checks whether any PF observation exists at all.
        reason = empty_reason(offset, items, lambda: db.execute(
            'SELECT EXISTS (SELECT 1 FROM pf.observations)').fetchone()[0])
        return 200, {'status': 'evidence_available' if items else 'no_disclosure_evidence',
                     'scope': 'reference', 'absence_implies_no_debt': False, 'empty_reason': reason,
                     'items': items, 'next_offset': next_offset}

def dispatch(handler, parsed):
    from services.x1_consumer.sessions import SessionError

    if parsed.path == '/api/pf/schedule-risk':
        from services.management.pf_schedule import schedule_view
        try:
            handler.check_origin()
            raw = parse_qs(parsed.query, strict_parsing=True, max_num_fields=2, keep_blank_values=True)
            if set(raw) != {'bridge_maturity', 'first_pf_expected_draw'} or any(len(v) != 1 for v in raw.values()):
                raise ValueError
            dates = {}
            for key, values in raw.items():
                value = values[0]
                dates[key] = date.fromisoformat(value).isoformat() if value else None
                if value and dates[key] != value:
                    raise ValueError
            result = schedule_view({'id': 'scenario', 'forecast_version': 0, 'pf_schedule': dates})
            return handler.respond(200, result)
        except ValueError:
            return handler.respond(400, {'error': 'invalid_pf_schedule_query'})
        except SessionError as error:
            return handler.respond(error.status, {'error': error.code})
    if parsed.path == '/api/pf/search':
        try:
            handler.check_origin()
            raw = parse_qs(parsed.query, strict_parsing=True, max_num_fields=12, keep_blank_values=True)
            if any(len(v) != 1 for v in raw.values()):
                raise ValueError
            offset = int(raw.pop('offset', ['0'])[0])
            limit = int(raw.pop('limit', ['100'])[0])
            if not 0 <= offset <= 1000000 or not 1 <= limit <= 200:
                raise ValueError
            return handler.respond(*search({k: v[0] for k, v in raw.items()}, offset=offset, limit=limit))
        except ValueError:
            return handler.respond(400, {'error': 'invalid_pf_query'})
        except SessionError as error:
            return handler.respond(error.status, {'error': error.code})
        except InventoryUnavailable:
            return handler.respond(503, {'error': 'pf_evidence_database_unavailable'})
    match = ROUTE.fullmatch(parsed.path)
    if not match:
        return handler.respond(404, {'error': 'pf_route_not_found'})
    site, site_id, resource, object_kind, object_id = match.groups()
    identifier = unquote(site_id or object_id)
    try:
        handler.check_origin()
        raw = parse_qs(parsed.query, strict_parsing=True, max_num_fields=2, keep_blank_values=True)
        if any(k not in ('offset', 'limit') or len(v) != 1 for k, v in raw.items()):
            raise ValueError
        offset = int(raw.get('offset', ['0'])[0])
        limit = int(raw.get('limit', ['100'])[0])
        if not 0 <= offset <= 1000000 or not 1 <= limit <= 200 or not re.fullmatch(r'[A-Za-z0-9:._-]{1,220}', identifier):
            raise ValueError
    except ValueError:
        return handler.respond(400, {'error': 'invalid_pf_query'})
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    try:
        return handler.respond(*query(site or object_kind, identifier, resource, offset=offset, limit=limit))
    except InventoryUnavailable:
        return handler.respond(503, {'error': 'pf_evidence_database_unavailable'})
