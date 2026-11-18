"""Export the quoted-.env retry and the first successful legal-dong building sample."""
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import ROOT,dump,table
from processing.normalize import normalize_buildings, pnu


def main():
    dest=ROOT/'reports/quoted-20261105';entries=[]
    for folder,filename in [('quoted-retry-20261105','raw_manifest.json'),('quoted-building-20261105','building_probe.json')]:
        recorded=json.loads((ROOT/'runs'/folder/'reports'/filename).read_text(encoding='utf8'))
        for original in recorded if isinstance(recorded,list) else [recorded]:
            entry={**original,'observation_stage':folder,'body_committed':original['kind'] not in ('catalog','xlsx')}
            if entry['body_committed']:
                body=(ROOT/'runs'/folder/'data/raw'/entry['saved_path']).read_bytes()
                assert hashlib.sha256(body).hexdigest()==entry['saved_sha256']
                name='quoted-'+entry['source']+'.txt'
                (ROOT/'data/samples'/name).write_bytes(body)
                entry['sample_path']='data/samples/'+name
            entries.append(entry)
    dump(dest/'raw_manifest.json',entries)
    entry=next(e for e in entries if e['source']=='building-gocheok-dong')
    body=(ROOT/entry['sample_path']).read_bytes()
    items=[{e.tag:(e.text or '') for e in item} for item in ET.fromstring(body).iter('item')]
    records=normalize_buildings(items,entry)
    dump(ROOT/'data/processed/building_dong_observed_sample.json',{'scope':'Gocheok legal-dong first page; not Gocheok4 parcel/site membership',
         'total_count':entry['total_count'],'retrieved_count':len(records),'records':records,
         'legal_accuracy':'not_verified','commercial_operation_approval':'not_verified',
         'fallback':'B_conditional_dong_reference_sample_only;site_enrichment_not_verified'})
    metrics=[]
    def metric(name,n,d,note):
        metrics.append({'metric':name,'numerator':n,'denominator':d,'value':n/d if n is not None and d else None,
                        'scope':'Gocheok_dong_first_page_10_records','note':note})
    n=len(records)
    metric('retrieved_fraction',n,entry['total_count'],'API reported count; not site/spatial population coverage')
    for field in ('building_pk','address','road_address','main_use','building_name','pnu','site_area_m2','building_area_m2','gross_floor_area_m2'):
        metric('completeness:'+field,sum(r[field] is not None for r in records),n,'parsed presence; numeric zero retained separately')
    for field in ('site_area_m2','building_area_m2','gross_floor_area_m2'):
        metric('zero_values:'+field,sum(r[field]==0 for r in records),n,'zero is source value; not proof of usable land/development area')
    counts=Counter(r['building_pk'] for r in records if r['building_pk'])
    metric('duplicate_PK_excess',sum(v-1 for v in counts.values()),n,'provider PK, not old/new PK conversion validation')
    metric('derived_PNU_syntax',sum(pnu(r['pnu']) is not None for r in records),n,'syntax and source components only; not independently verified existence/match')
    for name in ('independent_PNU_match','site_spatial_coverage','geometry_validity','area_relative_error','freshness'):
        metric(name,None,None,'independent site/PNU/geometry/area/date evidence absent; crtnDay is not source as-of date')
    table(dest/'building_quality_metrics.csv',metrics)
    api=[e for e in entries if e['kind'] not in ('catalog','xlsx')]
    dump(dest/'summary.json',{'http_requests':len(entries),'api_attempts':len(api),'data_successes':sum(e['outcome'] in ('success','empty') for e in api),
         'building_records':n,'building_total_count':entry['total_count'],'building_unique_PKs':len(counts),
         'derived_unique_PNUs':len({r['pnu'] for r in records if r['pnu']}),'pnu_match_rate':None,
         'quote_equivalence':{'v_world_api':True,'data_go_api':True},
         'quote_causality':'Not established: quoted and unquoted parsed values are equal. No credential values retained.',
         'first_requested_at':min(e['requested_at'] for e in entries),'last_requested_at':max(e['requested_at'] for e in entries)})
    print((dest/'summary.json').read_text(encoding='utf8'))


if __name__=='__main__':
    main()
