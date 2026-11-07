import sys
import unittest
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from administrative_crosswalk import compare_quantities, missing_anchor_reason
from hub_claims import HubClaims
from run_hub_backend import execute, backend, post
from services.data_adapter.service import digest
from services.screening_adapter import ScreeningService

class CrosswalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results={r['case']:r for r in execute()}

    def claim(self,name):
        row=self.results[name]
        self.assertEqual(row['status'],200)
        self.assertFalse(row['body']['activation_enabled'])
        self.assertIsNone(row['body']['legal_threshold'])
        return row['body']['source_result']

    def test_plot_parent_identity_preserves_seven_permits(self):
        view=self.claim('observation')['crosswalk']
        self.assertEqual(view['official_project_id'],'530900000056X73')
        self.assertEqual(view['permit_selection'],'ambiguous')
        self.assertEqual(len(view['records']['permit_plot']['candidates']),7)
        self.assertEqual(len(view['provider_children']['housing_building']),29)
        self.assertEqual(len(view['provider_children']['permit_building']),17)
        self.assertTrue(any(e['method']=='provider_parent_id_and_plot_tuple' and
                            e['left_id']=='1000000000000000880269' for e in view['relationships']))
        self.assertFalse(any(e['relationship']=='same_approval_version' and e['state']=='verified'
                             for e in view['relationships']))
        self.assertIsNone(view['approval_version'])

    def test_field_evidence_preserves_plot_grain_and_missing_counted_area(self):
        fields=self.claim('observation')['fields']
        plot=next(f for f in fields if f['evidence']['source_id']=='housing_plot' and f['source_path'].endswith('platArea'))
        self.assertEqual(plot['value'],'19')
        self.assertEqual(plot['evidence']['spatial_scope'],'plot')
        self.assertEqual(plot['evidence']['unit'],'m2')
        self.assertTrue(any(f['evidence']['status']=='unknown' and f['rejection_reason'] for f in fields))

    def test_actual_cross_source_comparison(self):
        result=self.claim('consistency')
        checks=result['checks']
        self.assertTrue(checks['footprint']['exact_equal'])
        self.assertEqual(Fraction(checks['total_gfa']['signed_difference']),Fraction('16.3370'))
        self.assertEqual(checks['counted_gfa']['state'],'blocked')
        self.assertEqual(checks['bcr_display']['precision_compatibility'],'compatible_nearest')
        self.assertEqual(checks['bcr_display']['publication_method'],'unknown')
        self.assertFalse(result['same_approval_version_verified'])

    def test_precision_tie_and_truncation_are_separate(self):
        self.assertEqual(compare_quantities('20.255','20.25',same_version=False,comparable='display',
                         decimal_places=2)['precision_compatibility'],'tie_policy_unknown')
        self.assertTrue(compare_quantities('20.259','20.25',same_version=False,comparable='display',
                        decimal_places=2)['truncated_display_compatible'])

    def test_transfer_observations_and_missing_evidence(self):
        for site in ('myeonmok7:lot1','guwol3:2025-309'):
            view=self.claim(f'{site}:observation')['crosswalk']
            self.assertEqual(view['state'],'limited')
            self.assertEqual(len(view['records']['register_title']['candidates']),1)
            self.assertTrue(any(e['right_id']=='building_permit' and e['reason']=='no_record_at_tested_anchor'
                                for e in view['relationships']))
            self.assertEqual(self.claim(f'{site}:consistency')['state'],'blocked')
            self.assertEqual(self.claim(f'{site}:arithmetic')['state'],'blocked')
        self.assertEqual(self.claim('myeonmok7:lot1:conditional')['scope'],'same_notice_displayed_values')
        self.assertEqual(self.claim('guwol3:2025-309:conditional')['state'],'blocked')

    def test_recomputed_token_cannot_authorize_altered_plot_evidence(self):
        claims=HubClaims()
        claims.crosswalk.plots[0]['outcome']='changed'
        with backend(ScreeningService(source_evaluator=claims)) as endpoint:
            status,result=post(endpoint,{'source_claim':{'site_id':'gocheok4','snapshot':claims.snapshot,'claim':'observation'}})
        self.assertEqual(status,200)
        self.assertEqual(result['source_result'],{'state':'stale','reason':'reviewed_evidence_binding_changed'})

    def test_conflicting_housing_identity_and_failed_permit_query_over_http(self):
        claims=HubClaims()
        site='gocheok4'
        case=claims.crosswalk.context['sites'][site]['case']
        events={e['operation']:e for e in claims.packet['events'] if e['case']==case}
        housing=events['housing_approval']['records']
        conflict=deepcopy(housing[0])
        conflict['provenance']['row_sha256']='0'*64
        housing.append(conflict)
        events['building_permit'].update(outcome='transport_failure',records=[],pagination=None)
        claims.crosswalk.context['bindings']['hub']=digest(claims.packet)
        with backend(ScreeningService(source_evaluator=claims)) as endpoint:
            for claim in ('observation','arithmetic'):
                status,body=post(endpoint,{'source_claim':{'site_id':site,'snapshot':claims.snapshot,'claim':claim}})
                self.assertEqual(status,200)
                self.assertFalse(body['activation_enabled'])
                self.assertIsNone(body['legal_threshold'])
                if claim=='arithmetic':
                    self.assertEqual(body['source_result']['state'],'blocked')
                    continue
                result=body['source_result']
                self.assertIsNone(result['housing'])
                self.assertIsNone(result['permit'])
                view=result['crosswalk']
                self.assertEqual(len(view['records']['housing_approval']['candidates']),2)
                self.assertEqual(view['provider_children']['housing_building'],[])
                self.assertTrue(any(e['reason']=='source_record_identity_conflict' for e in view['relationships']))
                self.assertTrue(any(e['right_id']=='building_permit' and e['reason']=='source_query_unavailable'
                                    for e in view['relationships']))
            status,body=post(endpoint,{'source_claim':{'site_id':'unreviewed-jurisdiction',
                                                      'snapshot':claims.snapshot,'claim':'observation'}})
            self.assertEqual(status,200)
            self.assertEqual(body['source_result'],{'state':'blocked','reason':'unsupported_site_scope'})

    def test_nonmatching_results_require_complete_anchor_query(self):
        event=dict(outcome='success',records=[{}],pagination={'total':2})
        self.assertEqual(missing_anchor_reason(event),'source_query_incomplete')
        event['pagination']['total']=1
        self.assertEqual(missing_anchor_reason(event),'no_exact_cadastral_match')

if __name__=='__main__':
    unittest.main()
