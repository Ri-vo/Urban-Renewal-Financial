"""Read-only, edition-scoped batch identification for catalog consumers.

Relationships are discovery evidence; they do not authorize PF, boundary or finance adoption.
"""
from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from domain.korean_identifiers import legacy_lot_address
from services.source_geo.batch_candidate_evidence import (
    ProjectLabelIndex, eligible_pf_priors, match_retained_zone_actors, retained_zone_actors,
    sale_title_ref, share_reviewed_facility_candidates, workbook_refs,
)
from services.source_geo.pf_ingest import compact
from services.source_geo.pf_site_mapping import retained_cases
from services.source_geo.site_identity import (CatalogScope, CandidateSignals, SiteRef,
    build_candidate_index, find_candidates, resolve_sites)


def identify(catalog, observations, resolutions=(), *, zone_actors=None):
    """Identify observations against one indexed catalog; preserve observation grain.

    Each input has dataset, edition, record_id and names; optional jurisdiction,
    addresses and an authority-qualified official_ref. Returned IDs are edition-scoped.
    No database writes or consumer-specific adoption decisions are made.
    """
    index = build_candidate_index(catalog)
    project_labels = ProjectLabelIndex(catalog)
    address_index = defaultdict(list)
    for row in catalog:
        for value in row.get('addresses', ()):
            address = legacy_lot_address(value)
            if address:
                address_index[address].append(row)
    catalog_by_id = {f"{r['snapshot_id']}:{r['source_row']}": r for r in catalog}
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
        for prior in obs.get('prior_candidates', ()):
            cid = prior.get('catalog_id')
            if cid in catalog_by_id:
                matches.setdefault(cid, {'catalog_id': cid, 'name': catalog_by_id[cid]['project_name'],
                                         'same_address': bool(prior.get('same_parcel')),
                                         'method': ('retained_pf_candidate' if obs['dataset'].startswith('pf:')
                                                    else 'retained_reference_candidate')})
        if not matches and not ref and not obs.get('conflicting_refs') and obs['dataset'].startswith(('pf:', 'opendart:', 'kind:')):
            for row, method, evidence in project_labels.candidates(obs):
                cid = f"{row['snapshot_id']}:{row['source_row']}"
                candidate = matches.setdefault(cid, {'catalog_id': cid, 'name': row['project_name'],
                    'same_address': False, 'method': method, 'candidate_evidence': []})
                candidate['candidate_evidence'].append({'method': method, **evidence})
        for cid, method, evidence in obs.get('candidate_refs', ()):
            if cid in catalog_by_id:
                matches.setdefault(cid, {'catalog_id': cid, 'name': catalog_by_id[cid]['project_name'],
                    'same_address': False, 'method': method, 'candidate_evidence': [evidence]})
        direct = obs.get('catalog_ref')
        if direct in catalog_by_id:
            matches.setdefault(direct, {'catalog_id': direct, 'name': catalog_by_id[direct]['project_name'],
                                        'same_address': False, 'method': 'recorded_catalog_reference'})
        if resolution:
            for link in resolution.links:
                cid = link['catalog_id']
                matches.setdefault(cid, {'catalog_id': cid, 'name': None,
                                         'same_address': False, 'method': 'official_id'})
        ids = sorted(matches)
        if obs.get('conflicting_refs') or (resolution and resolution.status == 'conflicting'):
            status = 'conflicting'
        elif resolution and resolution.status == 'verified':
            verified_ids = {link['catalog_id'] for link in resolution.links
                            if link['relation_status'] == 'reviewed_project_identity'}
            status = 'ambiguous' if set(ids) - verified_ids else 'verified'
        elif ids and ((resolution and resolution.status == 'ambiguous') or
                      obs.get('prior_ambiguous', any(link['status'] == 'ambiguous'
                                                   for link in obs.get('prior_links', ())))):
            status = 'ambiguous'
        elif direct in catalog_by_id and len(ids) == 1:
            status = 'supported'
        elif len(ids) > 1:
            status = 'ambiguous'
        elif ids:
            status = 'candidate'
        else:
            status = 'missing'
        results.append({'dataset': key[0], 'edition': key[1], 'record_id': key[2],
                        'status': status, 'candidates': [matches[x] for x in ids],
                        'source_status': obs.get('source_status'),
                        'provenance': obs.get('provenance'), 'facility_id': obs.get('facility_id'),
                        'receipt_no': obs.get('receipt_no'), 'case_id': obs.get('case_id'),
                        'prior_links': obs.get('prior_links', []),
                        'duplicate_locations': obs.get('duplicate_locations', []),
                        'observation': obs.get('observation'),
                        'official_identifiers': obs.get('official_identifiers', []),
                        'lookup_ref': asdict(ref) if ref else None})
    share_reviewed_facility_candidates(results)
    if zone_actors:
        match_retained_zone_actors(results, zone_actors)
    return {'results': results, 'duplicate_observations': duplicates}


def load_and_identify(db, *, scope, include_r8=True, include_r6=True, include_locations=False, research_root=None):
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
    if set(scope.editions) != {row[0] for row in rows}:
        raise ValueError('catalog_edition_missing_or_empty')
    catalog = []
    for edition, number, province, district, name, attrs in rows:
        addresses = [v for k, v in attrs.items() if isinstance(v, str) and
                     any(x in k for x in ('주소', '위치', '소재지', 'address'))]
        catalog.append(dict(snapshot_id=edition, source_row=number, project_name=name,
                            jurisdiction=(province, district), addresses=addresses,
                            project_type=attrs.get('사업유형')))
    timings['catalog_query_seconds'] = round(perf_counter()-t, 4)
    t = perf_counter()
    pf = db.execute("""SELECT o.snapshot_id,o.observation_id,o.payload,s.source_id,o.facility_id,o.receipt_no
        FROM pf.observations o JOIN evidence.source_snapshots s USING(snapshot_id)
        WHERE s.status='observed' ORDER BY 1,2""").fetchall()
    disclosures = db.execute("""SELECT d.snapshot_id,d.record_key,d.project_name,d.status,s.source_id,d.attributes
        FROM evidence.contract_disclosures d JOIN evidence.source_snapshots s USING(snapshot_id)
        WHERE s.status='observed'
          AND COALESCE(d.attributes->>'classification', '') <> 'termination'
          AND COALESCE((d.attributes->>'is_latest_valid')::boolean, true)
        ORDER BY 1,2""").fetchall()
    links = db.execute("""SELECT observation_id,status,site_id,evidence FROM pf.site_links
        ORDER BY observation_id,link_id""").fetchall()
    timings['observation_query_seconds'] = round(perf_counter()-t, 4)
    prior = defaultdict(list)
    for observation_id, status, site, evidence in links:
        prior[observation_id].append(dict(status=status, site_id=site, evidence=evidence))
    root = Path(research_root) if research_root else Path(__file__).resolve().parents[2] / 'experiments'
    cases, borrower_cases = retained_cases(root)
    case_hashes = {}
    for case in cases.values():
        file = case['reference'].split(':', 1)[0]
        if file not in case_hashes:
            case_hashes[file] = sha256((root.parent / file).read_bytes()).hexdigest()
    observations = []
    for edition, record_id, payload, source, facility, receipt in pf:
        case = cases.get(payload.get('case_id'))
        prior_links = prior.get(record_id, [])
        prior_candidates, prior_ambiguous = eligible_pf_priors(payload, case, borrower_cases, prior_links)
        refs = [link['site_id'] for link in prior_links if link['status'] == 'verified' and link['site_id']]
        case_name = case.get('name') if case else None
        obs = dict(dataset=':'.join(source.split(':')[:2]), edition=edition, record_id=record_id,
            names=tuple(x for x in (payload.get('source_site'), payload.get('borrower'), case_name) if x),
            addresses=(case_name,) if case_name else (), source_status=payload.get('verification_status'),
            facility_id=facility, receipt_no=receipt, case_id=payload.get('case_id'),
            provenance={'snapshot_id': edition, 'source_location': payload.get('source_location'),
                        'case': case, 'case_sha256': case_hashes.get(case['reference'].split(':', 1)[0]) if case else None},
            prior_candidates=prior_candidates, prior_links=prior_links, prior_ambiguous=prior_ambiguous,
            conflicting_refs=len(set(refs)) > 1, duplicate_locations=payload.get('duplicate_locations') or [],
            observation=payload)
        if len(set(refs)) == 1:
            obs['official_ref'] = SiteRef('internal', refs[0])
        observations.append(obs)
    title_refs = sale_title_ref(catalog) if disclosures else {}
    for edition, record_id, name, status, source, attrs in disclosures:
        attrs = attrs if isinstance(attrs, dict) else {}
        title = title_refs.get(compact(name))
        province, district = attrs.get('province'), attrs.get('district')
        source_site = ' '.join(x for x in (province, district, name) if x) or name
        obs_payload = dict(attrs, project_name=name, source_site=source_site, borrower=attrs.get('contracting_party'))
        observations.append(dict(dataset=source, edition=edition, record_id=record_id,
            names=tuple(x for x in (name, attrs.get('contracting_party')) if x),
            jurisdiction=(province, district) if province else None,
            receipt_no=attrs.get('receipt_no'), source_status=status,
            candidate_refs=((title[0], 'retained_sale_title', title[1]),) if title else (),
            observation=obs_payload, provenance={'snapshot_id': edition}))
    t = perf_counter()
    workbook = {}
    catalog_location_source = None
    locations = {}
    if include_r6:
        from services.review_ui.evidence_packets import r6_packets
        from services.review_ui.atlas_catalog import R6
        manifest, registry, source_hashes = r6_packets(db)
        r6_edition = 'molit:15160169:' + registry['snapshot_sha256']
        if r6_edition in scope.editions:
            if include_locations:
                catalog_location_source = next(item for item in manifest if item['file'] == 'molit.csv')
            if include_r8:
                workbook = workbook_refs(manifest, source_hashes, r6_edition)
            records = [{'source_row': number, 'raw': attrs}
                       for edition, number, _, _, _, attrs in rows if edition == r6_edition]
            reviews = R6.load_review_registry(records, registry=registry, manifest=manifest,
                                               source_hashes=source_hashes)
            for ordinal, review in sorted(reviews.items()):
                evidence = review['evidence']
                cid = f'{r6_edition}:{ordinal}'
                peer = review.get('peer_row')
                observations.append(dict(dataset='r6:review', edition=evidence['source_sha256'],
                    record_id=str(ordinal), names=(), catalog_ref=cid,
                    prior_candidates=[{'catalog_id': f'{r6_edition}:{peer}'}] if peer is not None else [],
                    source_status=review['status'], provenance=review, observation=review))
    repository = None
    if include_r8:
        from services.review_ui.evidence_packets import packet_batch
        from services.review_ui.r8_membership import REPORTS, PROJECTION_SHA, R8, PROJECTION, _recorded_repository
        identities = [('r8:membership:' + name, digest) for name, digest in REPORTS.items()]
        identities.append(('r8:membership:projection', PROJECTION_SHA))
        docs = packet_batch(db, identities)
        def loader(path, expected):
            name = 'projection' if path == PROJECTION else path.relative_to(R8).as_posix()
            return docs['r8:membership:' + name, expected]
        repository = _recorded_repository(R8, PROJECTION, loader=loader)
        projection = docs['r8:membership:projection', PROJECTION_SHA]
        for evidence in repository.evidence():
            data = asdict(evidence)
            namespace, _, code = evidence.site_id.rpartition(':')
            reference = workbook.get(code) if namespace == 'seoul:OA-22856' else None
            candidate_refs = ((reference[0], 'retained_workbook_reference', reference[1]),) if reference else ()
            observations.append(dict(dataset='r8:membership', edition=evidence.source_version,
                record_id=evidence.site_id + ':' + evidence.pnu, names=(), catalog_ref=evidence.site_id,
                source_status='reference_unverified', provenance=data, candidate_refs=candidate_refs,
                official_identifiers=([{'authority': 'r8:official_registry',
                                       'value': projection['official_registry_id']}]
                    if evidence.site_id == projection['catalog_id'] else [])))
        boundaries = db.execute("""SELECT r.snapshot_id,r.reference_key,r.status,r.attributes
            FROM geo.spatial_references r JOIN evidence.source_snapshots s USING(snapshot_id)
            WHERE s.status='observed' AND s.source_id LIKE 'r8-d:boundary:%' ORDER BY 1,2""").fetchall()
        memberships = db.execute("""SELECT m.snapshot_id,m.site_key,m.parcel_edition,m.pnu,m.status,m.attributes
            FROM geo.site_parcel_memberships m JOIN evidence.source_snapshots s USING(snapshot_id)
            WHERE s.status='observed' AND s.source_id='r8-d:reference-membership'
            ORDER BY 1,2,3,4""").fetchall()
        reference_by_case = defaultdict(list)
        holdouts = {item['id']: item for item in docs['r8:membership:holdouts.json', REPORTS['holdouts.json']]['cases']}
        for edition, key, status, attrs in boundaries:
            case = key.rpartition(':')[0]
            reference_by_case[case].append((edition, attrs))
        for edition, key, status, attrs in boundaries:
            case = key.rpartition(':')[0]
            props = attrs.get('properties') or {}
            case_data = holdouts.get(case, {})
            names = tuple(x for x in (props.get('object_cn'), props.get('job_refrn_cn'), case_data.get('name')) if x)
            prior = ([{'catalog_id': f"{projection['catalog_id'].rsplit(':', 1)[0]}:{case_data['catalog_row']}"}]
                     if case_data.get('catalog_row') else [])
            observations.append(dict(dataset='r8:reference-boundary', edition=edition, record_id=key,
                names=names, source_status=status, prior_candidates=prior,
                provenance={'snapshot_id': edition, 'reference_key': key}, observation=attrs))
        for edition, site, parcel_edition, pnu, status, attrs in memberships:
            case_data = holdouts.get(site, {})
            refs_for_case = reference_by_case.get(site, ())
            props = refs_for_case[0][1].get('properties', {}) if len(refs_for_case) == 1 else {}
            names = tuple(x for x in (props.get('object_cn'), props.get('job_refrn_cn'), case_data.get('name')) if x)
            prior = ([{'catalog_id': f"{projection['catalog_id'].rsplit(':', 1)[0]}:{case_data['catalog_row']}"}]
                     if case_data.get('catalog_row') else [])
            observations.append(dict(dataset='r8:reference-membership', edition=edition,
                record_id=f'{site}:{parcel_edition}:{pnu}', names=names, source_status=status,
                prior_candidates=prior, provenance={'snapshot_id': edition, 'site_key': site,
                'parcel_edition': parcel_edition, 'boundary_snapshots': [r[0] for r in refs_for_case]}, observation=attrs))
    if include_locations:
        from psycopg import Error as DatabaseError
        from services.review_ui.atlas_parcels import InventoryUnavailable
        from services.review_ui.atlas_projects import ADDRESS_SOURCE, project_locations
        from services.review_ui.source_geo_postgres import catalog_snapshot, parcel_refs
        from services.source_geo.edition_refs import Exact, EditionError
        for selected in scope.editions:
            try:
                with db.transaction():
                    historical = catalog_location_source and selected == r6_edition
                    if historical:
                        source = catalog_location_source
                        workbook_source = next((item for item in manifest if item['file'] == ADDRESS_SOURCE), None)
                    else:
                        _, source, _, _ = catalog_snapshot(db, selection=Exact(selected))
                        workbook_source = None
                    refs = parcel_refs(db)
                    editions = {ref.edition_id: ref for ref in refs.values()}
                    points, _, _ = project_locations(
                        db, [(number, raw) for edition, number, _, _, _, raw in rows if edition == selected],
                        source, workbook_source, selected, repository if historical else None, editions=refs)
                    for number, (point, location) in points.items():
                        ref = editions[location['parcel_edition']]
                        locations[f'{selected}:{number}'] = dict(
                            location, coordinates=json.loads(point)['coordinates'],
                            parcel_source_snapshot=ref.source_snapshot_id, parcel_sha256=ref.sha256,
                        )
            except (InventoryUnavailable, DatabaseError, EditionError):
                # Optional vicinity reads roll back to a savepoint without hiding other evidence.
                continue
    timings['evidence_query_validation_seconds'] = round(perf_counter()-t, 4)
    refs = list(dict.fromkeys(o['official_ref'] for o in observations if o.get('official_ref')))
    t = perf_counter()
    resolutions = resolve_sites(db, refs, scope=scope) if refs else ()
    timings['official_query_seconds'] = round(perf_counter()-t, 4)
    t = perf_counter()
    result = identify(catalog, observations, resolutions,
                      zone_actors=retained_zone_actors(catalog, cases, case_hashes))
    timings['matching_seconds'] = round(perf_counter()-t, 4)
    result.update(contract_version='batch-identification-v1', catalog_count=len(catalog), catalog_editions=list(scope.editions), timings=timings,
                  counts=[{'dataset': d, 'status': st, 'count': n} for (d, st), n in
                          sorted(Counter((r['dataset'], r['status']) for r in result['results']).items())])
    result['by_catalog'] = {}
    if include_locations:
        result['spatial_locations'] = locations
    result['by_official'] = {}
    for i, row in enumerate(result['results']):
        for candidate in row['candidates']:
            result['by_catalog'].setdefault(candidate['catalog_id'], []).append(i)
        for identifier in row['official_identifiers']:
            key = json.dumps([identifier['authority'], identifier['value']], ensure_ascii=False, separators=(',', ':'))
            result['by_official'].setdefault(key, []).append(i)
    return result


def for_catalog(result, catalog_id):
    """Return source observations linked to the exact catalog edition and row."""
    if 'by_catalog' in result:
        return [result['results'][i] for i in result['by_catalog'].get(catalog_id, ())]
    return [row for row in result['results'] if any(c['catalog_id'] == catalog_id
                                                    for c in row['candidates'])]


def save_snapshot(result, path):
    """Persist a deterministic, integrity-checked result without writing the database.

    Snapshots are explicitly selected by the consumer and do not activate source editions.
    """
    payload = {key: value for key, value in result.items() if key != 'timings'}
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')
    envelope = {'sha256': sha256(raw).hexdigest(), 'result': payload}
    Path(path).write_text(json.dumps(envelope, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')), encoding='utf8')
    return envelope['sha256']


def read_snapshot(path):
    envelope = json.loads(Path(path).read_text(encoding='utf8'))
    payload = envelope['result']
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')
    if envelope['sha256'] != sha256(raw).hexdigest() or payload.get('contract_version') != 'batch-identification-v1':
        raise ValueError('invalid_identification_snapshot')
    expected = defaultdict(list)
    for i, row in enumerate(payload['results']):
        for candidate in row['candidates']:
            expected[candidate['catalog_id']].append(i)
    if dict(expected) != payload['by_catalog']:
        raise ValueError('invalid_identification_index')
    official = defaultdict(list)
    for i, row in enumerate(payload['results']):
        for identifier in row.get('official_identifiers', ()):
            key = json.dumps([identifier['authority'], identifier['value']], ensure_ascii=False, separators=(',', ':'))
            official[key].append(i)
    if dict(official) != payload.get('by_official', {}):
        raise ValueError('invalid_identification_index')
    return payload




def for_official(result, authority, value):
    """Look up a recorded authority-qualified identifier without rerunning matching."""
    key = json.dumps([authority, value], ensure_ascii=False, separators=(',', ':'))
    return [result['results'][i] for i in result.get('by_official', {}).get(key, ())]

def summarize(result):
    """Count observation statuses and distinct known facilities/cases.

    A group with several possible catalog IDs is ambiguous; missing identities do
    not become a fabricated project or facility. Group counts are exclusive.
    """
    grouped = {}
    for dimension in ('facility_id', 'case_id'):
        groups = defaultdict(list)
        for row in result['results']:
            if row.get(dimension):
                groups[row[dimension]].append(row)
        counts = Counter()
        for rows in groups.values():
            statuses = {row['status'] for row in rows}
            ids = {c['catalog_id'] for row in rows for c in row['candidates']}
            if 'conflicting' in statuses:
                status = 'conflicting'
            elif len(ids) > 1 or 'ambiguous' in statuses:
                status = 'ambiguous'
            elif 'verified' in statuses:
                status = 'verified'
            elif 'supported' in statuses:
                status = 'supported'
            elif ids:
                status = 'candidate'
            else:
                status = 'missing'
            counts[status] += 1
        grouped[dimension] = {'total': len(groups), 'statuses': dict(sorted(counts.items()))}
    return {'observations': result['counts'], 'groups': grouped,
            'duplicate_observations': result['duplicate_observations'],
            'observations_with_duplicate_locations': sum(bool(r['duplicate_locations']) for r in result['results']),
            'duplicate_locations': sum(len(r['duplicate_locations']) for r in result['results'])}

def main():
    import argparse
    import os
    import psycopg
    parser = argparse.ArgumentParser(description='Create an explicit read-only identification snapshot')
    parser.add_argument('--catalog-edition', action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--without-r6', action='store_true', help='explicitly exclude R6 review evidence')
    parser.add_argument('--without-r8', action='store_true', help='explicitly exclude R8 packet evidence')
    args = parser.parse_args()
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        parser.error('SOURCE_GEO_POSTGRES_DSN is required')
    with psycopg.connect(dsn) as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        result = load_and_identify(db, scope=CatalogScope(tuple(args.catalog_edition)),
                                   include_r8=not args.without_r8, include_r6=not args.without_r6)
    digest = save_snapshot(result, args.output)
    print(json.dumps({'sha256': digest, 'catalog_count': result['catalog_count'],
                      'summary': summarize(result), 'timings': result['timings']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
