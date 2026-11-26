"""Read-only Review UI contract for a reviewed market evidence snapshot."""
import os
import re
from urllib.parse import parse_qs

from .snapshot import SCHEMA_VERSION, read_snapshot
from services.x1_consumer.sessions import SessionError


def dispatch(handler, query):
    try:
        handler.check_origin()
        params = parse_qs(query, keep_blank_values=True, max_num_fields=1)
        values = params.get('site', [])
        if set(params) != {'site'} or len(values) != 1 or not re.fullmatch(r'[a-z0-9_]{1,64}', values[0]):
            raise ValueError('invalid site query')
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except ValueError:
        return handler.respond(400, {'error': 'invalid_market_site_query'})
    path = os.environ.get('P32_MARKET_SNAPSHOT')
    sites = read_snapshot(path) if path else None
    if sites is None:
        return handler.respond(503, {'error': 'market_snapshot_unavailable'})
    if values[0] not in sites:
        return handler.respond(404, {'error': 'unknown_market_site'})
    entry = sites[values[0]]
    if not isinstance(entry, dict) or not isinstance(entry.get('indicators'), dict):
        return handler.respond(503, {'error': 'market_snapshot_unavailable'})
    return handler.respond(200, {**entry, 'schema_version': SCHEMA_VERSION})
