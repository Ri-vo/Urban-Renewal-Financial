"""Deterministic, opt-in research evaluator for versioned source claims."""
from fractions import Fraction
import json
from pathlib import Path
from copy import deepcopy

from buildinghub import arithmetic, match_parcel
from legal_api import document_comparison
from real_site import HERE, ROOT, source_at_reference
from services.data_adapter.service import digest

REPORT=HERE/'reports/buildinghub_evidence.json'
GOCHEOK_PNU='1153010600101480001'

def three_valued(*conditions):
    if any(x is not None and type(x) is not bool for x in conditions):
        raise ValueError('invalid_condition')
    return 'FALSE' if False in conditions else 'UNKNOWN' if None in conditions else 'TRUE'

def child_totals(pages,parent_id,pnu):
    """Provider-page completeness only. A returned row set is not a legal approval version."""
    if len(pages)!=2 or {p['pagination']['page'] for p in pages if p['pagination']}!={1,2}:
        return {'state':'blocked','reason':'incomplete_pages'}
    totals={p['pagination']['total'] for p in pages}
    page_sizes={p['pagination']['page_size'] for p in pages}
    rows=[r for p in pages for r in p['records']]
    if (len(totals)!=1 or len(page_sizes)!=1 or len(rows)!=next(iter(totals))
        or any(p['outcome']!='success' or p['operation']!='housing_building' for p in pages)
        or len({r['record_id'] for r in rows})!=len(rows)
        or any(not r['record_id'] or r['pnu']!=pnu or r['date_conflict'] or r['invalid_dates']
               or r['identifiers'].get('mgmHsrgstPk')!=parent_id for r in rows)):
        return {'state':'blocked','reason':'scope_count_version_or_parent_conflict'}
    keys=('archArea','totArea','vlRatEstmTotArea')
    if any(r['values'][k] is None for r in rows for k in keys):
        return {'state':'blocked','reason':'missing_child_area'}
    return dict(state='calculated',scope='returned_provider_child_set',count=len(rows),
                totals_m2={k:str(sum(Fraction(r['values'][k]) for r in rows)) for k in keys},
                legal_area_m2=None)

class HubClaims:
    def __init__(self,path=REPORT):
        self.packet=json.loads(Path(path).read_text(encoding='utf8'))
        self.site='gocheok4'

    @property
    def snapshot(self):
        return digest(self.packet)

    def __call__(self,site_id,snapshot,claim):
        if site_id!=self.site:
            return {'state':'blocked','reason':'unsupported_site_scope'}
        if snapshot!=self.snapshot:
            return {'state':'stale','reason':'source_snapshot_changed'}
        if claim not in ('observation','arithmetic','conditional'):
            raise ValueError('unsupported_claim')
        p=self.packet
        parents=[r for e in p['events'] if e['case']=='gocheok_dated_lot' and e['operation']=='housing_approval'
                 for r in match_parcel(e['records'],GOCHEOK_PNU)['candidates']]
        permits=[r for e in p['events'] if e['case']=='gocheok_dated_lot' and e['operation']=='building_permit'
                 for r in match_parcel(e['records'],GOCHEOK_PNU)['candidates']]
        permit=[r for r in permits if r['record_id']==p['conditional']['permit_record_id']]
        checked=[r for e in p['events'] if e['case']=='gocheok_date_recheck'
                 for r in e['records'] if r['record_id']==p['conditional']['permit_record_id']]
        if (len(parents)!=1 or len(permit)!=1 or len(checked)!=1
                or permit[0]['provenance']['row_sha256']!=checked[0]['provenance']['row_sha256']):
            return {'state':'blocked','reason':'ambiguous_or_missing_source_identity'}
        parent,permit=parents[0],checked[0]
        if claim=='observation':
            return dict(state='observed',scope='parcel_candidates_only',housing=deepcopy(parent),permit=deepcopy(permit),
                        plan_linked=False,reason='official_permit_and_notice_version_crosswalk_missing')
        pages=[e for e in p['events'] if e['case']=='gocheok_children' and e['operation']=='housing_building']
        aggregate=child_totals(pages,parent['record_id'],GOCHEOK_PNU)
        if claim=='arithmetic':
            return dict(state='calculated' if aggregate['state']=='calculated' else 'blocked',
                        housing_child_set=aggregate,permit_bcr=arithmetic(permit,'BCR'),
                        expected_footprint_m2=p['independent_footprint_m2'],
                        footprint_matches_notice=aggregate.get('totals_m2',{}).get('archArea')==str(Fraction(p['independent_footprint_m2'])),
                        page_hashes=[page['response_sha256'] for page in pages])
        rule=p['conditional']
        values=permit['values']
        decision=three_valued(permit['pnu']==GOCHEOK_PNU,permit['entity']=='building_permit',
                             not permit['date_conflict'] and not permit['invalid_dates'],
                             True if values['archArea'] is not None and values['platArea'] is not None else None)
        if decision!='TRUE':
            return dict(state='blocked',conditions=decision,reason='conditional_inputs_unavailable')
        out=document_comparison(values['archArea'],values['platArea'],rule['percent'])
        return dict(state='conditional',scenario_conditions=decision,legal_applicability='UNKNOWN',
                    inputs={'footprint_m2':values['archArea'],'site_area_m2':values['platArea']},
                    bcr_exact_fraction=str(Fraction(values['archArea'])*100/Fraction(values['platArea'])),
                    reference=deepcopy(rule),permit_evidence=deepcopy(permit['provenance']),
                    assumptions=['same permit row areas as reported','published rounded design ratio is a comparison reference, not a limit'],
                    within_reference=out['within_documented_limit'],
                    unresolved=['permit_notice_version_link','applicable_effective_date','same_legal_site','exceptions'])

def build_report(capture=None):
    private=HERE/'private/hub'
    events=(json.loads(Path(capture).read_text(encoding='utf8')) if capture else
            sum((json.loads((private/n).read_text(encoding='utf8')) for n in ('events.json','followup.json')),[]))
    summaries=[]
    for e in events:
        r=e['records']
        if e['case']=='regional_control':
            e['observed_fields']={k:sum(x['values'][k] is not None for x in r) for k in r[0]['values']} if r else {}
            e['ratio_checks']={m:{s:sum(arithmetic(x,m)['state']==s for x in r) for s in ('agree','disagree','blocked')}
                               for m in ('BCR','FAR')}
            # Keep only one actual control per call; counts refer to the full returned page.
            e['records']=sorted(r,key=lambda x:sum(arithmetic(x,m)['state']=='agree' for m in ('BCR','FAR')),reverse=True)[:1]
            e['retention']='one purposive control row; metrics computed on full page'
        else:
            e['retention']='all whitelisted fields; raw provider response not committed'
        if e['case'] in ('mm7_vicinity','gocheok_dated_lot','guwol_dated_lot'):
            pnu=e['params']['sigunguCd']+e['params']['bjdongCd']+'1'+e['params']['bun']+e['params']['ji']
            match=match_parcel(r,pnu)
            summaries.append(dict(case=e['case'],operation=e['operation'],API_SUCCESS=e['outcome'] in ('empty','success'),
                RECORD_FOUND=bool(r),IDENTITY_MATCHED='parcel_only' if match['candidates'] else 'unresolved',
                parcel_candidates=len(match['candidates']),FIELD_COMPLETE=sum(
                    all(x['values'][k] is not None and Fraction(x['values'][k])>0 for k in
                        ('platArea','archArea','vlRatEstmTotArea','bcRat','vlRat')) for x in r),
                ARITHMETIC_VERIFIED=sum(arithmetic(x,m)['state']=='agree' for x in r for m in ('BCR','FAR')),
                PLAN_LINKED=False,LEGAL_APPLICABILITY_VERIFIED=False))
    observed=json.loads((ROOT/'experiments/r2-screening-rules/evidence/observations.json').read_text(encoding='utf8'))
    prior=json.loads((ROOT/'services/screening_adapter/fixtures/gocheok4.json').read_text(encoding='utf8'))[0]['input']
    packet=dict(events=events,target_outcomes=summaries,independent_footprint_m2=prior['areas']['building_footprint_m2']['value'],
        conditional={'rule_id':'gocheok-design-bcr-reference','version':'2025-134-observed',
          'percent':observed['published_bcr_percent'],'unit':'%','source_kind':'published_design_ratio_not_limit',
          'jurisdiction':'11530','category':'housing_redevelopment','required_input_definitions':['permit_archArea','permit_platArea'],
          'zoning_condition':'unresolved_mixed_zoning','applicability_interval':None,'known_exceptions':'unresolved',
          'claim_type':'conditional','source':prior['evidence'],'permit_record_id':'1000000000000000880269'},
        later_version_counterexample=source_at_reference({'effective_date':'2026-09-18'},'2026-08-13'))
    REPORT.write_text(json.dumps(packet,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',type=Path)
    build_report(parser.parse_args().capture)
