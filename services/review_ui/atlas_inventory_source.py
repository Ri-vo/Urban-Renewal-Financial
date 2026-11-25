"""Select the Atlas inventory without silently replacing an explicit source."""
import os
from pathlib import Path

DEFAULT_ATLAS_EXTRACT = Path(__file__).resolve().parents[2] / 'geometric_diagram' / 'atlas-review.geojson'


def inventory_source(environ=None):
    """Explicit extract > explicit index > explicit PostGIS > bundled extract."""
    env = os.environ if environ is None else environ
    if env.get('ATLAS_PARCEL_EXTRACT'):
        return 'file', env['ATLAS_PARCEL_EXTRACT']
    if env.get('ATLAS_PARCEL_INDEX'):
        return 'index', env['ATLAS_PARCEL_INDEX']
    if env.get('ATLAS_POSTGIS_DSN'):
        return 'postgis', None
    return 'file', str(DEFAULT_ATLAS_EXTRACT)
