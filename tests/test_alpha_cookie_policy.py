from email.message import Message
from http.cookies import SimpleCookie
from unittest.mock import patch

import pytest

from services.review_ui import alpha_access as policy
from services.review_ui.alpha_access import AccessError, AlphaAccess

ORIGIN = 'https://peak.example.invalid'
PROXY = 'p' * 43
SECRET = 's' * 43
NOW = 1800000000


def headers(cookie=None, **overrides):
    result = Message()
    values = {'Host': 'peak.example.invalid', 'X-Peak-Proxy-Token': PROXY}
    if cookie:
        values['Cookie'] = cookie
    values.update(overrides)
    for name, value in values.items():
        if value is not None:
            result[name] = value
    return result


def auth(alpha, h, method='GET', path='/'):
    return alpha.authorize(h, method, path, '127.0.0.1', 8767)


def cookie_pair(set_cookie):
    return set_cookie.split(';', 1)[0]


def assert_rejected(alpha, h, status, method='GET', path='/api/management/projects'):
    with pytest.raises(AccessError) as err:
        auth(alpha, h, method, path)
    assert err.value.status == status


def test_renewal_retains_workspace_and_tab_scope():
    alpha = AlphaAccess(ORIGIN, PROXY, SECRET)
    with patch.object(policy, 'time', return_value=NOW):
        owner, raw = auth(alpha, headers())
        cookie = cookie_pair(raw)
        parsed = SimpleCookie(raw)[alpha.cookie_name]
        assert parsed['httponly'] and parsed['secure']
        assert parsed['samesite'] == 'Lax' and parsed['path'] == '/' and not parsed['domain']
        assert int(parsed['max-age']) == policy.WORKSPACE_TTL
        assert auth(alpha, headers(cookie)) == (owner, None)
    with patch.object(policy, 'time', return_value=NOW + policy.WORKSPACE_TTL - policy.WORKSPACE_RENEW_WINDOW - 1):
        assert auth(alpha, headers(cookie)) == (owner, None)
    renew_at = NOW + policy.WORKSPACE_TTL - policy.WORKSPACE_RENEW_WINDOW
    scope = AlphaAccess.storage_scope(owner)
    with patch.object(policy, 'time', return_value=renew_at):
        h = headers(cookie, **{'X-Peak-Workspace-Scope': scope})
        assert auth(alpha, h, path='/api/management/projects') == (owner, None)
        renewed_owner, renewed = auth(alpha, headers(cookie))
        assert renewed_owner == owner and renewed and cookie_pair(renewed) != cookie
        fresh = cookie_pair(renewed)
        assert int(fresh.split('.')[1]) == renew_at + policy.WORKSPACE_TTL
        assert auth(alpha, headers(fresh)) == (owner, None)
    with patch.object(policy, 'time', return_value=NOW + policy.WORKSPACE_TTL):
        restart = AlphaAccess(ORIGIN, PROXY, SECRET)
        assert auth(restart, headers(fresh, **{'X-Peak-Workspace-Scope': scope}), path='/api/management/projects') == (owner, None)
        assert_rejected(restart, headers(cookie, **{'X-Peak-Workspace-Scope': scope}), 401)
        replacement, _ = auth(restart, headers(cookie))
        assert replacement != owner


def test_forgery_duplicate_cookie_stale_scope_and_ingress():
    alpha = AlphaAccess(ORIGIN, PROXY, SECRET)
    owner, raw = auth(alpha, headers())
    cookie = cookie_pair(raw)
    forged = cookie[:-1] + ('0' if cookie[-1] != '0' else '1')
    assert_rejected(alpha, headers(forged), 401)
    assert_rejected(alpha, headers(cookie + '; ' + cookie), 401)
    replacement, _ = auth(alpha, headers(forged))
    assert replacement != owner
    assert_rejected(alpha, headers(cookie, **{'X-Peak-Workspace-Scope': AlphaAccess.storage_scope(replacement)}), 409)
    assert_rejected(alpha, headers(cookie, **{'X-Peak-Workspace-Scope': AlphaAccess.storage_scope(owner), 'Origin': 'https://evil.invalid'}), 403, 'POST')
    assert_rejected(alpha, headers(cookie, **{'X-Peak-Proxy-Token': None}), 403)
    assert_rejected(alpha, headers(cookie, **{'Forwarded': 'proto=https'}), 403)
    assert_rejected(alpha, headers(cookie, **{'Transfer-Encoding': 'chunked'}), 400)


def test_local_cookie_and_rate_limit():
    alpha = AlphaAccess('http://127.0.0.1:8767', PROXY, SECRET)
    h = headers(Host='127.0.0.1:8767')
    owner, raw = auth(alpha, h)
    parsed = SimpleCookie(raw)[alpha.cookie_name]
    assert alpha.cookie_name == 'peak_workspace_dev' and not parsed['secure'] and parsed['httponly']
    assert len(owner) == 64
    with patch.object(policy, 'NEW_WORKSPACES_PER_MINUTE', 1):
        assert_rejected(alpha, h, 429, path='/')
