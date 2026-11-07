"""Run acquisition explicitly or replay hash-pinned private captures offline."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from acquisition import read_env, request, parcel_params, land_params, city_params
from pipeline import transfer, parcel_check, layers
from inventory import history, catalog

HERE = Path(__file__).parent


def dump(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf8')


def replay(private, manifest):
    config = json.loads((HERE / 'holdouts.json').read_text(encoding='utf8'))
    config_sha = hashlib.sha256((HERE / 'holdouts.json').read_bytes()).hexdigest()
    if manifest['holdouts_sha256'] != config_sha:
        raise ValueError('holdout protocol changed')
    results = []
    for case in config['cases']:
        entries, bodies = manifest['cases'][case['id']], {}
        for name, entry in entries.items():
            if not entry.get('saved_path'):
                continue
            path = private / entry['saved_path']
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != entry['saved_sha256']:
                raise ValueError('response hash drift')
            bodies[name] = data.decode('utf8')
        results.append(transfer(case, entries, bodies))
    holdouts = [r for r in results if r['role'] == 'holdout']
    return {'protocol': 'r8-a-v1', 'holdouts_sha256': config_sha, 'cases': results,
            'metrics': {'holdout_jurisdictions': len(holdouts), 'case_count': len(results),
                'parcel_success': {'numerator': sum(r['claims']['cadastral_geometry']['state'] == 'retrieved' for r in holdouts), 'denominator': len(holdouts)},
                'land_attribute_success': {'numerator': sum(r['claims']['current_land_use_attributes']['state'] == 'retrieved' for r in holdouts), 'denominator': len(holdouts)},
                'authoritative_boundary_success': {'numerator': 0, 'denominator': len(holdouts)},
                'complete_membership_success': {'numerator': 0, 'denominator': len(holdouts)},
                'new_adapters_after_holdout_freeze': 0,
                'per_jurisdiction_code_branches': 0,
                'independent_spatial_accuracy': 'not_measured'},
            'limitations': ['purposive two-jurisdiction sample, not nationwide coverage',
                'current API feed != independently verified legal currentness',
                'one sample parcel per site != complete or current site membership',
                'raw geometry retained privately; commercial serving rights unverified']}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--env-file', type=Path)
    parser.add_argument('--private-dir', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    private = args.private_dir
    manifest_path = private / 'manifest.json'
    if args.live:
        if manifest_path.exists():
            raise SystemExit('preserve previous observation; choose a fresh private directory')
        credentials = read_env(args.env_file)
        cases = json.loads((HERE / 'holdouts.json').read_text(encoding='utf8'))['cases']
        manifest = {'holdouts_sha256': hashlib.sha256((HERE / 'holdouts.json').read_bytes()).hexdigest(), 'cases': {}}
        for case in cases:
            entries = {}
            for name, service, params, kind in [('parcel', 'wfs', parcel_params(case['pnu']), 'features'),
                ('land', 'land', land_params(case['pnu']), 'land_attributes')]:
                entries[name] = request(service, params, kind, private / (case['id'] + '-' + name + '.json'), credentials, enable_live=True)
            parcel = entries['parcel']
            if parcel.get('outcome') == 'success':
                body = (private / parcel['saved_path']).read_text(encoding='utf8')
                check, geom = parcel_check(body, case['pnu'], 'EPSG:4326')
                if geom is not None:
                    entries['city'] = request('city', city_params(geom.bounds), 'features',
                        private / (case['id'] + '-city.json'), credentials, enable_live=True)
                else:
                    entries['city'] = {'outcome': 'blocked', 'reason': check['reason']}
            else:
                entries['city'] = {'outcome': 'blocked', 'reason': 'no_valid_observed_parcel_bounds'}
            manifest['cases'][case['id']] = entries
            # Persist progress so failed follow-up requests do not erase successful observations.
            dump(manifest_path, manifest)
            print(case['id'], {k: v.get('outcome') for k, v in entries.items()}, flush=True)
    manifest = json.loads(manifest_path.read_text(encoding='utf8'))
    dump(args.report, replay(private, manifest))


if __name__ == '__main__':
    main()
