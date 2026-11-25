"""Synthetic selection probe only; no production contract or geocoding."""
from datetime import date
from math import asin, cos, radians, sin, sqrt

def distance_m(a, b):
    lat1, lon1 = map(radians, a); lat2, lon2 = map(radians, b)
    h = sin((lat2-lat1)/2)**2 + cos(lat1)*cos(lat2)*sin((lon2-lon1)/2)**2
    return 12742000 * asin(sqrt(min(1, h)))

def select(rows, *, asof, snapshot_date, start, district, mode, center=None, radius_m=None,
           area_min, area_max, year_min, year_max, property_type):
    if snapshot_date > asof:
        raise ValueError('snapshot unavailable at as-of date')
    if mode not in ('radius', 'district') or (mode == 'radius' and (center is None or radius_m is None or radius_m < 0)):
        raise ValueError('explicit valid selection mode required')
    selected, excluded = [], []
    for r in rows:
        if r.get('cancelled') or r.get('correction_unknown') or not (start <= r['date'] <= asof):
            excluded.append(r); continue
        if r.get('property_type') != property_type or not (area_min <= r['area'] <= area_max) or not (year_min <= r['year'] <= year_max):
            excluded.append(r); continue
        if mode == 'district':
            inside = r.get('district') == district
        else:
            point = r.get('coordinates')
            inside = point is not None and distance_m(center, point) <= radius_m
        (selected if inside else excluded).append(r)
    return selected, excluded
