"""Traverse normalized R8 BuildingHUB captures and reviewed authority records."""
import hashlib
import re
from collections import defaultdict
from datetime import date

from services.data_adapter.service import digest
from .administrative_identity import area_totals
from .buildinghub_history import LOT_KEYS, _complete_rows, _scope, compare_snapshots

FAMILIES = {
    'housing_plot': ('housing_approval', 'housing_building', 'mgmHsrgstPk', 'mgmHsrgstPk'),
    'permit_plot': ('building_permit', 'permit_building', 'mgmPmsrgstPk', 'mgmPlatPlcPk'),
}


def _pnu(page):
    region, district, kind, main, sub = (page.get('params', {}).get(k) for k in LOT_KEYS)
    if kind in ('0', '1') and all(isinstance(v, str) for v in (region, district, main, sub)):
        value = region + district + str(int(kind) + 1) + main + sub
        if re.fullmatch(r'[0-9]{10}[12][0-9]{8}', value):
            return value
    return None


def _source(page, row=None):
    return dict(source_id=page.get('endpoint'), snapshot=page.get('response_sha256'),
                record_id=(row or {}).get('record_id'), locator='response.body.items.item',
                retrieved_at=page.get('retrieved_at'), page=page.get('params', {}).get('pageNo'))


def _edge(kind, left, right, outcome, method, evidence, reason=None):
    return dict(kind=kind, left=left, right=right, outcome=outcome, method=method,
                evidence=evidence, reason=reason)


def _query(operation, parcel, pages, allowed_parcels=None):
    """Only validated pages contribute rows. A missing page does not erase its peers."""
    evidence = [_source(page) for page in pages]
    rows = []
    valid_pages = 0
    for page in pages:
        pagination = page.get('pagination') or {}
        if (page.get('outcome') not in ('success', 'empty') or _pnu(page) != parcel
                or page.get('operation') != operation or not page.get('response_sha256')
                or type(pagination.get('total')) is not int or pagination['total'] < 0
                or type(pagination.get('page_size')) is not int or pagination['page_size'] < 1
                or type(pagination.get('page')) is not int
                or not 1 <= pagination['page'] <= max(1, (pagination['total'] + pagination['page_size'] - 1)
                                                      // pagination['page_size'])
                or pagination['page'] != page['params'].get('pageNo')
                or pagination['page_size'] != page['params'].get('numOfRows')):
            continue
        records = page.get('records', [])
        expected = min(pagination['page_size'], pagination['total'] -
                       (pagination['page'] - 1) * pagination['page_size'])
        if len(records) != expected or (page['outcome'] == 'empty') != (pagination['total'] == 0):
            continue
        valid_pages += 1
        allowed = allowed_parcels if allowed_parcels is not None else {parcel}
        for row in records:
            valid = (row.get('operation') == operation and row.get('pnu') in allowed
                     and row.get('record_id') and (row.get('jurisdiction') is None
                     or row['jurisdiction'] == row['pnu'][:5]))
            rows.append((row, _source(page, row), bool(valid)))
    full = None
    if pages and valid_pages == len(pages):
        try:
            full = _complete_rows(pages, _scope(pages[0]), allowed_parcels=allowed_parcels)
        except (KeyError, TypeError, ValueError):
            pass
    if full is not None and all(valid for _, _, valid in rows):
        state = 'complete' if full else 'empty'
    elif not pages:
        state = 'missing_capture'
    elif not any(p.get('outcome') in ('success', 'empty') for p in pages):
        state = 'failed'
    else:
        state = 'partial'
    report = dict(operation=operation, parcel=parcel, state=state, evidence=evidence,
                  outcomes=[p.get('outcome') for p in pages])
    return report, rows


def _authority_records(project, documents, trusted_digests):
    """Read typed records only from the independently reviewed artifact manifest.

    A pinned digest covers the whole artifact (including provenance and references).
    Free text/legacy assertions do not issue authoritative edges.
    """
    trusted_digests = set(trusted_digests)
    accepted = defaultdict(list)
    for document in documents:
        if not isinstance(document, dict) or digest(document) not in trusted_digests:
            continue
        if (document.get('project_id') != project or not all(
                document.get(k) for k in ('document_id', 'authority', 'source_url', 'locator'))
                or not re.fullmatch(r'[a-f0-9]{64}', document.get('sha256', ''))):
            continue
        kind = document.get('kind')
        if kind in ('approval_register', 'approved_schedule', 'approval_amendment', 'official_notice'):
            accepted[kind].append(document)
    return accepted


def _approval_evidence(candidate, authorities):
    key = (candidate['family'], candidate['parent_id'])
    return [record for record in authorities['approval_register']
            if (record.get('family'), record.get('management_id')) == key and record.get('approval_id')]


def _scope_evidence(candidate, registers, authorities):
    approval_ids = {r['approval_id'] for r in registers}
    matching = [m for schedule in authorities['approved_schedule']
                for m in schedule.get('approvals', [])
                if (m.get('family'), m.get('management_id')) ==
                (candidate['family'], candidate['parent_id'])]
    if not registers:
        return 'unresolved', 'project_to_approval_reference_missing'
    if len(approval_ids) != 1:
        return 'conflicting', 'official_approval_references_disagree'
    if not matching:
        return 'unresolved', 'approved_parcel_and_building_schedule_missing'
    if candidate['provider_population'] != 'verified':
        return 'unresolved', 'provider_population_incomplete'
    if not all(m.get('approval_id') in approval_ids
               and set(m.get('parcels', ())) == set(candidate['parcels'])
               and set(m.get('building_ids', ())) == set(candidate['building_ids']) for m in matching):
        return 'conflicting', 'approved_schedule_membership_differs'
    return 'verified', None


def _project_population(candidates, authorities):
    schedules = [s for s in authorities['approved_schedule'] if s.get('inventory') == 'whole_project']
    if not schedules:
        return dict(state='unresolved', reason='complete_official_approval_schedule_missing', approvals=None)
    indexed = {(c['family'], c['parent_id']): c for c in candidates}
    schedules_keys = [{(m.get('family'), m.get('management_id')) for m in s.get('approvals', [])}
                      for s in schedules]
    expected = schedules_keys[0]
    if any(keys != expected for keys in schedules_keys):
        return dict(state='conflicting', reason='official_approval_schedules_disagree', approvals=None)
    if not expected or any(indexed.get(key, {}).get('project_scope') != 'verified' for key in expected):
        return dict(state='unresolved', reason='official_approval_population_incomplete', approvals=None)
    return dict(state='verified', reason=None, approvals=[
        dict(family=key[0], parent_id=key[1], building_ids=indexed[key]['building_ids'])
        for key in sorted(expected)])


def _building_rows(entries, parent, parent_field, parcels):
    grouped = defaultdict(list)
    invalid = False
    for row, evidence, valid in entries:
        identifiers = row.get('identifiers', {})
        if identifiers.get(parent_field) != parent:
            if not identifiers.get(parent_field):
                invalid = True
            continue
        rid = row.get('record_id')
        if not valid or row.get('pnu') not in parcels or identifiers.get('mgmDongOulnPk') != rid:
            invalid = True
            continue
        grouped[rid].append((row, evidence))
    records, conflicts, links = {}, {}, []
    for rid, observations in sorted(grouped.items()):
        # Same stable ID may be repeated across parcel queries. Compare substantive
        # fields; query provenance and parcel association are recorded separately.
        signatures = {digest({k: r.get(k) for k in ('identifiers', 'values', 'dates', 'raw_dates',
                       'use', 'reported_zoning', 'date_conflict', 'invalid_dates')}) for r, _ in observations}
        evidence = [e for _, e in observations]
        if len(signatures) > 1:
            conflicts[rid] = [dict(record=r, evidence=e) for r, e in observations]
        else:
            records[rid] = observations[0][0]
        for parcel in sorted({row['pnu'] for row, _ in observations}):
            links.append(_edge('building_parcel', rid, parcel, 'verified', 'provider_cadastral_tuple',
                               [e for row, e in observations if row['pnu'] == parcel]))
        links.append(_edge('provider_parent_child', parent, rid,
                           'conflicting' if rid in conflicts else 'verified',
                           'provider_parent_and_building_identifiers', evidence,
                           'building_records_disagree' if rid in conflicts else None))
    return records, conflicts, links, invalid


def discover(project, documents, events=(), *, parcels=(), management_id=None, family=None,
             lookup=None, trusted_digests=(), previous_events=(), notice_id=None):
    """Resolve a bounded project. A supplied lookup(operation, PNU) returns normalized pages.

    With a management-ID seed, saved records can supply the initial parcels;
    live lookups require a cadastral seed because the R8 endpoints query by lot.
    """
    graph = dict(project_id=project, nodes=[dict(type='project', id=project)] if project else [],
                 edges=[], candidates=[], queries=[], scope='unresolved', reason=None,
                 project_population=None)
    documents, trusted_digests = tuple(documents), frozenset(trusted_digests)
    authorities = _authority_records(project, documents, trusted_digests)
    for official_notice in authorities['official_notice']:
        document_id = official_notice['document_id']
        graph['nodes'].append(dict(type='official_notice', id=document_id))
        graph['edges'].append(_edge('project_notice', project, document_id, 'verified',
                                    'reviewed_authority_document_subject', [official_notice]))
    parcel_set = set(parcels)
    anchors = defaultdict(list)
    for document in documents:
        # Legacy reviewed-anchor packets can seed lookup. They establish
        # no cross-provider relationship.
        for claim in document.get('assertions', []):
            if (claim.get('kind') == 'project_parcel' and claim.get('project_id') == project
                    and isinstance(document.get('content'), str)
                    and hashlib.sha256(document['content'].encode('utf8')).hexdigest() == document.get('sha256')
                    and claim.get('target_id') and claim['target_id'] in document['content']):
                parcel = claim['target_id']
                parcel_set.add(parcel)
                anchors[parcel].append({k: document.get(k) for k in ('source_url', 'locator', 'sha256',
                                                                    'anchor_evidence')})
    indexed = defaultdict(list)
    for page in events:
        parcel = _pnu(page)
        if parcel:
            indexed[page.get('operation'), parcel].append(page)
    if management_id and not parcel_set:
        for plot, (overview, children, parent_field, _) in FAMILIES.items():
            if family and family != overview:
                continue
            for (op, parcel), pages in indexed.items():
                if op in (plot, overview, children) and any(
                        row.get('identifiers', {}).get(parent_field) == management_id
                        for page in pages for row in page.get('records', [])):
                    parcel_set.add(parcel)
    parcel_set = {p for p in parcel_set if isinstance(p, str) and re.fullmatch(r'[0-9]{10}[12][0-9]{8}', p)}
    if not parcel_set:
        graph['reason'] = ('management_id_parcel_or_capture_missing' if management_id
                           else 'verified_project_parcels_missing')
        return graph

    def get_pages(operation, parcel):
        key = operation, parcel
        if key not in indexed and lookup:
            indexed[key] = list(lookup(operation, parcel))
        return indexed[key]

    for parcel in sorted(parcel_set):
        graph['nodes'].append(dict(type='parcel', id=parcel))
        if project:
            graph['edges'].append(_edge('project_parcel', project, parcel, 'candidate',
                                        'bounded_input_parcel', anchors[parcel]))

    for plot, (overview, children, parent_field, plot_field) in FAMILIES.items():
        if family and family != overview:
            continue
        pending = defaultdict(set)
        overviews = defaultdict(list)
        for parcel in sorted(parcel_set):
            report, rows = _query(plot, parcel, get_pages(plot, parcel))
            graph['queries'].append(report)
            for row, evidence, valid in rows:
                ids = row.get('identifiers', {})
                parent, rid = ids.get(parent_field), row.get('record_id')
                if not valid or not parent or ids.get(plot_field) != rid or (management_id and parent != management_id):
                    continue
                pending[parent].add(parcel)
                graph['nodes'].append(dict(type='plot', id=rid, parcel=parcel, family=overview,
                                           record=row, evidence=evidence))
                graph['edges'].extend([
                    _edge('same_parcel', rid, parcel, 'verified', 'provider_cadastral_tuple', [evidence]),
                    _edge('provider_plot_parent', rid, parent, 'verified', 'provider_parent_identifier', [evidence]),
                ])

        plot_parents = set(pending)
        for parcel in sorted(parcel_set):
            report, rows = _query(overview, parcel, get_pages(overview, parcel))
            graph['queries'].append(report)
            for row, evidence, valid in rows:
                parent = row.get('identifiers', {}).get(parent_field)
                if not valid or not parent or row.get('record_id') != parent:
                    continue
                if parent in pending or (management_id and parent == management_id):
                    pending[parent].add(parcel)
                    overviews[parent].append(dict(record=row, evidence=evidence))
                    graph['edges'].append(_edge('same_administrative_record', parent, parent, 'verified',
                                                'provider_management_identifier', [evidence]))
        child_queries = {}
        child_parcels = {p for linked in pending.values() for p in linked}
        if management_id and management_id not in pending:
            child_parcels = parcel_set
        for parcel in sorted(child_parcels):
            report, rows = _query(children, parcel, get_pages(children, parcel), parcel_set)
            graph['queries'].append(report)
            child_queries[parcel] = report, rows
        if management_id and management_id not in pending:
            seen = {p for p, (_, rows) in child_queries.items() if any(
                valid and row.get('identifiers', {}).get(parent_field) == management_id
                for row, _, valid in rows)}
            if seen:
                pending[management_id] = seen
            elif family == overview:
                pending[management_id] = parcel_set

        for report, rows in child_queries.values():
            unmatched = {row.get('identifiers', {}).get(parent_field) for row, _, valid in rows if valid}
            report['parents_without_linked_plot_or_overview'] = sorted(
                parent for parent in unmatched if parent and parent not in pending)

        for parent, linked in sorted(pending.items()):
            _append_candidate(graph, authorities, overview, children, parent_field, parent,
                              linked, child_queries, previous_events, indexed, overviews[parent], parent in plot_parents)
    graph['project_population'] = _project_population(graph['candidates'], authorities)
    graph['scope'] = graph['project_population']['state']
    if notice_id:
        for candidate in graph['candidates']:
            candidate['edition'] = version(graph, candidate['parent_id'], notice_id,
                                           family=candidate['family'], documents=documents,
                                           trusted_digests=trusted_digests)
    graph['reason'] = None if graph['candidates'] else 'no_plot_or_seeded_management_id_found'
    return graph


def _append_candidate(graph, authorities, family, children, parent_field, parent, linked,
                      queries, previous_events, indexed, overviews, has_plot):
    reports = [queries[p][0] for p in sorted(linked)]
    rows, conflicts, edges, invalid = _building_rows(
        [entry for p in sorted(linked) for entry in queries[p][1]], parent, parent_field, linked)
    graph['edges'].extend(edges)
    graph['nodes'].append(dict(type=family, id=parent))
    graph['nodes'].extend(dict(type='building', id=rid, family=family, parent_id=parent)
                          for rid in sorted(set(rows) | set(conflicts)))
    complete = (bool(has_plot or overviews or rows) and not invalid and not conflicts
                and all(r['state'] in ('complete', 'empty') for r in reports))
    candidate = dict(parent_id=parent, family=family, parcels=sorted(linked),
                     building_ids=sorted(rows), conflicting_buildings=conflicts,
                     parent_record='verified' if overviews else 'unresolved',
                     overview_records=overviews,
                     provider_population='verified' if complete else 'conflicting' if conflicts else 'unresolved',
                     population_reason=None if complete else 'conflicting_building_records' if conflicts
                     else 'invalid_building_membership' if invalid else 'building_collection_incomplete',
                     totals=area_totals(rows.values()) if complete and rows else None,
                     provenance=[ev for report in reports for ev in report['evidence']],
                     changes=_changes(previous_events, indexed, linked, children, parent, parent_field))
    registers = _approval_evidence(candidate, authorities)
    scope, reason = _scope_evidence(candidate, registers, authorities)
    candidate['scope_evidence'] = [s for s in authorities['approved_schedule']
                                   if any(m.get('management_id') == parent and m.get('family') == family
                                          for m in s.get('approvals', []))]
    identity = 'candidate'
    if registers:
        identity = 'verified' if len({r['approval_id'] for r in registers}) == 1 else 'conflicting'
    candidate.update(project_identity=identity, project_scope=scope,
                     scope_reason=reason, approval_register=registers)
    graph['candidates'].append(candidate)
    graph['edges'].append(_edge('same_official_project', graph['project_id'], parent,
                                candidate['project_identity'], 'authority_register' if registers else 'parcel_coincidence',
                                registers, {'candidate': 'project_to_approval_reference_missing',
                                            'conflicting': 'official_approval_references_disagree'}.get(identity)))
    for register in registers:
        graph['nodes'].append(dict(type='official_approval', id=register['approval_id']))
    for amendment in authorities['approval_amendment']:
        if amendment.get('approval_id') in {r['approval_id'] for r in registers}:
            graph['nodes'].append(dict(type='official_notice', id=amendment['document_id']))
            graph['edges'].append(_edge('related_amendment', amendment['approval_id'],
                                        amendment['document_id'], 'verified', 'official_approval_reference', [amendment]))


def _changes(previous, current, parcels, operation, parent, parent_field):
    if not previous:
        return None
    captures = []
    for parcel in sorted(parcels):
        before = [p for p in previous if p.get('operation') == operation and _pnu(p) == parcel]
        after = current[operation, parcel]
        changes = compare_snapshots(before, after, operation, allowed_parcels=parcels,
                                    parent=(parent_field, parent))
        captures.append(dict(parcel=parcel, **changes))
    return captures


def version(graph, parent_id, notice_id, *, family=None, documents=(), trusted_digests=()):
    authorities = _authority_records(graph['project_id'], documents, trusted_digests)
    matches = [c for c in graph['candidates'] if c['parent_id'] == parent_id
               and (not family or c['family'] == family)]
    result = dict(state='unresolved', controlling='unresolved', evidence=[], reason=None,
                  approval_date=None, effective_date=None)
    if len(matches) != 1:
        return dict(result, reason='management_id_missing_or_ambiguous')
    candidate = matches[0]
    registers = _approval_evidence(candidate, authorities)
    if not registers:
        return dict(result, reason='project_to_approval_reference_missing')
    if candidate['project_identity'] == 'conflicting':
        return dict(result, state='conflicting', evidence=registers,
                    reason='official_approval_references_disagree')
    amendment = [d for d in authorities['approval_amendment'] if d['document_id'] == notice_id
                 and d.get('approval_id') in {r['approval_id'] for r in registers}]
    if not amendment:
        return dict(result, evidence=registers, reason='notice_to_official_approval_reference_missing')
    captures = {p['snapshot'] for p in candidate['provenance']}
    bound = [(r, a) for r in registers for a in amendment
             if r['approval_id'] == a['approval_id'] and r.get('edition_id')
             and r['edition_id'] == a.get('edition_id')
             and candidate['provider_population'] == 'verified'
             and captures and captures == set(r.get('building_response_sha256', []))]
    if not bound:
        return dict(result, evidence=registers + amendment, reason='provider_capture_to_edition_reference_missing')
    dates = {d['approval_date'] for pair in bound for d in pair if d.get('approval_date')}
    editions = {(a['approval_id'], a['edition_id']) for _, a in bound}
    if len(editions) != 1 or len(dates) > 1:
        return dict(result, state='conflicting', evidence=registers + amendment,
                    reason='official_approval_date_or_edition_conflict')
    effective_dates = {a.get('effective_date') for _, a in bound}
    effective = next(iter(effective_dates)) if len(effective_dates) == 1 else None
    if effective:
        try:
            date.fromisoformat(effective)
        except (ValueError, TypeError):
            effective = None
    return dict(result, state='verified', evidence=registers + amendment,
                approval_date=next(iter(dates), None), effective_date=effective,
                controlling_reason='controlling_edition_requires_separate_review')
