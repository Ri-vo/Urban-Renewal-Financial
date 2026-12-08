"""Anonymous browser workspaces behind a controlled same-origin ingress."""
from collections import deque
from hashlib import sha256
from hmac import compare_digest, new as hmac_new
import re
from secrets import token_hex
from threading import Lock
from time import monotonic, time
from urllib.parse import urlsplit

SECRET = re.compile(r'[A-Za-z0-9_-]{43,128}')
CREDENTIAL = re.compile(r'([0-9a-f]{64})\.([0-9]{1,12})\.([0-9a-f]{64})')
WORKSPACE_TTL = 30 * 24 * 60 * 60
WORKSPACE_RENEW_WINDOW = 7 * 24 * 60 * 60
STORE_IDLE_TTL = 2 * 60 * 60
MAX_RESIDENT_STORES = 64
MAX_SESSIONS_PER_WORKSPACE = 16
MAX_ACTIVE_REQUESTS = 8
NEW_WORKSPACES_PER_MINUTE = 120
HEALTH = frozenset(('/health', '/ready'))
INTERNAL_ONLY = frozenset((
    '/sp2.html', '/api/atlas/sp2-synthetic-reference',
    # Retired preview URLs still return 404 at ingress before workspace checks.
    '/api/atlas/reference-wfs', '/api/atlas/reference-wms',
    '/api/x1/examples', '/api/x1/schema', '/api/x1/comparison-schema', '/api/x1/source-schema',
    '/api/b2/schema',
))


class AccessError(ValueError):
    def __init__(self, code, status):
        super().__init__(code)
        self.code, self.status = code, status


def local_origin(origin):
    parts = urlsplit(origin)
    return parts.scheme == 'http' and parts.hostname in ('localhost', '127.0.0.1')


class AlphaAccess:
    def __init__(self, origin, proxy_token, workspace_secret):
        from .runtime import allowed_origins
        if allowed_origins(origin) != frozenset((origin,)):
            raise ValueError('Alpha requires one explicit origin')
        if not (origin.startswith('https://') or local_origin(origin)):
            raise ValueError('Alpha requires HTTPS (HTTP loopback only for local testing)')
        if not SECRET.fullmatch(proxy_token) or not SECRET.fullmatch(workspace_secret):
            raise ValueError('Invalid Alpha secret')
        if compare_digest(proxy_token, workspace_secret):
            raise ValueError('Use independent Alpha secrets')
        self.origin = origin
        self._proxy_token = proxy_token
        self._workspace_secret = workspace_secret.encode('ascii')
        self.secure = origin.startswith('https://')
        self.cookie_name = '__Host-peak_workspace' if self.secure else 'peak_workspace_dev'
        self._issued = deque()
        self._issue_lock = Lock()

    @classmethod
    def from_environment(cls, environ, origins):
        proxy = environ.get('URF_ALPHA_PROXY_TOKEN')
        secret = environ.get('URF_ALPHA_WORKSPACE_SECRET')
        if proxy is None and secret is None:
            if origins and any(not local_origin(origin) for origin in origins):
                raise ValueError('External origins require controlled Alpha ingress')
            return None
        if not proxy or not secret or not origins or len(origins) != 1:
            raise ValueError('Alpha requires two secrets and one origin')
        return cls(next(iter(origins)), proxy, secret)

    @staticmethod
    def storage_scope(workspace):
        # Public UI marker, not a credential.
        return sha256(('peak-alpha-tab-v2:' + workspace).encode('ascii')).hexdigest()

    def _mac(self, payload):
        return hmac_new(self._workspace_secret, ('peak-workspace-v1:' + self.origin + ':' + payload).encode('ascii'), sha256).hexdigest()

    def _verified_credential(self, headers):
        found = []
        for header in headers.get_all('Cookie', []):
            for part in header.split(';'):
                key, sep, value = part.strip().partition('=')
                if sep and key == self.cookie_name:
                    found.append(value)
        if len(found) != 1:
            return None
        match = CREDENTIAL.fullmatch(found[0])
        if not match:
            return None
        workspace, expires, signature = match.groups()
        now = int(time())
        if not now < int(expires) <= now + WORKSPACE_TTL:
            return None
        if not compare_digest(signature, self._mac(workspace + '.' + expires)):
            return None
        return workspace, int(expires)

    def _credential(self, headers):
        verified = self._verified_credential(headers)
        return verified[0] if verified else None

    def _issue(self):
        now = monotonic()
        with self._issue_lock:
            while self._issued and self._issued[0] <= now - 60:
                self._issued.popleft()
            if len(self._issued) >= NEW_WORKSPACES_PER_MINUTE:
                raise AccessError('workspace_creation_rate', 429)
            self._issued.append(now)
        workspace = token_hex(32)
        return workspace, self._cookie(workspace)

    def _cookie(self, workspace):
        payload = workspace + '.' + str(int(time()) + WORKSPACE_TTL)
        value = payload + '.' + self._mac(payload)
        cookie = (f'{self.cookie_name}={value}; Path=/; Max-Age={WORKSPACE_TTL}; '
                  'HttpOnly; SameSite=Lax')
        if self.secure:
            cookie += '; Secure'
        return cookie

    def authorize(self, headers, method, target, peer, port):
        if not target.startswith('/') or target.startswith('//'):
            raise AccessError('invalid_request_target', 400)
        if any(name.lower() == 'forwarded' or name.lower().startswith('x-forwarded-')
               or name.lower() in ('x-real-ip', 'x-original-url', 'x-rewrite-url', 'x-peak-user')
               for name in headers.keys()):
            raise AccessError('untrusted_forwarded_header', 403)
        path = urlsplit(target).path
        if len(target) > 8192:
            raise AccessError('request_target_too_long', 414)
        if headers.get_all('Transfer-Encoding', []) or len(headers.get_all('Content-Length', [])) > 1:
            raise AccessError('invalid_request_framing', 400)
        hosts = headers.get_all('Host', [])
        origins = headers.get_all('Origin', [])
        tokens = headers.get_all('X-Peak-Proxy-Token', [])
        if path in HEALTH:
            if (method == 'GET' and target == path and peer == '127.0.0.1'
                    and len(hosts) == 1 and hosts[0] in (f'127.0.0.1:{port}', f'localhost:{port}')
                    and not origins and not tokens):
                return None, None
            raise AccessError('not_found', 404)
        if hosts != [urlsplit(self.origin).netloc]:
            raise AccessError('host_not_allowed', 403)
        if origins not in ([], [self.origin]) or (method not in ('GET', 'HEAD') and not origins):
            raise AccessError('origin_not_allowed', 403)
        if (len(tokens) != 1 or not SECRET.fullmatch(tokens[0])
                or not compare_digest(tokens[0], self._proxy_token)):
            raise AccessError('ingress_not_allowed', 403)
        if path in INTERNAL_ONLY:
            raise AccessError('not_found', 404)
        verified = self._verified_credential(headers)
        if verified is not None:
            workspace, expires = verified
            # A stale tab must not submit or retrieve private work under a
            # replacement cookie issued in another tab. This marker is public;
            # the authenticated cookie remains the sole ownership credential.
            scoped = (method not in ('GET', 'HEAD') or
                      path.startswith(('/api/management/', '/api/x1/sessions/')) or
                      path in ('/api/p32/market-evidence', '/api/review/contract-disclosures'))
            if scoped and headers.get_all('X-Peak-Workspace-Scope', []) != [self.storage_scope(workspace)]:
                raise AccessError('workspace_changed', 409)
            # Renew only on a normal homepage navigation near expiration.
            # A new signature retains the workspace and its non-secret tab scope.
            renew = (method == 'GET' and path == '/'
                     and expires - int(time()) <= WORKSPACE_RENEW_WINDOW)
            return workspace, self._cookie(workspace) if renew else None
        if method == 'GET' and path == '/':
            return self._issue()
        if method in ('GET', 'HEAD') and path.startswith(('/assets/', '/design/')):
            return None, None
        raise AccessError('workspace_required', 401)
