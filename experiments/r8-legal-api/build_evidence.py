"""Publish sanitized metadata and selected public legal provisions, never secrets.

Consumes existing captures only. Manual expected values were inspected separately
in source text and frozen in fixtures/manual_checks.json, not parsed into an oracle.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from legal_api import normalize, parse_response, quantities, temporal, evidence_for, document_comparison

HERE = Path(__file__).resolve().parent


def write(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


def main():
    calls, sources, paths = [], {}, {}
    for run in ('probe', 'full', 'followup', 'seoul_history', 'older_ordin'):
        folder = HERE/'private'/run
        for saved in json.loads((folder/'manifest.json').read_text(encoding='utf8')):
            c = deepcopy(saved)
            capture_id = c['capture_id']
            c['run'] = run
            c['evidence_id'] = run+':'+capture_id
            body_path = folder/c['saved_path']
            content = body_path.read_bytes()
            # Apply improved classification to captured bytes without re-requesting.
            parsed = parse_response(content, c['http_status'], c['target'], c['operation'])
            c.update({k:v for k,v in parsed.items() if k!='records'})
            c['record_count'] = len(parsed['records'])
            c['records'] = parsed['records'] if c['operation']=='search' else []
            calls.append(c)
            if c['operation']=='body' and c['outcome']=='success' and run!='probe':
                jurisdiction = ('서울특별시' if capture_id.startswith('seoul') else
                                '세종특별자치시' if capture_id.startswith('sejong') else '대한민국')
                sources[capture_id] = normalize(content, c, jurisdiction)
                paths[capture_id] = body_path

    write('reports/live_calls.json',calls)
    summaries=[]
    for key, n in sources.items():
        summaries.append({**{k:v for k,v in n.items() if k not in ('provisions','supplements_xml','tables_xml')},
                          'capture_id':key,'provisions_count':len(n['provisions']),
                          'supplement_nodes_count':len(n['supplements_xml']),
                          'table_nodes_count':len(n['tables_xml']),
                          'content_storage':'ignored private captures; selected public excerpts in fixtures'})
    write('reports/source_ledger.json',summaries)

    checks=json.loads((HERE/'fixtures/manual_checks.json').read_text(encoding='utf8'))
    selected={}
    results=[]
    for check in checks:
        n=sources[check['source']]
        provision=next(p for p in n['provisions'] if p['reference']==check['provision'] and p['kind'] in ('Y','조문'))
        text='\n'.join(ET.fromstring(provision['text_xml']).itertext())
        line=next(line.strip() for line in text.splitlines() if check['zone'] in line)
        candidates=quantities(line)
        # FAR national interval has lower and upper bounds; independently reviewed upper is last.
        observed=candidates[-1]
        exact=observed['value']==check['value'] and observed['unit']==check['unit']
        expected=Fraction(check['denominator_m2'])*Fraction(check['value'])/100
        oracle=expected==Fraction(check['independent_max_m2'])
        comparison=document_comparison(check['independent_max_m2'],check['denominator_m2'],check['value'])
        results.append({**check,'original_source_line':line,'extracted':observed,
                        'extraction_matches_manual':exact,'independent_rational_check':oracle,
                        'comparison':comparison,'raw_sha256':n['raw_sha256'],
                        'evidence':evidence_for(n,check['provision'],'2026-11-07'),
                        'status':'VERIFIED' if exact and oracle else 'BLOCKED',
                        'verified_scope':'document_value_and_arithmetic_only',
                        'applicability_conditions':{'jurisdiction':n['jurisdiction'],'zone':check['zone'],
                            'project_legal_site_scope':None,'area_definition_reviewed':False},
                        'exceptions':{'status':'unresolved','reason':'full_project_priority_incentive_and_transition_review_not_performed'},
                        'supplementary_provisions':{'nodes_observed':len(n['supplements_xml']),'applicability_reviewed':False},
                        'applicability':'BLOCKED','reason':'project_scope_area_definition_exceptions_transitions_unreviewed'})
        selected.setdefault(check['source'],{})[check['provision']]=provision
    # Conditional height/land-use example, not a universal redevelopment height limit.
    for key in ('seoul_a_body','sejong_a_body'):
        n=sources[key]
        p=next(p for p in n['provisions'] if p['reference']=='001600' and p['kind']=='Y')
        selected.setdefault(key,{})['001600']=p
    for key, provisions in selected.items():
        source=sources[key]
        root=ET.fromstring(paths[key].read_bytes())
        excerpt=ET.Element(root.tag, {'coverage':'selected_provisions_only_not_complete_text'})
        for tag in ('기본정보','자치법규기본정보'):
            basic=root.find(tag)
            if basic is not None:excerpt.append(deepcopy(basic))
        group=ET.SubElement(excerpt,'조문')
        for p in provisions.values():group.append(ET.fromstring(p['text_xml']))
        data=ET.tostring(excerpt,encoding='utf-8',xml_declaration=True)
        (HERE/'fixtures'/(key+'.xml')).write_bytes(data)
        write('fixtures/'+key+'.provenance.json',{'raw_response_sha256':source['raw_sha256'],
              'excerpt_sha256':hashlib.sha256(data).hexdigest(), 'capture_id':key,
              'coverage':'selected provisions only; supplementary provisions/tables omitted from excerpt',
              'source_reference':source['source_reference'],'retrieved_at':source['retrieved_at']})
    write('reports/quantitative_validation.json',results)

    comparisons=[]
    full=[c for c in calls if c['run']=='full']
    for a in [c for c in full if c['capture_id'].endswith('_a_search')]:
        b=next(c for c in full if c['capture_id']==a['capture_id'].replace('_a_search','_b_search'))
        fields_to_compare=(['법령ID','법령일련번호','법령명한글','공포일자','시행일자','공포번호'] if a['target']=='eflaw'
                           else ['자치법규ID','자치법규일련번호','자치법규명','지자체기관명','공포일자','시행일자','공포번호'])
        aa=sorted([tuple(r.get(k) for k in fields_to_compare) for r in a['records']])
        bb=sorted([tuple(r.get(k) for k in fields_to_compare) for r in b['records']])
        equal=bool(aa) and aa==bb
        comparisons.append({'query':a['params']['query'],'target':'law' if a['target']=='eflaw' else a['target'],
            'operation':'search','verified':equal,'a_records':len(aa),'b_records':len(bb),
            'a_total':a.get('total_count'),'b_total':b.get('total_count'),'fields':fields_to_compare,
            'comparison_hash':hashlib.sha256(json.dumps([aa,bb],ensure_ascii=False).encode()).hexdigest(),
            'scope':'returned page at capture time only; no independent legal corroboration',
            'limitation':None if equal else 'no equivalent A admin permission; no fallback equivalence'})
    write('reports/source_equivalence.json',comparisons)
    pairs=[]
    for key,n in sources.items():
        if not key.endswith('_a_body'):continue
        name=key[:-7]
        old=sources.get(name+'_a_older_body') or sources.get(name+'_a_historical_body')
        if not old:continue
        def textmap(s):
            return {(p['reference'],p['source_key'],p['kind']):'\n'.join(
                e.text or '' for e in ET.fromstring(p['text_xml']).iter()
                if e.tag in ('조문내용','항내용','호내용','목내용','조내용')) for p in s['provisions']}
        current_map,old_map=textmap(n),textmap(old)
        changed=[list(k) for k in set(current_map)|set(old_map) if current_map.get(k)!=old_map.get(k)]
        pairs.append({'title':n['title'],'document_id':n['document_id'],
                      'current_version':n['version_request'],'historical_version':old['version_request'],
                      'current_effective':n['effective_date'],'historical_effective':old['effective_date'],
                      'current_promulgation':n['promulgation_date'],'historical_promulgation':old['promulgation_date'],
                      'distinct_older_version':old['effective_date']<n['effective_date'],
                      'changed_text_provisions':changed,'current_supplement_nodes':len(n['supplements_xml']),
                      'historical_supplement_nodes':len(old['supplements_xml']),
                      'applicability':temporal(n,'2026-11-07')})
    write('reports/temporal_validation.json',pairs)
    write('reports/metrics.json',{'calls':len(calls),'outcomes':dict(Counter(c['outcome'] for c in calls)),
        'probe_calls':sum(c['run']=='probe' for c in calls),
        'main_matrix_calls':len(full),'main_outcomes':dict(Counter(c['outcome'] for c in full)),
        'normalized_captures':len(sources),'distinct_current_documents':8,
        'distinct_older_version_pairs':sum(p['distinct_older_version'] for p in pairs),
        'manual_extraction_correct':sum(r['extraction_matches_manual'] for r in results),'manual_extraction_n':len(results),
        'legally_applicable_rules':0,'legal_accuracy':None,'jurisdictions':['서울특별시','세종특별자치시'],
        'additional_adapter_code_per_jurisdiction':0,'jurisdiction_config':'title and exact expected authority; Seoul history org=6110000',
        'assessed_parameters':{'FAR':'document_verified_applicability_blocked','BCR':'document_verified_applicability_blocked',
         'height':'conditional 10m source at ordinance article16; universal redevelopment height unknown',
         'land_use':'article16 conditional types observed; complete site zoning/table applicability blocked',
         'project_density_units':'NOT TESTED: project-specific approved source absent; no GIS/project acquisition in scope'}})


if __name__=='__main__':main()
