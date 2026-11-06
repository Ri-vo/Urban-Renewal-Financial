"""R8-C orchestration only: reuse R6 parsing and R8-A transport/GIS validators.

No catalog name is converted into a PNU, legal boundary or official identity.
Private response checkpoints permit bounded, serial, no-duplicate resumption.
"""
import argparse
import csv
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R6 = ROOT / 'experiments/r6-nationwide-catalog'
R8 = ROOT / 'experiments/r8-api-transfer'
sys.path[:0] = [str(ROOT), str(R8)]
from acquisition import request, read_env, city_params
from pipeline import geometry_check, response_crs, compare_parcel_sets
from services.data_adapter.service import feature_items

spec = importlib.util.spec_from_file_location('r6_catalog', R6 / 'validate.py')
r6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r6)
CATALOG_SHA = '0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6'
BASE = 'bfeefcf820d4eaf125a79675cbc4842e76abba6f'
STAGES = ['catalogued', 'official_id', 'cadastral', 'urban_object', 'official_boundary', 'complete_pnu']
PROVINCES = {'서울특별시':'11', '부산광역시':'26', '대구광역시':'27', '인천광역시':'28',
             '광주광역시':'29', '대전광역시':'30', '울산광역시':'31', '세종특별자치시':'36',
             '경기도':'41', '강원특별자치도':'51', '충청북도':'43', '충청남도':'44',
             '전북특별자치도':'52', '전라남도':'46', '경상북도':'47', '경상남도':'48',
             '제주특별자치도':'50'}


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    # Large row-level evidence stays reviewable as one JSON object per line.
    if path.name in ('coverage_matrix.json','failure_matrix.json','source_format_jurisdiction_matrix.json','format_stage_coverage.json'):
        text='[\n'+',\n'.join(json.dumps(x,ensure_ascii=False,allow_nan=False) for x in value)+'\n]\n'
    elif path.name=='thematic_inventory.json':
        header={k:v for k,v in value.items() if k!='objects'}
        text=json.dumps(header,ensure_ascii=False,indent=2,allow_nan=False)[:-2]+',\n  "objects": [\n'
        text+=',\n'.join(json.dumps(x,ensure_ascii=False,allow_nan=False) for x in value['objects'])+'\n  ]\n}\n'
    else:
        text=json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n'
    temporary.write_text(text, encoding='utf8')
    temporary.replace(path)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def catalog():
    data = (R6 / 'raw/molit.csv').read_bytes()
    if digest(data) != CATALOG_SHA:
        raise ValueError('fixed catalog byte drift')
    rows, errors = r6.parse(data)
    if errors or len(rows) != 1566:
        raise ValueError('catalog population drift')
    return rows


def stratum(row):
    raw = row['raw']
    province = raw['시도']
    macro = '서울' if province == '서울특별시' else '그 외 수도권' if province in ('경기도', '인천광역시') else '비수도권'
    kind = '주거환경개선' if raw['사업유형'].startswith('5)') else '재건축' if raw['사업유형'].startswith(('3)', '4)')) else '재개발'
    stage = '초기' if raw['현 사업추진단계'].startswith(('2)', '3)')) else '착공·분양' if raw['현 사업추진단계'].startswith('7)') else '인가 전후'
    return macro, kind, stage


def freeze(path):
    if path.exists():
        raise ValueError('protocol already frozen; do not select on outcomes')
    rows = catalog()
    # Exclude development / prior independent identity and transfer cases.
    excluded = {x['source_row'] for x in load(R6 / 'review_evidence.json')['reviews']} | {495, 654}
    excluded |= {r['source_row'] for r in rows if '고척' in r['raw']['구역명칭']}
    cells = [('그 외 수도권', '주거환경개선', '초기'), ('비수도권', '주거환경개선', '초기'),
             ('그 외 수도권', '재건축', '착공·분양'), ('비수도권', '재개발', '인가 전후'),
             ('서울', '재건축', '초기')]
    samples = []
    for cell in cells:
        eligible = [r for r in rows if stratum(r) == cell and r['source_row'] not in excluded]
        ranked = sorted(eligible, key=lambda r: digest(('r8-c-v1:' + str(r['source_row'])).encode()))
        if not ranked:
            samples.append({'stratum': cell, 'source_row': None, 'eligible_n': 0, 'state': 'untested'})
            continue
        chosen = ranked[0]
        samples.append({'stratum': cell, 'eligible_n': len(eligible), **chosen, 'role':'holdout'})
    dump(path, {'protocol':'r8-c-v1', 'frozen_at':now(), 'catalog_sha256':CATALOG_SHA,
                'base_commit':BASE, 'main_inspected':'73718035e564493cf56ffc055bb14a8c2b8c6eff',
                'selection':'Five predeclared P8 macro-region/type/stage cells; one smallest SHA256(r8-c-v1:source_row) per cell after excluding prior cases. Purposefully chosen cells; not a national probability sample. No replacement after outcomes.',
                'excluded_rows':sorted(excluded), 'holdouts':samples,
                'scan':{'bbox_xy':[124,32,132,39.5], 'layers':['dt_d027','dt_d028','dt_d029'],
                        'max_features':1000, 'max_requests':80, 'max_depth':6,
                        'concurrency':1, 'minimum_interval_seconds':1,
                        'strategy':'Bisect longest bbox dimension when returned count reaches cap; no undocumented pagination. Retry failures once on explicit --retry; stop auth/quota. Boundary-crossing features deduplicated by layer+feature ID and property hash; conflicts retained.',
                        'account_quota':'not independently visible; documentation traffic is not account entitlement'},
                'rights':'Research-only private captures following R8-A; no coordinate redistribution, commercial permission or product activation.',
                'official_review_budget':'Five frozen holdouts, official source search and source inspection; no tracing, parcel unions or mass official attachment acquisition. Missing version/complete schedule may remain unmeasured.'})


def cache_request(private, checkpoint, service, params, kind, credentials, retry=False, enable_live=True):
    key = digest(json.dumps([service, params, kind], sort_keys=True).encode())
    events = checkpoint.setdefault('requests', {}).setdefault(key, [])
    if events and (not retry or events[-1].get('outcome') in ('success', 'empty') or len(events) >= 2):
        entry = events[-1]
        if entry.get('saved_path'):
            if digest((private / entry['saved_path']).read_bytes()) != entry['saved_sha256']:
                raise ValueError('cached response hash drift')
        return entry, False
    name = key[:24] + '-' + str(len(events)) + '.json'
    if not enable_live:
        raise ValueError('offline replay missing required checkpoint')
    # A response without its checkpoint is an interrupted acquisition. Refuse to overwrite.
    entry = request(service, params, kind, private / name, credentials, enable_live=True)
    events.append(entry)
    dump(private / 'checkpoint.json', checkpoint)
    return entry, True


def scan(private, protocol, credentials, retry=False, enable_live=True):
    private.mkdir(parents=True, exist_ok=True)
    pin = digest((HERE / 'protocol.json').read_bytes())
    path = private / 'checkpoint.json'
    checkpoint = load(path) if path.exists() else {'protocol_sha256':pin, 'started_at':now(), 'requests':{}}
    if checkpoint['protocol_sha256'] != pin:
        raise ValueError('frozen protocol drift')
    limits = protocol['scan']
    pending = [(limits['bbox_xy'], 0)]
    leaves, features, conflicts = [], {}, []
    calls_before = sum(map(len, checkpoint['requests'].values()))
    while pending:
        bounds, depth = pending.pop(0)
        params = {**city_params(bounds), 'maxFeatures':str(limits['max_features'])}
        key = digest(json.dumps(['city', params, 'features'], sort_keys=True).encode())
        history=checkpoint['requests'].get(key,[])
        needs_call=not history or (retry and history[-1].get('outcome') not in ('success','empty') and len(history)<2)
        if needs_call and sum(map(len, checkpoint['requests'].values())) >= limits['max_requests']:
            leaves.append({'bbox':bounds, 'state':'untested', 'reason':'predeclared_request_budget'})
            continue
        entry, called = cache_request(private, checkpoint, 'city', params, 'features', credentials, retry, enable_live)
        if called:
            print('tile', bounds, entry.get('outcome'), entry.get('record_count'), flush=True)
            time.sleep(limits['minimum_interval_seconds'])
        if entry.get('http_status') in (401, 403, 429) or entry.get('failure_category') in ('quota_exceeded','invalid_credentials','credential_or_domain_mapping_rejected'):
            leaves.append({'bbox':bounds,'state':'blocked','request':key,'reason':'access_or_quota_stop'})
            leaves.extend({'bbox':b,'state':'untested','reason':'access_or_quota_stop'} for b,d in pending)
            break
        if entry.get('outcome') not in ('success', 'empty'):
            leaves.append({'bbox':bounds,'state':'failure','request':key,'reason':entry.get('failure_category',entry.get('outcome'))})
            continue
        try:
            body = (private / entry['saved_path']).read_text(encoding='utf8')
            items = feature_items(body)
            if items:
                response_crs(body, 'EPSG:4326')
        except (ValueError, KeyError, TypeError, AttributeError):
            leaves.append({'bbox':bounds,'state':'failure','request':key,'reason':'geometry_crs_schema_mismatch'})
            continue
        truncated=len(items)>=limits['max_features'] or (entry.get('total_count') is not None and entry['total_count']>len(items))
        if truncated and depth < limits['max_depth']:
            xmin,ymin,xmax,ymax = bounds
            if xmax-xmin >= ymax-ymin:
                m=(xmin+xmax)/2
                children = [[xmin,ymin,m,ymax],[m,ymin,xmax,ymax]]
            else:
                m=(ymin+ymax)/2
                children = [[xmin,ymin,xmax,m],[xmin,m,xmax,ymax]]
            pending.extend((b,depth+1) for b in children)
            continue
        state = 'blocked' if truncated else 'success'
        leaves.append({'bbox':bounds,'state':state,'reason':'cap_reached' if state=='blocked' else None,'count':len(items),'request':key})
        for f in items:
            props = f.get('properties') or {}
            fid = f.get('id')
            layer = str(fid).split('.')[0]
            # GeoServer fid contains a request/session component. Source object ID is
            # not globally unique either: retain layer + drawing number + source ID.
            ident = '|'.join(map(str,(layer,props.get('manage_no'),props.get('src_objectid'))))
            canonical = digest(json.dumps({'properties':props,'geometry':f.get('geometry')},sort_keys=True).encode())
            if not props.get('manage_no') or props.get('src_objectid') is None:
                ident = layer + '|hash:' + canonical
            check, _ = geometry_check(f.get('geometry'), 'EPSG:4326')
            if check.get('reason'):
                check['reason']=re.sub(r'\[[^\]]*\]', '[coordinates withheld]',check['reason'])
            scalar = {'id':ident, 'response_feature_id':fid, 'properties':props, 'geometry_check':check, 'feature_sha256':canonical,
                      'source_request':key, 'requested_at':entry['requested_at']}
            if ident in features and features[ident]['feature_sha256'] != canonical:
                conflicts.append({'id':ident,'previous':features[ident]['feature_sha256'],'new':canonical})
            else:
                features[ident] = scalar
    counts=[e.get('total_count') for history in checkpoint['requests'].values() for e in history
            if e.get('params',{}).get('bbox')==city_params(limits['bbox_xy'])['bbox'] and e.get('outcome') in ('success','empty')]
    dump(HERE / 'reports/thematic_inventory.json', {'protocol_sha256':pin,'finished_at':now(),
         'requests_this_invocation':sum(map(len,checkpoint['requests'].values()))-calls_before,
         'total_requests':sum(map(len,checkpoint['requests'].values())), 'leaves':leaves,
         'envelope_complete':bool(leaves) and all(x['state']=='success' for x in leaves) and
                             bool(counts) and counts[-1]==len(features) and not conflicts,
         'unique_objects':len(features),'conflicts':conflicts,'objects':list(features.values()),
         'root_reported_total':counts[-1] if counts else None,
         'unique_count_matches_root_total':bool(counts) and counts[-1]==len(features),
         'limitation':'Completeness of queried bbox responses only, not census completeness or verified catalog linkage. Source dates and legal dates differ.'})
    dump(HERE / 'reports/request_manifest.json', checkpoint)


def stage(state='untested', reason='not_tested', eligible=False, **evidence):
    return {'state':state,'reason':reason,'eligible':eligible,**evidence}


def normalize(value):
    return re.sub(r'\s+', '', value or '')


def count_stages(rows):
    results = {}
    for name in STAGES:
        states = Counter(r['stages'][name]['state'] for r in rows)
        n = sum(r['stages'][name]['eligible'] for r in rows)
        success = states['success']
        tested = states['success'] + states['failure']
        results[name] = {'population_n':len(rows),'eligible_denominator':n,'observed_numerator':success,
                        **{s:states[s] for s in ('success','failure','blocked','untested')},
                        'conditional_pass_rate':success/n if n else None,
                        'tested_denominator':tested,'tested_pass_rate':success/tested if tested else None,
                        'overall_catalog_coverage':success/len(rows) if rows else None,
                        'rate_limitation':'Observed lower-bound evidence coverage; untested and blocked are not assumed negative ground truth.'}
    return results


def report():
    rows = catalog()
    protocol = load(HERE/'protocol.json')
    inventory = load(HERE/'reports/thematic_inventory.json')
    # Original R6 independent review is validated against exact saved source bytes.
    reviews = r6.load_review_registry(rows)
    crosswalk = load(R6/'reports/seoul_crosswalk.json')
    cross = {r['source_row']:r for r in crosswalk}
    samples = {r['source_row'] for r in protocol['holdouts'] if r['source_row']}
    configured={r['source_row']:r for r in load(HERE/'sample_inputs.json')['cases']}
    sample_data=load(HERE/'reports/sample_measurements.json')
    for name,value in sample_data['input_hashes'].items():
        if digest((HERE/name).read_bytes())!=value: raise ValueError('sample provenance drift')
    observed={r['source_row']:r for r in sample_data['results']}
    sources=load(HERE/'reports/official_source_manifest.json')
    catalog_sources={s['file']:s for s in load(R6/'source_manifest.json')}
    catalog_manifest=catalog_sources['molit.csv']
    reviewed_at=max(x['retrieved_at'] for x in sources)
    byname = defaultdict(list)
    for obj in inventory['objects']:
        name = normalize(obj['properties'].get('object_cn'))
        if name:
            byname[name].append(obj)
    output=[]
    for row in rows:
        raw = row['raw']; ordinal=row['source_row']
        s={x:stage() for x in STAGES}
        s['catalogued']=stage('success','pinned_source_row',True,source_sha256=CATALOG_SHA,
                             source_url=catalog_manifest['url'],collected_at=catalog_manifest['retrieved_at'],
                             evidence_level='fixed_catalog_snapshot',confidence_limitation='2026-05-18 source population; not current national census')
        reviewed = reviews.get(ordinal)
        match = cross.get(ordinal)
        confirmed = reviewed and reviewed['status']=='confirmed_identity_only' and match and len(match['codes'])==1
        conflict = reviewed and reviewed['status']=='ambiguous'
        s['official_id']=stage('success' if confirmed else 'failure' if conflict else 'blocked',
             'independently_reviewed_dated_identity' if confirmed else 'conflicting_official_identity' if conflict else 'missing_independently_verified_official_id',
             True, official_id=match['codes'][0] if confirmed else None,
             evidence=reviewed.get('evidence') if reviewed else None,
             candidate_codes=match['codes'] if match else [],current_verified=False)
        if reviewed:
            s['official_id']['collected_at']=catalog_sources[reviewed['evidence']['source_file']]['retrieved_at']
        s['cadastral']=stage('blocked','no_independently_linked_catalog_pnu',False)
        candidates=byname.get(normalize(raw['구역명칭']),[])
        province = PROVINCES.get(raw['시도'])
        candidates=[o for o in candidates if province and str(o['properties'].get('src_signgu_code','')).startswith(province)]
        s['urban_object']=stage('blocked' if candidates else 'failure' if inventory['envelope_complete'] else 'untested',
             'name_province_candidate_needs_district_and_version_review' if candidates else 'no_exact_name_province_candidate' if inventory['envelope_complete'] else 'incomplete_query_envelope',
             True, candidate_object_ids=[x['id'] for x in candidates],
             valid_geometry_candidates=sum(x['geometry_check']['valid'] for x in candidates),
             evidence_level='reference_candidate_only',independent_accuracy=None,
             endpoint='https://api.vworld.kr/ned/wfs/getCtySpceWFS',
             measured_at=inventory['finished_at'],source_manifest='request_manifest.json',
             confidence_limitation='No exact name match does not establish data absence; official district/version identity unverified.')
        case=configured.get(ordinal)
        measurement=observed.get(ordinal)
        if case:
            official=next(x for x in sources if x['url']==case['official_source'])
            provenance={'source_url':case['official_source'],'source_sha256':official.get('sha256'),
                        'collected_at':official['retrieved_at'],'evidence_level':'dated_reference_identity',
                        'current_verified':False,'confidence_limitation':case['review']}
            if official.get('http_status')==200 and case.get('official_id'):
                s['official_id']=stage('success','official_source_identity_reviewed',True,
                                      official_id=case['official_id'],**provenance)
            elif ordinal==447:
                s['official_id']=stage('failure','conflicting_project_name_and_type',True,official_id=None,**provenance)
            checked=[o for o in inventory['objects'] if case.get('thematic_name') and
                     normalize(o['properties'].get('object_cn'))==normalize(case['thematic_name']) and
                     o['properties'].get('src_signgu_code')==case['district_code']]
            if len(checked)==1 and checked[0]['geometry_check']['valid'] and official.get('http_status')==200:
                s['urban_object']=stage('success','dated_official_name_district_reference_object_reviewed',True,
                    object_id=checked[0]['id'],candidate_object_ids=[checked[0]['id']],
                    source_request=checked[0]['source_request'],notice_date=checked[0]['properties'].get('ntfc_de'),
                    source_update=checked[0]['properties'].get('last_updt_dt'),**provenance)
            if measurement and measurement['state']=='measured':
                claims=measurement['result']['claims']
                parcel,land=claims['cadastral_geometry'],claims['current_land_use_attributes']
                passed=parcel['state']=='retrieved' and land['state']=='retrieved' and land['truncated'] is False
                s['cadastral']=stage('success' if passed else 'failure','vicinity_parcel_geometry_and_attributes' if passed else 'incomplete_parcel_or_attributes',True,
                    pnu=measurement['result']['pnu'],source_manifest='sample_request_manifest.json',
                    geometry=parcel,attribute_rows=land['row_count'],
                    scope='One exact official-vicinity parcel; not complete project membership.',
                    independent_area_accuracy=None,**provenance)
            elif measurement and measurement['state']=='failure':
                s['cadastral']=stage('failure',measurement['reason'],True,**provenance)
            elif case.get('address'):
                s['cadastral']=stage('untested','official_address_query_not_executed',True,**provenance)
            else:
                s['cadastral']=stage('blocked','missing_unambiguous_official_vicinity_address',False,**provenance)
        # Expensive official verification is only assigned to the frozen holdouts.
        for name,reason in [('official_boundary','missing_independent_official_boundary_version'),('complete_pnu','missing_same_version_complete_incorporation_schedule')]:
            s[name]=stage('blocked' if ordinal in samples else 'untested',reason if ordinal in samples else 'outside_frozen_sample',ordinal in samples,
                         evidence_level='not_verified' if ordinal in samples else 'not_measured',
                         source_manifest='official_source_manifest.json + attachment_attempts.json' if ordinal in samples else None,
                         measured_at=reviewed_at if ordinal in samples else None,
                         confidence_limitation='No independently verified same-version official geometry/complete schedule; no extrapolation.')
        output.append({**row,'catalog_id':f'molit:15160169:{CATALOG_SHA}:{ordinal}',
                       'p8_stratum':stratum(row),'holdout':ordinal in samples,'stages':s,
                       'applicability':{'candidate-only':'supported', 'reference-spatial':'evidence_supported_rights_pending' if s['urban_object']['state']=='success' else 'proposal_only_pending_linkage_and_rights',
                         'official-boundary-verified':'unsupported','full-PNU-verified':'unsupported',
                         'technically_executable':True,'source_data_available':s['urban_object']['state']=='success' or s['cadastral']['state']=='success' or bool(candidates),
                         'officially_verified':False,'operationally_permitted':'unverified','product_ready':False},
                       'product_geometry':None,'parcel_ids':None,'legal_site_area_m2':None,'legal_verdict':'needs_expert','rule_enabled':False})
    dump(HERE/'reports/coverage_matrix.json',output)
    dimensions = [('province',lambda r:(r['raw']['시도'],)),('type',lambda r:(r['raw']['사업유형'],)),
                  ('project_stage',lambda r:(r['raw']['현 사업추진단계'],)),
                  ('region_type_stage',lambda r:tuple(r['raw'][f] for f in ('시도','시군구','사업유형','현 사업추진단계')))]
    summaries={}
    for name,key in dimensions:
        groups=defaultdict(list)
        for r in output: groups[key(r)].append(r)
        summaries[name]=[{'key':k,'n':len(v),'stages':count_stages(v)} for k,v in sorted(groups.items())]
    # Tidy CSV: one independently counted stage per regional/type/stage group.
    with (HERE/'reports/coverage_summaries.csv').open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['dimension','group','stage','population_n','eligible_denominator','observed_numerator','success','failure','blocked','untested','conditional_pass_rate','overall_catalog_coverage'])
        writer.writeheader()
        for dim,groups in summaries.items():
            for group in groups:
                for name,counts in group['stages'].items():
                    writer.writerow({'dimension':dim,'group':' | '.join(group['key']),'stage':name,
                                     **{k:v for k,v in counts.items() if k in writer.fieldnames}})
    dump(HERE/'reports/summary.json',{'catalog_population':1566,'stages':count_stages(output),
         'thematic_candidate_rows_including_reviewed_aliases':sum(bool(r['stages']['urban_object']['candidate_object_ids']) for r in output),
         'strict_name_province_candidate_rows':sum(bool([o for o in byname.get(normalize(r['raw']['구역명칭']),[]) if str(o['properties'].get('src_signgu_code','')).startswith(PROVINCES.get(r['raw']['시도'],'NO_CODE'))]) for r in output),
         'nationwide_completeness':None,'breakdowns':'coverage_summaries.csv',
         'outside_population':[{'type':t,'state':'catalog_not_covered'} for t in ['가로주택정비','소규모재건축','소규모재개발']],
         'sampling':protocol['holdouts'],'sample_rates':count_stages([r for r in output if r['holdout']]),
         'limitations':['No national accuracy extrapolation from five purposive cells.',
           'Catalog identity lacks PNUs and addresses; nationwide API success cannot create legal membership.',
           'Thematic exact name + province is a candidate, not independently verified jurisdiction/version.',
           'Stage 3 measured parcel-unit diagnostics are separate from project completeness.']})
    failures=[]
    for r in output:
        for name,s in r['stages'].items():
            if s['state']!='success':
                failures.append({'source_row':r['source_row'],'region':r['raw']['시도'],'district':r['raw']['시군구'],
                    'type':r['raw']['사업유형'],'project_stage':r['raw']['현 사업추진단계'],'stage':name,
                    'state':s['state'],'reason':s['reason'],'api_failure':False,
                    'diagnostic_register':'../../r8-api-transfer/reports/error_feedback.json#R8C',
                    'evidence_timestamp':reviewed_at if r['holdout'] else inventory['finished_at']})
    dump(HERE/'reports/failure_matrix.json',failures)
    event_groups=[('national',e) for history in load(HERE/'reports/request_manifest.json')['requests'].values() for e in history]
    event_groups += [('sample',e) for history in load(HERE/'reports/sample_request_manifest.json')['requests'].values() for e in history]
    event_groups += [('official_page',e) for e in sources]
    event_groups += [('attachment',e) for e in load(HERE/'reports/attachment_attempts.json')]
    service_failures=[]
    for group,event in event_groups:
        if event.get('outcome') in ('success','empty','retrieved'): continue
        service_failures.append({'scope':group,'source_row':event.get('source_row'),
            'endpoint':event.get('endpoint',event.get('url')),'params':event.get('params'),
            'timestamp_utc':event.get('requested_at'),'http_status':event.get('http_status'),
            'outcome':event.get('outcome'),'category':event.get('failure_category',event.get('error_type',event.get('outcome'))),
            'response_sha256':event.get('response_sha256',event.get('sha256')),
            'error_register':'../../r8-api-transfer/reports/error_feedback.json#R8C'})
    dump(HERE/'reports/service_failure_matrix.json',service_failures)
    manifest=next(x for x in load(R6/'source_manifest.json') if x['file']=='molit.csv')
    dump(HERE/'source_manifest.json',{'version':'r8-c-v1','source':manifest,
         'canonical_path':'../r6-nationwide-catalog/raw/molit.csv','raw_rows':1566,'parsed_rows':1566,
         'source_schema':r6.FIELDS,'encoding':'cp949','snapshot':'2026-05-18','catalog_sha256':CATALOG_SHA,
         'protocol_sha256':digest((HERE/'protocol.json').read_bytes()),'base_commit':BASE,
         'scope':'Versioned source already tracked by R6; no duplicate CSV. Not a national census.',
         'licenses':'Catalog source unrestricted per R6; combined spatial commercial/caching/redistribution rights unverified.'})
    print(json.dumps({'population':1566,'stages':count_stages(output),'candidate_rows':sum(bool(r['stages']['urban_object']['candidate_object_ids']) for r in output)},ensure_ascii=False))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['freeze','scan','replay','report'])
    p.add_argument('--live',action='store_true')
    p.add_argument('--env-file',type=Path)
    p.add_argument('--private-dir',type=Path,default=ROOT/'.test-tmp/r8-c/national')
    p.add_argument('--retry',action='store_true')
    a=p.parse_args()
    if a.action=='freeze': freeze(HERE/'protocol.json')
    elif a.action=='scan':
        if not a.live or not a.env_file: p.error('scan requires --live and --env-file')
        # Additional user requirement: finish format discovery before selecting any
        # future national extraction. The earlier frozen scan is historical evidence.
        from formats import require_preflight
        require_preflight()
        scan(a.private_dir,load(HERE/'protocol.json'),read_env(a.env_file),a.retry)
    elif a.action=='replay':
        scan(a.private_dir,load(HERE/'protocol.json'),{},enable_live=False)
    else: report()


if __name__=='__main__': main()
