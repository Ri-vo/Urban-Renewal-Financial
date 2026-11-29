"""Offline R6 catalog audit. Raw source values are never project underwriting inputs."""
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = ['시도','시군구','구역명칭','현 사업추진단계','사업유형','사업시행자','공급 예정 세대수']
MISSING = {'', '-', '미정', '미상', '해당없음', 'N/A', 'null'}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def norm(value):
    return re.sub(r'\s+', '', value or '')

def parse(data):
    text = data.decode('cp949', errors='strict')
    reader = csv.reader(io.StringIO(text, newline=''), strict=True)
    if next(reader) != FIELDS:
        raise ValueError('seven-field header drift')
    records, failures = [], []
    for row, values in enumerate(reader, 2):
        if len(values) != 7:
            failures.append({'source_row':row,'field_count':len(values)})
            continue
        records.append({'source_row':row,'raw':dict(zip(FIELDS, values))})
    return records, failures

def measure(records):
    n = len(records)
    rows = [r['raw'] for r in records]
    def metric(count, denominator=n):
        return {'numerator':count,'denominator':denominator,'rate':count/denominator if denominator else None}
    def distribution(field):
        return {k:metric(v) for k,v in sorted(Counter(r[field].strip() for r in rows).items())}
    exact = Counter(tuple(r[f] for f in FIELDS) for r in rows)
    keys, names = defaultdict(list), defaultdict(set)
    for r in rows:
        key = tuple(norm(r[f]) for f in FIELDS[:3])
        keys[key].append(tuple(r[f].strip() for f in FIELDS[3:]))
        names[norm(r[FIELDS[2]])].add(tuple(norm(r[f]) for f in FIELDS[:2]))
    return {'parsed_records':n,'missing':{f:metric(sum(r[f].strip() in MISSING for r in rows)) for f in FIELDS},
            'exact_duplicate_excess_rows':metric(sum(v-1 for v in exact.values())),
            'duplicate_identity_groups':metric(sum(len(v)>1 for v in keys.values()),len(keys)),
            'conflicting_identity_groups':metric(sum(len(set(v))>1 for v in keys.values()),len(keys)),
            'names_in_multiple_jurisdictions':metric(sum(len(v)>1 for v in names.values()),len(names)),
            'zero_households':metric(sum(r[FIELDS[6]].strip()=='0' for r in rows)),
            'invalid_households':metric(sum(r[FIELDS[6]].strip() not in MISSING and not re.fullmatch(r'\d+',r[FIELDS[6]].strip()) for r in rows)),
            'province':distribution(FIELDS[0]),'project_type':distribution(FIELDS[4]),'stage':distribution(FIELDS[3]),
            'province_presence':metric(len(set(r[FIELDS[0]] for r in rows)),17),
            'jurisdictions_observed':len(set((r[FIELDS[0]],r[FIELDS[1]]) for r in rows)),
            'completeness_against_all_real_projects':None}

def crosswalk(records, seoul):
    index = defaultdict(list)
    for r in seoul:
        index[(norm(r['district']),norm(r['site_name']))].append(r)
    output=[]
    for r in records:
        v=r['raw']
        if v[FIELDS[0]] != '서울특별시':
            continue
        candidates=index.get((norm(v[FIELDS[1]]),norm(v[FIELDS[2]])),[])
        output.append({'source_row':r['source_row'],'name':v[FIELDS[2]],'district':v[FIELDS[1]],
                       'status':'ambiguous' if len(candidates)>1 else ('candidate_exact' if candidates else 'unverified'),
                       'codes':[x['source_code'] for x in candidates],
                       'seoul_rows':[x['source_row'] for x in candidates],
                       'stages':[x['stage'] for x in candidates],
                       'rule':'jurisdiction+whitespace-normalized-name; identity review required; no fuzzy auto-link'})
    return output

def catalog_row(record, manifest):
    return {'catalog_id':f"molit:15160169:{manifest['sha256']}:{record['source_row']}",
            'raw_fields':record['raw'],'source_snapshot':manifest,'mode':'catalog_only',
            'pnu':None,'geometry':None,'investment_availability':None,'financial_feasibility':None,
            'verification':'unverified','legal_verdict':'needs_expert'}

def load_review_registry(records, registry=None, manifest=None, source_hashes=None):
    """Fail closed if reviewed identities are detached from the pinned raw and independent evidence."""
    if registry is None:
        registry = json.loads((ROOT/'review_evidence.json').read_text(encoding='utf8'))
    if manifest is None:
        manifest = json.loads((ROOT/'source_manifest.json').read_text(encoding='utf8'))
    sources = {source['file']: source for source in manifest}
    csv_source = sources['molit.csv']
    def checked_hash(name):
        return sha(ROOT / 'raw' / name) if source_hashes is None else source_hashes.get(name)
    if (registry.get('schema_version') != 'r6-review-evidence-v1'
            or registry.get('dataset_id') != '15160169'
            or registry.get('snapshot_sha256') != csv_source['sha256']
            or checked_hash('molit.csv') != csv_source['sha256']):
        raise ValueError('review registry snapshot/hash drift')
    by_row = {r['source_row']: r for r in records}
    reviews = {}
    for entry in registry['reviews']:
        ordinal = entry['source_row']
        if ordinal in reviews or ordinal not in by_row:
            raise ValueError('duplicate or absent reviewed ordinal')
        if entry['status'] not in ('confirmed_identity_only', 'ambiguous'):
            raise ValueError('unsupported review status')
        if entry['raw_identity'] != {field: by_row[ordinal]['raw'][field] for field in FIELDS[:3]}:
            raise ValueError('review raw identity drift')
        evidence = entry['evidence']
        source = sources.get(evidence['source_file'])
        if (source is None or evidence['source_url'] != source['url']
                or evidence['source_sha256'] != source['sha256']
                or checked_hash(source['file']) != source['sha256']
                or not evidence.get('locator')):
            raise ValueError('unverifiable review source/provenance')
        if entry['status'] == 'confirmed_identity_only':
            if evidence['source_file'] == 'molit.csv' or evidence.get('scope') != 'dated_identity_only':
                raise ValueError('catalog cannot independently confirm its own identity')
            if entry.get('peer_row') is not None:
                raise ValueError('confirmed row has unexpected conflict peer')
        else:
            if evidence['source_file'] != 'molit.csv' or evidence.get('scope') != 'catalog_conflict_only':
                raise ValueError('ambiguous row must cite the pinned conflicting catalog')
        reviews[ordinal] = entry
    for ordinal, entry in reviews.items():
        if entry['status'] == 'ambiguous':
            peer = entry.get('peer_row')
            if peer not in reviews or reviews[peer].get('peer_row') != ordinal or reviews[peer]['status'] != 'ambiguous':
                raise ValueError('one-sided ambiguity evidence')
            a, b = by_row[ordinal]['raw'], by_row[peer]['raw']
            if any(norm(a[f]) != norm(b[f]) for f in FIELDS[:3]) or all(a[f].strip() == b[f].strip() for f in FIELDS[3:]):
                raise ValueError('purported identity conflict not reproducible')
    return reviews

def main():
    import sys
    sys.path.insert(0,str(ROOT.parents[1]/'services/data_adapter/_r3'))
    from processing.normalize import parse_workbook
    records, failures=parse((ROOT/'raw/molit.csv').read_bytes())
    seoul,audit=parse_workbook(ROOT/'raw/seoul.xlsx','2026-06-30')
    for item in audit:
        item['merged_cells'] = sorted(item['merged_cells'])
    matches=crosswalk(records,seoul)
    report={'quality':measure(records),'parse_failures':failures,'seoul_records':len(seoul),
            'seoul_crosswalk':dict(Counter(x['status'] for x in matches)), 'seoul_denominator':len(matches),
            'seoul_confirmed_automatically':0,'seoul_workbook_audit':audit}
    out=ROOT/'reports'; out.mkdir(exist_ok=True)
    identities=defaultdict(list)
    for record in records:
        identities[tuple(norm(record['raw'][f]) for f in FIELDS[:3])].append(record)
    conflicts=[{'key':key,'records':items,'conflicting':len({tuple(x['raw'][f].strip() for f in FIELDS[3:]) for x in items})>1} for key,items in identities.items() if len(items)>1]
    (out/'identity_collisions.json').write_text(json.dumps(conflicts,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    reviewed = load_review_registry(records)
    reviews=[{'source_row':r['source_row'],
              'status':reviewed[r['source_row']]['status'] if r['source_row'] in reviewed else 'unverified',
              'review_basis':reviewed[r['source_row']]['review_basis'] if r['source_row'] in reviewed else None}
             for r in records]
    (out/'review_dispositions.json').write_text(json.dumps(reviews,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for name,value in [('quality.json',report),('seoul_crosswalk.json',matches),('records.json',records)]:
        (out/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
