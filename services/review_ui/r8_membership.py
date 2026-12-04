
"""Load versioned R8 verification summaries without loading any source geometries."""
from functools import lru_cache
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re
from urllib.parse import urlsplit

from domain.site_parcel_membership import Evidence, Fact, MembershipService, ParcelSet, Source, valid_pnu

ROOT = Path(__file__).resolve().parents[2]
R8 = ROOT / 'experiments/r8-api-transfer'
PROJECTION = Path(__file__).with_name('data') / 'r8c_membership_provenance.json'
REPORTS = {
    'holdouts.json': '66baf68d2a4bcf37148752344de5ccaab088ed82687f407b544c7a6e64428220',
    'reports/transfer.json': 'ad0f46d599dd71b1f6668b53ba0d1101103f11308718099f18d71cd6d45a67c2',
    'reports/request_manifest.json': 'e72f5b288d243100384d8b4ad435af1a4cd01814efe33a945a4c988b9ce3f641',
    'reports/official_case_resolution.json': '21ed7f960f950485cfb2b86d16d986cf74f2304a3786610c337ac491af3c963d',
    'reports/official_partial_parcel_crosscheck.json': 'e41ff6d9dc7c7b97e935d05f506dd5f635c075aa2ed21baab5ffd72ce1157373',
    'reports/official_resolution_sources.json': '36e45040ac2d53504a2ac2e07241a523547f8d32efee430edfaa80c83357ef06',
}
PROJECTION_SHA = '6fa4ebdf42cada9dd93cc82d95b3f772e0791da6ee84c1be4a0900b301addcdc'
STATUSES = {'success', 'failure', 'blocked', 'untested', 'unavailable'}


def digest(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value) is not None


def checked_json(path, expected_sha):
    with path.open('rb') as stream:
        data = stream.read(4 * 1024 * 1024 + 1)
    if len(data) > 4 * 1024 * 1024 or not digest(expected_sha) or sha256(data).hexdigest() != expected_sha:
        raise ValueError('evidence_hash_mismatch')
    return json.loads(data)


@lru_cache(maxsize=1)
def _retained_approval_index():
    """Project notice lineage with the same catalog edition used by R8 membership."""
    resolution_path = 'reports/official_case_resolution.json'
    source_path = 'reports/official_resolution_sources.json'
    report = checked_json(R8 / resolution_path, REPORTS[resolution_path])
    source = checked_json(R8 / source_path, REPORTS[source_path])
    archived = checked_json(PROJECTION, PROJECTION_SHA)
    if report['closed_measurement_sha256'].get(archived['report']) != archived['report_sha256']:
        raise ValueError('r8_source_lineage_mismatch')
    catalog_edition = archived['catalog_id'].rpartition(':')[0]
    cases = {row['source_row']: row['official_registry'] for row in report['cases']}
    events = {row['event_id']: row for row in source['events'] if row.get('http_status') == 200}
    identities = {}
    for case in report['cases']:
        identity = case['official_registry']
        if identity['identity_state'] != 'verified_source_identity':
            continue
        ordinal = case['source_row']
        official = identity['project_id']
        registry = [events[key] for key in case['source_events'] if key in events
                    and events[key].get('source_row') == ordinal and events[key].get('method') == 'GET']
        refs = [event for event in registry if official in (event.get('url') or '')]
        if not refs:
            # R8 retained the registry list for Guwol. The report records the ID
            # and the exact catalog ordinal established from that list.
            refs = [event for event in registry if event.get('source_kind') == 'R8C_official_page'
                    and urlsplit(event.get('url') or '').hostname == 'renewal.incheon.go.kr']
        if refs:
            entry = refs[0]
            identities[f'{catalog_edition}:{ordinal}'] = dict(
                official_project_id=official, authority=identity['authority'], scope=identity['scope'],
                reference_date=entry['retrieved_at'][:10], source_url=entry['url'],
                source_sha256=entry['sha256'], source_event=entry['event_id'],
                status='verified', edition='r8:membership:' + resolution_path + ':' + REPORTS[resolution_path],
            )
    result = {}
    for row in report['lineage']:
        if row.get('accepted_for_holdout') is False:
            continue
        ordinal = row['source_row']
        identity = cases[ordinal]
        sources = [events[key] for key in row.get('source_events', ())
                   if key in events and events[key]['source_row'] == ordinal]
        refs = [{'source_url': entry.get('url') or entry['endpoint'], 'source_sha256': entry['sha256'],
                 'source_event': entry['event_id'], 'method': entry['method']} for entry in sources]
        first = next((entry for entry in refs if entry['method'] == 'GET'), {})
        result.setdefault(f'{catalog_edition}:{ordinal}', []).append(dict(
            document_id=row.get('notice_id') or row.get('record_id') or row['role'],
            official_project_id=identity.get('project_id'), authority=identity.get('authority'),
            event_type=row['role'], status=row['evidence_state'], relationship='supported',
            reference_date=None, publication_date=row.get('publication_date'), effective_date=row.get('effective_at'),
            source_url=first.get('source_url'), source_sha256=first.get('source_sha256'), source_refs=refs,
            retrieved_at=events.get(first.get('source_event'), {}).get('retrieved_at'),
            edition='r8:membership:reports/official_case_resolution.json:' + REPORTS[resolution_path],
            limitation=row.get('limitation') or row.get('date_resolution') or identity['scope'],
        ))
    return result, identities


def retained_approval_lineage(catalog_id):
    return _retained_approval_index()[0].get(catalog_id, [])


def retained_registry_identity(catalog_id):
    return _retained_approval_index()[1].get(catalog_id)


class FileEvidenceRepository:
    """An immutable snapshot of verified report records and fixture records."""

    def __init__(self, records, sets=(), *, mode='recorded'):
        if mode not in ('recorded', 'synthetic'):
            raise ValueError('invalid_evidence_mode')
        self.mode = mode
        self._records = tuple(records)
        sets = tuple(sets)
        self._sets = {(row.site_id, row.source_version): row for row in sets}
        keys = {(row.site_id, row.pnu, row.source_version) for row in self._records}
        if len(keys) != len(self._records) or len(self._sets) != len(sets):
            raise ValueError('duplicate_evidence')
        if not self._sets.keys() <= {(site, version) for site, _, version in keys}:
            raise ValueError('unknown_parcel_set_reference')
        legacy_pnus = set()
        for row in self._records:
            if (not valid_pnu(row.pnu) or not row.provenance
                    or not all(isinstance(v, str) and 1 <= len(v) <= 160
                               for v in (row.site_id, row.site_name, row.source_version))
                    or type(row.legacy_candidate) is not bool):
                raise ValueError('invalid_evidence_record')
            for fact in (row.pnu_identity, row.reference_overlap, row.official_schedule, row.official_boundary):
                _validate_fact(fact)
            for source in row.provenance:
                if not digest(source.sha256) or not source.version or not source.kind:
                    raise ValueError('invalid_source_provenance')
                if source.url:
                    url = urlsplit(source.url)
                    if url.scheme != 'https' or not url.hostname or url.username or url.password:
                        raise ValueError('invalid_source_url')
            if row.legacy_candidate:
                if row.pnu in legacy_pnus:
                    raise ValueError('ambiguous_legacy_candidate')
                legacy_pnus.add(row.pnu)
        for row in sets:
            _validate_fact(row.assessment)
            if any(not valid_pnu(v) for v in (*row.inferred, *(row.official or ()))):
                raise ValueError('invalid_parcel_set_pnu')

    def evidence(self, *, site_id=None, pnu=None, source_version=None):
        return tuple(row for row in self._records
                     if (site_id is None or row.site_id == site_id)
                     and (pnu is None or row.pnu == pnu)
                     and (source_version is None or row.source_version == source_version))

    def parcel_set(self, site_id, source_version):
        return self._sets.get((site_id, source_version))

    @classmethod
    def synthetic(cls, path, expected_sha):
        payload = checked_json(path, expected_sha)
        if payload['schema_version'] != 'atlas-membership-fixture-v1':
            raise ValueError('invalid_fixture_schema')
        records = []
        for row in payload['relationships']:
            row = dict(row)
            for key in ('pnu_identity', 'reference_overlap', 'official_schedule', 'official_boundary'):
                row[key] = Fact(**row[key])
            row['provenance'] = tuple(Source(**source) for source in row['provenance'])
            records.append(Evidence(**row))
        sets = []
        for row in payload['parcel_sets']:
            sets.append(ParcelSet(**{**row, 'assessment': Fact(**row['assessment']),
                                     'inferred': tuple(row['inferred']),
                                     'official': tuple(row['official']) if row['official'] is not None else None}))
        return cls(records, sets, mode='synthetic')


def _validate_fact(fact):
    if fact.status not in STATUSES or not isinstance(fact.reason, str) or not fact.reason:
        raise ValueError('invalid_verification_status')


def _availability(outcome):
    if outcome in ('blocked', 'untested'):
        return outcome
    if outcome in ('transport_error', 'network_error', 'missing_key', 'unavailable', 'not_configured'):
        return 'unavailable'
    return 'failure'


def _overlap(items, *, truncated=False):
    if any(item['valid'] is True and item['relation'] == 'positive_area'
           and isfinite(item['intersection_area_m2']) and item['intersection_area_m2'] > 0 for item in items):
        return Fact('success', 'positive_area_reference_intersection')
    if items and not truncated and all(item['valid'] is True and item['relation'] in ('disjoint', 'touch_only')
                                       and item['intersection_area_m2'] == 0 for item in items):
        return Fact('failure', 'no_positive_area_reference_intersection')
    return Fact('blocked', 'reference_intersection_incomplete')


def _archive_fact(item):
    return Fact(item['state'], item['reason'])


def _recorded_repository(root, projection, loader=checked_json):
    reports = {key: loader(root / key, digest) for key, digest in REPORTS.items()}
    holdouts = reports['holdouts.json']
    transfer = reports['reports/transfer.json']
    requests = reports['reports/request_manifest.json']
    partial = reports['reports/official_partial_parcel_crosscheck.json']
    resolution = reports['reports/official_case_resolution.json']
    events = reports['reports/official_resolution_sources.json']
    archived = loader(projection, PROJECTION_SHA)
    holdout_hash = REPORTS['holdouts.json']
    if (transfer['protocol'] != holdouts['protocol'] or transfer['holdouts_sha256'] != holdout_hash
            or requests['holdouts_sha256'] != holdout_hash
            or resolution['closed_measurement_sha256'][archived['report']] != archived['report_sha256']):
        raise ValueError('r8_source_lineage_mismatch')
    archive = Source('r8_c_coverage_matrix', archived['report_sha256'], archived['commit'])
    catalog_prefix = archived['catalog_id'].rsplit(':', 1)[0]
    holdout_rows = {item['id']: item for item in holdouts['cases']}
    cases, sets = [], []
    for result in transfer['cases']:
        case_id = result['case_id']
        case = holdout_rows[case_id]
        request = requests['cases'][case_id]
        if case['pnu'] != result['pnu']:
            raise ValueError('r8_pnu_mismatch')
        legacy = case_id == 'gocheok-control'
        site = 'seoul:OA-22856:1081' if legacy else f"{catalog_prefix}:{case['catalog_row']}"
        version = {'gocheok-control': 'guro:2021-793', 'daeheung2': 'daejeon:2019-150',
                   'namcheon2': 'suyeong:2020-white-paper'}[case_id]
        claims = result['claims']
        parcel = claims['cadastral_geometry']
        identity = Fact('success', 'exact_pnu_and_valid_geometry_in_recorded_capture') if (
            request['parcel']['outcome'] == 'success' and parcel['matched'] is True
            and parcel['exact_matches'] == parcel['returned'] == 1 and parcel['valid'] is True
        ) else Fact(_availability(request['parcel']['outcome']), parcel['reason'] or 'invalid_parcel_evidence')
        intersection = claims['inferred_intersection']
        reference = _overlap(intersection['features'], truncated=intersection['truncated']) if (
            intersection['state'] == 'computed' and request['city']['outcome'] == 'success'
        ) else Fact(_availability(request['city']['outcome']), intersection['reason'] or 'no_reference_observation')
        provenance = (
            Source('r8_a_transfer_summary', REPORTS['reports/transfer.json'], holdouts['protocol'], case['identity_url']),
            Source('r8_a_request_manifest', REPORTS['reports/request_manifest.json'], holdouts['protocol']),
            *(Source(f"recorded_{kind}_response", request[kind]['response_sha256'], request[kind]['retrieved_at'],
                     request[kind]['endpoint'])
              for kind in ('parcel', 'city') if request[kind].get('response_sha256')),
        )
        cases.append(Evidence(site, case['name'], case['pnu'], version, identity, reference,
                              Fact('untested', 'official_parcel_schedule_not_reviewed'),
                              _archive_fact(claims['official_boundary']), provenance, legacy_candidate=legacy))
        sets.append(ParcelSet(site, version, _archive_fact(claims['complete_pnu_membership'])))

    guwol = next(item for item in resolution['cases'] if item['source_row'] == archived['source_row'])
    version = partial['notice_version']
    lineage = [resolution['lineage'][index] for index in guwol['lineage_node_indices']]
    source = next(item for item in events['events'] if item.get('sha256') == partial['source_schedule_sha256'])
    if (partial['source_row'] != guwol['source_row']
            or guwol['official_registry']['project_id'] != archived['official_registry_id']
            or source['source_row'] != guwol['source_row'] or source['http_status'] != 200
            or len(lineage) != 1 or lineage[0]['notice_id'] != version
            or len(partial['records']) != partial['expected_residential_rows']
            or partial['whole_site_complete'] is not None):
        raise ValueError('r8_partial_schedule_lineage_mismatch')
    site = archived['catalog_id']
    provenance = (
        archive,
        Source('r8_partial_crosscheck', REPORTS['reports/official_partial_parcel_crosscheck.json'], version),
        Source('recorded_partial_schedule', source['sha256'], version, source['endpoint']),
        Source('recorded_reference_response', partial['geometry_source_request']['response_sha256'],
               partial['geometry_source_request']['retrieved_at'], partial['geometry_source_request']['endpoint']),
    )
    for row in partial['records']:
        identity = (Fact('success', 'exact_address_to_pnu_and_valid_geometry_in_recorded_capture')
                    if row['returned_address_matches'] == 1 and row['geometry_valid'] is True
                    else Fact('failure', 'recorded_parcel_match_failed'))
        cases.append(Evidence(
            site, guwol['name'], row['pnu'], version, identity, _overlap(row['intersection']),
            Fact('success', 'listed_in_official_residential_table_only'),
            _archive_fact(archived['official_boundary']), provenance, schedule_version=version,
        ))
    sets.append(ParcelSet(site, version, _archive_fact(archived['complete_pnu'])))
    return FileEvidenceRepository(cases, sets)


@lru_cache(maxsize=1)
def _file_membership():
    try:
        return MembershipService(_recorded_repository(R8, PROJECTION))
    except OSError:
        return MembershipService(None, 'unavailable')
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, StopIteration):
        return MembershipService(None, 'invalid')


def recorded_membership():
    from .source_geo_postgres import connection, database_mode
    from .evidence_packets import packet_batch
    if not database_mode():
        return _file_membership()
    identities = [('r8:membership:' + name, expected) for name, expected in REPORTS.items()]
    identities.append(('r8:membership:projection', PROJECTION_SHA))
    with connection() as db:
        try:
            documents = packet_batch(db, identities)
            def load(path, expected):
                name = 'projection' if path == PROJECTION else path.relative_to(R8).as_posix()
                return documents['r8:membership:' + name, expected]
            return MembershipService(_recorded_repository(R8, PROJECTION, loader=load))
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, StopIteration):
            from .atlas_parcels import InventoryUnavailable
            raise InventoryUnavailable('source_geo_evidence_mismatch') from None
