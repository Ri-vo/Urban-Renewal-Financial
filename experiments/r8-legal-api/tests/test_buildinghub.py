import json
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from buildinghub import arithmetic, identity_lookup, match_parcel, normalize, parcel, parse_page, probe
from hub_claims import HubClaims, GOCHEOK_PNU, child_totals, three_valued
from run_hub_backend import execute, backend, post
from services.screening_adapter import ScreeningService

class BuildingHubTests(unittest.TestCase):
    def setUp(self):
        self.claims=HubClaims()

    def test_exact_cadastral_tuple_and_block_not_parcel(self):
        row=dict(sigunguCd='11530',bjdongCd='10600',platGbCd='0',bun='148',ji='1')
        self.assertEqual(parcel(row),GOCHEOK_PNU)
        self.assertIsNone(parcel({**row,'platGbCd':'2'}))
        self.assertIsNone(parcel({**row,'ji':''}))
        self.assertIsNone(parcel({**row,'bun':'0000'}))

    def test_empty_error_and_invalid_page_are_distinct(self):
        xml=b'<response><header><resultCode>00</resultCode></header><body><totalCount>0</totalCount><pageNo>1</pageNo><numOfRows>20</numOfRows></body></response>'
        self.assertEqual(parse_page(xml,200)[0],'empty')
        self.assertEqual(parse_page(xml.replace(b'<pageNo>1</pageNo>',b''),200)[0],'invalid_schema')
        error=b'<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>20</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>'
        self.assertEqual(parse_page(error,200)[0],'permission_failure')
        self.assertEqual(parse_page(b'',429)[0],'quota_failure')

    def test_json_page_decimal_preservation(self):
        body=b'{"response":{"header":{"resultCode":"00"},"body":{"totalCount":1,"pageNo":2,"numOfRows":20,"items":{"item":{"platArea":123.45678901234567}}}}}'
        state,_,page,rows=parse_page(body,200)
        self.assertEqual((state,page['page'],str(rows[0]['platArea'])),('success',2,'123.45678901234567'))

    def test_budget_and_missing_key(self):
        with patch('buildinghub.requests.get') as get:
            for page,size in [(3,20),(1,21),(True,1)]:
                with self.assertRaises(ValueError):probe('building_permit',('11530','10600'),None,'key',page,size)
            self.assertEqual(probe('building_permit',('11530','10600'),None,None)[0]['outcome'],'missing_credential')
            get.assert_not_called()

    def test_identity_lookup_follows_reported_pages_with_explicit_budget(self):
        def saved_page(operation, region, lot, key, page=1, **options):
            return dict(operation=operation, outcome='success',
                        pagination=dict(page=page, page_size=20, total=45)), [{'page': page}]

        with patch('buildinghub.probe', side_effect=saved_page) as probe_page:
            lookup = identity_lookup('fixture-key', page_limit=3)
            probe_page.assert_not_called()
            result = list(lookup('housing_building', GOCHEOK_PNU))
            self.assertEqual([p['records'] for p in result], [[{'page': i}] for i in (1, 2, 3)])
            self.assertEqual(probe_page.call_args.args[:3],
                             ('housing_building', ('11530', '10600'), ('0148', '0001')))
            self.assertEqual(probe_page.call_args.kwargs, {'page': 3, 'page_limit': 3, 'lot_type': '0'})

    def test_one_to_many_and_duplicate_vs_conflicting_version(self):
        rows=next(e['records'] for e in self.claims.packet['events'] if e['case']=='gocheok_dated_lot' and e['operation']=='building_permit')
        self.assertEqual(len(match_parcel(rows+rows,GOCHEOK_PNU)['candidates']),7)
        changed=deepcopy(rows[0]);changed['provenance']['row_sha256']='0'*64
        self.assertEqual(match_parcel(rows+[changed],GOCHEOK_PNU)['state'],'ambiguous_version')
        self.assertEqual(match_parcel(rows,None)['candidates'],[])

    def test_actual_parent_totals_and_incomplete_pages(self):
        pages=[e for e in self.claims.packet['events'] if e['operation']=='housing_building' and e['case']=='gocheok_children']
        actual=child_totals(pages,'1018100016747',GOCHEOK_PNU)
        self.assertEqual(actual['count'],29)
        self.assertEqual(Fraction(actual['totals_m2']['archArea']),Fraction('6820.3287'))
        self.assertEqual(Fraction(actual['totals_m2']['vlRatEstmTotArea']),Fraction('90848.5408'))
        self.assertEqual(child_totals(pages[:1],'1018100016747',GOCHEOK_PNU)['state'],'blocked')
        bad=deepcopy(pages);bad[0]['records'][0]['identifiers']['mgmHsrgstPk']='different'
        self.assertEqual(child_totals(bad,'1018100016747',GOCHEOK_PNU)['state'],'blocked')

    def test_register_and_permit_actual_control_bcr_far(self):
        for op in ('register_title','building_permit'):
            row=next(e['records'][0] for e in self.claims.packet['events'] if e['operation']==op and e['case']=='regional_control')
            for metric in ('BCR','FAR'):
                self.assertEqual(arithmetic(row,metric)['state'],'agree')
            self.assertIsNone(row['legal_site_area_m2'])

    def test_missing_zero_conflict_and_grain(self):
        row=normalize('building_permit',dict(mgmPmsrgstPk='x',platArea='100',archArea='20',bcRat='0',
            archPmsDay='20260101',useAprDay='  '),{})
        self.assertEqual(row['invalid_dates'],[])
        self.assertEqual(arithmetic(row,'BCR')['reason'],'zero_quantities_not_independent_ratio_evidence')
        self.assertEqual(arithmetic({**row,'level':'building'},'BCR')['reason'],'area_scope_not_same_record')
        row=normalize('building_permit',dict(mgmPmsrgstPk='x',platArea='100',archArea='20',bcRat='20',
            archPmsDay='20260101',useAprDay='20250101'),{})
        self.assertTrue(row['date_conflict'])
        self.assertEqual(arithmetic(row,'BCR')['state'],'blocked')
        row['date_conflict']=False
        row['values']['bcRat']='20.0100000000000001'
        self.assertEqual(arithmetic(row,'BCR')['state'],'disagree')
        row['values']['bcRat']='20.01'
        self.assertEqual(arithmetic(row,'BCR')['state'],'agree')

    def test_three_valued_no_inferred_applicability(self):
        self.assertEqual(three_valued(True,None),'UNKNOWN')
        self.assertEqual(three_valued(None,False),'FALSE')
        self.assertEqual(three_valued(True,True),'TRUE')
        self.assertEqual(self.claims.packet['later_version_counterexample']['status'],'BLOCKED')

    def test_actual_http_claims_and_legal_gate(self):
        results={r['case']:(r['status'],r['body']) for r in execute()}
        self.assertEqual(results['observation'][1]['source_result']['scope'],'parcel_candidates_only')
        self.assertTrue(results['arithmetic'][1]['source_result']['footprint_matches_notice'])
        conditional=results['conditional'][1]['source_result']
        self.assertEqual(Fraction(conditional['bcr_exact_fraction']),Fraction(852540,42091))
        self.assertFalse(conditional['within_reference'])
        self.assertEqual(conditional['legal_applicability'],'UNKNOWN')
        self.assertIsNone(results['conditional'][1]['legal_threshold'])
        self.assertFalse(results['conditional'][1]['activation_enabled'])
        self.assertEqual(results['stale'][1]['source_result'],{'state':'stale','reason':'source_snapshot_changed'})
        self.assertEqual(results['cross_site'][1]['source_result']['state'],'blocked')
        self.assertEqual(results['injection'][0],400)
        self.assertEqual(results['legal'][1]['outcome'],'needs_expert')

    def test_default_server_does_not_publish_claims(self):
        with backend(ScreeningService()) as endpoint:
            code,_=post(endpoint,{'source_claim':{'site_id':'gocheok4','snapshot':self.claims.snapshot,'claim':'observation'}})
        self.assertEqual(code,400)

    def test_changed_evidence_invalidates_snapshot(self):
        snapshot=self.claims.snapshot
        self.claims.packet['independent_footprint_m2']='999'
        self.assertEqual(self.claims('gocheok4',snapshot,'arithmetic')['state'],'stale')

if __name__=='__main__':
    unittest.main()
