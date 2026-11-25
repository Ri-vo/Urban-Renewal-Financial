"""Select an explicitly configured Atlas inventory; no bundled real parcel data."""
import os


def inventory_source(environ=None):
    """Explicit extract > explicit index > explicit PostGIS; otherwise unconfigured."""
    env = os.environ if environ is None else environ
    if env.get('ATLAS_PARCEL_EXTRACT'):
        return 'file', env['ATLAS_PARCEL_EXTRACT']
    if env.get('ATLAS_PARCEL_INDEX'):
        return 'index', env['ATLAS_PARCEL_INDEX']
    if env.get('ATLAS_POSTGIS_DSN'):
        return 'postgis', None
    return 'unconfigured', None
