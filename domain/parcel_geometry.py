"""Shared R8 CRS validation and parcel/reference intersection measurements."""
from functools import lru_cache
import math

from pyproj import CRS, Transformer
from pyproj.exceptions import CRSError, ProjError
from shapely.errors import GEOSException
from shapely.geometry import shape
from shapely.ops import transform
from shapely.validation import explain_validity


@lru_cache(maxsize=16)
def _transformer(source, target):
    return Transformer.from_crs(source, target, always_xy=True).transform


def geometry_check(geometry, crs):
    """Explicit CRS, XY normalization, finite coordinates, no auto repair."""
    try:
        source = CRS.from_user_input(crs)
        if not isinstance(geometry, dict):
            raise ValueError('missing_geometry')
        obj = shape(geometry)
        if obj.geom_type not in ('Polygon', 'MultiPolygon') or obj.is_empty:
            raise ValueError('nonpolygon_or_empty')
        # Walk ALL coordinates: finite bounds alone cannot exclude internal NaN.
        def finite(coords):
            if isinstance(coords[0], (float, int)):
                return len(coords) >= 2 and all(math.isfinite(x) for x in coords)
            return all(finite(c) for c in coords)
        if not finite(geometry['coordinates']) or not obj.is_valid:
            raise ValueError('invalid_geometry:' + explain_validity(obj))
        wgs = transform(_transformer(source, 4326), obj)
        if not all(math.isfinite(x) for x in wgs.bounds) or not (
                120 < wgs.bounds[0] <= wgs.bounds[2] < 140 and
                30 < wgs.bounds[1] <= wgs.bounds[3] < 45):
            raise ValueError('outside_korea_or_axis_order')
        projected = transform(_transformer(source, 5179), obj)
        if not projected.is_valid or not math.isfinite(projected.area) or projected.area <= 0:
            raise ValueError('invalid_projected_polygon')
        return {'valid': True, 'reason': None, 'source_crs': source.to_string(),
                'normalized_crs': 'EPSG:4326', 'area_crs': 'EPSG:5179',
                'area_m2': projected.area, 'geometry_type': obj.geom_type}, wgs
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, CRSError, ProjError, GEOSException) as exc:
        return {'valid': False, 'reason': str(exc), 'source_crs': crs,
                'area_m2': None}, None


def polygon_overlap(parcel, boundary):
    """Measure WGS84 polygon topology and project positive areas to EPSG:5179."""
    project = _transformer(4326, 5179)
    overlap_geometry = parcel.intersection(boundary)
    if overlap_geometry.is_empty:
        return {'intersection_area_m2': 0.0, 'parcel_fraction': 0.0, 'relation': 'disjoint'}
    if overlap_geometry.area == 0:
        return {'intersection_area_m2': 0.0, 'parcel_fraction': 0.0, 'relation': 'touch_only'}
    parcel_area = transform(project, parcel).area
    # Full containment uses the same projected vertices for numerator and denominator.
    contained = boundary.covers(parcel)
    area = parcel_area if contained else transform(project, overlap_geometry).area
    # The projected intersection may have extra vertices along a contained edge.
    # For partial inclusion, clamp numerical overshoot without inventing containment.
    return {'intersection_area_m2': area, 'parcel_fraction': min(1.0, area / parcel_area),
            'relation': 'positive_area', 'partial_parcel': not contained}


def overlap(parcel, thematic, thematic_crs):
    """Computational intersections only. Boundary touch != positive area membership."""
    result = []
    for f in thematic:
        check, geom = geometry_check(f.get('geometry'), thematic_crs)
        item = {'id': f.get('id'), **check, 'intersection_area_m2': None,
                'parcel_fraction': None, 'relation': 'unvalidated'}
        if geom is not None and parcel is not None:
            measure = polygon_overlap(parcel, geom)
            item.update({key: measure[key] for key in ('intersection_area_m2', 'parcel_fraction', 'relation')})
        result.append(item)
    return result
