"""Run acquisition (--acquire) or replay captured evidence (default)."""
import argparse
import csv
import hashlib
import json
import os
import platform
import sys
from collections import Counter
from datetime import datetime, date, timezone, timedelta
from pathlib import Path
from acquisition.http import capture
from processing.normalize import FIELDS, parse_workbook
from config.env import load_credentials

ROOT = Path(__file__).resolve().parent


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def table(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def acquire(raw, report, contract, vworld_domain='http://localhost'):
    jobs = [('OA-catalog', 'https://data.seoul.go.kr/dataList/OA-22856/F/1/datasetView.do', {}, 'catalog')]
    for snap in contract['snapshots']:
        jobs.append(('OA-' + snap['seq'], 'https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do',
                     {'useCache': 'false', 'infId': 'OA-22856', 'infSeq': '2', 'seq': snap['seq']}, 'xlsx'))
    for code in ['15123899', '15123895', '15123973', '15134735', '15126469']:
        jobs.append(('catalog-' + code, f'https://www.data.go.kr/data/{code}/openapi.do', {}, 'catalog'))
    vkey, servicekey = os.getenv('VWORLD_API_KEY', ''), os.getenv('DATA_GO_KR_SERVICE_KEY', '')
    # No site BBOX, PNU, or building dong/lot is guessed. Missing-key requests are auth probes only.
    for name, endpoint, service in [('parcel-wfs', 'wfs', 'WFS'), ('parcel-wms', 'wms', 'WMS')]:
        params = {'service': service, 'request': 'GetCapabilities', 'version': '1.1.0' if service == 'WFS' else '1.3.0'}
        if vkey:
            params['key'] = vkey
        jobs.append((name, f'https://api.vworld.kr/req/{endpoint}', params, 'capabilities'))
    for name, layer in [('zone', 'LT_C_UQ111'), ('land-use', 'LT_C_LHBLPN')]:
        params = {'service': 'data', 'request': 'GetFeature', 'data': layer, 'size': '1', 'format': 'json'}
        if vkey:
            params['key'] = vkey
        # Unauthenticated diagnostic deliberately lacks geomFilter; not a valid spatial query.
        jobs.append((name, 'https://api.vworld.kr/req/data', params, 'auth_probe'))
    build = {'sigunguCd': contract['market']['lawd_cd'], 'numOfRows': '1', 'pageNo': '1'}
    market = {'LAWD_CD': contract['market']['lawd_cd'], 'DEAL_YMD': contract['market']['deal_ymd'], 'numOfRows': '100', 'pageNo': '1'}
    if servicekey:
        build['serviceKey'] = servicekey
        market['serviceKey'] = servicekey
    jobs.extend([('building', 'https://apis.data.go.kr/1613000/BldRgstHubService/getBrTitleInfo', build, 'auth_probe'),
                 ('market', 'https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade', market, 'rest')])
    for _,endpoint,params,_ in jobs:
        if endpoint.startswith('https://api.vworld.kr/') and vworld_domain:
            params['domain']=vworld_domain
    entries = []
    for name, endpoint, params, kind in jobs:
        suffix = '.xlsx' if kind == 'xlsx' else '.txt'
        entry = capture(name, endpoint, params, kind, raw / (name + suffix), (vkey, servicekey))
        entries.append(entry)
        print(name, entry['http_status'], entry['outcome'], flush=True)
    dump(report / 'raw_manifest.json', entries)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--acquire', action='store_true')
    parser.add_argument('--env-file', type=Path, help='explicit secret file; never copied to outputs')
    parser.add_argument('--vworld-domain', default='http://localhost',help='actual user-registered service URL; only sent to VWorld')
    parser.add_argument('--output', type=Path, default=ROOT)
    args = parser.parse_args()
    load_credentials(args.env_file)
    raw, processed, report = [args.output / p for p in ['data/raw', 'data/processed', 'reports']]
    for p in (raw, processed, report):
        p.mkdir(parents=True, exist_ok=True)
    contract = json.loads((ROOT / 'config/contract.json').read_text(encoding='utf8'))
    if args.acquire:
        if (report / 'raw_manifest.json').exists():
            raise SystemExit('Preserve previous acquisition: use --output runs/<new-id>')
        acquire(raw, report, contract, args.vworld_domain)
    manifest = json.loads((report / 'raw_manifest.json').read_text(encoding='utf8'))
    records_by_seq, workbook_audit, metrics, joins = {}, {}, [], []

    def metric(name, numerator, denominator, scope, reason='', value=None, unit='ratio'):
        metrics.append({'metric': name, 'numerator': numerator, 'denominator': denominator,
                        'value': value if value is not None else (numerator / denominator if numerator is not None and denominator else None),
                        'unit': unit, 'scope': scope, 'reason': reason})

    for snap in contract['snapshots']:
        entry = next(x for x in manifest if x['source'] == 'OA-' + snap['seq'])
        if entry['outcome'] != 'success':
            continue
        path = raw / entry['saved_path']
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry['saved_sha256']:
            raise ValueError('raw identity mismatch')
        records, audit = parse_workbook(path, snap['reference_date'])
        records_by_seq[snap['seq']], workbook_audit[snap['seq']] = records, audit
        for r in records:
            r.update(retrieved_at=entry['retrieved_at'], source_url=entry['endpoint'],
                     source_sha256=entry['response_sha256'])
        dump(processed / ('sites-' + snap['seq'] + '.json'), records)
        scope = 'Seoul/' + snap['reference_date']
        for field in FIELDS:
            n = sum(r[field] is not None for r in records)
            metric('completeness:' + field, n, len(records), scope)
            metric('missing:' + field, len(records) - n, len(records), scope)
        counts = Counter(r['source_code'] for r in records)
        metric('duplicate_CODE_rows', sum(v - 1 for v in counts.values()), len(records), scope)
        for field in ['pnu', 'geometry']:
            metric('completeness:' + field, sum(r[field] is not None for r in records), len(records), scope)
        as_of = datetime.fromisoformat(entry['retrieved_at']).astimezone(timezone(timedelta(hours=9))).date()
        lag = (as_of - date.fromisoformat(snap['reference_date'])).days
        metric('freshness_days', lag, 1, scope, 'retrieval Asia/Seoul calendar day minus snapshot month-end', unit='days')
        metric('publication_lag_days', (date.fromisoformat(snap['published_date']) - date.fromisoformat(snap['reference_date'])).days, 1, scope, unit='days')
        selected = [r for r in records if r['source_code'] == contract['site']['source_code'] and r['district'] == contract['site']['district'] and r['site_name'] == contract['site']['source_name']]
        metric('selected_site_attribute_coverage', int(len(selected) == 1), 1, '고척제4구역/' + snap['reference_date'], 'exact CODE/district/source label; not parcel or official-boundary identification')
        joins.append({'snapshot': snap['reference_date'], 'site': contract['site']['name'], 'source_rows': [r['source_row'] for r in selected],
                      'site_attribute_status': 'observed' if len(selected) == 1 else 'ambiguous_or_missing',
                      'parcel_join': 'not_evaluable_no_independent_PNU_population', 'zone_join': 'not_evaluable_no_boundary_or_features',
                      'building_join': 'not_evaluable_no_verified_keys_or_response', 'market_join': 'no_site_join_district_period_only'})
    for source in ['OA-1', 'OA-2', 'parcel-wfs', 'parcel-wms', 'zone', 'land-use', 'building', 'market']:
        attempts = [e for e in manifest if e['source'] == source]
        success = sum(e['outcome'] in ('success', 'empty') for e in attempts)
        metric('data_request_success', success, len(attempts), source, 'schema and service success; capabilities are not features')
        metric('request_error', sum(e['outcome'] in ('http_error', 'service_error', 'invalid_schema', 'transport_error') for e in attempts), len(attempts), source)
    for name, reason in [('spatial_coverage', 'independent parcel population/boundary unavailable'),
                         ('pnu_match_rate', 'no independently verified comparable PNU'),
                         ('geometry_validity', 'no returned real parcel/zone features'),
                         ('area_relative_error', 'no independent same-meaning/same-date parcel areas'),
                         ('market_sample_coverage', 'no successful trade response or population')]:
        metric(name, None, None, '고척제4구역', reason)
    dump(report / 'workbook_audit.json', workbook_audit)
    dump(report / 'join_audit.json', joins)
    table(report / 'quality_metrics.csv', metrics)
    if len(records_by_seq) == 2:
        a = {r['source_code']: r for r in records_by_seq['1']}
        b = {r['source_code']: r for r in records_by_seq['2']}
        common = a.keys() & b.keys()
        changes = [{'source_code': k, 'field': f, 'march': a[k][f], 'june': b[k][f]} for k in sorted(common) for f in FIELDS if f != 'ordinal' and a[k][f] != b[k][f]]
        dump(report / 'snapshot_diff.json', {'march_rows': len(records_by_seq['1']), 'june_rows': len(records_by_seq['2']),
              'common_codes': len(common), 'added_codes': sorted(b.keys() - a.keys()), 'removed_codes': sorted(a.keys() - b.keys()),
              'changes': changes, 'note': 'literal field differences; whitespace changes are not necessarily real project changes'})
        sample = [r for r in records_by_seq['2'] if r['source_code'] == '1081']
        dump(processed / 'atlas_contract_sample.json', {'contract_version': 'r3-v1', 'site': sample[0] if len(sample) == 1 else None,
             'parcel_ids': None, 'geometry': None, 'zones': None, 'buildings': None, 'market': None,
             'fallback': {'candidate_list': 'B', 'parcel': 'C', 'automatic_zoning': 'D', 'automatic_building': 'D', 'automatic_market': 'D'},
             'evidence': ([{'field_name': f, 'value': sample[0][f], 'status': 'observed' if sample[0][f] is not None else 'unknown',
                           'unit': 'households' if f in ('existing_households','housing_total','housing_sale','housing_rental') else None,
                           'spatial_unit': 'project_statistics_row', 'reference_period': sample[0]['reference_date'],
                           'retrieved_at': sample[0]['retrieved_at'], 'source_url': sample[0]['source_url'],
                           'source_record_id': sample[0]['source_code'], 'source_license': 'catalogue_unrestricted_operation_terms_not_verified',
                           'transform': 'r3-v1: clean placeholders; dates ISO; provider CODE string',
                           'confidence_note': 'source observation only; CODE is not PNU; sale units are not necessarily general-sale units'} for f in FIELDS] if len(sample)==1 else []) +
                          [{'field_name': f, 'value': None, 'status': 'unknown', 'source_record_id': None,
                            'spatial_unit':'parcel', 'reference_period':None, 'retrieved_at':None,
                            'source_url':None,'source_license':None,'unit':None,'transform':None,
                            'confidence_note':'no independently verified parcel population/boundary or data response'} for f in ('pnu','geometry')],
             'commercial_reuse': 'OA catalogue says unrestricted; API operation approval and redistribution unverified',
             'legal_accuracy': 'not_verified'})
    versions = {}
    from importlib.metadata import version
    for name in ('requests', 'openpyxl', 'shapely', 'pyproj', 'pytest'):
        try:
            versions[name] = version(name)
        except Exception:
            versions[name] = None
    dump(report / 'environment.json', {'python': sys.version, 'platform': platform.platform(), 'packages': versions,
         'contract_sha256': hashlib.sha256((ROOT / 'config/contract.json').read_bytes()).hexdigest(),
         'entrypoint_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
    print(json.dumps({'snapshot_rows': {k: len(v) for k,v in records_by_seq.items()}, 'metrics': len(metrics)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
