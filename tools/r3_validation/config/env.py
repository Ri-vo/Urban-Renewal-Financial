"""Explicit .env loading; accept encoded portal keys without double encoding."""
import os
from urllib.parse import unquote
from dotenv import dotenv_values


def load_credentials(path=None, *, additional_service_keys=()):
    values = dotenv_values(path, interpolate=False) if path else {}
    names = {'VWORLD_API_KEY': 'v_world_api', 'DATA_GO_KR_SERVICE_KEY': 'data_go_api'}
    names.update(dict.fromkeys(additional_service_keys))
    for canonical, alias in names.items():
        candidates = [values[k] for k in (canonical, alias) if k and values.get(k)]
        if len(set(candidates)) > 1:
            raise ValueError(f'conflicting credential variables: {canonical}/{alias}')
        fallback = os.getenv(alias, '') if alias else ''
        value = candidates[0] if candidates else os.getenv(canonical, fallback)
        if canonical == 'DATA_GO_KR_SERVICE_KEY' or canonical in additional_service_keys:
            value = unquote(value)  # requests applies URL encoding exactly once; '+' stays literal.
        os.environ[canonical] = value
    return {name: bool(os.getenv(name)) for name in names}
