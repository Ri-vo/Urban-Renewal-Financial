"""Bounded OpenDART disclosure access; a disclosure is not a signed contract."""
from datetime import date, datetime, timezone
from decimal import Decimal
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

VERSION = 'd12-disclosure-4'
BASE = 'https://opendart.fss.or.kr/api/'
PUBLIC_DISCLOSURE = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='
MAX_BYTES = 8_000_000

VAT = re.compile(r'(?:VAT|부가가치세|부가세)\s*[가는은이을를]?\s*(제외|별도|미포함|포함되지\s*않은|포함)', re.I)
VAT_NEGATION = re.compile(r'^\s*(?:되지|하지|아니|않|안)|금액\s*(?:이\s*)?(?:아님|아니)')
VAT_UNCERTAINTY = re.compile(r'여부|불명|미정|예정|추정|가능성|미확인|확인\s*(?:중|필요|불가|되지)|수\s*(?:있|없)')
NOTE_BREAK = re.compile(r'\s+(?:-\s+|\d{1,2}\)\s+)|(?<=[.!?])(?<![0-9][.!?])\s+')
AMOUNT_NOTE = r'(?:상기\s*(?:2\s*(?:항의|의|\.)\s*)?(?:계약내역(?:\s*중)?\s*|주요내용의\s*)?|위\s*공사건의?\s*)?[\'"]?계약금액[\'"]?은'
SHARE = r'(?:총\s*)?(?:당사(?:의)?\s*(?:분|지분|지분율|시공지분율)|지분율)\s*(?:은|는|:)?\s*(?:\(?(?P<pct>\d{1,3}(?:\.\d+)?)%?\)?)?\s*(?:에\s*해당|해당\s*금액|입니다|임|이며|에\s*관한)?'
DIRECT_SHARE = re.compile(
    AMOUNT_NOTE + r'\s*(?:[^.!?]{0,60}?(?:중|원에서|의|이며|이고|으로|,)\s*)?' + SHARE +
    r'(?:(?:하는|되는)\s+(?:부가세\s*제외\s*)?금액(?:을\s*원화로\s*환산한\s*금액)?(?:임|입니다|이며))?'
)
TOTAL_AND_SHARE = re.compile(
    r'(?:총|전체)\s*(?:계약|공사|도급)?\s*(?:금액|공사비|도급액)?\s*(?:은|는|:|\()?\s*[\d,.\s]+(?:억|백만|만)?원?(?:\([^)]*\))?(?:이며|이고|,|\s|중|의)+'
    r'(?:당사(?:의)?\s*(?:분|지분|지분율|시공지분율)\s*(?:은|는|:)?\s*\(?(?P<pct>\d{1,3}(?:\.\d+)?)%?\)?|'
    r'본\s*공사의\s*[^\s]{1,20}\s*계약지분은\s*(?P<pct2>\d{1,3}(?:\.\d+)?)%)'
)
OWN_SHARE_ONLY = re.compile(
    r'(?:본\s*공사의\s*[^\s]{1,20}\s*계약지분|위\s*공사(?:건|계약)은\s*당사\s*지분|이중\s*당사\s*지분|주요\s*계약조건\s*당사\s*지분)\s*(?:은|는)?\s*(?P<pct>\d{1,3}(?:\.\d+)?)%'
)
CONTRACT_SHARE_PAREN = re.compile(
    r'계약금액(?:\(원\))?[\'"]?은\s*총\s*계약금액\(\s*당사\s*지분\s*(?P<pct>\d{1,3}(?:\.\d+)?)%\s*\)'
)
DURATION_MONTHS = re.compile(
    r'(?:실\s*착공\s*(?:일|후)|착공\s*(?:예정)?일|공사\s*착수일|착공신고필증\s*교부일|실\s*착공\s*처리일|'
    r'본\s*공사\s*착공일|공사장\s*인도일|공사\s*기간)\s*(?:은|는|:)?\s*[^.!?\n]{0,40}?(?P<months>\d{1,3})\s*개월'
)
DURATION_UNCERTAINTY = re.compile(r'미정|확인\s*(?:중|필요|불가)|아님|아니')
FOREIGN_SHARE = re.compile(r'본 건의 총 계약금액은 USD [\d,]+이며\s+' + SHARE + r'함\s+-\s+' +
                           AMOUNT_NOTE + r'\s*[\d.]+\s+매매기준율 [\d,.]+원/USD를 적용하여 환산한 금액임')
COMPONENT = r'[^·:]{1,25}:\s*전체 [\d,]+억원 중 당사분\(\d+(?:\.\d+)?%\)\s*:?\s*[\d,]+억원'
COMPONENT_SHARES = re.compile(r'상기 계약금액의 구성내역은 아래와 같습니다\.\s*'
                              r'\(부가세 (?:제외|별도|포함)\)\s*·\s*' + COMPONENT + r'\s*·\s*' + COMPONENT)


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
        self.row_tables, self.tables = [], []
        self.table_count = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script'):
            self.ignored += 1
        elif tag == 'table':
            self.table_count += 1
            self.tables.append(self.table_count)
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
            self.row_tables.append(self.tables[-1] if self.tables else None)
            self.row = None
        elif tag == 'table' and self.tables:
            self.tables.pop()


def _share_evidence(notes):
    clauses = [clause for row in notes for clause in NOTE_BREAK.split(row)]
    matches = []
    for note in clauses:
        for pattern in (DIRECT_SHARE, FOREIGN_SHARE, TOTAL_AND_SHARE, OWN_SHARE_ONLY, CONTRACT_SHARE_PAREN):
            for match in pattern.finditer(note):
                tail = note[match.end():]
                if not VAT_NEGATION.search(tail) and not re.search(r'아님|아니', match[0]):
                    matches.append(match)
    components = [match for note in notes for match in COMPONENT_SHARES.finditer(note)]
    if components:
        return (None, components[0][0]) if len(components) == 1 else (None, None)
    if not matches:
        return None, None
    pcts = {m.groupdict().get('pct') or m.groupdict().get('pct2') for m in matches}
    non_null_pcts = {p for p in pcts if p is not None}
    if len(non_null_pcts) > 1 or (not non_null_pcts and len(pcts) != 1):
        return None, None
    match = next((m for m in matches if (m.groupdict().get('pct') or m.groupdict().get('pct2')) in non_null_pcts), matches[0])
    percentage = next(iter(non_null_pcts)) if non_null_pcts else None
    if percentage is None:
        return None, match[0]
    ratio = Decimal(percentage).scaleb(-2)
    return (format(ratio.normalize(), 'f'), match[0]) if 0 < ratio <= 1 else (None, None)


def _duration_months(notes):
    matches = []
    for clause in (c for row in notes for c in NOTE_BREAK.split(row)):
        for match in DURATION_MONTHS.finditer(clause):
            if not DURATION_UNCERTAINTY.search(clause[match.start():]):
                months = int(match.group('months'))
                if 1 <= months <= 240:
                    matches.append((months, match[0]))
    unique_months = {m for m, _ in matches}
    if len(unique_months) == 1:
        return matches[0]
    return None, None


def _contract_dates(body_rows):
    start_date, end_date = None, None
    for r in body_rows:
        if len(r) < 2:
            continue
        labels = r[:-1]
        val = r[-1].strip()
        m = re.fullmatch(r'(\d{4}-\d{2}-\d{2})', val)
        if not m:
            continue
        if any(c.strip() == '시작일' or c.strip().endswith('시작일') for c in labels):
            start_date = m.group(1)
        elif any(c.strip() == '종료일' or c.strip().endswith('종료일') for c in labels):
            end_date = m.group(1)
    return start_date, end_date


def _project_location(notes):
    for row in notes:
        m = re.search(r'(?:사업개요|공사개요|판매ㆍ공급지역)\s*[:：]?\s*([가-힣]+(?:특별시|광역시|특별자치시|특별자치도|도)\s+[가-힣]+(?:시|군|구)[^.\n]{0,40})', row)
        if m:
            return m.group(1).strip()
    return None


def _vat_basis(notes):
    bases = set()
    for note in (clause for row in notes for clause in NOTE_BREAK.split(row)):
        matches = list(VAT.finditer(note))
        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(note)
            tail = note[match.end():end]
            if not VAT_NEGATION.search(tail) and not VAT_UNCERTAINTY.search(tail):
                bases.add('included' if match[1] == '포함' else 'excluded')
    return bases.pop() if len(bases) == 1 else None


class _DisclosureFamily(HTMLParser):
    def __init__(self):
        super().__init__()
        self.count = 0
        self.active = False
        self.option = None
        self.entries = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'select' and attrs.get('id') == 'family':
            self.count += 1
            self.active = True
        elif tag == 'option' and self.active:
            receipt = re.fullmatch(r'rcpNo=([0-9]{14})', attrs.get('value') or '')
            self.option = (receipt[1], 'selected' in attrs, []) if receipt else None

    def handle_data(self, data):
        if self.option:
            self.option[2].append(data)

    def handle_endtag(self, tag):
        if tag == 'option' and self.option:
            receipt, selected, label = self.option
            self.entries.append((receipt, selected, ' '.join(''.join(label).split())))
            self.option = None
        elif tag == 'select':
            self.active = False
            self.option = None


def _predecessor(page, receipt, previous_date):
    family = _DisclosureFamily()
    family.feed(page)
    if family.count != 1 or family.active:
        return None
    selected = [(number, label) for number, active, label in family.entries if active]
    if len(selected) != 1 or selected[0][0] != receipt or classify(selected[0][1]) != 'corrected':
        return None
    candidates = [(number, label) for number, _, label in family.entries if
                  label.startswith(previous_date.replace('-', '.') + ' ') or
                  number.startswith(previous_date.replace('-', ''))]
    if len(candidates) != 1:
        return None
    number, label = candidates[0]
    if number.startswith(previous_date.replace('-', '')) and label.startswith(previous_date.replace('-', '.') + ' '):
        if classify(label) in ('initial', 'corrected'):
            return number
    return None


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
    name = (find('체결계약명') or find('세부내용') or find('판매ㆍ공급계약 내용')
            or find('계약명') or find('공사명'))
    amount_rows = [i for i, r in enumerate(rows) if len(r) >= 2 and '계약금액(원)' in r[:-1]]
    if not amount_rows:
        amount_rows = [i for i, r in enumerate(rows) if len(r) >= 2 and '계약금액 총액(원)' in r[:-1]]
    amounts = [rows[i][-1] for i in amount_rows]
    amount = amounts[0] if len(set(amounts)) == 1 else None
    if not name or not amount or not re.fullmatch(r'(?:0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)', amount):
        raise DartError('unsupported_document')
    body = [row for row in rows[amount_rows[-1] + 1:] if not (row and '정정 전' in row[0])]
    dates = [r[-1] for r in body if len(r) >= 2 and any(
        re.fullmatch(r'(?:\d+\.\s*)?계약\(수주\)일자?', c) for c in r[:-1])]
    notes = [' '.join(r) for r in body]
    vat = _vat_basis(notes)
    ratio, share_evidence = _share_evidence(notes)
    start_date, end_date = _contract_dates(body)
    dur_months, dur_evidence = _duration_months(notes)
    dur_basis = ('both' if (start_date and end_date and dur_months is not None)
                 else 'calendar_dates' if (start_date and end_date)
                 else 'relative_months' if dur_months is not None
                 else None)
    location = _project_location(notes)
    amount = amount.replace(',', '')
    total_amount = amount if ratio == '1' else None
    derived_total = (str(int((Decimal(amount) / Decimal(ratio)).quantize(Decimal('1'))))
                     if ratio and ratio != '1' and Decimal(ratio) > 0 else None)
    corrected_date = find('정정관련 공시서류제출일') if kind == 'corrected' else None
    reasons = ['signed_contract_missing', 'site_binding_unverified']
    if ratio != '1':
        reasons.extend(['scope_unverified', 'total_amount_unverified'])
    if share_evidence is None:
        reasons.append('amount_classification_unknown')
    if ratio is None:
        reasons.append('participation_unknown')
    if kind == 'corrected':
        reasons.append('amendment_predecessor_unverified')
    return {
        'source': 'opendart', 'corp_code': metadata['corp_code'],
        'company': metadata['corp_name'], 'receipt_no': metadata['rcept_no'],
        'title': metadata['report_nm'].strip(), 'disclosure_date': metadata['rcept_dt'],
        'classification': kind, 'project_name': name,
        'contracting_party': find('계약상대'), 'contract_date': dates[0] if len(dates) == 1 else None,
        'disclosed_amount_krw': amount,
        'total_amount_krw': total_amount,
        'derived_total_amount_krw': derived_total,
        'attributable_amount_krw': amount if share_evidence else None,
        'participation_ratio': ratio, 'contractor_share_evidence': share_evidence,
        'vat_basis': vat, 'contract_scope': 'disclosed_whole_contract' if ratio == '1' else None,
        'contract_start_date': start_date, 'contract_end_date': end_date,
        'construction_duration_months': dur_months, 'construction_duration_evidence': dur_evidence,
        'duration_basis': dur_basis, 'project_location': location,
        'amendment_original_date': corrected_date, 'amendment_receipt_no': None,
        'document_status': 'disclosure_available',
        'public_disclosure_url': PUBLIC_DISCLOSURE + receipt,
        'signed_contract_status': 'missing_evidence',
        'retrieved_at': retrieved_at or datetime.now(timezone.utc).isoformat(),
        'parser_version': VERSION, 'source_sha256': hashlib.sha256(document).hexdigest(),
        'unavailable_reasons': reasons,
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
        record = parse_disclosure(metadata, raw)
        if record['amendment_original_date']:
            previous = self._verified_predecessor(record)
            if previous:
                record['amendment_receipt_no'] = previous
                record['unavailable_reasons'].remove('amendment_predecessor_unverified')
        return record

    def _verified_predecessor(self, record):
        previous_date = record['amendment_original_date']
        try:
            if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', previous_date):
                return None
            receipt = record['receipt_no']
            if date.fromisoformat(previous_date) >= datetime.strptime(receipt[:8], '%Y%m%d').date():
                return None
            url = record['public_disclosure_url']
            with self.opener(url, timeout=3) as response:
                if response.geturl() != url:
                    return None
                page = response.read(MAX_BYTES + 1)
            if len(page) <= MAX_BYTES:
                return _predecessor(page.decode('utf-8-sig'), receipt, previous_date)
        except (OSError, ValueError):
            pass
        return None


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
