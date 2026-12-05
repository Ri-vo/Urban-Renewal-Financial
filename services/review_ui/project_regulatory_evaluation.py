"""Evaluate the selected project's retained regulatory evidence by condition."""
from collections import defaultdict
from dataclasses import fields, replace

from services.data_adapter.service import digest
from services.screening_adapter.ratio_evidence import (
    RatioEvidence, arithmetic, compare_editions, compare_limit, quantity,
)

from .atlas_planning import LAYERS
from .project_regulatory import checked_regulatory_evidence, regulatory_binding
from .project_screening import _document_source, _reference_date

METRICS = {
    'BCR': ('building_coverage_ratio_pct', 'footprint_over_site_area', 'bcRat'),
    'FAR': ('floor_area_ratio_pct', 'far_counted_floor_area_over_site_area', 'vlRat'),
}
RATIO_INPUT_FIELDS = {field.name for field in fields(RatioEvidence)}


def _result(status, reasons=(), **details):
    return dict(status=status, reasons=sorted(set(reasons)), **details)


def _spatial_query(row):
    status = row['status']
    reasons = [reason for reason in (row.get('reason'), *row.get('partial_reasons', ())) if reason]
    if status in ('spatial_reference', 'no_match'):
        if row.get('coverage') == 'full' and row.get('dataset_edition') and row.get('scope') and row.get('references'):
            status = 'confirmed_observation' if row['matches'] else 'verified_absence'
        else:
            status = 'partial_coverage'
            reasons.append('query_coverage_unverified')
    elif status == 'partial':
        status = 'partial_coverage'
    elif status == 'unavailable':
        status = 'source_failure'
    elif status == 'edition_mismatch':
        status = 'binding_conflict'
    else:
        status = 'missing_evidence'
    return row | _result(status, reasons, evidence_status=row['status'])


def _spatial(layer, regulatory):
    queries = [_spatial_query(row) for row in regulatory.get('planning', ()) if row['layer'] == layer]
    if not queries:
        state = 'source_failure' if regulatory.get('status') == 'unavailable' else 'missing_evidence'
        return _result(state, [regulatory.get('reason') or 'planning_evidence_missing'],
                       queries=[], project_coverage='unknown')
    states = {row['status'] for row in queries}
    reasons = {reason for row in queries for reason in row['reasons']}
    if 'binding_conflict' in states or len({row['dataset_edition'] for row in queries if row.get('dataset_edition')}) > 1:
        status = 'binding_conflict'
        if 'binding_conflict' not in states:
            reasons.add('planning_editions_disagree')
    elif 'partial_coverage' in states or (states & {'confirmed_observation', 'verified_absence'} and
                                        states & {'source_failure', 'missing_evidence'}):
        status = 'partial_coverage'
    elif 'confirmed_observation' in states:
        status = 'confirmed_observation'
    elif 'verified_absence' in states:
        status = 'verified_absence'
    elif 'source_failure' in states:
        status = 'source_failure'
    else:
        status = 'missing_evidence'
    project_coverage = 'partial' if any(row['project_coverage'] == 'partial' for row in queries) else 'unknown'
    reasons.add('project_extent_unverified')
    return _result(status, reasons, queries=queries, project_coverage=project_coverage)


def _reviewed_history(source):
    packet = source.get('legal_notice_evidence')
    if packet is None:
        return {}, 'missing'
    if not isinstance(packet, dict):
        return {}, 'reviewed_history_binding_invalid'
    expected = regulatory_binding(source)
    body = {key: value for key, value in packet.items() if key != 'version'}
    if (any(body.get(key) != expected[key] for key in ('site_id', 'site_version', 'source_version', 'source_snapshot'))
            or packet.get('version') != digest(body)):
        return {}, 'reviewed_history_binding_invalid'
    return packet.get('history') or {}, 'verified'


def _notice_reference(row):
    return {key: row.get(key) for key in (
        'document_id', 'edition', 'reference_date', 'source_url', 'source_sha256', 'scope',
    )} | {'locator': row.get('locator'), 'relationship': row.get('relationship')}


def _document_capture(ref):
    # Reviewed history and R1 can use different labels for the same source capture.
    return ref['source_sha256'], ref['source_url'], ref['reference_date']


def _reviewed_reference(row):
    return dict(document_id=row['edition'], edition=row['edition'], reference_date=row['publication_date'],
                source_url=row['official_url'], source_sha256=row.get('sha256'),
                status=row['document_status'], locator={'pdf_page': row.get('pdf_page'), 'section': row.get('section')})


def _reviewed_ratios(history, site, metric):
    documents = {}
    for row in history.get('notices', ()):
        ref = _reviewed_reference(row)
        key = (ref['edition'], _reference_date(ref), ref['source_url'])
        if _document_source(ref) and ref['status'] == 'original_obtained':
            documents[key] = ref
    for row in history.get('ratios', ()):
        if row['metric'] != metric or row['site_id'] != site:
            continue
        ref = documents.get((row['edition'], row['reference_date'], row['source']))
        if ref is None or not quantity(row.get('approved_value')):
            continue
        observation = RatioEvidence(**{key: value for key, value in row.items() if key in RATIO_INPUT_FIELDS})
        limit_ref = documents.get((observation.limit_edition, observation.limit_date, observation.limit_source))
        # The existing reviewed producer owns the attestations. The comparison also
        # requires the cited limit document in this same bound history.
        observation = replace(observation, limit_source_verified=bool(
            observation.limit_source_verified is True and limit_ref and quantity(observation.plan_limit)))
        yield observation, ref | {'scope': observation.scope}, limit_ref


def _notice_ratios(history, site, metric, ratio_field, definition):
    numerator = 'building_footprint_m2' if metric == 'BCR' else 'far_counted_gfa_m2'
    for row in history.get('editions', ()):
        values = row.get('recorded_values') or {}
        if (not values.get(ratio_field) or not row.get('edition') or not _document_source(row)
                or row.get('status') != 'original_obtained'):
            continue

        def confirmed(field):
            entry = values.get(field, {})
            return entry['values'][0] if entry.get('status') == 'confirmed' else None

        observed = RatioEvidence(site_id=site, metric=metric, scope=row['scope'], definition=definition,
                                 edition=row['edition'], reference_date=row['reference_date'], source=row['source_url'],
                                 approved_value=confirmed(ratio_field), legal_site_area=confirmed('legal_site_area_m2'),
                                 building_footprint=confirmed(numerator) if metric == 'BCR' else None,
                                 far_floor_area=confirmed(numerator) if metric == 'FAR' else None,
                                 gross_floor_area=confirmed('recorded_gross_floor_area_m2'), source_verified=True)
        conflicts = [field for field in (ratio_field, 'legal_site_area_m2', numerator)
                     if values.get(field, {}).get('status') == 'conflicting']
        yield observed, _notice_reference(row), conflicts


def _historical_changes(reviewed, history):
    by_edition = {item.edition: (item, ref) for item, ref, _ in reviewed}
    changes = []
    for interval in history.get('edition_comparisons', ()):
        old = by_edition.get(interval['before'])
        new = by_edition.get(interval['after'])
        if old and new and old[0].reference_date < new[0].reference_date:
            changes.append(dict(before=old[1], after=new[1], **compare_editions(old[0], new[0])))
    return changes


def _observation(item, ref, limit_ref):
    comparison = compare_limit(item)
    if comparison['state'] == 'comparable':
        observed, limit = quantity(item.approved_value), quantity(item.plan_limit)
        comparison['relation'] = 'above_limit' if observed > limit else 'below_limit' if observed < limit else 'at_limit'
    return dict(evidence=ref, published_percent=item.approved_value, definition=item.definition,
                arithmetic=arithmetic(item), limit_comparison=dict(comparison, evidence=limit_ref))


def _collect_notice_conflicts(notice_history, ratio_field, numerator):
    relevant = (ratio_field, 'legal_site_area_m2', numerator, 'recorded_gross_floor_area_m2')
    editions = notice_history.get('editions', ())
    conflicted_captures = set()
    conflicted_editions = set()
    conflicted_dates = set()
    conflicted_docs = set()
    field_conflicts = set()
    conflict_reasons = set()
    sources = {}

    def record_source(ref, fields, reason=None):
        key = (_document_capture(ref), ref.get('document_id'), ref.get('edition'))
        entry = sources.setdefault(key, dict(evidence=ref, fields=set()))
        entry['fields'].update(fields)
        if reason:
            entry['reason'] = reason

    original_rows = []
    for row in editions:
        ref = _notice_reference(row)
        if row.get('relationship') == 'conflicting':
            conflicted_captures.add(_document_capture(ref))
            if row.get('edition'):
                conflicted_editions.add(row['edition'])
            if row.get('reference_date'):
                conflicted_dates.add(row['reference_date'])
            if row.get('document_id'):
                conflicted_docs.add(row['document_id'])
            conflict_reasons.add('conflicting_notice_edition')
            record_source(ref, ['relationship'], 'conflicting_notice_edition')
            continue
        if (not row.get('edition') or not _document_source(row)
                or row.get('status') != 'original_obtained'):
            continue
        values = row.get('recorded_values') or {}
        if not any(values.get(field) for field in relevant):
            continue
        original_rows.append((row, ref, values))
        row_conflicts = [field for field in relevant if values.get(field, {}).get('status') == 'conflicting']
        if row_conflicts:
            field_conflicts.update(row_conflicts)
            conflicted_captures.add(_document_capture(ref))
            conflicted_editions.add(row['edition'])
            if row.get('reference_date'):
                conflicted_dates.add(row['reference_date'])
            if row.get('document_id'):
                conflicted_docs.add(row['document_id'])
            record_source(ref, row_conflicts, 'conflicting_notice_field')

    for selector in (
        lambda item: ('capture', _document_capture(item[1])),
        lambda item: ('date', item[0].get('reference_date')),
        lambda item: ('edition', item[0].get('edition')),
        lambda item: ('doc', item[0].get('document_id')),
    ):
        groups = defaultdict(list)
        for item in original_rows:
            kind, value = selector(item)
            if value and all(value):
                groups[(kind, value)].append(item)
            elif kind != 'capture' and value:
                groups[(kind, value)].append(item)
        for group in groups.values():
            if len(group) < 2:
                continue
            first_row, first_ref, first_values = group[0]
            first_key = (first_row.get('document_id'), first_row.get('source_sha256'))
            differing_fields = set()
            key_differs = False
            for row, ref, values in group[1:]:
                if ((row.get('document_id'), row.get('source_sha256')) != first_key
                        or row.get('reference_date') != first_row.get('reference_date')
                        or row.get('source_url') != first_row.get('source_url')):
                    key_differs = True
                for field in relevant:
                    if values.get(field) != first_values.get(field):
                        differing_fields.add(field)
            if not key_differs and not differing_fields:
                continue
            field_conflicts.update(differing_fields)
            conflict_reasons.add('conflicting_notice_edition')
            fields_for_entry = sorted(differing_fields) or ['edition']
            for row, ref, _ in group:
                conflicted_captures.add(_document_capture(ref))
                if row.get('edition'):
                    conflicted_editions.add(row['edition'])
                if row.get('reference_date'):
                    conflicted_dates.add(row['reference_date'])
                if row.get('document_id'):
                    conflicted_docs.add(row['document_id'])
                record_source(ref, fields_for_entry, 'conflicting_notice_edition')

    history_conflicting_unresolved = False
    if notice_history.get('status') == 'conflicting':
        conflict_reasons.add('conflicting_notice_history')
        area_editions = [
            (row, _notice_reference(row), row.get('recorded_values') or {})
            for row in editions
            if row.get('edition') and _document_source(row) and row.get('status') == 'original_obtained'
            and (set(row.get('recorded_values') or {}) - {'building_coverage_ratio_pct', 'floor_area_ratio_pct'})
        ]
        latest = max((row.get('reference_date') or '' for row, _, _ in area_editions), default='')
        latest_area = [(row, ref, values) for row, ref, values in area_editions if row.get('reference_date') == latest]
        if len(latest_area) > 1 or any(
            entry.get('status') == 'conflicting'
            for _, _, values in latest_area for entry in values.values()
        ):
            for row, ref, values in latest_area:
                conflicted_captures.add(_document_capture(ref))
                if row.get('edition'):
                    conflicted_editions.add(row['edition'])
                if row.get('reference_date'):
                    conflicted_dates.add(row['reference_date'])
                if row.get('document_id'):
                    conflicted_docs.add(row['document_id'])
                bad_fields = [k for k, v in values.items() if v.get('status') == 'conflicting']
                record_source(ref, bad_fields or sorted(values) or ['edition'], 'conflicting_notice_history')
        elif not sources:
            history_conflicting_unresolved = True
            for row, ref, values in original_rows:
                record_source(ref, sorted(values) or ['edition'], 'conflicting_notice_history')

    ordered = [dict(evidence=entry['evidence'], fields=sorted(entry['fields']),
                    **({'reason': entry['reason']} if entry.get('reason') else {}))
               for entry in sources.values()]
    return dict(
        history_conflicting=history_conflicting_unresolved,
        captures=conflicted_captures,
        editions=conflicted_editions,
        dates=conflicted_dates,
        docs=conflicted_docs,
        fields=field_conflicts,
        reasons=conflict_reasons,
        sources=ordered,
    )


def _ratio(metric, site, regulatory, history, history_binding):
    ratio_field, definition, registry_field = METRICS[metric]
    numerator = 'building_footprint_m2' if metric == 'BCR' else 'far_counted_gfa_m2'
    notice_history = regulatory.get('administrative_notices') or {}
    reviewed = list(_reviewed_ratios(history, site, metric))
    recorded = list(_notice_ratios(notice_history, site, metric, ratio_field, definition))
    edition_conflicts = _collect_notice_conflicts(notice_history, ratio_field, numerator)
    by_document = defaultdict(list)
    for item, ref, fields in recorded:
        by_document[_document_capture(ref)].append((item, fields))
    conflicts = set(edition_conflicts['fields'])
    conflict_reasons = set(edition_conflicts['reasons'])
    conflicts_by_source = list(edition_conflicts['sources'])
    seen_conflict_keys = {(_document_capture(entry['evidence']), entry['evidence'].get('document_id'),
                           entry['evidence'].get('edition')) for entry in conflicts_by_source}

    def add_conflict_source(ref, fields, reason=None):
        key = (_document_capture(ref), ref.get('document_id'), ref.get('edition'))
        if key in seen_conflict_keys:
            return
        seen_conflict_keys.add(key)
        entry = dict(evidence=ref, fields=sorted(set(fields)))
        if reason:
            entry['reason'] = reason
        conflicts_by_source.append(entry)

    reviewed_by_edition = defaultdict(list)
    for item, ref, _ in reviewed:
        reviewed_by_edition[item.edition].append((item, ref))
    reviewed_conflicted = set()
    for edition, items in reviewed_by_edition.items():
        if len(items) > 1:
            base = items[0][0]
            for other, ref in items[1:]:
                if any(getattr(base, attr) != getattr(other, attr) for attr in (
                        'approved_value', 'legal_site_area', 'building_footprint', 'far_floor_area', 'reference_date')):
                    reviewed_conflicted.add(edition)
                    conflict_reasons.add('conflicting_notice_edition')
                    add_conflict_source(ref, [ratio_field], 'conflicting_notice_edition')

    def is_conflicted_ref(ref, edition=None):
        ed = edition or ref.get('edition')
        return (edition_conflicts['history_conflicting']
                or _document_capture(ref) in edition_conflicts['captures']
                or (ed and ed in edition_conflicts['editions'])
                or (ed and ed in reviewed_conflicted)
                or (ref.get('reference_date') and ref.get('reference_date') in edition_conflicts['dates'])
                or (ref.get('document_id') and ref.get('document_id') in edition_conflicts['docs']))

    trusted = []
    used = set()
    for item, ref, limit_ref in reviewed:
        key = _document_capture(ref)
        counterparts = by_document.get(key, ())
        disagreements = {field for _, fields in counterparts for field in fields}
        for attr, field in [('approved_value', ratio_field), ('legal_site_area', 'legal_site_area_m2'),
                            ('building_footprint', 'building_footprint_m2'), ('far_floor_area', 'far_counted_gfa_m2')]:
            original = quantity(getattr(item, attr))
            if original is not None and any(quantity(getattr(other, attr)) not in (None, original)
                                            for other, _ in counterparts):
                disagreements.add(field)
        used.add(key)
        if disagreements or is_conflicted_ref(ref, item.edition):
            conflicts.update(disagreements)
            if is_conflicted_ref(ref, item.edition) and not disagreements:
                conflict_reasons.add('conflicting_notice_history' if edition_conflicts['history_conflicting']
                                     else 'conflicting_notice_edition')
            add_conflict_source(ref, sorted(disagreements) or [ratio_field],
                                'conflicting_notice_edition' if not disagreements else None)
            continue
        trusted.append((item, ref, limit_ref))

    observations = [] if edition_conflicts['history_conflicting'] else [
        _observation(item, ref, limit_ref) for item, ref, limit_ref in trusted
    ]
    seen_recorded = set()
    for item, ref, fields in recorded:
        key = _document_capture(ref)
        if fields:
            conflicts.update(fields)
            add_conflict_source(ref, fields)
            continue
        if is_conflicted_ref(ref, item.edition):
            add_conflict_source(ref, [ratio_field], 'conflicting_notice_edition')
            continue
        if edition_conflicts['history_conflicting']:
            continue
        if item.approved_value is not None and key not in used and key not in seen_recorded:
            seen_recorded.add(key)
            observations.append(_observation(item, ref, None))

    registry = regulatory.get('building_registry') or {}
    registry_observations = []
    for row in registry.get('records', ()):
        record = row['record']
        value = (record.get('values') or {}).get(registry_field)
        if quantity(value):
            registry_observations.append(dict(published_percent=value, scope='retained_parcel_record',
                edition=row['snapshot_id'], operation=row['operation'], pnu=row['pnu'], record_id=record['record_id'],
                dates=record['dates'], provenance=record['provenance']))

    changes = _historical_changes([] if edition_conflicts['history_conflicting'] else trusted, history)
    reasons = list(sorted(conflict_reasons))
    if conflicts:
        reasons.extend('conflicting_notice_field:' + field for field in sorted(conflicts))
    if history_binding not in ('verified', 'missing'):
        reasons.append(history_binding)
    if registry.get('status') == 'unavailable':
        reasons.append(registry.get('reason') or 'building_registry_unavailable')
    if notice_history.get('status') == 'unavailable':
        reasons.append('administrative_notices_unavailable')
    if not observations:
        reasons.append('dated_notice_ratio_missing')
    if not changes:
        changes = [dict(state='non_comparable', delta=None, reason='comparable_historical_editions_unverified')]
    if not any(row['limit_comparison']['state'] == 'comparable' for row in observations):
        reasons.append('applicable_limit_unverified')

    if conflicts or conflict_reasons or conflicts_by_source:
        status = 'evidence_conflict'
    elif observations or registry_observations:
        status = 'observed'
    elif history_binding not in ('verified', 'missing'):
        status = 'binding_conflict'
    elif 'administrative_notices_unavailable' in reasons or registry.get('status') == 'unavailable':
        status = 'source_failure'
    else:
        status = 'missing_evidence'
    return _result(status, reasons, observations=observations, registry_observations=registry_observations,
                   historical_changes=changes, conflicts=conflicts_by_source)


def evaluate_project_regulations(source):
    """Run reference evaluations for the B1 snapshot independently of legal activation."""
    evidence, binding_status = checked_regulatory_evidence(source)
    project = source['project_review']
    reviewed, history_binding = _reviewed_history(source) if binding_status == 'verified' else ({}, 'unchecked')
    binding = dict(status=binding_status, expected=regulatory_binding(source),
                   evidence_digest=project['regulatory_evidence']['binding']['evidence_digest']
                   if binding_status == 'verified' else None, reviewed_history_status=history_binding,
                   reviewed_history_digest=source['legal_notice_evidence']['version']
                   if history_binding == 'verified' else None)
    if binding_status != 'verified' or project.get('identity_conflict'):
        reason = ('regulatory_evidence_missing' if binding_status == 'missing' else binding_status
                  if binding_status != 'verified' else 'project_identity_conflict')
        status = 'missing_evidence' if reason == 'regulatory_evidence_missing' else 'binding_conflict'
        spatial = {layer: _result(status, [reason], queries=[], project_coverage='unknown') for layer in LAYERS}
        ratios = {metric: _result(status, [reason], observations=[], registry_observations=[], historical_changes=[], conflicts=[])
                  for metric in METRICS}
    else:
        spatial = {layer: _spatial(layer, evidence) for layer in LAYERS}
        ratios = {metric: _ratio(metric, binding['expected']['site_id'], evidence, reviewed, history_binding)
                  for metric in METRICS}
    return dict(binding=binding, spatial=spatial, ratios=ratios, legal_status='needs_expert', legal_approval=False)
