"""Explicit .env loading; accept encoded portal keys without double encoding."""
import os
from urllib.parse import unquote
from dotenv import dotenv_values


def load_credentials(path=None):
    values = dotenv_values(path, interpolate=False) if path else {}
    for canonical, alias in [('VWORLD_API_KEY', 'v_world_api'),
                             ('DATA_GO_KR_SERVICE_KEY', 'data_go_api')]:
        candidates = [values[k] for k in (canonical, alias) if values.get(k)]
        if len(set(candidates)) > 1:
            raise ValueError(f'conflicting credential variables: {canonical}/{alias}')
        value = candidates[0] if candidates else os.getenv(canonical, os.getenv(alias, ''))
        if canonical == 'DATA_GO_KR_SERVICE_KEY':
            value = unquote(value)  # requests applies URL encoding exactly once; '+' stays literal.
        os.environ[canonical] = value
    return {name: bool(os.getenv(name)) for name in ('VWORLD_API_KEY','DATA_GO_KR_SERVICE_KEY')}
