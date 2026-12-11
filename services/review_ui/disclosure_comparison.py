"""Assess public disclosures against the selected Review snapshot and DEV1 result."""
from decimal import Decimal, ROUND_HALF_UP, localcontext
import re
import unicodedata
from urllib.parse import parse_qs

from .source_geo_postgres import connection


# Reviewed records belong here only after independently checking the cited sources.
# Keys pin a Site/version/snapshot and the exact DART receipt/document hash.
REVIEWED_BINDINGS = {
    ('seoul:OA-22856:1081', '07fc3b2ee27f98099fa661ede66c2dcfc363a9f80bfc0e0d0f323df23a0f1bcd',
     'a57b8c6693bed9f5cc67a97e9bcc2ae6c6ff4af06f48ec2da7fd47efcb98a40d', '20251224800042',
     'e13705e4cee25919372c08c1be3d3df10fe52a397ca35f159630fecaf1e5c4a0'): {
        'status': 'rejected', 'reason': 'gocheok4_and_singil_usung2_uchang_are_distinct_projects',
        'reference_date': '2025-12-24',
        'source_refs': ['https://www.guro.go.kr/www/contents.do?key=2591',
                        'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251224800042'],
    },
}
# Additional scope evidence is specific to the DEV1 input hash, not just the Site.
REVIEWED_COMPARISONS = {}

CONTRACT_ROWS = """SELECT jsonb_build_object(
    'edition', d.snapshot_id, 'record_id', d.record_key, 'receipt_no', d.receipt_no,
    'source_id', s.source_id, 'source_sha256', s.sha256, 'status', d.status, 'issuer', d.issuer,
    'project_name', d.project_name, 'publication_date', d.publication_date, 'observation', d.attributes)
    FROM evidence.contract_disclosures d JOIN evidence.source_snapshots s USING(snapshot_id)
    WHERE s.status='observed'"""

RETAINED_CONTRACTS = CONTRACT_ROWS + """
      AND COALESCE(d.attributes->>'classification', '') <> 'termination'
      AND COALESCE((d.attributes->>'is_latest_valid')::boolean, true)"""


def retained_project_contracts(relationships, *, connect=connection):
    keys = {(row['edition'], row['record_id']): row['status'] for row in relationships
            if row['dataset'].startswith(('kind:', 'opendart:', 'redevelopment:'))}
    if not keys:
        return []
    with connect() as db:
        rows = db.execute(RETAINED_CONTRACTS + """ AND (d.snapshot_id,d.record_key) IN
            (SELECT * FROM unnest(%s::text[], %s::text[])) ORDER BY d.snapshot_id,d.record_key""",
            ([key[0] for key in keys], [key[1] for key in keys])).fetchall()
    return [dict(row, relationship=keys[row['edition'], row['record_id']]) for row, in rows]


def retained_reference_search(query, *, connect=connection):
    filters = parse_qs(query, strict_parsing=True, keep_blank_values=True, max_num_fields=5)
    columns = {'project': "d.project_name", 'party': "concat_ws(' ',d.issuer,d.attributes->>'contracting_party')",
               'receipt': "d.receipt_no", 'source': "s.source_id"}
    if (filters.pop('mode', None) != ['retained'] or not filters or filters.keys() - columns.keys()
            or any(len(values) != 1 or not values[0].strip() or len(values[0]) > 100 for values in filters.values())):
        raise ValueError('invalid_retained_disclosure_query')
    predicates = ['strpos(lower(' + columns[key] + '),lower(%s)) > 0' for key in filters]
    with connect() as db:
        rows = db.execute(RETAINED_CONTRACTS + ' AND ' + ' AND '.join(predicates) +
                          ' ORDER BY d.publication_date DESC NULLS LAST,d.snapshot_id,d.record_key LIMIT 101',
                          [values[0].strip() for values in filters.values()]).fetchall()
    return {'scope': 'reference', 'items': [row for row, in rows[:100]], 'truncated': len(rows) > 100}


def retained_contract_history(anchors, region=None, *, connect=connection):
    """Bounded reference lookup; include superseded receipts only by explicit lineage."""
    with connect() as db:
        regional = []
        if region:
            province, _, district = region.partition(' ')
            if district:
                regional = [row for row, in db.execute(
                    RETAINED_CONTRACTS + """ AND d.attributes->>'province'=%s
                    AND d.attributes->>'district'=%s
                    AND COALESCE(d.attributes->>'classification','') IN ('corrected','amendment')
                    ORDER BY (NULLIF(d.attributes->>'amendment_receipt_no','') IS NOT NULL OR EXISTS (
                        SELECT 1 FROM evidence.contract_disclosures p
                        WHERE p.snapshot_id=d.snapshot_id
                          AND p.attributes->>'superseded_by'=d.receipt_no
                    )) DESC, d.publication_date DESC NULLS LAST,d.snapshot_id,d.record_key LIMIT 6""",
                    (province, district)).fetchall()]
        starts = [dict(row, relationship='regional_reference') for row in regional[:5]]
        starts = list(anchors) + starts
        result, seen = [], set()
        for row in starts:
            key = (row.get('edition'), row.get('receipt_no'))
            if key in seen:
                continue
            seen.add(key)
            chain = [row]
            reason = None
            for _ in range(8):
                obs = chain[-1].get('observation') or {}
                if obs.get('classification') == 'initial':
                    break
                current = chain[-1]
                previous = obs.get('amendment_receipt_no')
                if previous:
                    matches = db.execute(CONTRACT_ROWS + """ AND d.snapshot_id=%s AND d.receipt_no=%s
                        ORDER BY d.record_key LIMIT 2""", (row.get('edition'), previous)).fetchall()
                else:
                    # Historical artifacts point earlier receipts at the latest valid one.
                    # The original filing date distinguishes siblings in that family.
                    original_date = obs.get('amendment_original_date')
                    if not original_date:
                        reason = 'correction_original_date_missing'
                        break
                    matches = db.execute(CONTRACT_ROWS + """ AND d.snapshot_id=%s
                        AND d.attributes->>'superseded_by'=%s
                        AND d.publication_date::text=%s
                        ORDER BY d.record_key LIMIT 2""",
                        (row.get('edition'), current.get('receipt_no'), original_date)).fetchall()
                if len(matches) != 1:
                    reason = 'predecessor_missing_or_ambiguous_in_edition'
                    break
                predecessor = matches[0][0]
                if predecessor.get('receipt_no') in {item.get('receipt_no') for item in chain}:
                    reason = 'predecessor_cycle'
                    break
                chain.append(predecessor)
            else:
                reason = 'history_depth_limit'
            result.append(dict(relationship=row.get('relationship'), chain=list(reversed(chain)),
                               reason=reason))
        return dict(histories=result, regional_truncated=len(regional) > 5)


def _name(value):
    text = unicodedata.normalize('NFKC', value or '')
    return re.sub(r'([가-힣])제(?=\d)', r'\1', re.sub(r'\s+', '', text)).casefold()


def _site_binding(site, snapshot, record, reviewed):
    names = site['fields']
    name = _name(names.get('site_name', {}).get('value'))
    project = _name(record['project_name'])
    # Match only a project-name prefix with a boundary, never a numeric substring.
    match = name and re.match(re.escape(name) + r'(?![0-9])(?=구역|주택|재개발|재건축|$)', project)
    key = (site['site_id'], site['version'], snapshot, record['receipt_no'], record['source_sha256'])
    proof = reviewed.get(key)
    if proof and (not proof.get('source_refs') or proof.get('status') not in ('verified', 'rejected')):
        proof = None
    status = proof['status'] if proof else 'candidate' if match else 'unmatched'
    return dict(site_id=site['site_id'], site_version=site['version'], source_snapshot=snapshot,
                status=status, reason=proof['reason'] if proof else
                'project_name_signal_only' if match else 'no_supported_project_identity_signal',
                source_refs=proof['source_refs'] if proof else [],
                reference_date=proof.get('reference_date') if proof else None)


def _f05(view, selected):
    result = view.get('result') or {}
    binding = result.get('binding') or {}
    if (not selected or view.get('calculation_state') != 'current'
            or result.get('status') != 'calculated' or result.get('currency') != 'KRW'
            or binding.get('site_id') != selected['site_id'] or not binding.get('input_hash')):
        return None
    lines = [line for line in result.get('lines', []) if (line['id'], line['side']) == ('construction', 'cost')]
    if len(lines) != 1:
        return None
    line = lines[0]
    value = line.get('economic_total')
    provenance = line.get('provenance') or {}
    c1_binding = provenance.get('c1_binding') or {}
    if (type(value) not in (int, str) or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', str(value))
            or not c1_binding.get('input_hash') or
            {k: v for k, v in c1_binding.items() if k != 'input_hash'} !=
            {k: v for k, v in binding.items() if k != 'input_hash'}):
        return None
    return dict(amount_krw=str(value), input_hash=binding['input_hash'],
                vat_basis=provenance.get('vat_basis'), reference_date=provenance.get('as_of'),
                evidence_status=provenance.get('status'), source_ref=provenance.get('source_ref'))


def _assess(record, binding, f05, superseded, current, reviewed):
    def field(status, reason):
        return dict(status=status, reason=reason)

    identity = binding['status'] if binding else 'unmatched'
    site_identity = field('verified' if identity == 'verified' else
                          'conflicting' if identity == 'rejected' else 'unresolved',
                          'site_identity_' + identity)
    key = None
    if binding and f05:
        key = (binding['site_id'], binding['site_version'], binding['source_snapshot'],
               record['receipt_no'], record['source_sha256'], f05['input_hash'])
    proof = reviewed.get(key) if current and identity == 'verified' else None
    if proof and not proof.get('source_refs'):
        proof = None
    version = field('unresolved', 'effective_contract_edition_unverified')
    if superseded or record['classification'] == 'termination':
        version = field('conflicting', 'superseded_or_terminated_disclosure')
    elif proof and proof.get('effective_version') is True:
        version = field('verified', 'reviewed_effective_edition')
    elif record.get('amendment_receipt_no'):
        version = field('unresolved', 'predecessor_verified_effective_edition_unverified')

    whole = record.get('total_amount_krw')
    if (proof and proof.get('whole_contract_krw') == record['disclosed_amount_krw']
            and (record.get('attributable_amount_krw') is None or record.get('participation_ratio') == '1')):
        whole = record['disclosed_amount_krw']
    verified_amount = isinstance(whole, str) and re.fullmatch(r'[0-9]+', whole)
    amount = field('verified', 'whole_contract_amount') if verified_amount else field(
        'unresolved', 'contractor_share_only' if record.get('attributable_amount_krw') else 'whole_contract_amount_unverified')
    vat_values = (f05['vat_basis'] if f05 else None, record.get('vat_basis'))
    vat = field('unresolved', 'vat_basis_missing')
    if all(value in ('included', 'excluded') for value in vat_values):
        vat = (field('verified', 'same_vat_basis') if vat_values[0] == vat_values[1]
               else field('conflicting', 'different_vat_basis'))

    def reviewed_field(key, reason):
        value = proof.get(key) if proof else None
        return field('verified' if value is True else 'conflicting' if value is False else 'unresolved',
                     'reviewed_' + key if value is not None else reason)

    checks = dict(site_identity=site_identity, contract_version=version, contract_scope=reviewed_field(
        'contract_scope', 'dev1_and_contract_scope_unverified'), amount_basis=amount, vat_compatibility=vat,
        financial_period=reviewed_field('financial_period', 'financial_period_unverified'),
        cost_responsibility=reviewed_field('cost_responsibility', 'developer_cost_responsibility_unverified'),
        duplicate_coverage=reviewed_field('duplicate_coverage', 'other_contract_or_consortium_coverage_unverified'),
        source_snapshot=field('verified' if current else 'unresolved',
                              'matching_current_snapshot' if current else 'review_snapshot_missing_or_stale'))
    reasons = [v['reason'] for v in checks.values() if v['status'] != 'verified']
    if not f05:
        reasons.append('f05_unavailable')
    elif Decimal(f05['amount_krw']) == 0:
        reasons.append('f05_zero')
    comparison = None
    if not reasons:
        baseline, disclosed = Decimal(f05['amount_krw']), Decimal(whole)
        with localcontext() as context:
            context.prec = max(60, len(f05['amount_krw']) + len(whole) + 10)
            difference = disclosed - baseline
            percentage = (difference * 100 / baseline).quantize(Decimal('0.000001'), ROUND_HALF_UP)
        comparison = dict(f05_krw=f05['amount_krw'], f12_krw=whole,
                          difference_krw=format(difference, 'f'), difference_pct=format(percentage, 'f'))
    status = ('comparable' if comparison else 'not_comparable' if
              any(v['status'] == 'conflicting' for v in checks.values()) else 'insufficient_evidence')
    return dict(status=status, checks=checks, blocking_reasons=reasons, comparison=comparison,
                source_refs=proof.get('source_refs', []) if proof else [])


def review_site_evidence(reply, catalog, session=None, *, bindings=REVIEWED_BINDINGS,
                         comparisons=REVIEWED_COMPARISONS):
    view = session['view'] if session else {}
    mapping = view.get('mapping', {})
    snapshot = catalog['snapshot_id']
    sites = catalog.get('records') or []
    selected = next((site for site in sites if (site['site_id'], site['version']) ==
                    (mapping.get('site_id'), mapping.get('site_version'))), None)
    current = bool(selected and snapshot == view.get('snapshot_id') == mapping.get('snapshot_id')
                   == view.get('source', {}).get('snapshot_id')
                   and view.get('mode') == 'recorded' and mapping.get('plan_site_id') == selected['site_id']
                   and all(source.get('freshness', {}).get(key) == 'current'
                           for source in (view, catalog) for key in ('reference', 'retrieval')))
    selected_context = (dict(site_id=selected['site_id'], site_version=selected['version'], source_snapshot=snapshot)
                        if current else None)
    f05 = _f05(view, selected_context)
    records = [record for record in reply['evidence'] if record.get('source') == 'opendart']
    superseded = {record.get('amendment_receipt_no') for record in records}
    assessments = []
    for record in records:
        options = [_site_binding(site, snapshot, record, bindings) for site in sites]
        plausible = [option for option in options if option['status'] in ('candidate', 'verified')]
        verified = [option for option in plausible if option['status'] == 'verified']
        ambiguous = len(verified) > 1 or (not verified and len(plausible) > 1)
        if ambiguous:
            for option in plausible:
                option.update(status='ambiguous', reason='multiple_plausible_sites')
        target = next((option for option in options if current and option['site_id'] == selected['site_id']), None)
        # Evaluate each receipt independently. Never accumulate money across a family or batch.
        assessment = _assess(record, target, f05, record['receipt_no'] in superseded, current, comparisons)
        assessments.append(dict(receipt_no=record['receipt_no'], project_name=record['project_name'],
                                contracting_party=record.get('contracting_party'), bindings=options, **assessment))
    return dict(session_id=session['session_id'] if session else None,
                event_version=session['event_version'] if session else None,
                catalog_snapshot=snapshot, selected_site=selected_context, f05=f05, assessments=assessments)
