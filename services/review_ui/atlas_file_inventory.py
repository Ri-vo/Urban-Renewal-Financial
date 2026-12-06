"""Opt-in, read-only inventory for a small Atlas local review extract."""
from copy import deepcopy
from datetime import date
from functools import lru_cache
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from shapely.geometry import box, shape

from domain.site_parcel_membership import valid_pnu

from .atlas_parcels import InventoryUnavailable, has_province_prefix

MAX_BYTES = 8 * 1024 * 1024
MAX_PARCELS = 1000


@lru_cache(maxsize=1)
def file_inventory(path):
    # The extract is prepared once for a review session. Restart after replacing it.
    try:
        return FileInventory(path)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        raise InventoryUnavailable('atlas_invalid_extract') from error


class FileInventory:
    inventory_mode = 'file'

    def __init__(self, path):
        with Path(path).open('rb') as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise InventoryUnavailable('atlas_extract_too_large')
        self.content_sha256 = sha256(data).hexdigest()
        payload = json.loads(data)
        features = payload.get('features')
        if (payload.get('type') != 'FeatureCollection' or not isinstance(features, list)
                or not 1 <= len(features) <= MAX_PARCELS):
            raise InventoryUnavailable('atlas_invalid_extract')

        self.parcels = {}
        for feature in features:
            props = feature['properties']
            pnu = props['pnu']
            area = props.get('map_area_m2')
            address = props.get('address')
            reference_date = props.get('reference_date')
            geometry = shape(feature['geometry'])
            if (feature.get('type') != 'Feature' or not valid_pnu(pnu) or pnu in self.parcels
                    or props['region'] != pnu[:2] or not isinstance(props['source_edition'], str)
                    or not 1 <= len(props['source_edition']) <= 120
                    or address is not None and not isinstance(address, str)
                    or area is not None and (type(area) not in (int, float) or not isfinite(area) or area <= 0)
                    or geometry.geom_type not in ('Polygon', 'MultiPolygon')
                    or geometry.is_empty or not geometry.is_valid):
                raise InventoryUnavailable('atlas_invalid_extract_parcel')
            if reference_date is not None:
                date.fromisoformat(reference_date)
            west, south, east, north = geometry.bounds
            if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
                raise InventoryUnavailable('atlas_invalid_extract_crs')

            self.parcels[pnu] = ({
                'type': 'Feature', 'geometry': feature['geometry'], 'properties': {
                    'pnu': pnu, 'address': address, 'region': props['region'],
                    'source_edition': props['source_edition'], 'reference_date': reference_date,
                    'map_area_m2': area,
                },
            }, geometry)

    def viewport(self, bounds, limit):
        window = box(*bounds)
        features = [feature for feature, geometry in self.parcels.values() if geometry.intersects(window)][:limit]
        sources = sorted({
            (props['region'], props['source_edition'], props['reference_date'])
            for feature in features for props in [feature['properties']]
        }, key=lambda source: (source[0], source[1], source[2] or ''))
        return deepcopy(features), 'unknown', [
            dict(region=region, source_edition=edition, reference_date=reference_date)
            for region, edition, reference_date in sources
        ]

    def candidates(self, pnus):
        rows = []
        for pnu in sorted(self.parcels.keys() & pnus):
            feature, _ = self.parcels[pnu]
            props = feature['properties']
            raw_date = props['reference_date']
            rows.append((props['source_edition'], date.fromisoformat(raw_date) if raw_date else None,
                         pnu, deepcopy(feature['geometry'])))
        return rows

    def find_parcels(self, *, pnus=(), lot=None, related=(), limit):
        addresses = [lot] if lot else related
        matches = []
        for pnu, (feature, _) in self.parcels.items():
            address = feature['properties']['address']
            if pnu in pnus or address and any(
                address == value or (not has_province_prefix(value)
                                     and address.endswith(' ' + value))
                for value in addresses
            ):
                matches.append(feature)
                if len(matches) == limit:
                    break
        return deepcopy(matches)
