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

def archive(vat='VAT 제외', extra='', corrected=False):
    correction = '<tr><td>2. 정정관련 공시서류제출일</td><td>2024-01-01</td></tr>' if corrected else ''
    content = f'''<html><body><table>{correction}
    <tr><td>- 체결계약명</td><td>가상 재개발</td></tr>
    <tr><td>2. 계약내역</td><td>계약금액(원)</td><td>1,234,000</td></tr>
    <tr><td>3. 계약상대</td><td>가상조합</td></tr>
    <tr><td>7. 계약(수주)일자</td><td>2025-01-01</td></tr>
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
        finally:
            server.shutdown(); server.server_close(); thread.join(2)

if __name__ == '__main__': unittest.main()
