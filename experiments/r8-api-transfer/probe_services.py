"""Reproduce the service-specific authentication matrix with bounded known requests."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from acquisition import read_env, request, land_params, city_params
from run import dump


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--env-file', type=Path, required=True)
    parser.add_argument('--private-dir', type=Path, required=True)
    args = parser.parse_args()
    if not args.live:
        raise SystemExit('explicit --live required')
    credentials = read_env(args.env_file)
    output = args.private_dir
    records = []
    # Fixed G1 control parcel extent from hash-pinned R8 acquisition, never a site boundary.
    services = [('wfs', {'service':'WFS','request':'GetCapabilities','version':'1.1.0'}, 'capabilities'),
                ('land', land_params('1153010600101480001'), 'land_attributes'),
                ('city', city_params((126.8581109,37.50357252,126.85817168,37.50367211)), 'features')]
    for variable in ('v_world_api', 'v_world_api_ground', 'v_world_api_legal'):
        for service, params, kind in services:
            entry = request(service, params, kind, output/(variable+'-'+service+'.txt'),
                            credentials, enable_live=True, key_name=variable)
            records.append(entry)
            print(variable, service, entry.get('outcome'), flush=True)
            dump(output/'manifest.json', records)


if __name__ == '__main__':
    main()
