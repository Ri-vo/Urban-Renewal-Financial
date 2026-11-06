"""Vicinity-parcel diagnostic on available frozen holdouts; not full site membership."""
import argparse
from pathlib import Path
import time
from xml.sax.saxutils import escape
from measure import (HERE, ROOT, load, dump, digest, cache_request, now, catalog)
from acquisition import read_env, land_params, city_params
from pipeline import parcel_check, transfer
from services.data_adapter.service import feature_items


def run(private, credentials, live=False, retry=False):
    private.mkdir(parents=True,exist_ok=True)
    path=private/'checkpoint.json'
    pins={name:digest((HERE/name).read_bytes()) for name in ('protocol.json','sample_inputs.json')}
    cp=load(path) if path.exists() else {'input_hashes':pins,'started_at':now(),'requests':{}}
    if cp['input_hashes']!=pins: raise ValueError('sample input drift')
    results=[]
    rows={r['source_row']:r['raw'] for r in catalog()}
    access_stop=False
    def stopped(entry):
        return entry.get('http_status') in (401,403,429) or entry.get('failure_category') in ('quota_exceeded','invalid_credentials','credential_or_domain_mapping_rejected')
    for case in load(HERE/'sample_inputs.json')['cases']:
        ordinal=case['source_row']
        if access_stop:
            results.append({'source_row':ordinal,'state':'untested','reason':'prior_access_or_quota_stop'})
            continue
        if not case.get('address'):
            results.append({'source_row':ordinal,'state':'blocked','reason':'missing_unambiguous_official_vicinity_address'})
            continue
        params={'service':'WFS','request':'GetFeature','version':'1.1.0','typeName':'lp_pa_cbnd_bubun',
                'outputFormat':'application/json','srsName':'EPSG:4326','maxFeatures':'10',
                'filter':'<Filter><PropertyIsEqualTo><PropertyName>addr</PropertyName><Literal>'+escape(case['address'])+'</Literal></PropertyIsEqualTo></Filter>'}
        entry,called=cache_request(private,cp,'wfs',params,'features',credentials,retry,live)
        if called: time.sleep(1)
        access_stop=stopped(entry)
        entries={'parcel':entry}; bodies={}
        if entry.get('saved_path'): bodies['parcel']=(private/entry['saved_path']).read_text(encoding='utf8')
        if entry.get('outcome') not in ('success','empty'):
            results.append({'source_row':ordinal,'state':'failure','reason':entry.get('failure_category',entry.get('outcome')),'address_request':entry})
            continue
        try:
            fs=feature_items(bodies['parcel'])
        except (ValueError,KeyError,TypeError):
            results.append({'source_row':ordinal,'state':'failure','reason':'malformed_cadastral_response','address_request':entry})
            continue
        exact=[f for f in fs if f.get('properties',{}).get('addr')==case['address']]
        if len(fs)!=1 or len(exact)!=1:
            results.append({'source_row':ordinal,'state':'failure','reason':'empty_or_ambiguous_exact_vicinity_address',
                            'address_request':entry,'returned':len(fs),'exact_address_matches':len(exact)})
            continue
        value=exact[0]['properties'].get('pnu')
        try:
            check,geom=parcel_check(bodies['parcel'],value,'EPSG:4326')
        except (ValueError,KeyError,TypeError,AttributeError):
            check,geom={'reason':'invalid_pnu_geometry_or_response_crs'},None
        if geom is None:
            results.append({'source_row':ordinal,'state':'failure','reason':check['reason'],'address_request':entry})
            continue
        for name,service,params,kind in [('land','land',land_params(value),'land_attributes'),
                                        ('city','city',city_params(geom.bounds),'features')]:
            if access_stop:
                entries[name]={'outcome':'blocked','reason':'prior_access_or_quota_stop'}
                continue
            entries[name],called=cache_request(private,cp,service,params,kind,credentials,retry,live)
            access_stop=stopped(entries[name])
            if entries[name].get('saved_path'): bodies[name]=(private/entries[name]['saved_path']).read_text(encoding='utf8')
            if called: time.sleep(1)
        configured={**case,'id':'r8-c-'+str(ordinal),'role':'holdout','pnu':value,
                    'jurisdiction':rows[ordinal]['시도']+' '+rows[ordinal]['시군구'],
                    'name':rows[ordinal]['구역명칭'],'type':rows[ordinal]['사업유형'],
                    'identity_basis':case['review'],'identity_url':case['official_source']}
        result=transfer(configured,entries,bodies)
        results.append({'source_row':ordinal,'state':'measured','address_request':entry,'result':result,
                        'scope':'One exact official-vicinity address, not legally certified project membership or the complete site.'})
        dump(HERE/'reports/sample_measurements.json',{'input_hashes':pins,'results':results})
        print(ordinal,'measured',flush=True)
    dump(HERE/'reports/sample_measurements.json',{'input_hashes':pins,'results':results})
    dump(HERE/'reports/sample_request_manifest.json',cp)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--live',action='store_true'); p.add_argument('--retry',action='store_true')
    p.add_argument('--env-file',type=Path)
    p.add_argument('--private-dir',type=Path,default=ROOT/'.test-tmp/r8-c/samples')
    a=p.parse_args()
    if a.live and not a.env_file: p.error('--live requires --env-file')
    run(a.private_dir,read_env(a.env_file) if a.live else {},a.live,a.retry)
