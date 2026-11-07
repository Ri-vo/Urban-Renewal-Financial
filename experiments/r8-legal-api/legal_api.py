"""Research-only legal-source acquisition; never creates an activated rule."""
from datetime import date, datetime, timezone
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import unquote
import xml.etree.ElementTree as ET

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from services.data_adapter._r3.acquisition.http import redact as r3_redact
from services.screening_adapter._upstream import load_engine

A = 'https://www.law.go.kr/DRF/'
B = 'https://apis.data.go.kr/1170000/law/'
TARGETS = {'eflaw', 'law', 'ordin', 'admrul'}


def redact(text, secrets=()):
    text = r3_redact(text, secrets)
    # Returned detail links can contain a provider-owned OC, also a secret.
    return re.sub(r'(?i)(\bOC\s*[=:]\s*)[^&\s<>"\']+', r'\1[REDACTED]', text)


def credentials(path=None):
    """Only explicitly supplied dotenv; never searches unrelated secret stores."""
    values = dict(os.environ)
    if path:
        for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
            match = re.match(r'^\s*([A-Za-z_]\w*)\s*=\s*(.*?)\s*$', line)
            if match:
                values.setdefault(match[1], match[2].strip('\"\''))
    return {'A': values.get('law_open_api') or values.get('LAW_OC'),
            'B': values.get('data_go_api') or values.get('DATA_GO_SERVICE_KEY')}


def request_spec(provider, target, operation, credential, **options):
    if provider not in ('A', 'B') or target not in TARGETS:
        raise ValueError('unsupported_provider_or_target')
    if not credential:
        raise ValueError('missing_credential')
    if operation not in ('search', 'body'):
        raise ValueError('unsupported_operation')
    if provider == 'B':
        if operation != 'search' or target == 'eflaw':
            raise ValueError('unsupported_operation')
        allowed = {'query', 'numOfRows', 'pageNo'}
        params = {'serviceKey': unquote(credential), 'target': target,
                  'numOfRows': 20, 'pageNo': 1}
        endpoint = B + target + 'SearchList.do'
    else:
        allowed = ({'query', 'nw', 'display', 'page', 'sort', 'efYd', 'LID', 'org'}
                   if operation == 'search' else {'ID', 'MST', 'efYd', 'JO'})
        params = {'OC': credential, 'target': target, 'type': 'XML'}
        endpoint = A + ('lawSearch.do' if operation == 'search' else 'lawService.do')
        if operation == 'body':
            if not (options.get('ID') or options.get('MST')):
                raise ValueError('missing_document_identifier')
            if target == 'eflaw' and options.get('MST') and not options.get('efYd'):
                raise ValueError('missing_version_effective_date')
    if set(options) - allowed:
        raise ValueError('unsupported_parameter')
    params.update(options)
    return endpoint, params


def fields(node):
    return {e.tag.split('}')[-1]: (e.text or '').strip() for e in node.iter()}


def parse_response(content, status, target, operation):
    if '미신청된 목록/본문에 대한 접근입니다' in content.decode('utf8', errors='replace'):
        return {'outcome': 'permission_failure', 'provider_code': None,
                'provider_message': '미신청된 목록/본문에 대한 접근입니다.',
                'schema_valid': False, 'records': []}
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return {'outcome': 'authentication_failure' if status == 401 else
                'permission_failure' if status == 403 else
                'http_error' if status != 200 else 'invalid_schema',
                'provider_code': None, 'schema_valid': False, 'records': []}
    f = fields(root)
    code = f.get('returnReasonCode') or f.get('resultCode')
    message = f.get('returnAuthMsg') or f.get('resultMsg') or f.get('errMsg') or ''
    if code and code not in ('00', '0', '000'):
        outcome = ('permission_failure' if code in ('20', '29') else
                   'authentication_failure' if code in ('30', '31') else
                   'quota_failure' if code in ('22', '23') else 'provider_error')
        if code == '20' and ('NULL' in message or '누락' in message):
            outcome = 'authentication_failure'
        return {'outcome': outcome, 'provider_code': code, 'provider_message': message,
                'schema_valid': False, 'records': []}
    if status != 200:
        return {'outcome': 'permission_failure' if status == 403 else
                'authentication_failure' if status == 401 else 'http_error',
                'provider_code': code, 'schema_valid': False, 'records': []}
    if operation == 'search':
        tag = 'law' if target in ('law', 'eflaw') else target
        nodes = list(root.iter(tag))
        # The data.go ordin operation documents <law> rows.
        if target == 'ordin' and not nodes:
            nodes = list(root.iter('law'))
        try:
            total = int(f['totalCnt'])
        except (KeyError, ValueError):
            total = -1
        records = [fields(n) for n in nodes]
        ids = {'law': '법령일련번호', 'eflaw': '법령일련번호',
               'ordin': '자치법규일련번호', 'admrul': '행정규칙일련번호'}
        valid = total >= 0 and len(records) <= total and (total == 0 or bool(records))
        valid = valid and all(r.get(ids[target]) for r in records)
        return {'outcome': ('empty' if total == 0 else 'success') if valid else 'invalid_schema',
                'provider_code': code, 'schema_valid': valid, 'records': records,
                'total_count': total if total >= 0 else None}
    title = f.get('법령명_한글') or f.get('자치법규명') or f.get('행정규칙명')
    identifier = f.get('법령ID') or f.get('자치법규ID') or f.get('행정규칙ID')
    valid = bool(title and identifier)
    return {'outcome': 'success' if valid else 'invalid_schema', 'provider_code': code,
            'schema_valid': valid, 'records': [f] if valid else []}


def capture(provider, target, operation, credential, output, *, session=None, **options):
    now = lambda: datetime.now(timezone.utc).isoformat()
    record = {'provider': provider, 'target': target, 'operation': operation,
              'requested_at': now(), 'http_status': None, 'authentication': 'not_tested',
              'provider_code': None, 'schema_valid': False, 'records': []}
    try:
        endpoint, params = request_spec(provider, target, operation, credential, **options)
    except ValueError as exc:
        record.update(outcome=str(exc), retrieved_at=now())
        return record
    record.update(endpoint=endpoint, method='GET', params={k: '[REDACTED]' if k in
                  ('OC', 'serviceKey') else v for k, v in params.items()}, authentication='provided')
    try:
        response = (session or requests).get(endpoint, params=params, timeout=(10, 25),
                                             allow_redirects=False)
        content = response.content
        parsed = parse_response(content, response.status_code, target, operation)
        record.update(parsed, http_status=response.status_code,
                      content_type=response.headers.get('Content-Type'),
                      response_sha256=hashlib.sha256(content).hexdigest(), response_bytes=len(content))
        if parsed['outcome'] in ('success', 'empty'):
            record['authentication'] = 'accepted'
        safe = redact(content.decode('utf-8-sig', errors='replace'), (credential,))
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(safe, encoding='utf8')
        record.update(saved_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                      saved_path=output.name, body_redacted=safe.encode() != content)
    except requests.RequestException as exc:
        # Do not serialize exception URLs, headers, requests, or credential fragments.
        record.update(outcome='transport_failure', error_type=type(exc).__name__)
    record['retrieved_at'] = now()
    return json.loads(redact(json.dumps(record, ensure_ascii=False), (credential,)))


def iso_date(value):
    if value is None or value == '':
        return None
    value = str(value).strip().replace('.', '').replace('-', '')
    if not re.fullmatch(r'\d{8}', value):
        raise ValueError('invalid_source_date')
    return date(int(value[:4]), int(value[4:6]), int(value[6:])).isoformat()


def normalize(content, capture_record, jurisdiction):
    """Source envelope compatible with Evidence; no project rule inferred."""
    if capture_record.get('saved_sha256') and hashlib.sha256(content).hexdigest() != capture_record['saved_sha256']:
        raise ValueError('saved_evidence_digest_mismatch')
    root = ET.fromstring(content)
    f = fields(root)
    target = capture_record['target']
    if capture_record.get('outcome') != 'success' or capture_record['operation'] != 'body':
        raise ValueError('verified_body_required')
    title = f.get('법령명_한글') or f.get('자치법규명') or f.get('행정규칙명')
    source_jurisdiction = f.get('지자체기관명') if target == 'ordin' else '대한민국'
    mismatch = source_jurisdiction != jurisdiction
    basic = root.find('기본정보')
    if basic is None:
        basic = root.find('자치법규기본정보')
    basic_fields = fields(basic) if basic is not None else f
    provisions = []
    for node in root.iter():
        if node.tag in ('조문단위', '조'):
            data = fields(node)
            provisions.append({'reference': data.get('조문번호'),
                               'source_key': node.attrib.get('조문키') or node.attrib.get('조문번호'),
                               'kind': data.get('조문여부'),
                               'branch': data.get('조문가지번호'),
                               'title': data.get('조문제목') or data.get('조제목'),
                               'effective_date': iso_date(data.get('조문시행일자')),
                               'text_xml': ET.tostring(node, encoding='unicode')})
    supplements = [ET.tostring(n, encoding='unicode') for n in root.iter()
                   if n.tag in ('부칙단위', '부칙')]
    tables = [ET.tostring(n, encoding='unicode') for n in root.iter()
              if n.tag in ('별표', '별표단위')]
    mismatch_reason = 'jurisdiction_mismatch' if mismatch else None
    if capture_record['params'].get('efYd') and iso_date(capture_record['params']['efYd']) != iso_date(basic_fields.get('시행일자')):
        mismatch_reason = 'version_effective_date_mismatch'
    if target in ('law', 'eflaw') and capture_record['params'].get('ID') and capture_record['params']['ID'].lstrip('0') != str(basic_fields.get('법령ID', '')).lstrip('0'):
        mismatch_reason = 'document_identity_mismatch'
    result = {'contract_version': 'r8-b-source-v1', 'provider': capture_record['provider'],
              'api': capture_record['endpoint'], 'document_id': basic_fields.get('법령ID') or
              f.get('자치법규ID') or f.get('행정규칙ID'), 'title': title,
              'jurisdiction': source_jurisdiction, 'requested_jurisdiction': jurisdiction,
              'promulgation_date': iso_date(basic_fields.get('공포일자') or f.get('발령일자')),
              'effective_date': iso_date(basic_fields.get('시행일자')),
              'amendment_id': basic_fields.get('공포번호') or f.get('발령번호'),
              'version_request': {k: v for k, v in capture_record['params'].items()
                                  if k in ('ID', 'MST', 'efYd')},
              'source_reference': {k: v for k, v in capture_record['params'].items() if k != 'OC'},
              'raw_sha256': capture_record['response_sha256'],
              'retrieved_at': capture_record['retrieved_at'], 'provisions': provisions,
              'supplements_xml': supplements, 'tables_xml': tables,
              'verification_status': 'blocked' if mismatch_reason else 'source_normalized',
              'reason': mismatch_reason or 'project_applicability_unreviewed',
              'current_legal_threshold': None, 'activation_enabled': False}
    return result


def evidence_for(source, provision, reference_date):
    """R2 Evidence trace only, never a RuleDefinition/ActivationRecord."""
    from dataclasses import asdict
    engine = load_engine()
    engine.iso_date(reference_date)
    return asdict(engine.Evidence(
        evidence_id='r8b:' + source['raw_sha256'][:16] + ':' + provision,
        source_uri=source['api'], locator=json.dumps(source['source_reference'], ensure_ascii=False)
        + ' provision=' + provision, sha256=source['raw_sha256'],
        reference_date=reference_date, retrieved_at=source['retrieved_at'], state='observed',
        site_id='research:unassigned', plan_version='unassigned'))


def quantities(text):
    """Candidate spans only; no inferred parameter, applicability, or legal ceiling."""
    return [{'value': m.group(1), 'unit': m.group(2), 'span': list(m.span()),
             'original': m.group(0), 'status': 'candidate_only'}
            for m in re.finditer(r'(?<![\d.,천만억])(\d+(?:\.\d+)?)\s*(퍼센트|%|제곱미터|미터|㎡|세대)', text)]


def temporal(source, reference_date):
    ref = date.fromisoformat(reference_date)
    effective = source.get('effective_date')
    reasons = ['project_scope_exceptions_transitions_unreviewed', 'version_interval_unverified']
    if source.get('verification_status') == 'blocked':
        reasons.append(source['reason'])
    if not effective:
        reasons.append('missing_effective_date')
    elif date.fromisoformat(effective) > ref:
        reasons.append('not_yet_effective')
    if not source.get('supplements_xml'):
        reasons.append('supplementary_provisions_unavailable')
    return {'status': 'blocked', 'reference_date': reference_date, 'reasons': reasons,
            'applicable_value': None, 'activation_enabled': False}


def document_comparison(numerator, denominator, percent):
    # Reuse the existing strict decimal-string validation; no financial logic.
    engine = load_engine()
    n, d, p = (engine.number(x) for x in (numerator, denominator, percent))
    if d == 0:
        raise ValueError('zero_denominator')
    return {'within_documented_limit': Fraction(n) * 100 <= Fraction(d) * Fraction(p),
            'scope': 'document_arithmetic_only', 'legal_outcome': 'needs_expert',
            'current_legal_threshold': None, 'activation_enabled': False}


def fallback_allowed(primary_outcome, equivalence, operation, target, query):
    return (primary_outcome in ('transport_failure', 'http_error', 'provider_error')
            and operation == 'search' and equivalence.get('verified') is True
            and equivalence.get('operation') == operation
            and equivalence.get('target') == target and equivalence.get('query') == query
            and bool(equivalence.get('comparison_hash')))


def reconcile_observations(observations):
    """Conflicts are within the SAME source scope; no priority or override inferred."""
    groups = {}
    for item in observations:
        key = tuple(item.get(k) for k in ('jurisdiction','parameter','kind','version','zone'))
        groups.setdefault(key,set()).add((item.get('value'),item.get('unit')))
    conflict = any(len(values)>1 for values in groups.values())
    return {'status':'blocked' if conflict else 'observations_only',
            'reason':'conflicting_same_scope_sources' if conflict else 'applicability_and_precedence_unreviewed',
            'current_legal_threshold':None, 'activation_enabled':False}
