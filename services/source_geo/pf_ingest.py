"""Transactional PF evidence import from retained research, original files, or OpenDART."""
from services.source_geo.site_identity import pf_official_sites

import argparse
import csv
import hashlib
import io
import json
import os
import re
import time
import unicodedata
import zipfile
import zlib
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from services.review_ui.opendart import DartError, MAX_BYTES, OpenDartDisclosureProvider
from .pf_parser import ROOT, parse_member, MAX_PF_DOCUMENT_BYTES

MAX_PF_ARCHIVE_BYTES = 32_000_000
MAX_PF_ARCHIVE_ENTRIES = 100
MAX_PF_COMPRESSION_RATIO = 100

TRACKS = ('r10-a', 'r10-b1', 'r10-b2', 'r10-c1', 'r10-c2', 'r10-c3', 'r10-c4')
SCALES = {'원': 1, '천원': 1000, '백만원': 1000000,
          'KRW': 1, 'KRW_thousand': 1000, 'KRW_million': 1000000}
A_FIELDS = {
    'commitment_amount': 'commitment_amount', 'outstanding_amount': 'outstanding_amount',
    'outstanding_prior_krw': 'outstanding_prior', 'guarantee_limit_krw': 'guarantee_limit',
    'guaranteed_amount_krw': 'guaranteed_amount', 'completion_amount_krw': 'completion_guarantee_amount',
    'interest_rate': 'interest_rate', 'maturity_date': 'loan_maturity',
    'maturity_month_derived': 'loan_maturity_month', 'abs_maturity_text': 'securities_maturity_text',
    'loan_period_text': 'loan_period_text', 'enhancement': 'credit_enhancement',
}
RECEIPT = re.compile(r'(?:KIND:)?[0-9]{14}', re.ASCII)


def digest_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def key(*parts):
    return digest_bytes(json.dumps(parts, ensure_ascii=False, sort_keys=True, allow_nan=False).encode())


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def manifest(root):
    manifests = defaultdict(list)
    for track in (*TRACKS, 'r10-b', 'r10-c'):
        with (root / track / 'source_manifest.csv').open(encoding='utf-8-sig', newline='') as source:
            for row in csv.DictReader(source):
                receipt = row.get('rcept_no', '')
                if RECEIPT.fullmatch(receipt):
                    manifests[receipt].append(row)
    return manifests


def date_iso(value):
    if not value:
        return None
    try:
        if re.fullmatch(r'[0-9]{8}', value):
            value = f'{value[:4]}-{value[4:6]}-{value[6:]}'
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def disclosure_meta(receipt, rows, raw_hash=None):
    if not RECEIPT.fullmatch(receipt):
        raise ValueError('invalid_receipt')
    kind = receipt.startswith('KIND:')
    base = 'https://kind.krx.co.kr/common/disclsviewer.do?acptno=' if kind else 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='
    candidates = sorted({r['sha256'] for r in rows if re.fullmatch(r'[a-f0-9]{64}', r.get('sha256') or '')})
    if raw_hash and candidates and raw_hash not in candidates:
        raise ValueError(f'cached_document_hash_mismatch:{receipt}')
    report = next((r for r in rows if r.get('report_nm')), {})
    title = report.get('report_nm')
    date_match = re.search(r'\((\d{4})\.(\d{2})\)', title or '')
    as_of = None
    if date_match:
        from calendar import monthrange
        year, month = map(int, date_match.groups())
        as_of = date(year, month, monthrange(year, month)[1]).isoformat()
    group = sorted({candidate for row in rows for candidate in (row.get('version_group') or '').split(';')
                    if RECEIPT.fullmatch(candidate) and candidate != receipt})
    predecessor = report.get('amendment_receipt_no')
    if predecessor and (not RECEIPT.fullmatch(predecessor) or predecessor >= receipt):
        raise ValueError('invalid_amendment_predecessor')
    return {
        'receipt_no': receipt, 'source_url': base + receipt.split(':')[-1],
        'document_sha256': raw_hash or (candidates[0] if len(candidates) == 1 else None),
        'document_hash_candidates': candidates,
        'publication_date': date_iso(next((r['rcept_dt'] for r in rows if r.get('rcept_dt')), receipt.split(':')[-1][:8])),
        'corp_name': report.get('corp_name'), 'corp_code': report.get('corp_code'),
        'report_nm': title, 'as_of_date': as_of,
        'amendment_receipt_no': predecessor, 'amendment_candidate_receipts': group,
        'revision_status': ('amended_predecessor_recorded' if predecessor else
                            'amended_predecessor_unresolved' if '정정' in (title or '') else 'reported'),
    }


def research_aliases(root):
    curated = {}
    checks = read_json(root / 'r10-c4' / 'validation_results.json')
    for item in checks['dedupe']:
        receipt = None
        for text in item['rows']:
            cited = re.findall(r'(?P<receipt>[0-9]{14})|L(?P<line>[0-9]+)', text)
            for new_receipt, line in cited:
                if new_receipt:
                    receipt = new_receipt
                elif receipt:
                    curated[receipt, int(line)] = item['facility_id']
    supported = defaultdict(set)
    for track in TRACKS[1:]:
        path = root / track / 'observations.json'
        if not path.is_file():
            continue
        for row in read_json(path)['observations']:
            receipt = row.get('source_document_id')
            facility = row.get('facility_id')
            location = row.get('source_location') or ''
            if (not receipt or not facility or row.get('evidence_status') != 'observed'
                    or row.get('verification_status') not in
                    ('matches_independent_expected', 'matched_expected', 'spec_reproduced')):
                continue
            line = re.search(r'(?:^|#)L([0-9]+)(?:$|:C[0-9]+$)', location)
            if line:
                supported[receipt, int(line.group(1))].add(
                    canonical_research_facility(facility))
    return ({
        **{location: next(iter(facilities)) for location, facilities in supported.items()
           if len(facilities) == 1},
        **curated,
        **{(receipt, line, 'reviewed_c4'): facility for (receipt, line), facility in curated.items()},
    }, checks)


def canonical_research_facility(research_id):
    # R10-B1 and R10-C4 use different IDs for the explicitly reconciled facility.
    return {'BUBAL-BRIDGE': 'BD-BR', 'BUBAL-PF': 'BD-PF'}.get(research_id, research_id)


def curated_facility(research_id, receipt, location, aliases, duplicates=()):
    locators = [location, *duplicates]
    matched = set()
    explicitly_reviewed = set()
    for locator in locators:
        if not locator:
            continue
        source_receipt = re.match(r'([0-9]{14})\.', locator)
        if source_receipt and source_receipt.group(1) != receipt:
            continue
        line = re.search(r'(?:^|#)L(\d+)', locator)
        if line and (receipt, int(line.group(1))) in aliases:
            coordinate = receipt, int(line.group(1))
            matched.add(aliases[coordinate])
            if (*coordinate, 'reviewed_c4') in aliases:
                explicitly_reviewed.add(aliases[*coordinate, 'reviewed_c4'])
    if len(explicitly_reviewed) == 1:
        return next(iter(explicitly_reviewed))
    return canonical_research_facility(research_id) if research_id else (
        next(iter(matched)) if len(matched) == 1 else None)


def research_row(row, track, receipt, aliases):
    original_unit = row.get('unit')
    fields = A_FIELDS if track == 'r10-a' else {row['field']: row['field']}
    identity = {
        'borrower': row.get('borrower_text') or row.get('borrower_id'),
        'lender': row.get('lender_text') or row.get('lender'),
        'filer': row.get('filer'), 'loan_type': row.get('loan_type'),
        'tranche': row.get('tranche_id'), 'source_site': row.get('site_id'),
        'case_id': row.get('case_id'), 'source_facility_id': row.get('facility_id'),
    }
    for original_field, field in fields.items():
        value = row.get(original_field) if track == 'r10-a' else row.get('value')
        if track == 'r10-a' and value is None:
            continue
        state = row.get('verification_status')
        evidence_state = row.get('evidence_status')
        blocked = state == 'blocked_fail_closed' or state == 'mismatch_or_missing'
        if blocked or (evidence_state == 'unknown' and track != 'r10-a'):
            normalized = None
        elif track != 'r10-a' and original_unit in SCALES and type(value) in (int, float):
            normalized = value * SCALES[original_unit]
        else:
            normalized = value
        monetary = (track != 'r10-a' and original_unit in SCALES) or field in {
            'commitment_amount', 'outstanding_amount', 'outstanding_prior', 'guarantee_limit',
            'guaranteed_amount', 'completion_guarantee_amount',
        }
        location = row.get('source_location')
        yield {
            **identity, 'field': field, 'value': normalized,
            'original_value': value, 'original_unit': original_unit,
            'original_value_already_normalized': track == 'r10-a' and monetary,
            'unit': 'KRW' if monetary else ('percent' if field == 'interest_rate' else original_unit),
            'source_location': location, 'source_file': row.get('source_file'),
            'reviewed_facility': curated_facility(None if track == 'r10-a' else row.get('facility_id'),
                                                 receipt, location, aliases, row.get('duplicate_locations') or ()),
            'source_version': row.get('source_version'), 'source_row_id': row.get('obs_id'),
            'parser_version': row.get('parser_version') or f'{track}:retained-ledger-v1',
            'verification_status': state, 'evidence_status': (
                'derived' if field == 'loan_maturity_month' else
                'unavailable' if normalized is None else evidence_state
            ),
            'as_of_date': date_iso(row.get('as_of_date')), 'event_date': date_iso(row.get('event_date')),
            'field_semantics': row.get('maturity_semantics'), 'duplicate_locations': row.get('duplicate_locations', []),
            'reasons': row.get('block_reasons') or ([state or 'missing'] if normalized is None else []),
        }


def retained_batches(root):
    manifests = manifest(root)
    aliases, checks = research_aliases(root)
    for track in TRACKS:
        path = root / track / 'observations.json'
        raw = path.read_bytes().replace(b'\r\n', b'\n')
        rows = json.loads(raw)['observations']
        grouped = defaultdict(list)
        for row in rows:
            grouped[row['source_document_id']].extend(research_row(row, track, row['source_document_id'], aliases))
        for receipt, observations in sorted(grouped.items()):
            yield track, receipt, digest_bytes(raw), disclosure_meta(receipt, manifests[receipt]), observations
    events_path = root / 'r10-b2' / 'validation_results.json'
    raw = events_path.read_bytes().replace(b'\r\n', b'\n')
    events = json.loads(raw)['event_ledger']
    b1 = read_json(root / 'r10-b1' / 'observations.json')['observations']
    for event in read_json(root / 'r10-b' / 'validation_results.json')['timeline']:
        if event['origin_task'] != 'R10-B1':
            continue
        supporting = [r for r in b1 if r['case_id'] == event['case_id'] and
                      r.get('value') == event['event_date']]
        if supporting:
            row = supporting[0]
            events.append({**event, 'notice': row['source_document_id'], 'facility_id': row['facility_id'],
                           'source_location': row['source_location'], 'support': 'r10-b:timeline',
                           'verification_status': row['verification_status']})
    c4 = read_json(root / 'r10-c4' / 'observations.json')['observations']
    for event in checks['refinancing_events']:
        cited = set(re.findall(r'\bF\d{3}\b', event['evidence']))
        supporting = [row for row in c4 if row['obs_id'] in cited]
        if supporting:
            row = supporting[0]
            events.append({**event, 'type': 'facility_relationship', 'notice': row['source_document_id'],
                           'facility_id': row['facility_id'], 'source_location': row['source_location'],
                           'support': 'r10-c4:refinancing_events',
                           'related_research_ids': [event[k].split('(')[0] for k in ('from', 'to')],
                           'evidence_status': 'derived' if 'derived' in event['kind'] else 'observed'})
    for event in events:
        receipt = event.get('notice') or (event.get('sources') or [None])[-1]
        if not receipt or not RECEIPT.fullmatch(receipt):
            continue
        facility = curated_facility(event.get('facility_id'), receipt, event.get('source_location'), aliases)
        state = event.get('evidence_status')
        event_type = event['type']
        classification = ('derived' if state == 'derived' else 'planned' if
                          ('planned' in event_type or 'planned' in event.get('kind', '')) else
                          'explicitly_confirmed' if event_type == 'conversion_executed' or
                          event.get('kind') == 'executed_observed' else 'observed')
        row = {**event, 'field': f'event:{event_type}', 'value': event_type,
               'reviewed_facility': facility, 'source_row_id': key(event),
               'as_of_date': date_iso(event.get('as_of_date')), 'event_date': date_iso(event.get('event_date') or event.get('repayment_date')),
               'verification_status': event.get('verification_status', 'research_ledger'),
               'parser_version': 'r10-event-ledger-v1', 'event_classification': classification}
        yield 'r10-event-ledger', receipt, key(digest_bytes(raw), event.get('support')), disclosure_meta(
            receipt, manifests[receipt]), [row]


def compact(value):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', value or '').casefold())


def facility_identity(row):
    if (row.get('facility_link_status') == 'unresolved'
            or 'ambiguous_legacy_row_alias' in (row.get('facility_link_reasons') or [])):
        return None, None
    reviewed = row.get('reviewed_facility')
    if reviewed:
        return 'reviewed:' + reviewed, {'reviewed_research_id': reviewed}
    if row.get('verification_status') == 'blocked_fail_closed':
        return None, None
    identity = {
        'borrower': compact(row.get('borrower_corp_code') or row.get('borrower')),
        'lender': compact(row.get('lender')), 'loan_type': compact(row.get('loan_type')),
        'tranche': compact(row.get('tranche')), 'project_id': row.get('project_id'),
        'execution_date': row.get('execution_date') or row.get('original_execution_date'),
    }
    if all(identity[k] for k in ('borrower', 'lender', 'loan_type')) and (
        identity['execution_date'] or (identity['project_id'] and identity['tranche'])
    ):
        return 'matched:' + key(identity), identity
    return None, None


def immutable(db, table, values, counters):
    columns = tuple(values)
    pk = columns[0]
    params = tuple(values.values())
    query = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join(['%s'] * len(params))})"
    inserted = db.execute(query + ' ON CONFLICT DO NOTHING RETURNING ' + pk, params).fetchone()
    if inserted:
        counters[table] += 1
        return
    comparisons = ' AND '.join(f'{column} IS NOT DISTINCT FROM %s' for column in columns)
    if not db.execute(f'SELECT 1 FROM {table} WHERE {comparisons}', params).fetchone():
        raise ValueError(f'immutable_pf_collision:{table}:{params[0]}')
    counters[f'{table}:existing'] += 1


def bind_site(db, receipt, row, reviewed_sites):
    mapping = reviewed_sites.get((receipt, row.get('source_location')), {})
    official = mapping.get('official_project_id') or row.get('project_id')
    if not official and mapping.get('status') in ('candidate', 'ambiguous'):
        return None, mapping['status'], mapping['evidence']
    if not official:
        return None, 'unmatched', {'reason': 'official_project_id_unavailable', 'reported_site': row.get('source_site')}
    links = pf_official_sites(db, official)
    matches = [r[0] for r in links]
    proof = {'official_project_id': official, 'candidates': matches, 'reviewed_source': mapping.get('evidence')}
    if len(matches) > 1:
        return None, 'ambiguous', proof
    if matches:
        return matches[0], 'verified' if mapping.get('evidence') else 'candidate', proof
    return None, 'unmatched', proof


def ingest(db, batches, reviewed_sites=None):
    counts = Counter()
    with db.transaction():
        if db.execute('SELECT current_database()').fetchone()[0] != 'source_geo':
            raise ValueError('wrong_source_geo_database')
        db.execute("SELECT pg_advisory_xact_lock(hashtext('source_geo:pf_ingest'))")
        for track, receipt, sha, metadata, observations in batches:
            source_id = f'pf:{track}:{receipt}'
            snapshot_id = f'{source_id}:{sha}'
            url = metadata['source_url']
            immutable(db, 'pf.disclosures', {'receipt_no': receipt, 'source_url': url}, counts)
            immutable(db, 'evidence.source_snapshots', {
                'snapshot_id': snapshot_id, 'source_id': source_id, 'sha256': sha,
                'reference_date': metadata.get('publication_date'), 'status': 'observed',
                'metadata': Jsonb(metadata),
            }, counts)
            for row in observations:
                field = row['field']
                facility, identity = facility_identity(row)
                if facility:
                    immutable(db, 'pf.facilities', {'facility_id': facility, 'identity': Jsonb(identity)}, counts)
                obs = key(snapshot_id, field, row.get('parser_version'), row.get('source_row_id'),
                          row.get('source_location'), row.get('record_line'), row.get('column'),
                          row.get('table'), row.get('as_of_date'), row.get('event_date'),
                          row.get('period'), row.get('reasons') if field == 'parse_issue' else None)
                immutable(db, 'pf.observations', {
                    'observation_id': obs, 'receipt_no': receipt, 'facility_id': facility,
                    'snapshot_id': snapshot_id, 'field': field, 'as_of_date': row.get('as_of_date'),
                    'payload': Jsonb(row),
                }, counts)
                site, status, evidence = bind_site(db, receipt, row, reviewed_sites or {})
                immutable(db, 'pf.site_links', {
                    'link_id': key(obs, site, status, evidence), 'observation_id': obs, 'site_id': site,
                    'status': status, 'evidence': Jsonb(evidence),
                }, counts)
                if row.get('event_classification'):
                    immutable(db, 'pf.events', {
                        'event_id': key(obs, field), 'observation_id': obs, 'event_date': row.get('event_date'),
                        'classification': row['event_classification'],
                    }, counts)
                related = row.get('related_research_ids')
                if related and facility:
                    known = [f'reviewed:{identifier}' for identifier in related]
                    existing = {r[0] for r in db.execute(
                        'SELECT facility_id FROM pf.facilities WHERE facility_id=ANY(%s)', (known,),
                    ).fetchall()}
                    origin = known[0] if known[0] in existing else facility
                    target = known[1] if known[1] in existing else None
                    immutable(db, 'pf.relationships', {
                        'relationship_id': key(obs, 'relationship'), 'from_facility': origin,
                        'to_facility': target, 'kind': row.get('kind', 'unresolved'),
                        'evidence': Jsonb({'observation_id': obs, 'reported_facilities': related,
                                           'source': row.get('evidence'), 'resolved': set(known) <= existing}),
                    }, counts)
    return dict(counts)


class PfDartProvider(OpenDartDisclosureProvider):
    """Reuse bounded OpenDART transport and the research request interval."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.last_request = 0.0

    def _get(self, endpoint, params):
        time.sleep(max(0, 5.2 - (time.monotonic() - self.last_request)))
        try:
            return super()._get(endpoint, params)
        finally:
            self.last_request = time.monotonic()

    def receipts(self, corp, start, end, pages):
        if not re.fullmatch(r'[0-9]{8}', corp) or not date_iso(start) or not date_iso(end):
            raise ValueError('invalid_pf_collection_window')
        elapsed = (date.fromisoformat(date_iso(end)) - date.fromisoformat(date_iso(start))).days
        if not 0 <= elapsed <= 366 or not 1 <= pages <= 10:
            raise ValueError('invalid_pf_collection_window')
        for page in range(1, pages + 1):
            result = json.loads(self._get('list.json', {
                'corp_code': corp, 'bgn_de': start, 'end_de': end,
                'page_no': page, 'page_count': 100, 'last_reprt_at': 'N',
            }))
            if result.get('status') == '013':
                return
            if result.get('status') != '000':
                raise DartError('source_error')
            for row in result['list']:
                if row.get('corp_code') != corp:
                    raise DartError('malformed_response')
                if re.search(r'사업보고서|반기보고서|분기보고서|감사보고서|채무보증|채무인수|대출|차입', row['report_nm']):
                    yield row
            if page >= int(result['total_page']):
                return
        raise DartError('pf_collection_page_limit')

    def original(self, receipt):
        if not re.fullmatch(r'[0-9]{14}', receipt):
            raise ValueError('invalid_receipt')
        return self._get('document.xml', {'rcept_no': receipt})


def original_facilities(receipt, observations, aliases, source_verified):
    """A legacy line alias cannot select one of several record/borrower cells.

    Keep raw observations intact; do not invent a replacement reviewed facility.
    Unlike retained, explicitly reviewed research IDs, originals only have row
    aliases. A shared field line therefore requires independent cell review.
    """
    scopes = defaultdict(set)
    for row in observations:
        location = row.get('source_location') or ''
        match = re.fullmatch(r'(.*)#L([0-9]+)(?::C[0-9]*)?', location)
        if match and row['field'] != 'parse_issue':
            scopes[match.group(1), int(match.group(2))].add((
                row.get('table'), row.get('record_line'), row.get('column'),
                row.get('borrower'), row.get('borrower_corp_code'), row.get('lender'),
                row.get('tranche'), row.get('loan_type'), row.get('execution_date')))
    for row in observations:
        location = row.get('source_location') or ''
        alias = curated_facility(None, receipt, location, aliases)
        match = re.fullmatch(r'(.*)#L([0-9]+)(?::C[0-9]*)?', location)
        if alias and match and len(scopes[match.group(1), int(match.group(2))]) > 1:
            row['reviewed_facility'] = None
            row['facility_link_status'] = 'unresolved'
            row['facility_link_reasons'] = ['ambiguous_legacy_row_alias']
        elif alias and not source_verified:
            row['reviewed_facility'] = None
            row['facility_link_status'] = 'unresolved'
            row['facility_link_reasons'] = ['legacy_alias_source_version_unverified']
        else:
            row['reviewed_facility'] = alias


def original_members(raw):
    """Bound compressed input, entry count, expansion ratio and actual bytes.

    Decompress one member at a time; no archive paths are extracted to disk.
    All member metadata is checked before any parse result can be returned.
    """
    if len(raw) > MAX_BYTES:
        raise DartError('response_too_large')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            members = [m for m in entries if m.filename.lower().endswith(('.xml', '.html', '.htm'))]
            if (not members or len(entries) > MAX_PF_ARCHIVE_ENTRIES
                    or sum(m.file_size for m in members) > MAX_PF_ARCHIVE_BYTES):
                raise DartError('invalid_pf_archive')
            if len({m.filename for m in members}) != len(members):
                raise DartError('duplicate_pf_archive_member')
            if any(m.flag_bits & 1 or m.file_size > MAX_PF_DOCUMENT_BYTES
                   or m.file_size > max(1, m.compress_size) * MAX_PF_COMPRESSION_RATIO
                   for m in members):
                raise DartError('invalid_pf_archive')
            total = 0
            for member in members:
                with archive.open(member) as source:
                    content = source.read(MAX_PF_DOCUMENT_BYTES + 1)
                total += len(content)
                if (len(content) != member.file_size or len(content) > MAX_PF_DOCUMENT_BYTES
                        or total > MAX_PF_ARCHIVE_BYTES):
                    raise DartError('invalid_pf_archive')
                yield member.filename, content
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zlib.error) as exc:
        raise DartError('invalid_pf_archive') from exc


def original_batch(receipt, raw, rows, aliases):
    sha = digest_bytes(raw)
    metadata = disclosure_meta(receipt, rows, sha)
    if len(raw) > MAX_BYTES:
        raise DartError('response_too_large')
    observations = []
    if raw.startswith(b'PK'):
        for member, content in original_members(raw):
            observations.extend(parse_member(content, member, metadata))
    elif receipt.startswith('KIND:'):
        observations.extend(parse_member(raw, f'kind_{receipt.split(":")[1]}.htm', metadata))
    else:
        raise DartError('document_unavailable')
    candidates = metadata['document_hash_candidates']
    original_facilities(receipt, observations, aliases,
                        len(candidates) == 1 and candidates[0] == sha)
    return 'original-v3', receipt, sha, metadata, observations


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root', type=Path, default=ROOT)
    cli.add_argument('--cache', type=Path, action='append', default=[])
    cli.add_argument('--site-map', type=Path)
    cli.add_argument('--corp')
    cli.add_argument('--start')
    cli.add_argument('--end')
    cli.add_argument('--pages', type=int, default=3)
    args = cli.parse_args()
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        cli.error('SOURCE_GEO_POSTGRES_DSN is required')
    reviewed = {}
    if args.site_map:
        for row in read_json(args.site_map):
            if not row.get('evidence') or not row.get('official_project_id') or not row.get('source_location'):
                cli.error('site map requires reviewed source location, official ID and evidence')
            identity = row['receipt_no'], row['source_location']
            if identity in reviewed and reviewed[identity] != row:
                cli.error('conflicting reviewed site mappings')
            reviewed[identity] = row
    try:
        manifests = manifest(args.root)
        aliases, _ = research_aliases(args.root)
        batches = []
        if args.corp:
            provider = PfDartProvider()
            for row in provider.receipts(args.corp, args.start or '', args.end or '', args.pages):
                receipt = row['rcept_no']
                batches.append(original_batch(receipt, provider.original(receipt), [row], aliases))
        else:
            batches.extend(retained_batches(args.root))
        for folder in args.cache:
            for path in sorted(folder.iterdir()):
                match = re.fullmatch(r'(doc_|kind_)([0-9]{14})\.(zip|htm)', path.name)
                if not match:
                    continue
                receipt = ('KIND:' if match[1] == 'kind_' else '') + match[2]
                if receipt in manifests:
                    batches.append(original_batch(receipt, path.read_bytes(), manifests[receipt], aliases))
        with psycopg.connect(dsn) as db:
            print(json.dumps(ingest(db, batches, reviewed), sort_keys=True))
    except psycopg.Error as error:
        raise SystemExit(f'PF database operation failed ({error.sqlstate or "connection"})') from None
    except DartError as error:
        raise SystemExit(f'PF source operation failed ({error.code})') from None


if __name__ == '__main__':
    main()
