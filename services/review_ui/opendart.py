"""Bounded OpenDART disclosure access; a disclosure is not a signed contract."""
from datetime import datetime, timezone
from html.parser import HTMLParser
from io import BytesIO
import hashlib
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

VERSION = 'd11-disclosure-2'
BASE = 'https://opendart.fss.or.kr/api/'
MAX_BYTES = 8_000_000


class DartError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def classify(title):
    if not isinstance(title, str):
        return None
    title = title.replace('·', 'ㆍ').replace(' ', '')
    if '단일판매ㆍ공급계약' not in title:
        return None
    if '해지' in title or '취소' in title:
        return 'termination'
    return 'corrected' if '정정' in title else 'initial'


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell = [], None, None
        self.ignored = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script'):
            self.ignored += 1
        elif tag == 'tr':
            self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if not self.ignored and self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ('style', 'script'):
            self.ignored = max(0, self.ignored - 1)
        elif tag in ('td', 'th') and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()))
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _unzip(data, max_size=MAX_BYTES):
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            files = [i for i in archive.infolist() if not i.is_dir()]
            if len(files) != 1 or files[0].file_size > max_size:
                raise DartError('unsupported_document')
            return archive.read(files[0])
    except (zipfile.BadZipFile, RuntimeError, OSError):
        raise DartError('malformed_response') from None


def parse_disclosure(metadata, raw, retrieved_at=None):
    """Parse only the recognized table; keep ambiguous amount classifications null."""
    receipt = metadata.get('rcept_no')
    if not isinstance(receipt, str) or not re.fullmatch(r'[0-9]{14}', receipt):
        raise DartError('malformed_response')
    kind = classify(metadata.get('report_nm', ''))
    if not kind:
        raise DartError('unsupported_document')
    document = _unzip(raw)
    try:
        parser = _Rows()
        parser.feed(document.decode('utf-8-sig'))
    except (UnicodeError, ValueError):
        raise DartError('unsupported_document') from None
    rows = parser.rows
    def find(label):
        candidates = [r[-1] for r in rows if len(r) >= 2 and any(label in c for c in r[:-1])]
        return candidates[-1] if len(candidates) == 1 else None
    name = find('체결계약명') or find('세부내용')
    amounts = [r[-1] for r in rows if len(r) >= 2 and any(c.strip() == '계약금액(원)' for c in r[:-1])]
    amount = amounts[0] if len(set(amounts)) == 1 else None
    if not name or not amount or not re.fullmatch(r'(?:0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)', amount):
        raise DartError('unsupported_document')
    text = ' '.join(' '.join(r) for r in rows)
    vat_matches = re.findall(r'(?:VAT|부가가치세)\s*(?:가|는|이|을|를)?\s*(?:제외|별도|포함)(?!\s*(?:되지|하지|아니|않|안))', text, re.I)
    vat = None
    if vat_matches:
        bases = {('excluded' if '제외' in v or '별도' in v else 'included') for v in vat_matches}
        if len(bases) == 1:
            vat = bases.pop()
    corrected_date = find('정정관련 공시서류제출일') if kind == 'corrected' else None
    return {
        'source': 'opendart', 'corp_code': metadata['corp_code'],
        'company': metadata['corp_name'], 'receipt_no': metadata['rcept_no'],
        'title': metadata['report_nm'].strip(), 'disclosure_date': metadata['rcept_dt'],
        'classification': kind, 'project_name': name,
        'contracting_party': find('계약상대'), 'contract_date': find('계약(수주)일자'),
        'disclosed_amount_krw': amount.replace(',', ''),
        'total_amount_krw': None, 'attributable_amount_krw': None,
        'participation_ratio': None, 'vat_basis': vat, 'contract_scope': None,
        'amendment_original_date': corrected_date, 'amendment_receipt_no': None,
        'document_status': 'disclosure_available',
        'public_disclosure_url': 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=' + receipt,
        'signed_contract_status': 'missing_evidence',
        'retrieved_at': retrieved_at or datetime.now(timezone.utc).isoformat(),
        'parser_version': VERSION, 'source_sha256': hashlib.sha256(document).hexdigest(),
        'unavailable_reasons': ['amount_classification_unknown', 'participation_unknown',
                                'scope_unverified', 'signed_contract_missing', 'site_binding_unverified'],
    }


class OpenDartDisclosureProvider:
    def __init__(self, key=None, opener=None):
        self.key = key if key is not None else os.environ.get('DART_API_KEY')
        self.opener = opener or urllib.request.urlopen
        self._corporations = None

    def _get(self, endpoint, params):
        if not self.key:
            raise DartError('credential_missing')
        url = BASE + endpoint + '?' + urllib.parse.urlencode({'crtfc_key': self.key, **params})
        for attempt in range(2):
            try:
                with self.opener(url, timeout=10) as response:
                    data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise DartError('response_too_large')
                return data
            except (TimeoutError, socket.timeout):
                if attempt == 1:
                    raise DartError('timeout') from None
            except urllib.error.HTTPError:
                raise DartError('source_error') from None
            except (urllib.error.URLError, OSError):
                if attempt == 1:
                    raise DartError('source_error') from None
            time.sleep(0.1)
        raise DartError('source_error')

    def corporations(self):
        if self._corporations is None:
            data = self._get('corpCode.xml', {})
            try:
                root = ET.fromstring(_unzip(data, 64_000_000))
                self._corporations = {x.findtext('corp_code'): x.findtext('corp_name')
                                      for x in root.findall('list') if x.findtext('corp_code')}
            except ET.ParseError:
                raise DartError('malformed_response') from None
        return self._corporations

    def search(self, corp_code, start, end, max_pages=3):
        if not re.fullmatch(r'\d{8}', corp_code) or not re.fullmatch(r'\d{8}', start) or not re.fullmatch(r'\d{8}', end):
            raise ValueError('invalid_query')
        try:
            a, b = datetime.strptime(start, '%Y%m%d'), datetime.strptime(end, '%Y%m%d')
        except ValueError:
            raise ValueError('invalid_query') from None
        if b < a or (b - a).days > 366:
            raise ValueError('invalid_query')
        results = []
        for page in range(1, max_pages + 1):
            try:
                payload = json.loads(self._get('list.json', {'corp_code': corp_code, 'bgn_de': start,
                    'end_de': end, 'page_no': page, 'page_count': 100, 'last_reprt_at': 'N'}))
                if not isinstance(payload, dict):
                    raise ValueError
                if payload.get('status') == '013':
                    return results, False
                if payload.get('status') != '000':
                    raise DartError('source_error')
                items = payload['list']
                total_pages = int(payload['total_page'])
                if not isinstance(items, list):
                    raise ValueError
                for x in items:
                    if not isinstance(x, dict) or x.get('corp_code') != corp_code:
                        raise ValueError
                    if classify(x.get('report_nm', '')):
                        results.append(x)
                if page >= total_pages:
                    return results, False
            except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                raise DartError('malformed_response') from None
        return results, True

    def document(self, metadata):
        if not re.fullmatch(r'[0-9]{14}', metadata.get('rcept_no', '')):
            raise DartError('malformed_response')
        raw = self._get('document.xml', {'rcept_no': metadata['rcept_no']})
        if not raw.startswith(b'PK'):
            try:
                root = ET.fromstring(raw)
                if root.findtext('status') == '014':
                    raise DartError('document_unavailable')
            except ET.ParseError:
                raise DartError('malformed_response') from None
            raise DartError('source_error')
        return parse_disclosure(metadata, raw)


def review_response(provider, corp_code, start, end):
    """Expose public disclosure facts, never a signed contract or raw document."""
    if corp_code not in provider.corporations():
        raise ValueError('unknown_corporation')
    disclosures, truncated = provider.search(corp_code, start, end)
    evidence = []
    for item in disclosures[:10]:
        try:
            record = provider.document(item)
            record['amount_access'] = 'public'
            record['document_access'] = 'public_disclosure'
            evidence.append(record)
        except (DartError, KeyError) as error:
            evidence.append({'receipt_no': item.get('rcept_no'), 'title': item.get('report_nm'),
                             'state': getattr(error, 'code', 'malformed_response')})
    return {'contract_version': VERSION, 'corp_code': corp_code, 'start': start, 'end': end,
            'state': 'success' if any(x.get('source') == 'opendart' for x in evidence) else 'unavailable',
            'evidence': evidence, 'truncated': truncated or len(disclosures) > 10,
            'comparison': None, 'comparison_reason': 'site_scope_vat_and_contract_binding_unverified'}
