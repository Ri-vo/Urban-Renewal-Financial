"""Reference-boundary endpoint. Real data remains disabled pending source validation."""
from .atlas_parcels import collection, parse_viewport


def unavailable(query):
    parse_viewport(query)
    return collection(state='unavailable', coverage='unknown', source=None, reference_date=None,
                      limitations=['Reference boundary source and candidate crosswalk are not verified.'])
