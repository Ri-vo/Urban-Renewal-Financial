"""Bounded #426 legal references for #410; not a legal applicability engine."""
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from math import log
from pathlib import Path
from urllib.parse import urlsplit
import json
import importlib
import re
import unicodedata
import xml.etree.ElementTree as ET

from domain.finance.construction_benchmarks import normalize_project_scope
from services.review_ui.project_regulatory import regulatory_binding
from services.review_ui.source_geo_postgres import connection, database_mode
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.evidence_packets import packet
from services.review_ui.project_regulatory import checked_regulatory_evidence

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / 'experiments/r8-legal-api/fixtures/real_site_legal_sources.json'
FIXTURE_SHA = 'c962409675e43997204fe8cdec9c709b486cfb123c7595a695466beae18a17fd'
# Only separately reviewed and redistribution-authorized packets belong here.
# (law_id, version_id, effective_date) -> (relative_path, approved SHA256)
# Includes reviewed municipal text packets; raw originals stay separately retained.
APPROVED_FULL_PACKETS = {}
# P0 scope is an allowlist, not an assertion that a source is current or acquired.
# Prior full capture = R8 source_ledger.json, not accessible full text.
P0 = {
    'L01': ('국토의 계획 및 이용에 관한 법률', '009294', 'eflaw', True),
    'L02': ('국토의 계획 및 이용에 관한 법률 시행령', '009419', 'eflaw', True),
    'L03': ('국토의 계획 및 이용에 관한 법률 시행규칙', '009469', 'eflaw', True),
    'L04': ('도시 및 주거환경정비법', '009410', 'eflaw', True),
    'L05': ('도시 및 주거환경정비법 시행령', '009521', 'eflaw', True),
    'L06': ('도시 및 주거환경정비법 시행규칙', '009524', 'eflaw', True),
    'L07': ('건축법', '001823', 'eflaw', True),
    'L08': ('건축법 시행령', '002118', 'eflaw', True),
    'L09': ('건축법 시행규칙', None, 'eflaw', False),
    'L10': ('주택법', None, 'eflaw', False),
    'L11': ('주택법 시행령', None, 'eflaw', False),
    'L12': ('주택법 시행규칙', None, 'eflaw', False),
    'L13': ('정비사업의 임대주택 및 주택규모별 건설비율', None, 'admrul', False),
    'L14': ('서울특별시 도시계획 조례', '2000719', 'ordin', True),
    'L15': ('서울특별시 도시 및 주거환경정비 조례', None, 'ordin', False),
    'L16': ('서울특별시 도시·주거환경정비기본계획', None, 'plan', False),
    'L17': ('재개발사업의 임대주택 및 주택규모별 건설비율', None, 'seoul_notice', False),
}
IDS = {v[1]: k for k, v in P0.items() if v[1]}
# Direct locators only for reviewed known references; otherwise bounded lexical lookup.
TOPICS = {
    'development_scale': ({'L01': ('77','78'), 'L02': ('84','85'), 'L03': (),
                           'L04': ('16','17'), 'L05': (), 'L06': (), 'L07': ('55','56'),
                           'L08': ('119',), 'L09': (), 'L14': ('44','48'), 'L15': (), 'L16': ()},
                          '건폐율 용적률 정비계획 대지면적'),
    'housing_mix': ({'L04': ('10',), 'L05': (), 'L06': (), 'L10': (), 'L11': (),
                     'L12': (), 'L13': (), 'L15': (), 'L16': (), 'L17': ()},
                    '임대주택 주택규모별 건설비율 공급계획'),
    'far_relaxation': ({'L01': ('78',), 'L02': ('85',), 'L04': ('54',), 'L05': (),
                        'L14': ('47','48'), 'L15': (), 'L16': ()},
                       '용적률 완화 특례 국민주택규모'),
    'area_definition': ({'L04': ('16',), 'L06': (), 'L07': (), 'L08': ('119',), 'L09': (),
                         'L15': (), 'L16': ()}, '면적 산정 대지면적 연면적 용적률 산입'),
}
OFFICIAL = {
    'L13': 'https://www.law.go.kr/LSW/admRulLsInfoP.do?admRulSeq=2100000235448',
    'L16': 'https://news.seoul.go.kr/citybuild/archives/525547',
}
# R8 ledger / real-site captures: known version intervals remain unverified.
# Legacy SQL ingestion stores only planning decree and municipal excerpt articles.
DB_VERSIONS = {
    ('L02','288857'): ('planning_decree_a_body','2026-09-18','c59bed75dc2c76674f5d61b50e3187eace1b74449b4c6013badbeb12be46e59e','e33c04b895657d9553bf3e109cc260279d64d7fe158b334e8e5bb60d7f82020c'),
    ('L14','2149501'): ('seoul_a_body','2026-07-13','218c826837e6e9713c619cea6378d59be09c14c5867f5ffdfeeb131e15005297','df7438251d39e5d774a636a49f815d2bfaa3394f289652f2bc72a0bb47c5fc97'),
}
REASONS = ['version_interval_unverified', 'project_scope_exceptions_transitions_unreviewed',
           'supplements_tables_attachments_not_verified', 'reference_only_not_legal_threshold']


def _source_url(target, version):
    if target == 'admrul':
        return 'https://www.law.go.kr/LSW/admRulLsInfoP.do?admRulSeq=' + version
    if target == 'ordin':
        return 'https://www.law.go.kr/LSW/ordinInfoP.do?gubun=KLAW&ordinSeq=' + version
    return 'https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=' + version


def _text(node):
    # Keep the original subtree separately; repeated paragraphs are never flattened into a dict.
    return '\n'.join(e.text.strip() for e in node.iter()
                     if e.tag in ('조문내용','항내용','호내용','목내용','조내용','조문제목','조제목')
                     and e.text and e.text.strip())


def _article(xml):
    node = ET.fromstring(xml)
    if node.tag not in ('조문단위', '조') or node.findtext('조문여부') not in ('Y','조문'):
        raise ValueError('not_article')
    # Ordinance XML uses a six-digit key; the displayed header preserves branch number.
    body = node.findtext('조문내용') or node.findtext('조내용') or ''
    match = re.match(r'\s*제\s*(\d+)\s*조(?:의\s*(\d+))?', body)
    if not match:
        raise ValueError('article_locator_unresolved')
    number, branch = match.groups()
    if node.tag == '조문단위':
        if str(int(node.findtext('조문번호'))) != str(int(number)):
            raise ValueError('article_locator_mismatch')
        declared = node.findtext('조문가지번호')
        if (str(int(declared)) if declared and int(declared) else None) != branch:
            raise ValueError('article_branch_mismatch')
    return number + ('의' + branch if branch else ''), _text(node), node.findtext('조문시행일자')


def _row(law, version, effective, xml, raw_hash, retrieved, storage_hash, origin,
         promulgation=None, amendment=None, document_id=None, coverage='selected_provisions_only'):
    article, text, article_date = _article(xml)
    day = date.fromisoformat(effective)
    provision_day = date.fromisoformat(article_date[:4]+'-'+article_date[4:6]+'-'+article_date[6:]) if article_date else day
    if not re.fullmatch(r'[0-9a-f]{64}', raw_hash or '') or not re.fullmatch(r'[0-9a-f]{64}', storage_hash or ''):
        raise ValueError('source_digest_missing')
    if not re.fullmatch(r'\d+', version):
        raise ValueError('source_version_invalid')
    title, identifier, target, _ = P0[law]
    return dict(law_id=law, document_id=document_id or identifier, title=title, version_id=version,
                jurisdiction='서울특별시' if target=='ordin' else '대한민국',
                source_kind=('municipal_ordinance_reference' if target=='ordin' else
                             'administrative_rule_reference' if target=='admrul' else 'general_statutory_reference'),
                effective_date=day.isoformat(), article_effective_date=provision_day.isoformat(),
                promulgation_date=promulgation, amendment_id=amendment,
                article_id=article, locator='제'+article.replace('의','조의')+('조' if '의' not in article else ''),
                text=text, text_xml=xml, source_url=_source_url(target, version),
                raw_response_sha256=raw_hash, retained_sha256=storage_hash,
                article_xml_sha256=sha256(xml.encode('utf8')).hexdigest(), retrieved_at=retrieved,
                origin=origin, coverage=coverage, status='reference_only',
                current_legal_threshold=None, activation_enabled=False)


def _fixture_rows():
    raw = FIXTURE.read_bytes()
    if sha256(raw).hexdigest() != FIXTURE_SHA:
        raise ValueError('r8_fixture_digest_mismatch')
    rows = []
    for source in json.loads(raw):
        law = IDS.get(source['document_id'])
        if not law or source['title'] != P0[law][0] or source['verification_status'] != 'source_normalized':
            raise ValueError('r8_fixture_identity_mismatch')
        if source['jurisdiction'] != ('서울특별시' if P0[law][2]=='ordin' else '대한민국'):
            raise ValueError('r8_fixture_jurisdiction_mismatch')
        for p in source['provisions']:
            try:
                rows.append(_row(law, source['version_request']['MST'], source['effective_date'],
                                 p['text_xml'], source['raw_sha256'], source['retrieved_at'], FIXTURE_SHA,
                                 'r8_retained_fixture', source['promulgation_date'], source['amendment_id']))
            except ValueError:
                # A title-only or malformed locator cannot be returned as a cited provision.
                continue
    return rows


def _xml_rows():
    # Reuse the same R8 normalizer as the existing SQL ingestion for retained XML.
    rows = []
    for (law,version),(capture,effective,digest,raw_hash) in DB_VERSIONS.items():
        path = FIXTURE.parent / (capture+'.xml')
        blob = path.read_bytes()
        provenance = json.loads(path.with_suffix('.provenance.json').read_bytes())
        if (sha256(blob).hexdigest()!=digest or provenance['excerpt_sha256']!=digest
                or provenance['raw_response_sha256']!=raw_hash
                or provenance['capture_id']!=capture):
            raise ValueError('r8_xml_digest_mismatch')
        spec = provenance['source_reference']
        if spec.get('MST')!=version or spec.get('target')!=P0[law][2]:
            raise ValueError('r8_xml_version_mismatch')
        api = importlib.import_module('experiments.r8-legal-api.legal_api')
        source = api.normalize(blob,dict(target=spec['target'],operation='body',provider='A',
            endpoint='https://www.law.go.kr/DRF/lawService.do',params=spec,outcome='success',
            saved_sha256=digest,response_sha256=raw_hash,retrieved_at=provenance['retrieved_at']),
            '서울특별시' if spec['target']=='ordin' else '대한민국')
        if (source['verification_status']!='source_normalized' or source['document_id']!=P0[law][1]
                or source['title']!=P0[law][0] or source['effective_date']!=effective):
            raise ValueError('r8_xml_identity_mismatch')
        for p in source['provisions']:
            rows.append(_row(law,version,effective,p['text_xml'],raw_hash,source['retrieved_at'],
                digest,'r8_retained_xml',source['promulgation_date'],source['amendment_id']))
    return rows


def _db_rows(laws, reference_date):
    ids = [P0[k][1] for k in laws if P0[k][1]]
    if not ids:
        return []
    with connection() as db:
        records = db.execute("""SELECT a.document_id,a.version_id,a.effective_date,a.body_xml,
                     a.attributes,s.source_id,s.sha256,s.metadata,s.acquired_at
                 FROM evidence.legal_articles a JOIN evidence.source_snapshots s USING(snapshot_id)
                 WHERE a.document_id=ANY(%s) AND a.effective_date<=%s AND s.status='observed'
                 AND s.source_id LIKE 'law:%%'
                 ORDER BY a.document_id,a.version_id,a.article_id""", (ids,reference_date)).fetchall()
    rows = []
    for doc, version, effective, xml, attrs, source_id, digest, meta, acquired in records:
        law = IDS[doc]
        pinned = DB_VERSIONS.get((law,version))
        spec = meta.get('source_reference') or {}
        if (not pinned or source_id != 'law:'+pinned[0] or effective.isoformat()!=pinned[1]
                or digest!=pinned[2] or meta.get('raw_response_sha256')!=pinned[3]
                or meta.get('capture_id')!=pinned[0] or spec.get('MST')!=version
                or spec.get('target')!=P0[law][2] or meta.get('excerpt_sha256')!=digest
                or attrs.get('raw_response_sha256')!=meta.get('raw_response_sha256')
                or not str(meta.get('coverage','')).startswith('selected provisions only')):
            continue
        try:
            rows.append(_row(law,version,effective.isoformat(),xml,meta['raw_response_sha256'],
                             meta.get('retrieved_at'),digest,'r8_source_geo_excerpt'))
        except (ValueError, ET.ParseError, TypeError):
            continue
    return rows


def _municipal_rows(law, version, effective, source, digest):
    """Consume reviewed PDF/HWP text with native page/paragraph locators, not fake XML."""
    target = P0[law][2]
    url = urlsplit(source['source_url'])
    host = url.hostname or ''
    fmt = source['format']
    if (source.get('contract_version') != 'ax-legal-municipal-text-1'
            or source.get('law_id') != law or source.get('document_type') != target
            or source.get('jurisdiction') != '서울특별시'
            or source.get('version_id') != version or source.get('effective_date') != effective
            or not source.get('document_id') or not source.get('title') or not source.get('retrieved_at')
            or url.scheme != 'https' or not (host == 'seoul.go.kr' or host.endswith('.seoul.go.kr'))
            or fmt not in ('pdf', 'hwp')
            or not re.fullmatch(r'[0-9a-f]{64}', source.get('raw_sha256', ''))):
        raise ValueError('municipal_packet_identity_mismatch')
    unit = 'page' if fmt == 'pdf' else 'paragraph'
    rows = []
    seen = set()
    for segment in source['segments']:
        index, text = segment['index'], segment['text']
        if type(index) is not int or index < 1 or index in seen or not isinstance(text, str):
            raise ValueError('municipal_segment_invalid')
        seen.add(index)
        if not text.strip():
            continue
        rows.append(dict(law_id=law, document_id=source['document_id'], title=source['title'],
            version_id=version, jurisdiction='서울특별시', source_kind='municipal_'+target+'_reference',
            effective_date=effective, article_effective_date=effective,
            promulgation_date=source.get('promulgation_date'), amendment_id=source.get('amendment_id'),
            article_id=f'{unit}:{index}', locator=f'{fmt.upper()} {unit} {index}',
            text=text, text_xml=None, source_url=source['source_url'],
            raw_response_sha256=source['raw_sha256'], retained_sha256=digest,
            article_xml_sha256=None, text_sha256=sha256(text.encode('utf8')).hexdigest(),
            retrieved_at=source['retrieved_at'], origin='approved_municipal_text_packet',
            coverage='document_text_extract', status='reference_only',
            current_legal_threshold=None, activation_enabled=False))
    if not rows:
        raise ValueError('empty_municipal_text_packet')
    metadata = dict(law_id=law, version_id=version, effective_date=effective,
        promulgation_date=source.get('promulgation_date'), document_id=source['document_id'],
        retrieved_at=source['retrieved_at'], source_url=source['source_url'],
        raw_response_sha256=source['raw_sha256'], retained_sha256=digest,
        coverage='document_text_extract', segments_total=len(seen), segments_with_text=len(rows),
        supplements_status='not_verified', tables_status='not_verified', attachments_status='not_verified')
    return rows, metadata


def _full_rows(laws, reference_date):
    """Read only approved immutable R8 packets via the existing L5 evidence contract."""
    rows, metadata, failures = [], [], []
    for (law,version,effective),(path,digest) in sorted(APPROVED_FULL_PACKETS.items()):
        if law not in laws or effective > reference_date:
            continue
        try:
            with connection() as db:
                source = packet(db, ('law:p0:'+law+':'+version,digest))
            title, identifier, target, _ = P0[law]
            if target in ('plan', 'seoul_notice'):
                captured, info = _municipal_rows(law, version, effective, source, digest)
                rows.extend(captured)
                metadata.append(info)
                continue
            if (source.get('contract_version')!='r8-b-source-v1'
                    or source.get('title')!=title or (identifier and source.get('document_id')!=identifier)
                    or not source.get('document_id')
                    or source.get('jurisdiction')!=('서울특별시' if target=='ordin' else '대한민국')
                    or source.get('effective_date')!=effective
                    or source.get('version_request',{}).get('MST',source.get('version_request',{}).get('ID'))!=version
                    or source.get('verification_status')!='source_normalized'
                    or source.get('coverage')!='full_body_capture'
                    or source.get('source_reference',{}).get('target')!=target
                    or source.get('current_legal_threshold') is not None
                    or source.get('activation_enabled') is not False):
                raise ValueError('full_packet_identity_mismatch')
            captured = []
            for p in source['provisions']:
                if p.get('kind') not in ('Y','조문'):
                    continue
                captured.append(_row(law,version,effective,p['text_xml'],source['raw_sha256'],
                    source['retrieved_at'],digest,'r8_approved_full_packet',
                    source['promulgation_date'],source['amendment_id'],
                    document_id=source['document_id'],coverage='full_body_capture'))
            if not captured:
                raise ValueError('empty_full_packet')
            rows.extend(captured)
            metadata.append(dict(law_id=law,version_id=version,effective_date=effective,
                promulgation_date=source['promulgation_date'],document_id=source['document_id'],
                retrieved_at=source['retrieved_at'],source_url=_source_url(target,version),
                raw_response_sha256=source['raw_sha256'],retained_sha256=digest,
                supplements_status='nodes_retained' if source.get('supplements_xml') else 'none_observed',
                tables_status='nodes_retained' if source.get('tables_xml') else 'none_observed',
                attachments_status='not_verified'))
        except (InventoryUnavailable,OSError,ValueError,ET.ParseError,TypeError,KeyError):
            failures.append(dict(law_id=law,version_id=version,reason='approved_packet_unavailable_or_invalid'))
    return rows,metadata,failures


def _bigrams(text):
    normalized = ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())
    return Counter(normalized[i:i+2] for i in range(len(normalized)-1))


def _fallback(rows, query, limit=3):
    if not rows:
        return []
    vectors = [_bigrams(row['text']) for row in rows]
    avg = sum(map(lambda v: sum(v.values()), vectors))/len(vectors) or 1
    terms = _bigrams(query)
    df = Counter(term for vector in vectors for term in vector)
    scores = []
    for row, vector in zip(rows,vectors):
        size = sum(vector.values())
        score = sum(log(1+(len(rows)-df[t]+.5)/(df[t]+.5)) * vector[t]*2.2 /
                    (vector[t]+1.2*(.25+.75*size/avg)) for t in terms if vector[t])
        if score > 0:
            scores.append((score,row))
    return [row for _,row in sorted(scores,key=lambda pair:(-pair[0],pair[1]['article_id']))[:limit]]


def _manifest(rows, full_metadata=()):
    result = []
    for law,(title,doc,target,prior) in P0.items():
        found = [row for row in rows if row['law_id']==law]
        full = [item for item in full_metadata if item['law_id']==law]
        result.append(dict(law_id=law,title=title,document_id=doc,document_type=target,
                           jurisdiction='서울특별시' if target in ('ordin','plan','seoul_notice') else '대한민국',
                           prior_full_capture_reported=prior,full_text_status=(
                               'retained_text_extract' if any(m.get('coverage')=='document_text_extract' for m in full)
                               else 'retained_body' if full else 'not_available'),
                           full_versions=full,
                           excerpt_status='retained_partial' if any(row['coverage']=='selected_provisions_only' for row in found) else 'not_available',
                           versions=sorted({(row['version_id'],row['effective_date']) for row in found}),
                           supplements_status='see_full_versions' if full else 'not_available',
                           tables_status='see_full_versions' if full else 'not_available',
                           attachments_status='not_verified',official_source_hint=OFFICIAL.get(law),
                           reason=None if full else ('full_capture_private_or_not_acquired' if prior else 'acquisition_not_verified')))
    result['legal_constraints'] = _development_constraints(result, regulatory, regulatory_status)
    return result



def _development_constraints(result, regulatory, regulatory_status):
    """Selected ordinance general limits, never a project-wide legal threshold."""
    from .project_regulatory_evaluation import _spatial

    out = dict(status='unavailable', constraints=[], missing=[],
               legal_outcome='needs_expert', current_legal_threshold=None,
               activation_enabled=False)
    missing = out['missing']
    missing.extend(dict(metric=metric, reason=reason) for metric, reason in (
        ('rental_ratio', 'ordinary_rental_rule_and_denominator_not_verified'),
        ('housing_size_ratio', 'whole_project_housing_mix_and_rule_not_verified'),
        ('project_specific_plan_limit', 'applicable_plan_limit_not_verified'),
    ))
    if regulatory_status != 'verified':
        out['zoning'] = dict(status='missing_evidence' if regulatory_status == 'missing' else 'binding_conflict',
                             reason=regulatory_status)
        missing.append(dict(metric='bcr_far', reason='regulatory_binding_unverified'))
        return out
    spatial = regulatory.get('spatial') or regulatory
    zone = _spatial('LT_C_UQ111', spatial)
    queries = zone['queries']
    out['zoning'] = dict(status=zone['status'], reasons=zone['reasons'],
                         project_coverage=zone['project_coverage'],
                         queries=[{k: q.get(k) for k in ('scope', 'pnu', 'status', 'coverage',
                             'dataset_edition', 'observed_at', 'reason', 'partial_reasons', 'matches')}
                                  for q in queries])
    # Do not extrapolate a partial, mixed, absent or stale lookup to a project.
    if zone['status'] != 'confirmed_observation' or any(
            q['status'] != 'confirmed_observation' for q in queries):
        missing.append(dict(metric='bcr_far', reason='zoning_' + zone['status']))
        return out
    zones = {re.sub(r'\s+', '', m.get('label') or '') for q in queries for m in q['matches']}
    allowed = {'제1종전용주거지역', '제2종전용주거지역', '제1종일반주거지역',
               '제2종일반주거지역', '제3종일반주거지역', '준주거지역'}
    if len(zones) != 1 or not zones <= allowed:
        missing.append(dict(metric='bcr_far', reason='mixed_or_unsupported_reference_zoning'))
        return out
    if any(not q.get('observed_at') or q['observed_at'][:10] > result['reference_date'] for q in queries):
        missing.append(dict(metric='bcr_far', reason='zoning_date_unverified_or_after_reference_date'))
        return out
    name, = zones
    for metric, article in (('bcr_percent', '44'), ('far_percent', '48')):
        rows = [r for r in result['evidence'] if r['law_id'] == 'L14'
                and r['article_id'] == article and r['method'] == 'direct'
                and r['topic'] == 'development_scale']
        if len(rows) != 1:
            missing.append(dict(metric=metric, reason='ordinance_direct_provision_unavailable'))
            continue
        row, = rows
        # Exact whole line from the reviewed ordinary residential-zone table.
        # No fallback extraction, exceptions, ranges or special commercial subcases.
        matches = re.findall(r'^\s*\d+\.\s*' + re.escape(name)
                             + r'\s*:\s*(\d+)퍼센트\s*
    """Consume a trusted server-selected ProjectReview source; never fetch URLs from an LLM."""
    if not isinstance(review_topics,(list,tuple)) or not review_topics or any(
            not isinstance(t,str) or t not in TOPICS for t in review_topics):
        raise ValueError('unsupported_legal_review_topic')
    topics = sorted(set(review_topics))
    ref = date.fromisoformat(reference_date).isoformat()
    binding = regulatory_binding(source)
    project = source['project_review']
    fields = project.get('basic_information',{}).get('fields',{})
    province = fields.get('시도')
    raw_type = project.get('catalog_context',{}).get('project_type')
    project_type = normalize_project_scope(raw_type)
    result = dict(contract_version='ax-legal-retrieval-1',site_id=site_id,reference_date=ref,
                  review_topics=topics,binding=binding,project_type=project_type,jurisdiction=province,
                  legal_outcome='needs_expert',current_legal_threshold=None,activation_enabled=False,
                  applicability='unresolved',zone_scope='project_wide_zoning_unverified',
                  evidence=[],missing=[],limitations=list(REASONS),
                  legal_constraints=dict(status='unavailable', constraints=[], missing=[
                      dict(reason='legal_scope_or_evidence_unavailable')], legal_outcome='needs_expert',
                      current_legal_threshold=None, activation_enabled=False))
    if (not site_id or binding['site_id']!=site_id or project.get('identity_conflict')
            or not binding['site_version'] or not binding['source_snapshot']
            or province not in ('서울','서울시','서울특별시')
            or project_type not in ('redevelopment','reconstruction')
            or any(term in (raw_type or '') for term in ('공공','도심','촉진','소규모','도시정비형'))):
        return result | dict(status='unsupported_scope',source_state='not_queried',
                             manifest=_manifest([]))
    regulatory, regulatory_status = checked_regulatory_evidence(source)
    spatial = regulatory.get('spatial') or regulatory
    # Preserve the existing spatial evidence state, never promote a representative parcel to the whole project.
    jurisdiction = spatial.get('jurisdiction') or {}
    result['site_regulatory_context'] = dict(status=regulatory_status,
        jurisdiction={k:jurisdiction.get(k) for k in ('status','province','district','reason')},
        planning=[{k:item.get(k) for k in ('layer','status','scope','project_coverage')} 
                  for item in spatial.get('planning') or ()],
        scope='project_wide_applicability_unverified')
    if jurisdiction.get('status')=='conflicting' or jurisdiction.get('province') not in (None,'서울','서울시','서울특별시'):
        return result | dict(status='unsupported_scope',source_state='not_queried',manifest=_manifest([]))
    laws = {law for topic in topics for law in TOPICS[topic][0]}
    rows = []
    source_state = {}
    try:
        rows.extend(_fixture_rows())
        source_state['retained_fixture']='available'
    except (OSError,ValueError,ET.ParseError,TypeError,KeyError,ImportError):
        source_state['retained_fixture']='unavailable_or_integrity_failure'
    try:
        rows.extend(_xml_rows())
        source_state['retained_xml']='available'
    except (OSError,ValueError,ET.ParseError,TypeError,KeyError,ImportError):
        source_state['retained_xml']='unavailable_or_integrity_failure'
    if database_mode():
        try:
            db_rows = _db_rows(laws,ref)
            # SQL is the default metadata lookup; when retained source bytes are accessible,
            # reject any disagreeing projection instead of promoting an unverified DB copy.
            local = {(row['law_id'],row['version_id'],row['article_id']): row for row in rows
                     if row['origin']=='r8_retained_xml'}
            for row in db_rows:
                prior = local.get((row['law_id'],row['version_id'],row['article_id']))
                if prior and prior['article_xml_sha256']!=row['article_xml_sha256']:
                    result['missing'].append(dict(law_id=row['law_id'],article_id=row['article_id'],reason='database_projection_conflict'))
                else:
                    rows.append(row)
            source_state['database']='queried'
        except InventoryUnavailable:
            source_state['database']='unavailable'
    else:
        source_state['database']='unconfigured'
    full_metadata = []
    if database_mode():
        full_rows,full_metadata,failures = _full_rows(laws,ref)
        rows.extend(full_rows)
        result['missing'].extend(failures)
        source_state['approved_full_packets']='partial_or_unavailable' if failures else ('available' if full_metadata else 'not_configured')
    else:
        source_state['approved_full_packets']='database_unconfigured'
    result['manifest']=_manifest(rows,full_metadata)
    result['source_state']=source_state
    # Do not use a future edition or provision at an earlier review date.
    candidates = defaultdict(list)
    for row in rows:
        if row['law_id'] in laws and row['effective_date']<=ref and row['article_effective_date']<=ref:
            candidates[row['law_id']].append(row)
    selected = {}
    for law in sorted(laws):
        choices = candidates[law]
        if not choices:
            result['missing'].append(dict(law_id=law,reason='no_retained_provision_at_reference_date'))
            continue
        latest = max(row['effective_date'] for row in choices)
        version_rows = [row for row in choices if row['effective_date']==latest]
        # Capture hashes prove individual source integrity, not edition identity.
        # Re-acquiring the same edition must not invalidate identical provisions.
        if len({row['version_id'] for row in version_rows})!=1:
            result['missing'].append(dict(law_id=law,reason='conflicting_retained_versions'))
            continue
        articles = defaultdict(list)
        for row in version_rows:
            articles[row['article_id']].append(row)
        selected[law] = []
        for article, duplicates in sorted(articles.items()):
            if len({row['text'] for row in duplicates})!=1:
                result['missing'].append(dict(law_id=law,article_id=article,reason='conflicting_retained_article'))
            else:
                selected[law].append(sorted(duplicates,key=lambda row: row['coverage']!='full_body_capture')[0])
    for topic in topics:
        locators, query = TOPICS[topic]
        for law, wanted in sorted(locators.items()):
            available = selected.get(law,[])
            exact = [row for row in available if row['article_id'] in wanted]
            missing = sorted(set(wanted)-{row['article_id'] for row in exact})
            if missing:
                result['missing'].append(dict(topic=topic,law_id=law,article_ids=missing,reason='direct_locator_missing'))
            # Fallback is only a reference candidate; never silently satisfies an exact locator.
            hits = [(row,'direct') for row in exact]
            if not exact or missing:
                hits.extend((row,'bm25_reference_candidate') for row in _fallback(
                    [row for row in available if row['article_id'] not in wanted],query))
            if not hits:
                result['missing'].append(dict(topic=topic,law_id=law,reason='no_topic_match_in_retained_sources'))
            for row,method in hits:
                result['evidence'].append(row | dict(topic=topic,method=method,reference_date=ref,
                    applicability_conditions={'site_id':site_id,'project_type':project_type,
                    'jurisdiction':province,'zone_scope':'unverified','legal_area_definition':'unverified',
                    'project_specific_plan_and_exceptions':'unreviewed'},limitations=list(REASONS)))
    result['status']='partial' if result['evidence'] else 'no_retained_match'
    if (not result['evidence'] and source_state['retained_fixture']!='available'
            and source_state['retained_xml']!='available' and source_state['database']!='queried'
            and source_state['approved_full_packets']!='available'):
        result['status']='source_unavailable'
    return result
, row['text'], re.M)
        if len(matches) != 1 or not 0 < int(matches[0]) <= (100 if article == '44' else 1000):
            missing.append(dict(metric=metric, reason='ordinary_ordinance_value_unresolved'))
            continue
        evidence = {key: row.get(key) for key in ('law_id', 'document_id', 'version_id', 'effective_date',
            'article_effective_date', 'article_id', 'locator', 'source_url', 'raw_response_sha256',
            'retained_sha256', 'article_xml_sha256')}
        out['constraints'].append(dict(
            metric=metric, operator='<=', value=matches[0], unit='percent',
            denominator='legal_site_area_m2',
            numerator='building_footprint_m2' if article == '44' else 'far_counted_gfa_m2',
            source_kind='municipal_ordinance_general', applicability='conditional',
            assumptions=['reference_zoning_represents_candidate_site', 'retained_edition_applicable',
                         'ordinary_rule_without_exceptions_or_individual_plan_override'],
            zoning=name, evidence=evidence))
    if out['constraints']:
        out['status'] = 'conditional'
    return out


def retrieve(source, *, site_id, reference_date, review_topics):
    """Consume a trusted server-selected ProjectReview source; never fetch URLs from an LLM."""
    if not isinstance(review_topics,(list,tuple)) or not review_topics or any(
            not isinstance(t,str) or t not in TOPICS for t in review_topics):
        raise ValueError('unsupported_legal_review_topic')
    topics = sorted(set(review_topics))
    ref = date.fromisoformat(reference_date).isoformat()
    binding = regulatory_binding(source)
    project = source['project_review']
    fields = project.get('basic_information',{}).get('fields',{})
    province = fields.get('시도')
    raw_type = project.get('catalog_context',{}).get('project_type')
    project_type = normalize_project_scope(raw_type)
    result = dict(contract_version='ax-legal-retrieval-1',site_id=site_id,reference_date=ref,
                  review_topics=topics,binding=binding,project_type=project_type,jurisdiction=province,
                  legal_outcome='needs_expert',current_legal_threshold=None,activation_enabled=False,
                  applicability='unresolved',zone_scope='project_wide_zoning_unverified',
                  evidence=[],missing=[],limitations=list(REASONS))
    if (not site_id or binding['site_id']!=site_id or project.get('identity_conflict')
            or not binding['site_version'] or not binding['source_snapshot']
            or province not in ('서울','서울시','서울특별시')
            or project_type not in ('redevelopment','reconstruction')
            or any(term in (raw_type or '') for term in ('공공','도심','촉진','소규모','도시정비형'))):
        return result | dict(status='unsupported_scope',source_state='not_queried',
                             manifest=_manifest([]))
    regulatory, regulatory_status = checked_regulatory_evidence(source)
    spatial = regulatory.get('spatial') or regulatory
    # Preserve the existing spatial evidence state, never promote a representative parcel to the whole project.
    jurisdiction = spatial.get('jurisdiction') or {}
    result['site_regulatory_context'] = dict(status=regulatory_status,
        jurisdiction={k:jurisdiction.get(k) for k in ('status','province','district','reason')},
        planning=[{k:item.get(k) for k in ('layer','status','scope','project_coverage')} 
                  for item in spatial.get('planning') or ()],
        scope='project_wide_applicability_unverified')
    if jurisdiction.get('status')=='conflicting' or jurisdiction.get('province') not in (None,'서울','서울시','서울특별시'):
        return result | dict(status='unsupported_scope',source_state='not_queried',manifest=_manifest([]))
    laws = {law for topic in topics for law in TOPICS[topic][0]}
    rows = []
    source_state = {}
    try:
        rows.extend(_fixture_rows())
        source_state['retained_fixture']='available'
    except (OSError,ValueError,ET.ParseError,TypeError,KeyError,ImportError):
        source_state['retained_fixture']='unavailable_or_integrity_failure'
    try:
        rows.extend(_xml_rows())
        source_state['retained_xml']='available'
    except (OSError,ValueError,ET.ParseError,TypeError,KeyError,ImportError):
        source_state['retained_xml']='unavailable_or_integrity_failure'
    if database_mode():
        try:
            db_rows = _db_rows(laws,ref)
            # SQL is the default metadata lookup; when retained source bytes are accessible,
            # reject any disagreeing projection instead of promoting an unverified DB copy.
            local = {(row['law_id'],row['version_id'],row['article_id']): row for row in rows
                     if row['origin']=='r8_retained_xml'}
            for row in db_rows:
                prior = local.get((row['law_id'],row['version_id'],row['article_id']))
                if prior and prior['article_xml_sha256']!=row['article_xml_sha256']:
                    result['missing'].append(dict(law_id=row['law_id'],article_id=row['article_id'],reason='database_projection_conflict'))
                else:
                    rows.append(row)
            source_state['database']='queried'
        except InventoryUnavailable:
            source_state['database']='unavailable'
    else:
        source_state['database']='unconfigured'
    full_metadata = []
    if database_mode():
        full_rows,full_metadata,failures = _full_rows(laws,ref)
        rows.extend(full_rows)
        result['missing'].extend(failures)
        source_state['approved_full_packets']='partial_or_unavailable' if failures else ('available' if full_metadata else 'not_configured')
    else:
        source_state['approved_full_packets']='database_unconfigured'
    result['manifest']=_manifest(rows,full_metadata)
    result['source_state']=source_state
    # Do not use a future edition or provision at an earlier review date.
    candidates = defaultdict(list)
    for row in rows:
        if row['law_id'] in laws and row['effective_date']<=ref and row['article_effective_date']<=ref:
            candidates[row['law_id']].append(row)
    selected = {}
    for law in sorted(laws):
        choices = candidates[law]
        if not choices:
            result['missing'].append(dict(law_id=law,reason='no_retained_provision_at_reference_date'))
            continue
        latest = max(row['effective_date'] for row in choices)
        version_rows = [row for row in choices if row['effective_date']==latest]
        # Capture hashes prove individual source integrity, not edition identity.
        # Re-acquiring the same edition must not invalidate identical provisions.
        if len({row['version_id'] for row in version_rows})!=1:
            result['missing'].append(dict(law_id=law,reason='conflicting_retained_versions'))
            continue
        articles = defaultdict(list)
        for row in version_rows:
            articles[row['article_id']].append(row)
        selected[law] = []
        for article, duplicates in sorted(articles.items()):
            if len({row['text'] for row in duplicates})!=1:
                result['missing'].append(dict(law_id=law,article_id=article,reason='conflicting_retained_article'))
            else:
                selected[law].append(sorted(duplicates,key=lambda row: row['coverage']!='full_body_capture')[0])
    for topic in topics:
        locators, query = TOPICS[topic]
        for law, wanted in sorted(locators.items()):
            available = selected.get(law,[])
            exact = [row for row in available if row['article_id'] in wanted]
            missing = sorted(set(wanted)-{row['article_id'] for row in exact})
            if missing:
                result['missing'].append(dict(topic=topic,law_id=law,article_ids=missing,reason='direct_locator_missing'))
            # Fallback is only a reference candidate; never silently satisfies an exact locator.
            hits = [(row,'direct') for row in exact]
            if not exact or missing:
                hits.extend((row,'bm25_reference_candidate') for row in _fallback(
                    [row for row in available if row['article_id'] not in wanted],query))
            if not hits:
                result['missing'].append(dict(topic=topic,law_id=law,reason='no_topic_match_in_retained_sources'))
            for row,method in hits:
                result['evidence'].append(row | dict(topic=topic,method=method,reference_date=ref,
                    applicability_conditions={'site_id':site_id,'project_type':project_type,
                    'jurisdiction':province,'zone_scope':'unverified','legal_area_definition':'unverified',
                    'project_specific_plan_and_exceptions':'unreviewed'},limitations=list(REASONS)))
    result['status']='partial' if result['evidence'] else 'no_retained_match'
    if (not result['evidence'] and source_state['retained_fixture']!='available'
            and source_state['retained_xml']!='available' and source_state['database']!='queried'
            and source_state['approved_full_packets']!='available'):
        result['status']='source_unavailable'
    return result
