
"""Replay hash-pinned private R8 responses with the production Atlas API and AL_D002 parser."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import urlencode

from shapely.geometry import box, mapping, shape

from domain.parcel_geometry import geometry_check
from services.review_ui import atlas_redevelopment as ned
from services.review_ui.atlas_file_inventory import FileInventory
from services.review_ui.atlas_parcels import parse_viewport
from services.review_ui.atlas_reference_parcels import query
from services.review_ui.r8_membership import R8, REPORTS, checked_json, recorded_membership
from tools.import_atlas_parcels import Inventory, REGIONS, iter_parcels
from tools.parse_gocheok_cadastral import sha256 as file_sha256


def report(filename):
    versioned = 'reports/' + filename
    return checked_json(R8 / versioned, REPORTS[versioned])


def read_capture(folder, entry):
    body = (folder / entry['saved_path']).read_bytes()
    if sha256(body).hexdigest() != entry['saved_sha256'] or entry['http_status'] != 200:
        raise ValueError('private_capture_inconsistent_with_r8_manifest')
    return body


def provider_body_extent(entry):
    south, west, north, east, crs = entry['params']['bbox'].split(',')
    if crs != 'EPSG:4326':
        raise ValueError('unknown_ned_capture_crs')
    return tuple(map(float, (west, south, east, north)))


def response_replay(body, entry, query_string):
    bounds, _ = parse_viewport(query_string)
    # Validate against the original request first. Filter the exact retained objects for the replay viewport.
    response = ned.decode(body, provider_body_extent(entry), http_status=entry['http_status'],
                          observation='recorded', observed_at=entry['retrieved_at'],
                          source_sha256=entry['response_sha256'])
    viewport = box(*bounds)
    return {**response, 'features': [row for row in response['features'] if shape(row['geometry']).intersects(viewport)]}


def parcel_feature(pnu, geom, address, edition, area):
    return {'type': 'Feature', 'geometry': geom, 'properties': {
        'pnu': pnu, 'region': pnu[:2], 'address': address, 'source_edition': edition,
        'reference_date': None, 'map_area_m2': area,
    }}


def parcels_from_wfs(folder, entries):
    features = []
    for entry in entries:
        payload = json.loads(read_capture(folder, entry))
        declared = payload.get('crs', {}).get('properties', {}).get('name')
        if declared not in ('EPSG:4326', 'urn:ogc:def:crs:EPSG::4326'):
            raise ValueError('unverified_wfs_crs')
        rows = payload['features']
        if len(rows) != entry['record_count'] or entry.get('total_count') != len(rows):
            raise ValueError('incomplete_recorded_wfs_batch')
        for feature in rows:
            properties = feature['properties']
            geom = feature['geometry']
            check, _ = geometry_check(geom, declared)
            if not check['valid']:
                raise ValueError('invalid_recorded_wfs_geometry')
            features.append(parcel_feature(properties['pnu'], geom, properties.get('addr'),
                                           'recorded-r8-wfs:' + entry['retrieved_at'][:10], check['area_m2']))
    return features


def setup(case, archive_root, output, seoul_zip):
    partial = report('official_partial_parcel_crosscheck.json')
    transfer = report('request_manifest.json')['cases']
    if case == 'guwol':
        boundary_folder = archive_root / 'r8-c/.test-tmp/r8-c/samples'
        boundary_entry = partial['geometry_source_request']
        parcel_folder = archive_root / 'r8-official-evidence/.test-tmp/r8-official'
        entries = [entry for entry in report('official_resolution_sources.json')['events']
                   if entry.get('source_row') == 1481 and entry.get('source') == 'wfs'
                   and 'expected_addresses' in entry]
        parcels = parcels_from_wfs(parcel_folder, entries)
        if {row['properties']['pnu'] for row in parcels} != {row['pnu'] for row in partial['records']}:
            raise ValueError('recorded_guwol_pnu_mismatch')
        parcel_source = {'observation': 'recorded', 'scope': '37 residential schedule rows',
                         'responses': [_source(entry) for entry in entries]}
    else:
        boundary_folder = archive_root / 'r8-a/.test-tmp/r8/transfer-1'
        boundary_entry = transfer[case]['city']
        if case == 'daeheung2':
            entry = transfer[case]['parcel']
            parcels = parcels_from_wfs(boundary_folder, [entry])
            parcel_source = {'observation': 'recorded', 'scope': 'one R8 vicinity PNU', 'responses': [_source(entry)]}
        else:
            body = read_capture(boundary_folder, boundary_entry)
            bounds = provider_body_extent(boundary_entry)
            decoded = ned.decode(body, bounds, http_status=200, observation='recorded')
            boundary, = decoded['features']
            report_bounds = shape(boundary['geometry']).bounds
            stats = Inventory()
            parcels = [parcel_feature(pnu, mapping(geom), address, seoul_zip.stem, None)
                       for pnu, address, geom, _ in iter_parcels(seoul_zip, REGIONS['seoul'], stats, bounds=report_bounds)]
            parcel_source = {'observation': 'local_edition', 'source_edition': seoul_zip.stem,
                             'sha256': file_sha256(seoul_zip), 'source_crs': 'EPSG:5186',
                             'scope': 'all extracted AL_D002 parcels intersecting reference bbox',
                             'scanned_rows': stats.source_rows, 'repaired': stats.repaired}
    path = output / (case + '-private-parcels.geojson')
    path.write_text(json.dumps({'type': 'FeatureCollection', 'features': parcels}, ensure_ascii=False), encoding='utf8')
    return path, read_capture(boundary_folder, boundary_entry), boundary_entry, parcel_source


def _source(entry):
    return {key: entry[key] for key in ('endpoint', 'http_status', 'record_count', 'retrieved_at', 'response_sha256')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worktrees', type=Path, required=True)
    parser.add_argument('--seoul-zip', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=['gocheok-control', 'daeheung2', 'guwol'], required=True)
    parser.add_argument('--stdio', action='store_true', help='Serve the recorded API and built frontend over the test bridge.')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    path, body, entry, parcel_source = setup(args.case, args.worktrees, args.output, args.seoul_zip)
    inventory = FileInventory(path)
    boundaries = lambda query_string: response_replay(body, entry, query_string)
    bounds = provider_body_extent(entry)
    viewport = urlencode({'bbox': ','.join(map(str, bounds)), 'zoom': 17})
    feature, = boundaries(viewport)['features']
    props = feature['properties']
    lookup = viewport + '&' + urlencode({key: props[key] for key in ('boundary_id', 'source_version')})
    result = query(lookup, boundaries=boundaries, inventory=lambda: inventory, membership=recorded_membership())
    summary = {key: value for key, value in result.items() if key not in ('boundary', 'features')}
    summary['parcel_source'] = parcel_source
    (args.output / (args.case + '-summary.json')).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf8')
    if args.stdio:
        # Imported only for the in-process browser bridge.
        from services.review_ui.server import Handler
        from tests.atlas_parcel_fixture import InProcessHandler, exchange

        class ReplayHandler(InProcessHandler):
            atlas_membership = Handler.atlas_membership

            def atlas_inventory(self):
                return inventory

            def redevelopment_boundaries(self, query_string):
                return boundaries(query_string)

        for line in sys.stdin:
            print(json.dumps(exchange(json.loads(line), 18767, handler=ReplayHandler)), flush=True)
    else:
        counts = {relation: sum(row['relation'] == relation for row in result.get('intersections', []))
                  for relation in ('positive_area', 'touch_only', 'disjoint', 'invalid')}
        print(json.dumps({'case': args.case, 'state': result['state'], 'counts': counts,
                          'reference_http_status': result['boundary_source']['http_status'],
                          'reference_features': result['boundary_source']['valid_features'],
                          'candidate_set_sha256': result.get('candidate_set_sha256')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
