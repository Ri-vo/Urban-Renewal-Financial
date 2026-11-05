"""Export small, redacted keyed-attempt evidence without overwriting v1 observations."""
import hashlib
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from acquisition.http import classify
from run import ROOT, dump, table


def main():
    report=ROOT/'reports/keyed-20261105'
    samples=ROOT/'data/samples'
    entries=[]
    inputs=[('initial_encoded','keyed-initial','raw_manifest.json'),
            ('decoded','keyed-decoded','raw_manifest.json'),
            ('bounded_retry','keyed-decoded','building_retry.json'),
            ('required_dong_query','keyed-building-valid','building_probe.json')]
    for stage,folder,filename in inputs:
        path=ROOT/'runs'/folder/'reports'/filename
        observed=json.loads(path.read_text(encoding='utf8'))
        for original in observed if isinstance(observed,list) else [observed]:
            entry={**original,'observation_stage':stage}
            entry['credential_sent']=any(k.lower() in ('key','servicekey') for k in entry['params'])
            entry['original_classification']={k:entry.get(k) for k in ('outcome','service_code','message')}
            raw=ROOT/'runs'/folder/'data/raw'/entry['saved_path']
            body=raw.read_bytes()
            assert hashlib.sha256(body).hexdigest()==entry['saved_sha256']
            entry.update(classify(entry['http_status'],body,entry['kind']))
            entry['body_committed']=entry['kind'] not in ('catalog','xlsx')
            if entry['body_committed']:
                name='keyed-'+stage+'-'+entry['saved_path']
                (samples/name).write_bytes(body)
                entry['sample_path']='data/samples/'+name
            entries.append(entry)
    dump(report/'raw_manifest.json',entries)
    api=[x for x in entries if x['kind'] not in ('catalog','xlsx')]
    metrics=[]
    for stage in sorted({e['observation_stage'] for e in api}):
        attempts=[e for e in api if e['observation_stage']==stage]
        successes=sum(e['outcome'] in ('success','empty') for e in attempts)
        metrics.append({'metric':'data_request_success','stage':stage,'numerator':successes,'denominator':len(attempts),'value':successes/len(attempts),'region':'Guro/Gocheok authentication or dong diagnostic only','reference_period':'202606 market; other data reference unknown'})
    successes=sum(e['outcome'] in ('success','empty') for e in api)
    metrics.append({'metric':'data_request_success','stage':'all_keyed_attempts','numerator':successes,'denominator':len(api),'value':successes/len(api),'region':'mixed diagnostics; not population coverage','reference_period':'mixed; no records'})
    table(report/'quality_metrics.csv',metrics)
    dump(report/'summary.json',{'http_requests':len(entries),'api_attempts':len(api),'data_successes':successes,
         'catalogue_requests':sum(x['kind']=='catalog' for x in entries),
         'xlsx_requests':sum(x['kind']=='xlsx' for x in entries),
         'corrected_encoding_api_attempts':sum(x['observation_stage']!='initial_encoded' for x in api),
         'scope':'Repeated authentication and bounded building diagnostics, not spatial/market population samples',
         'first_requested_at':min(x['requested_at'] for x in entries),'last_requested_at':max(x['requested_at'] for x in entries),
         'market_records':None,'building_records':None,'geometry_records':None,'pnu_population':None,
         'note':'Original outcomes preserved; corrected classifier additionally recognizes JSON resultCode00 with missing body as invalid_schema. No totalCount means not a valid zero-record response.'})
    table(report/'source_matrix.csv',[
        {'source':'parcel_WFS_WMS','result':'INCORRECT_KEY','status':'key_provided_but_rejected','fallback':'C_pending_authorized_manual_geometry;automatic_D'},
        {'source':'zone_land_use','result':'INCORRECT_KEY','status':'key_provided_but_rejected;layer_query_not_validated','fallback':'D'},
        {'source':'building','result':'HTTP403/30 before encoding fix;HTTP503/05 then JSON00_body_without_totalCount then HTTP200_empty_body','status':'data_unavailable;approval_not_confirmed','fallback':'D'},
        {'source':'market','result':'HTTP403/30 before_and_after_encoding_fix','status':'service_key_not_registered_response;actual_approval_unknown','fallback':'D'},
        {'source':'OA_XLSX','result':'4_of_4_downloads_success_across_two_observations','status':'same_472_and_496_rows','fallback':'B'},
    ])
    print({'requests':len(entries),'api_attempts':len(api),'successes':successes})


if __name__=='__main__':
    main()
