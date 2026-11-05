"""Local-only GIS inspection. Export scalar diagnostics, never source coordinates."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import zipfile


def pnu_from_lot(lot):
    mountain = lot.startswith('산')
    main, _, sub = lot.removeprefix('산').partition('-')
    if not main.isdigit() or (sub and not sub.isdigit()):
        raise ValueError('invalid lot')
    if not 0 < int(main) <= 9999 or not 0 <= int(sub or 0) <= 9999:
        raise ValueError('lot out of range')
    return '1153010600' + ('2' if mountain else '1') + f'{int(main):04d}{int(sub or 0):04d}'


def inspect(raw):
    import shapefile
    import shapely
    from shapely.geometry import shape
    from shapely.ops import transform
    from shapely.validation import explain_validity
    from pyproj import CRS, Transformer, __version__ as proj_version
    import pyproj

    # Refuse changed or unrecognized inputs before computing anything.
    source = Path(__file__).parent / 'reports'
    manifest = json.loads((source / 'source_access_manifest.json').read_text(encoding='utf8'))
    wfs = json.loads((source / 'wfs_manifest.json').read_text(encoding='utf8'))
    expected = {e['name']: e['sha256'] for e in manifest if e.get('sha256')}
    expected.update({e['saved_path']: e['saved_sha256'] for e in wfs})
    names = ['plan-4.zip', 'plan-5.zip'] + ['wfs-' + e['candidate_pnu'] + '.json' for e in wfs]
    for name in names:
        if hashlib.sha256((raw / name).read_bytes()).hexdigest() != expected[name]:
            raise ValueError('source hash mismatch: ' + name)

    result = {'tool_versions': {'pyshp': shapefile.__version__, 'shapely': shapely.__version__,
                               'pyproj': proj_version, 'proj': pyproj.proj_version_str},
              'restricted_geometry_exported': False, 'boundaries': [], 'parcels': []}
    geometries = []
    for name in ['plan-4.zip', 'plan-5.zip']:
        with zipfile.ZipFile(raw / name) as z:
            shp = next(n for n in z.namelist() if n.endswith('.shp'))
            base = shp[:-4]
            crs = CRS.from_wkt(z.read(base + '.prj').decode())
            r = shapefile.Reader(shp=io.BytesIO(z.read(shp)), shx=io.BytesIO(z.read(base + '.shx')),
                                 dbf=io.BytesIO(z.read(base + '.dbf')), encoding='cp949')
            selected = [(i, rec) for i, rec in enumerate(r.iterRecords())
                        if rec['DGM_NM'] == '고척4' and rec['SIGNGU_SE'] == '11530']
            if len(selected) != 1:
                raise ValueError('ambiguous or absent Gocheok 4 feature')
            index, rec = selected[0]
            g = shape(r.shape(index).__geo_interface__)
            forward = Transformer.from_crs(crs, 4326, always_xy=True)
            backward = Transformer.from_crs(4326, crs, always_xy=True)
            wgs = transform(forward.transform, g)
            rt = transform(backward.transform, wgs)
            geometries.append(g)
            result['boundaries'].append({
                'source_file': name, 'source_feature_index_0': index,
                'source_record_id': rec['PRESENT_SN'], 'feature_count': 1,
                'source_crs_epsg': crs.to_epsg(), 'source_crs_wkt': crs.to_wkt(),
                'unit': crs.axis_info[0].unit_name, 'geometry_type': g.geom_type,
                'is_valid': g.is_valid, 'validity': explain_validity(g), 'is_empty': g.is_empty,
                'finite_coordinates': all(math.isfinite(v) for v in g.bounds),
                'parts': len(g.geoms) if hasattr(g, 'geoms') else 1,
                'holes': sum(len(p.interiors) for p in g.geoms) if hasattr(g, 'geoms') else len(g.interiors),
                'computed_projected_area_m2': g.area, 'attribute_shape_area_m2': rec['SHAPE_AREA'],
                'display_area_attribute_m2': rec['DGM_AR'], 'record_create_date': str(rec['CREATE_DAT']),
                'notice_id_attribute': rec['NTFC_SN'] or None, 'drawing_id_attribute': rec['DRAWING_NO'] or None,
                'wgs84_seoul_sanity': 126 < wgs.centroid.x < 128 and 37 < wgs.centroid.y < 38,
                'roundtrip_hausdorff_m': g.hausdorff_distance(rt),
                'legal_boundary_effective_at': None,
                'legal_area_relative_error': None,
                'null_reason': 'same_date_same_definition_independent_legal_geometry_missing',
                'usage_decision': 'internal_inspection_only_no_service_geometry'})
    result['boundary_snapshot_comparison'] = {
        'topologically_equal': geometries[0].equals(geometries[1]),
        'symmetric_difference_m2': geometries[0].symmetric_difference(geometries[1]).area,
        'hausdorff_m': geometries[0].hausdorff_distance(geometries[1]),
        'interpretation': 'two_reference_snapshots_only_not_legal_currentness'}

    for e in wfs:
        pnu = e['candidate_pnu']
        d = json.loads((raw / e['saved_path']).read_text(encoding='utf8'))
        features = d.get('features', [])
        exact = [f for f in features if f['properties'].get('pnu') == pnu]
        item = {'pnu': pnu, 'official_lot': e['official_lot'], 'returned_count': len(features),
                'exact_pnu_count': len(exact), 'official_membership_as_of': '2021-04-14',
                'current_membership': None, 'current_membership_reason': 'current_dated_schedule_missing',
                'crs_response': d.get('crs'), 'geometry_effective_at': None,
                'geometry_date_reason': 'land_price_gosi_year_month_is_not_geometry_version',
                'area_relative_error': None, 'area_error_reason': 'independent_parcel_area_missing',
                'building_relation': None, 'building_reason': 'no_parcel_specific_building_evidence_in_reused_sample'}
        if len(exact) == 1:
            g = shape(exact[0]['geometry'])
            item.update(geometry_type=g.geom_type, is_valid=g.is_valid, validity=explain_validity(g),
                        is_empty=g.is_empty, finite_coordinates=all(math.isfinite(v) for v in g.bounds),
                        lon_lat_axis_sanity=126 < g.centroid.x < 128 and 37 < g.centroid.y < 38,
                        land_price_reference_year_month=exact[0]['properties'].get('gosi_year','') + '-' + exact[0]['properties'].get('gosi_month',''))
            # No overlay: the available zone is restricted and not validated as current legal geometry.
        result['parcels'].append(item)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--raw-dir', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(inspect(args.raw_dir), ensure_ascii=False, indent=2) + '\n', encoding='utf8')
