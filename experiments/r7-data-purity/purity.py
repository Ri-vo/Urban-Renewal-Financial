"""Offline research evidence assessment. Never enables product/legal activation."""
import csv
import hashlib
import json
import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CATALOG_SHA = '0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6'


class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def normalize(value):
    return re.sub(r'\s+', '', value)


def source_text(body, encoding='euc-kr'):
    parser = Text()
    parser.feed(body.decode(encoding))
    return normalize(' '.join(parser.parts))


def load_packet(root=ROOT):
    """Reject source drift before emitting any positive evidence assessment."""
    registry = json.loads((root / 'reviews.json').read_text(encoding='utf-8'))
    if registry.get('schema_version') != 'r7-review-v1' or registry.get('analysis_date') != '2026-11-06':
        raise ValueError('frozen review contract drift')
    manifest = json.loads((root / 'source_manifest.json').read_text(encoding='utf-8'))
    sources = {}
    for entry in manifest:
        file = (root / entry['file']).resolve()
        if not file.is_relative_to(root.resolve()) or entry['id'] in sources:
            raise ValueError('unsafe path or duplicate source')
        if urlparse(entry['url']).hostname not in {'www.eum.go.kr', 'eum.go.kr'}:
            raise ValueError('unapproved source authority')
        body = file.read_bytes()
        if hashlib.sha256(body).hexdigest() != entry['sha256'] or len(body) != entry['bytes'] or entry['status'] != 200:
            raise ValueError('official source hash/status drift')
        sources[entry['id']] = (entry, source_text(body))
    catalog = (root / 'raw/molit.csv').read_bytes()
    if hashlib.sha256(catalog).hexdigest() != CATALOG_SHA:
        raise ValueError('catalog snapshot drift')
    rows = list(csv.DictReader(catalog.decode('cp949').splitlines()))
    if len(rows) != 1566:
        raise ValueError('catalog population drift')
    seen = set()
    for case in registry['cases']:
        if case['id'] in seen:
            raise ValueError('duplicate review')
        seen.add(case['id'])
        entry, text = sources[case['source_id']]
        if case['source_sha256'] != entry['sha256']:
            raise ValueError('review binding drift')
        if not case['source_anchors'] or case['catalog']['snapshot_sha256'] != CATALOG_SHA:
            raise ValueError('missing anchors or catalog binding drift')
        if f"seq={case['notice']['eum_seq']}" not in entry['url']:
            raise ValueError('notice id drift')
        if not all(normalize(token) in text for token in case['source_anchors']):
            raise ValueError('review locator drift')
        line = case['catalog']['physical_csv_line']
        if type(line) is not int or not 2 <= line <= len(rows) + 1 or rows[line - 2] != case['catalog']['raw_fields']:
            raise ValueError('catalog identity/locator drift')
    if seen != {'gaepo', 'yeongtong', 'sajik'} or len({c['jurisdiction'] for c in registry['cases']}) != 3:
        raise ValueError('frozen three-jurisdiction sample drift')
    return registry, sources


def assess(case, source, analysis_date):
    """Assesses only dated documentary identity; spatial/legal remain fail-closed.

    Source-derived checks are required even after a reviewer marked a row reviewed.
    This intentionally has no path for turning user-supplied geometry into verified GIS.
    """
    entry, text = source
    identity_reasons = []
    notice = case['notice']
    if case['identity_review'] != 'dated_identity_verified':
        identity_reasons.append('identity_unverified')
    if case.get('identity_conflict') is not False:
        identity_reasons.append('ambiguous_identity')
    if case['jurisdiction'] != notice['jurisdiction']:
        identity_reasons.append('jurisdiction_mismatch')
    if case['source_sha256'] != entry['sha256'] or not all(normalize(t) in text for t in case['source_anchors']):
        identity_reasons.append('source_binding_mismatch')
    if normalize(case['official_name_anchor']) not in text:
        identity_reasons.append('official_name_mismatch')
    if not normalize(notice['authority_anchor']) in text or not normalize(notice['number_anchor']) in text:
        identity_reasons.append('notice_identity_mismatch')
    if normalize(notice['id']) not in text:
        identity_reasons.append('notice_identity_mismatch')
    try:
        published = date.fromisoformat(notice['published_at'])
        collected = date.fromisoformat(entry['collected_at'][:10])
        if published > collected or collected > analysis_date:
            identity_reasons.append('invalid_source_time')
        if normalize(notice['published_at']) not in text:
            identity_reasons.append('notice_date_mismatch')
    except (ValueError, TypeError):
        identity_reasons.append('invalid_source_time')
    spatial_reasons = ['boundary_parcel_crosswalk_unverified', 'pnu_population_unverified',
                       'crs_unverified', 'area_basis_unverified', 'geometry_rights_unverified']
    if case['spatial']['acquisition'] == 'raster_map_only':
        spatial_reasons.append('raster_not_georeferenced_polygon')
    else:
        spatial_reasons.append('attachment_access_failed')
    if case['spatial'].get('geometry') is not None:
        spatial_reasons.append('unreviewed_geometry_rejected')
    if case['spatial'].get('pnu') is not None:
        spatial_reasons.append('unreviewed_pnu_rejected')
    legal_reasons = ['quantitative_rules_unverified', 'transitional_rules_unverified',
                     'notice_chain_incomplete', 'latest_notice_unverified']
    if notice.get('legal_effective_at') is None:
        legal_reasons.append('effective_date_unverified')
    else:
        legal_reasons.append('unreviewed_effective_date_rejected')
    if notice.get('kind') != 'plan_change_and_topographic_notice':
        legal_reasons.append('notice_kind_mismatch')
    if case.get('rule_jurisdiction', case['jurisdiction']) != case['jurisdiction']:
        legal_reasons.append('cross_jurisdiction_rule_rejected')
    if notice.get('latest_verified') is not True:
        legal_reasons.append('historical_notice_only')
    if case.get('usage_rights') != 'metadata_attribution_only':
        identity_reasons.append('rights_unverified')
    identity_ok = not identity_reasons
    # No current spatial/quantitative truth reviewed in this packet, regardless of flags.
    return {'schema_version': 'r7-purity-v1', 'id': case['id'], 'jurisdiction': case['jurisdiction'],
            'identity_status': 'identity_verified' if identity_ok else 'unverified',
            'identity_scope': 'dated_document_only' if identity_ok else None,
            'identity_reasons': identity_reasons,
            'catalog': {'state': 'limited', 'grade': 'A', 'reason_code': 'catalog_only_snapshot',
                        'as_of': '2026-05-18'},
            'identity': {'state': 'limited' if identity_ok and not identity_reasons else 'blocked',
                         'grade': 'C' if identity_ok and not identity_reasons else 'D',
                         'reason_code': 'manual_dated_identity_only' if identity_ok else 'identity_unverified'},
            'spatial': {'state': 'blocked', 'grade': 'D', 'reason_codes': spatial_reasons},
            'legal': {'state': 'unknown', 'grade': 'C', 'reason_codes': legal_reasons},
            'geometry': None, 'pnu': None, 'legal_area_m2': None, 'bcr_limit': None, 'far_limit': None,
            'legal_verdict': 'needs_expert', 'rule_activation': False,
            'source': {'url': entry['url'], 'sha256': entry['sha256'], 'collected_at': entry['collected_at'],
                       'notice_id': notice['id'], 'published_at': notice['published_at'],
                       'legal_effective_at': None, 'current_as_of': None},
            'usage_restrictions': ['attributed_metadata_research_only', 'no_operational_geometry',
                                   'no_commercial_map_redistribution_approval', 'no_legal_pass'],
            'product_activation': False}


def report(root=ROOT):
    registry, sources = load_packet(root)
    as_of = date.fromisoformat(registry['analysis_date'])
    cases = [assess(c, sources[c['source_id']], as_of) for c in registry['cases']]
    return {'analysis_date': registry['analysis_date'], 'research_disposition': 'CONDITIONAL_CLOSURE',
            'denominator': len(cases), 'jurisdictions': len({c['jurisdiction'] for c in cases}),
            'dated_identity_verified': sum(c['identity_status'] == 'identity_verified' for c in cases),
            'spatial_verified': 0, 'quantitative_legal_verified': 0,
            'product_activation': False, 'cases': cases}


if __name__ == '__main__':
    output = ROOT / 'reports/results.json'
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('R7 offline report written; product activation=false')
