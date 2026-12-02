"""Read-only, edition-scoped batch identification for catalog consumers.

Relationships are discovery evidence; they do not authorize PF, boundary or finance adoption.
"""
from collections import Counter, defaultdict
from time import perf_counter

from domain.korean_identifiers import legacy_lot_address
from services.source_geo.site_identity import (CatalogScope, CandidateSignals, SiteRef,
    build_candidate_index, find_candidates, resolve_sites)


def identify(catalog, observations, resolutions=()):
    """Identify observations against one indexed catalog; preserve observation grain.

    Each input has dataset, edition, record_id and names; optional jurisdiction,
    addresses and an authority-qualified official_ref. Returned IDs are edition-scoped.
    No database writes or consumer-specific adoption decisions are made.
    """
    index = build_candidate_index(catalog)
    address_index = defaultdict(list)
    for row in catalog:
        for value in row.get('addresses', ()):
            address = legacy_lot_address(value)
            if address:
                address_index[address].append(row)
    by_ref = {r.ref: r for r in resolutions}
    results, seen, duplicates = [], {}, 0
    for obs in observations:
        key = (obs['dataset'], obs['edition'], obs['record_id'])
        if key in seen:
            if seen[key] != obs:
                raise ValueError('conflicting_observation_identity')
            duplicates += 1
            continue
        seen[key] = obs
        ref = obs.get('official_ref')
        resolution = by_ref.get(ref)
        candidates = find_candidates(index, CandidateSignals(tuple(obs.get('names') or ()),
                                     obs.get('jurisdiction')), limit=max(1, len(catalog)))
        matches = {}
        addresses = {legacy_lot_address(x) for x in obs.get('addresses', ())}
        addresses.discard(None)
        possible = list(candidates.rows)
        for address in addresses:
            possible.extend(address_index.get(address, ()))
        for row in possible:
            cid = f"{row['snapshot_id']}:{row['source_row']}"
            lots = {legacy_lot_address(x) for x in row.get('addresses', ())}
            lots.discard(None)
            matches[cid] = {'catalog_id': cid, 'name': row['project_name'],
                            'same_address': bool(addresses & lots),
                            'method': 'normalized_name' if row in candidates.rows else 'address'}
        if resolution:
            for link in resolution.links:
                cid = link['catalog_id']
                matches.setdefault(cid, {'catalog_id': cid, 'name': None,
                                         'same_address': False, 'method': 'official_id'})
        ids = sorted(matches)
        if resolution and resolution.status == 'conflicting':
            status = 'conflicting'
        elif resolution and resolution.status == 'verified':
            verified_ids = {link['catalog_id'] for link in resolution.links
                            if link['relation_status'] == 'reviewed_project_identity'}
            status = 'conflicting' if set(ids) - verified_ids else 'verified'
        elif len(ids) > 1:
            status = 'ambiguous'
        elif ids:
            status = 'candidate'
        else:
            status = 'missing'
        results.append({'dataset': key[0], 'edition': key[1], 'record_id': key[2],
                        'status': status, 'candidates': [matches[x] for x in ids],
                        'source_status': obs.get('source_status')})
    return {'results': results, 'duplicate_observations': duplicates}


def load_and_identify(db, *, scope):
    """Read R6, PF observations and contractor disclosures in bounded batch queries.

    Scope explicitly selects catalog editions; observed source snapshots are retained.
    The caller owns the transaction and chooses whether source editions are suitable.
    """
    if not isinstance(scope, CatalogScope):
        raise ValueError('catalog_scope_required')
    timings = {}
    t = perf_counter()
    rows = db.execute("""SELECT p.snapshot_id,p.source_row,p.province,p.district,p.project_name,p.attributes
        FROM catalog.redevelopment_projects p JOIN evidence.source_snapshots s USING(snapshot_id)
        WHERE p.snapshot_id=ANY(%s) AND s.status='observed' ORDER BY 1,2""", (list(scope.editions),)).fetchall()
    catalog = []
    for edition, number, province, district, name, attrs in rows:
        addresses = [v for k, v in attrs.items() if isinstance(v, str) and
                     any(x in k for x in ('주소', '위치', '소재지', 'address'))]
        catalog.append(dict(snapshot_id=edition, source_row=number, project_name=name,
                            jurisdiction=(province, district), addresses=addresses))
    timings['catalog_query_seconds'] = round(perf_counter()-t, 4)
    t = perf_counter()
    pf = db.execute("""SELECT o.snapshot_id,o.observation_id,o.payload,s.source_id
        FROM pf.observations o JOIN evidence.source_snapshots s USING(snapshot_id)
        WHERE s.status='observed' ORDER BY 1,2""").fetchall()
    disclosures = db.execute("""SELECT d.snapshot_id,d.record_key,d.project_name,d.status,s.source_id
        FROM evidence.contract_disclosures d JOIN evidence.source_snapshots s USING(snapshot_id)
        WHERE s.status='observed' ORDER BY 1,2""").fetchall()
    timings['observation_query_seconds'] = round(perf_counter()-t, 4)
    observations = []
    for edition, record_id, payload, source in pf:
        observations.append(dict(dataset=source.split(':')[0] + ':' + source.split(':')[1],
            edition=edition, record_id=record_id,
            names=tuple(x for x in (payload.get('source_site'), payload.get('borrower')) if x),
            source_status=payload.get('verification_status')))
    for edition, record_id, name, status, source in disclosures:
        observations.append(dict(dataset=source, edition=edition, record_id=record_id,
                                 names=(name,) if name else (), source_status=status))
    refs = list(dict.fromkeys(o['official_ref'] for o in observations if o.get('official_ref')))
    resolutions = resolve_sites(db, refs, scope=scope) if refs else ()
    t = perf_counter()
    result = identify(catalog, observations, resolutions)
    timings['matching_seconds'] = round(perf_counter()-t, 4)
    result.update(catalog_count=len(catalog), timings=timings,
                  counts=dict(Counter((r['dataset'], r['status']) for r in result['results'])))
    return result


def for_catalog(result, catalog_id):
    """Return source observations linked to the exact catalog edition and row."""
    return [row for row in result['results'] if any(c['catalog_id'] == catalog_id
                                                    for c in row['candidates'])]
