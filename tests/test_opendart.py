"""Synthetic fixtures: not evidence of actual contracts or API availability."""
from io import BytesIO
import json
import socket
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from services.review_ui.opendart import DartError, OpenDartDisclosureProvider, parse_disclosure, review_response

META = {'corp_code': '00000001', 'corp_name': '가상건설', 'rcept_no': '20250101000001',
        'rcept_dt': '20250101', 'report_nm': '단일판매ㆍ공급계약체결'}

def archive(vat='VAT 제외', extra='', corrected=False, *, previous='2024-01-01',
            date_label='계약(수주)일자', earlier_notes=''):
    correction = (f'<table><tr><td>2. 정정관련 공시서류제출일</td><td>{previous}</td></tr>'
                  f'<tr><td>정정 전 주석</td><td>{earlier_notes}</td></tr></table>') if corrected else ''
    content = f'''<html><body>{correction}<table>
    <tr><td>- 체결계약명</td><td>가상 재개발</td></tr>
    <tr><td>2. 계약내역</td><td>계약금액(원)</td><td>1,234,000</td></tr>
    <tr><td>3. 계약상대</td><td>가상조합</td></tr>
    <tr><td>7. {date_label}</td><td>2025-01-01</td></tr>
    <tr><td>9. 기타</td><td>{vat} {extra}</td></tr></table></body></html>'''
    buf = BytesIO()
    with ZipFile(buf, 'w') as z: z.writestr('document.xml', content)
    return buf.getvalue()

class Tests(unittest.TestCase):
    def test_initial_and_corrected_are_distinct_and_values_not_conflated(self):
        a = parse_disclosure(META, archive(extra='시공사 지분율 40%'))
        b = parse_disclosure({**META, 'rcept_no': '20250202000002', 'report_nm': '[기재정정]단일판매ㆍ공급계약체결'}, archive(corrected=True))
        self.assertEqual((a['classification'], b['classification']), ('initial', 'corrected'))
        self.assertEqual(b['amendment_original_date'], '2024-01-01')
        self.assertIsNone(b['amendment_receipt_no'])
        self.assertEqual(a['disclosed_amount_krw'], '1234000')
        self.assertIsNone(a['total_amount_krw']); self.assertIsNone(a['attributable_amount_krw'])
        self.assertIsNone(a['participation_ratio']); self.assertEqual(a['vat_basis'], 'excluded')
        self.assertEqual(len(a['source_sha256']), 64)

    def test_vat_ambiguity_scope_and_missing_contract(self):
        a = parse_disclosure(META, archive(vat='VAT 제외. VAT 포함.', extra='주택 및 상가 혼합 공사'))
        self.assertIsNone(a['vat_basis']); self.assertIsNone(a['contract_scope'])
        self.assertEqual(a['signed_contract_status'], 'missing_evidence')
        self.assertIsNone(parse_disclosure(META, archive(vat='확인되지 않음'))['vat_basis'])
        self.assertIsNone(parse_disclosure(META, archive(vat='VAT 포함되지 않음'))['vat_basis'])

    def test_vat_aliases_and_nonassertions(self):
        for wording, expected in [
            ('부가세 제외', 'excluded'), ('부가세 별도', 'excluded'), ('부가세 포함 금액입니다', 'included'),
            ('부가세 포함 금액이 아님', None), ('부가세 별도인지 확인 중', None),
            ('부가세 제외 여부 미정', None), ('VAT 제외 금액으로 추정', None),
            ('VAT 제외. 부가세 포함.', None),
        ]:
            with self.subTest(wording=wording):
                self.assertEqual(parse_disclosure(META, archive(vat=wording))['vat_basis'], expected)

    def test_contract_date_accepts_both_exact_labels(self):
        for label, expected in [('계약(수주)일자', '2025-01-01'), ('계약(수주)일', '2025-01-01'),
                                ('예정 계약(수주)일', None)]:
            with self.subTest(label=label):
                self.assertEqual(parse_disclosure(META, archive(date_label=label))['contract_date'], expected)

    def test_attribution_requires_explicit_current_amount_binding(self):
        metadata = {**META, 'report_nm': '[기재정정]' + META['report_nm']}
        wording = '상기 2항의 계약금액은 총도급액 2,468,000원에서 당사분 50%에 해당되는 금액이며'
        record = parse_disclosure(metadata, archive(vat='VAT 포함', extra=wording + ' VAT 포함', corrected=True,
            earlier_notes='상기 2항의 계약금액은 당사분 25%에 해당하는 금액임. VAT 제외.'))
        self.assertEqual(record['vat_basis'], 'included')
        self.assertEqual(record['participation_ratio'], '0.5')
        self.assertEqual(record['attributable_amount_krw'], record['disclosed_amount_krw'])
        self.assertEqual(record['contractor_share_evidence'], wording)
        self.assertIsNone(record['total_amount_krw'])
        self.assertNotIn('participation_unknown', record['unavailable_reasons'])
        self.assertNotIn('amount_classification_unknown', record['unavailable_reasons'])
        for note in ('매출액 대비 50%. 공정률 25%. 다른 현장 당사분 30%에 해당하는 금액임.',
                     '상기 계약금액은 당사분 50%에 해당하는 금액이 아님.',
                     '상기 계약금액은 당사분 101%에 해당하는 금액임.'):
            with self.subTest(note=note):
                record = parse_disclosure(META, archive(extra=note))
                self.assertIsNone(record['attributable_amount_krw'])
                self.assertIsNone(record['participation_ratio'])

    def test_attributable_amount_can_be_confirmed_without_a_scalar_ratio(self):
        for note in ('상기 계약금액은 총 계약금액 2억원 중 당사분에 해당하는 금액임.',
                     '상기 계약금액의 구성내역은 아래와 같습니다. (부가세 제외) '
                     '· 우선공사분 : 전체 100억원 중 당사분(40%) 40억원 '
                     '· 본공사분 : 전체 200억원 중 당사분(45%) : 90억원'):
            with self.subTest(note=note):
                record = parse_disclosure(META, archive(extra=note))
                self.assertEqual(record['attributable_amount_krw'], '1234000')
                self.assertIsNone(record['participation_ratio'])
                self.assertIsNone(record['total_amount_krw'])
                self.assertIn('participation_unknown', record['unavailable_reasons'])

    def test_version_chain_uses_official_family_and_unique_predecessor(self):
        original, first, second, latest = ('20240101000001', '20240201000001', '20240301000001', '20240401000001')
        numbers = (latest, second, first, original)
        base = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='
        report = META['report_nm']
        calls = []

        def family(current, entries):
            options = []
            for number in entries:
                label = ('' if number == original else '[정정] ') + report
                displayed = f'{number[:4]}.{number[4:6]}.{number[6:8]}'
                selected = ' selected' if number == current else ''
                options.append(f'<option value="rcpNo={number}"{selected}>{displayed}&nbsp; {label}</option>')
            return '<select id="family">' + ''.join(options) + '</select>'

        class Page(BytesIO):
            def geturl(self): return self.url

        def document(current, date, html=None, fail=False):
            def opener(url, timeout):
                calls.append(url)
                self.assertEqual(url, base + current)
                self.assertEqual(timeout, 3)
                if fail:
                    raise TimeoutError
                page = Page((html if html is not None else family(current, numbers)).encode())
                page.url = url
                return page
            provider = OpenDartDisclosureProvider('ignored', opener)
            provider._get = lambda *args: archive(corrected=True, previous=date)
            return provider.document({**META, 'rcept_no': current, 'rcept_dt': current[:8],
                                      'report_nm': '[기재정정]' + report})

        for current, date, preceding in ((latest, '2024-03-01', second), (second, '2024-02-01', first),
                                         (first, '2024-01-01', original)):
            record = document(current, date)
            self.assertEqual(record['amendment_receipt_no'], preceding)
            self.assertEqual(record['amendment_original_date'], date)
            self.assertNotIn('amendment_predecessor_unverified', record['unavailable_reasons'])
        self.assertEqual(len(calls), 3)

        missing = family(latest, (latest, first, original))
        ambiguous = family(latest, (*numbers, '20240301000002'))
        wrong_page = family(second, numbers)
        wrong_selector = family(latest, numbers).replace('id="family"', 'id="doc"')
        for html in (missing, ambiguous, wrong_page, wrong_selector, None):
            record = document(latest, '2024-03-01', html, fail=html is None)
            self.assertIsNone(record['amendment_receipt_no'])
            self.assertEqual(record['disclosed_amount_krw'], '1234000')
            self.assertIn('amendment_predecessor_unverified', record['unavailable_reasons'])
        self.assertIsNone(document(first, '2024-02-01')['amendment_receipt_no'])
        self.assertEqual(len(calls), 8)

    def test_unsupported_and_malformed(self):
        with self.assertRaises(DartError): parse_disclosure(META, b'not zip')
        with self.assertRaises(DartError): parse_disclosure({**META, 'report_nm': '사업보고서'}, archive())
        with self.assertRaises(DartError): parse_disclosure(META, archive().replace(b'PK', b'NO'))

    def test_public_disclosure_and_signed_contract_are_distinct(self):
        class Fake:
            def corporations(self): return {'00000001': '가상건설'}
            def search(self, *args): return [META], False
            def document(self, m): return parse_disclosure(m, archive())
        result = review_response(Fake(), '00000001', '20250101', '20250131')
        item = result['evidence'][0]
        self.assertEqual(item['disclosed_amount_krw'], '1234000')
        self.assertEqual(item['amount_access'], 'public')
        self.assertEqual(item['document_access'], 'public_disclosure')
        self.assertEqual(item['public_disclosure_url'], 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20250101000001')
        self.assertEqual(item['signed_contract_status'], 'missing_evidence')
        self.assertFalse(any('signed_contract' in k and k.endswith('url') for k in item))
        self.assertIsNone(result['comparison']); self.assertIn('scope', result['comparison_reason'])

    def test_voluntary_label_vat_separate_and_correction_table(self):
        data = archive(vat='부가가치세 별도')
        with ZipFile(BytesIO(data)) as z: source = z.read('document.xml').decode()
        source = source.replace('체결계약명', '세부내용').replace('<tr><td>2. 계약내역',
            '<tr><td>정정 전 계약금액(원)</td><td>999</td><td>1,234,000</td></tr><tr><td>2. 계약내역')
        buf = BytesIO()
        with ZipFile(buf, 'w') as z: z.writestr('document.xml', source)
        item = parse_disclosure({**META, 'report_nm': '[기재정정]단일판매ㆍ공급계약체결(자율공시)'}, buf.getvalue())
        self.assertEqual(item['project_name'], '가상 재개발')
        self.assertEqual(item['disclosed_amount_krw'], '1234000')
        self.assertEqual(item['vat_basis'], 'excluded')
        with self.assertRaises(DartError):
            parse_disclosure({**META, 'rcept_no': '12345678901234&next=bad'}, buf.getvalue())

    def test_unsupported_entry_has_no_amount_or_document_url(self):
        class Fake:
            def corporations(self): return {'00000001': '가상건설'}
            def search(self, *args): return [META], False
            def document(self, m): raise DartError('unsupported_document')
        reply = review_response(Fake(), '00000001', '20250101', '20250131')
        self.assertEqual(reply['state'], 'unavailable')
        self.assertEqual(reply['evidence'][0]['state'], 'unsupported_document')
        self.assertNotIn('disclosed_amount_krw', reply['evidence'][0])
        self.assertNotIn('public_disclosure_url', reply['evidence'][0])

    def test_api_timeout_and_malformed(self):
        def timeout(*args, **kwargs): raise socket.timeout()
        p = OpenDartDisclosureProvider('secret', timeout)
        with patch('services.review_ui.opendart.time.sleep'):
            with self.assertRaises(DartError) as e: p.search('00000001', '20250101', '20250131')
        self.assertEqual(str(e.exception), 'timeout'); self.assertNotIn('secret', str(e.exception))
        p._get = lambda *args: b'not json'
        with self.assertRaises(DartError) as e: p.search('00000001', '20250101', '20250131')
        self.assertEqual(str(e.exception), 'malformed_response')

    def test_pagination_and_corrections_retained(self):
        p = OpenDartDisclosureProvider('secret')
        pages = [dict(status='000', total_page=2, list=[META]), dict(status='000', total_page=2,
            list=[{**META, 'rcept_no':'20250102000002', 'report_nm':'[기재정정]단일판매ㆍ공급계약체결'}])]
        p._get = lambda *args: json.dumps(pages.pop(0)).encode()
        result, truncated = p.search('00000001', '20250101', '20250131')
        self.assertEqual(len(result), 2); self.assertFalse(truncated)

    def test_kosdaq_format_duration_and_whole_vs_jv_share(self):
        kosdaq_html = '''<html><body><table>
        <tr><td>1. 판매ㆍ공급계약 내용</td><td>가상2구역 재개발정비사업</td></tr>
        <tr><td>계약금액 총액(원)</td><td>500,000,000</td></tr>
        <tr><td>3. 계약상대방</td><td>가상2구역재개발정비사업조합</td></tr>
        <tr><td>5. 계약기간</td><td>시작일</td><td>2026-03-01</td></tr>
        <tr><td>종료일</td><td>2029-02-28</td></tr>
        <tr><td>7. 계약(수주)일자</td><td>2026-02-15</td></tr>
        <tr><td>9. 기타</td><td>- 사업개요 : 서울특별시 구로구 고척동 100번지 일대 - 상기 2항의 계약금액은 총 계약금액 10억원 중 당사분 50%에 해당하는 금액이며 부가세 별도임 - 공사기간은 실착공일로부터 36개월임.</td></tr>
        </table></body></html>'''
        buf = BytesIO()
        with ZipFile(buf, 'w') as z:
            z.writestr('document.xml', kosdaq_html)
        rec = parse_disclosure(META, buf.getvalue())
        self.assertEqual(rec['project_name'], '가상2구역 재개발정비사업')
        self.assertEqual(rec['disclosed_amount_krw'], '500000000')
        self.assertEqual(rec['participation_ratio'], '0.5')
        self.assertIsNone(rec['total_amount_krw'])
        self.assertEqual(rec['derived_total_amount_krw'], '1000000000')
        self.assertEqual(rec['contract_start_date'], '2026-03-01')
        self.assertEqual(rec['contract_end_date'], '2029-02-28')
        self.assertEqual(rec['construction_duration_months'], 36)
        self.assertEqual(rec['duration_basis'], 'both')
        self.assertEqual(rec['vat_basis'], 'excluded')
        self.assertIn('서울특별시 구로구', rec['project_location'])


class HttpTests(unittest.TestCase):
    def test_read_only_http_response_and_server_access_policy(self):
        from http.server import ThreadingHTTPServer
        from threading import Thread
        from urllib.request import urlopen
        from services.review_ui.server import Handler
        class Fake:
            def corporations(self): return {'00000001': '가상건설'}
            def search(self, *args): return [META], False
            def document(self, m): return parse_disclosure(m, archive())
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True); thread.start()
        try:
            with patch('services.review_ui.server.DART_PROVIDER', Fake()):
                with urlopen(f'http://127.0.0.1:{server.server_port}/api/review/contract-disclosures?corp_code=00000001&start=20250101&end=20250131') as response:
                    result = json.load(response)
            self.assertEqual(result['state'], 'success')
            self.assertEqual(result['evidence'][0]['disclosed_amount_krw'], '1234000')
            self.assertEqual(result['evidence'][0]['document_access'], 'public_disclosure')
            self.assertTrue(result['evidence'][0]['public_disclosure_url'].endswith(META['rcept_no']))
            self.assertEqual(result['evidence'][0]['signed_contract_status'], 'missing_evidence')
            self.assertIsNone(result['comparison'])
            review = result['site_review']
            self.assertIsNone(review['session_id'])
            self.assertIsNone(review['f05'])
            self.assertEqual(review['assessments'][0]['receipt_no'], META['rcept_no'])
            self.assertEqual(review['assessments'][0]['bindings'][0]['status'], 'unmatched')
        finally:
            server.shutdown(); server.server_close(); thread.join(2)

if __name__ == '__main__': unittest.main()
