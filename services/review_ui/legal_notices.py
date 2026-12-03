"""Reviewed historical notice observations for the Recorded Gocheok 4 Site."""
from pathlib import Path
from hashlib import sha256
import json
import logging

from services.data_adapter.service import digest, read_json
from .legal_history import gocheok_history
from .atlas_parcels import InventoryUnavailable
from .source_geo_postgres import database_mode


ROOT = Path(__file__).resolve().parents[2]
AUTHORITY = '서울특별시 구로구'
GAZETTE = 'https://www.guro.go.kr/www/selectBbsNttView.do?bbsNo=667&key=1795&nttNo='
NOTICE_2025_SHA256 = '2396e2b0d5bdf58442096a6dfa5c516b1a2188b890783b3358e31ee047500b8a'
RESTRICTED = ('denied', 'revoked', 'expired', 'restricted')
LOGGER = logging.getLogger(__name__)


def retained_approval_history(official_id, relationships):
    """Read dated observations from the pinned administrative context."""
    official_ids = ({official_id} if official_id else set())
    official_ids.update(identifier['value'] for row in relationships
                        if row['status'] in ('verified', 'supported')
                        for identifier in row.get('official_identifiers') or ()
                        if identifier['authority'] == 'r8:official_registry')
    if len(official_ids) != 1:
        return []
    from .legal_packets import HASHES
    path = 'services/review_ui/data/administrative_context.json'
    data = (ROOT / path).read_bytes()
    edition = HASHES[path]
    if sha256(data).hexdigest() != edition:
        raise ValueError('administrative_context_edition_mismatch')
    official, = official_ids
    rows = []
    for site in json.loads(data)['sites'].values():
        if site['official_project_id'] != official:
            continue
        for item in site.get('amendments', []):
            rows.append(dict(document_id=item['id'], official_project_id=official,
                             event_type=item['event'], reference_date=item['reference_date'],
                             publication_date=None, source_url=item['source_uri'], source_sha256=item['sha256'],
                             edition='review:administrative_context:' + edition,
                             status='observed_metadata', limitation=site['anchor_scope']))
        for item in site['notice_evidence']:
            rows.append(dict(document_id=site['notice_id'], official_project_id=official,
                             event_type=None, reference_date=item.get('reference_date'),
                             publication_date=item.get('publication_date'), source_url=item['source_uri'],
                             source_sha256=item['sha256'], edition='review:administrative_context:' + edition,
                             status='observed_notice_reference', limitation=site['anchor_scope']))
    return rows


def _diagnose(error, stage):
    code = str(error) if isinstance(error, InventoryUnavailable) else ''
    category = ('missing' if code == 'source_geo_evidence_missing' else
                'unavailable' if code in ('source_geo_unavailable', 'source_geo_unconfigured') else 'integrity')
    LOGGER.warning('legal evidence %s: %s', stage, category)


def attach_legal_notices(source):
    """Add Review-only evidence with a backlink to the original B1 snapshot."""
    source.pop('legal_notice_evidence', None)
    if (source['mode'] != 'recorded'
            or source['state'] not in ('ready', 'partial', 'missing_fields')
            or 'stale' in source['freshness'].values()
            or source.get('usage_rights') in RESTRICTED):
        return source
    rows = [row for row in source['records'] or [] if row['site_id'] == 'seoul:OA-22856:1081']
    if len(rows) != 1 or rows[0].get('usage_rights') in RESTRICTED:
        return source
    row = rows[0]
    try:
        payload = _reviewed_notices(row)
    except (OSError, ValueError, KeyError, TypeError, StopIteration, InventoryUnavailable) as error:
        _diagnose(error, 'notices')
        # A missing or inconsistent evidence packet must leave catalog selection usable.
        return source
    if payload is not None:
        bind_notice_evidence(source, row, payload)
    return source


def bind_notice_evidence(source, row, payload):
    evidence = dict(payload, site_id=row['site_id'], site_version=row['version'],
                    source_version=source['source_version'], source_snapshot=source['snapshot_id'])
    source['legal_notice_evidence'] = dict(evidence, version=digest(evidence))


def _reviewed_notices(row):
    if database_mode():
        from .legal_packets import HASHES, database_documents
        base_names = [name for name in HASHES if name.startswith('services/review_ui/data/')]
        documents = database_documents(base_names)
        def reader(path):
            name = Path(path).relative_to(ROOT).as_posix()
            if name not in documents:
                documents.update(database_documents([key for key in HASHES if key not in documents]))
            return documents[name]
    else:
        reader = read_json
    return reviewed_notices(row, reader=reader)


def reviewed_notices(row, *, reader, captures=None):
    context = reader(ROOT / 'services/review_ui/data/administrative_context.json')
    reviewed = context['sites']['gocheok4']
    catalog = row['fields']['source_code']
    anchor = next(item for item in reviewed['identity_evidence'] if item.get('source_id') == '1081')
    catalog_evidence = catalog['evidence']
    if (reviewed['official_project_id'] != '530900000056X73'
            or str(catalog['value']) != anchor['source_id']
            or catalog_evidence['source_id'] != 'OA-22856'
            or catalog_evidence['response_sha256'] != anchor['sha256']
            or catalog_evidence['reference_date'] != anchor['reference_date']
            or catalog_evidence.get('usage_rights') in RESTRICTED):
        return None

    approved = reader(ROOT / 'services/review_ui/data/gocheok4_approved_plan_20250814.json')
    prior = next(item for item in reviewed['amendments'] if item['id'] == '2022-121')
    document = next(item for item in reviewed['notice_evidence']
                    if item.get('evidence_id') == 'guro_gazette_attachment_2')
    change = reader(ROOT / 'services/review_ui/data/approval_2026_metadata.json')
    change_ref = next(item for item in reviewed['amendments'] if item['id'] == '도시개발과-8442')
    if (not prior['anchors']['2022-121'] or not prior['anchors']['2025-134']
            or approved['source_sha256'] != document['sha256'] or document['sha256'] != NOTICE_2025_SHA256
            or approved['reference_date'] != document['reference_date']
            or approved['notice_number'] != reviewed['notice_id']
            or approved['status'] != 'observed' or 4 not in approved['source_pages']
            or change['document_no'] != change_ref['id']
            or change['produced_date'].replace('.', '-') != change_ref['reference_date']
            or change['source_sha256'] != change_ref['sha256']
            or change['source_url'] != change_ref['source_uri']):
        return None

    evidence = {
        'official_project_id': reviewed['official_project_id'],
        'notices': [
            {
                'authority': AUTHORITY, 'number': '구로구 고시 제2022-121호',
                'publication_date': prior['reference_date'],
                'gazette_number': 2160, 'official_url': GAZETTE + '139576',
                'pdf_page': 33, 'section': '6',
                'sha256': '3945aaf6ce12463c4b26116f0ca7d7e615f8df2d5d310150f0542e71d99280ce',
                'observations': {
                    'site_area_m2': '33672.80',
                    'building_footprint_m2': '6758.6927',
                    'gross_floor_area_m2': '147239.5269',
                    'building_coverage_ratio_pct': '20.07',
                    'floor_area_ratio_pct': '269.80',
                },
            },
            {
                'authority': AUTHORITY, 'number': approved['notice_number'],
                'publication_date': approved['reference_date'],
                'gazette_number': approved['gazette_number'], 'official_url': GAZETTE + '222799',
                'pdf_page': 4, 'section': '6', 'sha256': approved['source_sha256'],
                'cites_prior_amendment': '2022-121',
                'observations': {key: approved['site'][key] for key in (
                    'site_area_m2', 'building_footprint_m2', 'gross_floor_area_m2',
                    'building_coverage_ratio_pct', 'floor_area_ratio_pct',
                )},
            },
        ],
        'change_record': {
            'authority': change['institution'], 'number': change['document_no'],
            'record_date': change_ref['reference_date'], 'official_url': change['source_url'],
            'metadata_sha256': change['source_sha256'],
            'document_access': 'contents_unavailable',
            'change_details': None, 'effective_date': None, 'current_disclosure_status': None,
        },
    }
    first = {
        'authority': AUTHORITY, 'number': '구로구 고시 제2018-257호',
        'publication_date': '2018-12-20', 'gazette_number': 1962, 'official_url': GAZETTE + '42440',
        'pdf_page': 20, 'section': '7',
        'sha256': 'cb0bd49a8a180645c20057c433116e937f7d72110da27cc67ede5a0fed2ff7a8',
        'observations': {
            'site_area_m2': '33672.8', 'building_footprint_m2': '6596.28',
            'gross_floor_area_m2': '145196.73', 'building_coverage_ratio_pct': '19.59',
            'floor_area_ratio_pct': '269.80',
        },
    }
    try:
        evidence['history'] = gocheok_history(row['site_id'], [first, *evidence['notices']], change, reader=reader, captures=captures)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, InventoryUnavailable) as error:
        _diagnose(error, 'history')
        # Extended observations can fail independently of the legacy two notices.
        pass
    return evidence
