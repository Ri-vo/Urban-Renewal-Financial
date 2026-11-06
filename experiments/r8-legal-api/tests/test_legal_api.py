import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock
from fractions import Fraction
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal_api import (request_spec, redact, capture, parse_response, normalize,
                       iso_date, quantities, temporal, evidence_for,
                       document_comparison, fallback_allowed, credentials)
from legal_api import reconcile_observations

BODY = '<법령><기본정보><법령ID>1</법령ID><법령명_한글>법</법령명_한글><공포일자>20260101</공포일자><시행일자>20260701</시행일자></기본정보><조문><조문단위 조문키="0001001"><조문번호>1</조문번호><조문여부>조문</조문여부><조문내용>건폐율 50퍼센트 이하</조문내용></조문단위></조문><부칙><부칙단위><부칙내용>경과조치</부칙내용></부칙단위></부칙></법령>'.encode()


def record():
    return dict(provider='A', target='eflaw', operation='body', outcome='success',
                endpoint='https://www.law.go.kr/DRF/lawService.do', params={'ID':'1'},
                response_sha256=hashlib.sha256(BODY).hexdigest(), retrieved_at='2026-11-07T00:00:00+00:00')


class LegalAPI(unittest.TestCase):
    def test_request_a(self):
        url, p = request_spec('A', 'eflaw', 'search', 'secret', nw=1, LID='1')
        self.assertTrue(url.endswith('lawSearch.do'))
        self.assertEqual(p['OC'], 'secret')
        self.assertEqual(p['nw'], 1)

    def test_request_b(self):
        url, p = request_spec('B', 'ordin', 'search', 'abc%2Bdef%3D', query='조례')
        self.assertTrue(url.endswith('ordinSearchList.do'))
        self.assertEqual(p['serviceKey'], 'abc+def=')
        self.assertNotIn('OC', p)

    def test_unsupported_operations(self):
        for provider, target, op in [('B','law','body'),('B','eflaw','search'),('A','fake','search'),('X','law','search')]:
            with self.subTest(provider=provider, target=target, op=op), self.assertRaises(ValueError):
                request_spec(provider,target,op,'secret')

    def test_request_guards(self):
        for args, kw in [(('A','eflaw','body','s'), {}), (('A','eflaw','body','s'), {'MST':'2'}),
                         (('A','law','search',None), {}), (('B','law','search','s'), {'nw':1}),
                         (('A','law','search','s'), {'OC':'override'})]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                request_spec(*args,**kw)

    def test_redacts_provider_owned_oc_and_encoded_secret(self):
        s=redact('OC=other-account&serviceKey=abc%2Bdef&key=x', ['abc+def'])
        self.assertNotIn('other-account',s)
        self.assertNotIn('abc',s)

    def test_html_permission_is_not_empty(self):
        p=parse_response('미신청된 목록/본문에 대한 접근입니다.'.encode(),200,'admrul','search')
        self.assertEqual(p['outcome'],'permission_failure')
        self.assertEqual(parse_response(b'Unauthorized',401,'law','search')['outcome'],'authentication_failure')
        self.assertEqual(parse_response(b'Forbidden',403,'law','search')['outcome'],'permission_failure')

    def test_provider_error_classes(self):
        for code, expected in [('20','permission_failure'),('30','authentication_failure'),('31','authentication_failure'),('22','quota_failure'),('12','provider_error')]:
            p=parse_response(f'<r><returnReasonCode>{code}</returnReasonCode></r>'.encode(),200,'law','search')
            self.assertEqual(p['outcome'],expected)

    def test_empty_and_invalid_lists(self):
        for text, outcome in [('<r><totalCnt>0</totalCnt></r>','empty'),('<r><totalCnt>1</totalCnt></r>','invalid_schema'),('<html/>','invalid_schema'),('<r><totalCnt>1</totalCnt><law/></r>','invalid_schema')]:
            self.assertEqual(parse_response(text.encode(),200,'law','search')['outcome'],outcome)

    def test_ordin_law_row(self):
        p=parse_response('<r><totalCnt>1</totalCnt><law><자치법규일련번호>123</자치법규일련번호></law></r>'.encode(),200,'ordin','search')
        self.assertEqual(p['outcome'],'success')

    def test_body_identity_required(self):
        self.assertEqual(parse_response(BODY,200,'eflaw','body')['outcome'],'success')
        self.assertFalse(parse_response(b'<r/>',200,'law','body')['schema_valid'])

    def test_transport_and_redacted_capture(self):
        session=Mock()
        session.get.side_effect=requests.ConnectionError('OC=must-not-escape')
        with tempfile.TemporaryDirectory() as d:
            r=capture('A','eflaw','search','secret',Path(d)/'body.xml',session=session)
        self.assertEqual(r['outcome'],'transport_failure')
        self.assertNotIn('must-not-escape',json.dumps(r))
        self.assertNotIn('secret',json.dumps(r))

    def test_capture_success_and_hashes(self):
        session=Mock()
        session.get.return_value=Mock(content=BODY,status_code=200,headers={'Content-Type':'application/xml'})
        with tempfile.TemporaryDirectory() as d:
            r=capture('A','eflaw','body','secret',Path(d)/'body.xml',session=session,ID='1')
        self.assertEqual(r['authentication'],'accepted')
        self.assertEqual(r['response_sha256'],hashlib.sha256(BODY).hexdigest())
        self.assertEqual(session.get.call_args.kwargs['allow_redirects'],False)

    def test_missing_config_does_not_send_request(self):
        session=Mock()
        r=capture('A','law','search',None,Path('unused.xml'),session=session)
        self.assertEqual(r['outcome'],'missing_credential')
        session.get.assert_not_called()

    def test_dates_not_interchangeable(self):
        n=normalize(BODY,record(),'대한민국')
        self.assertEqual(n['promulgation_date'],'2026-01-01')
        self.assertEqual(n['effective_date'],'2026-07-01')
        self.assertEqual(iso_date('2026.07.01'),'2026-07-01')
        with self.assertRaises(ValueError):iso_date('20260230')

    def test_identity_and_version_mismatch_block(self):
        for params,reason in [({'ID':'2'},'document_identity_mismatch'),({'MST':'2','efYd':'20260101'},'version_effective_date_mismatch')]:
            r={**record(),'params':params}
            n=normalize(BODY,r,'대한민국')
            self.assertEqual(n['reason'],reason)
            self.assertEqual(n['verification_status'],'blocked')

    def test_jurisdiction_mismatch(self):
        n=normalize(BODY,record(),'서울특별시')
        self.assertEqual(n['verification_status'],'blocked')

    def test_hierarchy_preserved_and_no_activation(self):
        n=normalize(BODY,record(),'대한민국')
        self.assertEqual(n['provisions'][0]['source_key'],'0001001')
        self.assertIn('건폐율 50퍼센트',n['provisions'][0]['text_xml'])
        self.assertFalse(n['activation_enabled'])
        self.assertIsNone(n['current_legal_threshold'])

    def test_list_cannot_be_promoted_to_body(self):
        with self.assertRaises(ValueError):normalize(BODY,{**record(),'operation':'search'},'대한민국')

    def test_temporal_always_preserves_missing_prerequisites(self):
        n=normalize(BODY,record(),'대한민국')
        for day in ['2026-06-30','2026-07-01','2026-11-07']:
            r=temporal(n,day)
            self.assertEqual(r['status'],'blocked')
            self.assertIsNone(r['applicable_value'])
        self.assertIn('not_yet_effective',temporal(n,'2026-06-30')['reasons'])

    def test_missing_supplements(self):
        r=temporal({'effective_date':None,'supplements_xml':[]},'2026-11-07')
        self.assertIn('supplementary_provisions_unavailable',r['reasons'])
        self.assertIn('missing_effective_date',r['reasons'])

    def test_quantities_are_only_candidates(self):
        x=quantities('50퍼센트 10미터 1000제곱미터 200세대')
        self.assertEqual([(v['value'],v['unit']) for v in x],[('50','퍼센트'),('10','미터'),('1000','제곱미터'),('200','세대')])
        self.assertTrue(all(v['status']=='candidate_only' for v in x))
        self.assertEqual(quantities('1천300퍼센트 1,300퍼센트'),[])

    def test_independent_rational_oracle_and_boundary(self):
        for percent in ['50','250','300']:
            expected=Fraction(1000)*Fraction(percent)/100
            r=document_comparison(str(expected.numerator//expected.denominator),'1000',percent)
            self.assertTrue(r['within_documented_limit'])
            over= {'50':'500.0001','250':'2500.0001','300':'3000.0001'}[percent]
            self.assertFalse(document_comparison(over,'1000',percent)['within_documented_limit'])
            self.assertEqual(r['legal_outcome'],'needs_expert')

    def test_invalid_numbers(self):
        for num,den in [('NaN','1000'),('1e3','1000'),('500','0'),('-1','1000')]:
            with self.assertRaises(ValueError):document_comparison(num,den,'50')

    def test_evidence_compatibility(self):
        e=evidence_for(normalize(BODY,record(),'대한민국'),'1','2026-11-07')
        self.assertEqual(e['state'],'observed')
        self.assertEqual(e['site_id'],'research:unassigned')
        self.assertEqual(e['sha256'],hashlib.sha256(BODY).hexdigest())

    def test_fallback_scope_and_failures(self):
        eq={'verified':True,'operation':'search','target':'law','query':'q','comparison_hash':'a'*64}
        self.assertTrue(fallback_allowed('transport_failure',eq,'search','law','q'))
        for outcome in ['authentication_failure','permission_failure','empty','invalid_schema','success']:
            self.assertFalse(fallback_allowed(outcome,eq,'search','law','q'))
        self.assertFalse(fallback_allowed('transport_failure',eq,'body','law','q'))
        self.assertFalse(fallback_allowed('transport_failure',eq,'search','ordin','q'))
        self.assertFalse(fallback_allowed('transport_failure',eq,'search','law','other'))

    def test_conflicts_and_distinct_source_kinds(self):
        a=dict(jurisdiction='서울특별시',parameter='FAR',kind='ordinance',version='1',zone='제3종',value='250',unit='%')
        self.assertEqual(reconcile_observations([a,{**a,'value':'300'}])['status'],'blocked')
        self.assertEqual(reconcile_observations([a,{**a,'value':'270','kind':'project_decision'}])['status'],'observations_only')
        self.assertIsNone(reconcile_observations([a])['current_legal_threshold'])

    def test_saved_integrity(self):
        with self.assertRaises(ValueError):normalize(BODY,{**record(),'saved_sha256':'0'*64},'대한민국')

    def test_real_source_fixtures_and_manual_oracle(self):
        base=Path(__file__).resolve().parents[1]
        checks=json.loads((base/'fixtures/manual_checks.json').read_text(encoding='utf8'))
        import xml.etree.ElementTree as ET
        for check in checks:
            with self.subTest(source=check['source'],provision=check['provision']):
                path=base/'fixtures'/(check['source']+'.xml')
                provenance=json.loads(path.with_suffix('.provenance.json').read_text(encoding='utf8'))
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),provenance['excerpt_sha256'])
                root=ET.fromstring(path.read_bytes())
                node=next(n for n in root.iter() if n.tag in ('조','조문단위') and n.findtext('조문번호')==check['provision'])
                line=next(t for t in '\n'.join(node.itertext()).splitlines() if check['zone'] in t)
                self.assertEqual(quantities(line)[-1]['value'],check['value'])
                expected=Fraction(check['denominator_m2'])*Fraction(check['value'])/100
                self.assertEqual(expected,Fraction(check['independent_max_m2']))

    def test_published_metrics_and_temporal_pairs(self):
        base=Path(__file__).resolve().parents[1]/'reports'
        calls=json.loads((base/'live_calls.json').read_text(encoding='utf8'))
        metrics=json.loads((base/'metrics.json').read_text(encoding='utf8'))
        self.assertEqual(metrics['calls'],len(calls))
        self.assertEqual(sum(c['outcome']=='success' for c in calls),49)
        pairs=json.loads((base/'temporal_validation.json').read_text(encoding='utf8'))
        self.assertEqual(len(pairs),8)
        self.assertTrue(all(p['historical_effective']<p['current_effective'] for p in pairs))
        self.assertTrue(all(p['applicability']['status']=='blocked' for p in pairs))


if __name__ == '__main__':unittest.main()
