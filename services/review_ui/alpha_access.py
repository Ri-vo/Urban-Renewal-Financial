"""Fail-closed access contract for a controlled, authenticated Alpha ingress.

The proxy authenticates the user; the application verifies its independent
shared secret and the explicit principal allowlist on every request.
Forwarded network identity is deliberately not used.
"""
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
import re
from urllib.parse import urlsplit

USER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.@+-]{0,127}')
TOKEN = re.compile(r'[A-Za-z0-9_-]{32,128}')
MAX_USERS = 16
MAX_SESSIONS_PER_USER = 32
MAX_ACTIVE_REQUESTS = 8
HEALTH = frozenset(('/health', '/ready'))
INTERNAL_ONLY = frozenset((
    '/sp2.html', '/api/atlas/sp2-synthetic-reference',
    '/api/atlas/reference-wfs', '/api/atlas/reference-wms',
    '/api/x1/schema', '/api/x1/comparison-schema', '/api/x1/source-schema',
    '/api/b2/schema',
))


class AccessError(ValueError):
    def __init__(self, code, status):
        super().__init__(code)
        self.code, self.status = code, status


def local_origin(origin):
    parts = urlsplit(origin)
    return parts.scheme == 'http' and parts.hostname in ('localhost', '127.0.0.1')


@dataclass(frozen=True)
class AlphaAccess:
    origin: str
    users: frozenset
    proxy_token: str = field(repr=False)
    management_user: str | None = None

    def __post_init__(self):
        from .runtime import allowed_origins
        if allowed_origins(self.origin) != frozenset((self.origin,)):
            raise ValueError('Alpha requires one explicit origin')
        if not (self.origin.startswith('https://') or local_origin(self.origin)):
            raise ValueError('Alpha requires HTTPS (HTTP loopback only for local testing)')
        if (not 1 <= len(self.users) <= MAX_USERS
                or not all(USER.fullmatch(user) for user in self.users)):
            raise ValueError('Invalid Alpha user allowlist')
        if not TOKEN.fullmatch(self.proxy_token):
            raise ValueError('Invalid Alpha proxy secret')
        if self.management_user is not None and self.management_user not in self.users:
            raise ValueError('Alpha management user must be allowlisted')

    @classmethod
    def from_environment(cls, environ, origins):
        token = environ.get('URF_ALPHA_PROXY_TOKEN')
        raw_users = environ.get('URF_ALPHA_USERS')
        management_user = environ.get('URF_ALPHA_MANAGEMENT_USER')
        if token is None and raw_users is None and management_user is None:
            if origins and any(not local_origin(origin) for origin in origins):
                raise ValueError('External origins require authenticated Alpha ingress')
            return None
        if not token or not raw_users or not origins or len(origins) != 1:
            raise ValueError('Alpha requires a proxy secret, users and one origin')
        users = [user.strip() for user in raw_users.split(',')]
        if len(set(users)) != len(users):
            raise ValueError('Duplicate Alpha user')
        return cls(next(iter(origins)), frozenset(users), token, management_user)

    @staticmethod
    def storage_scope(user):
        return sha256(('peak-alpha-tab-v1:' + user).encode('ascii')).hexdigest()

    def authorize(self, headers, method, target, peer, port):
        if not target.startswith('/') or target.startswith('//'):
            raise AccessError('invalid_request_target', 400)
        path = urlsplit(target).path
        if any(name.lower() == 'forwarded' or name.lower().startswith('x-forwarded-')
               or name.lower() in ('x-real-ip', 'x-original-url', 'x-rewrite-url')
               for name in headers.keys()):
            raise AccessError('untrusted_forwarded_header', 403)
        hosts = headers.get_all('Host', [])
        origins = headers.get_all('Origin', [])
        users = headers.get_all('X-Peak-User', [])
        tokens = headers.get_all('X-Peak-Proxy-Token', [])
        if path in HEALTH:
            if (method == 'GET' and target == path and peer == '127.0.0.1'
                    and len(hosts) == 1 and hosts[0] in (f'127.0.0.1:{port}', f'localhost:{port}')
                    and not origins and not users and not tokens):
                return None
            raise AccessError('not_found', 404)
        if hosts != [urlsplit(self.origin).netloc]:
            raise AccessError('host_not_allowed', 403)
        if origins not in ([], [self.origin]) or (method not in ('GET', 'HEAD') and not origins):
            raise AccessError('origin_not_allowed', 403)
        if (len(users) != 1 or len(tokens) != 1 or not TOKEN.fullmatch(tokens[0])
                or not compare_digest(tokens[0], self.proxy_token) or users[0] not in self.users):
            raise AccessError('authentication_required', 401)
        user = users[0]
        if path in INTERNAL_ONLY:
            raise AccessError('not_found', 404)
        if (path == '/api/management' or path.startswith('/api/management/')) and user != self.management_user:
            raise AccessError('management_access_denied', 403)
        return user
