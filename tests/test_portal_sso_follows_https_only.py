"""The client portal's SSO button follows only an https URL, and the JSON route it asks
hands out only a URL the login link would redirect to.

  * GET /api/auth/oidc/authorize put whatever the URL builder made into its answer, while
    GET /api/auth/oidc/login checks it first (_idp_location): an absolute https URL of
    the identity provider. Both check it now; the JSON keeps its shape, and a URL that
    fails answers like a setup that cannot start.
  * the portal's startOidcLogin went to d.auth_url whatever it was. It takes the rule of
    the main login button (web/src/auth.js): https:// or nothing, and says why.

Portal Proxmox UI ships no Client Portal (plugins removed): the route's half stays.

MK Nov 2026
"""

import pytest

from test_oidc_login_link_768 import (
    AUTHORIZE, ENTRA, ENTRA_AUTHORIZE, KEYCLOAK, _configure, _open, _state_cookie,
)

NOT_CONFIGURED = {'error': 'OIDC authentication is not configured'}
UNUSABLE = ['http://idp.example/auth', 'javascript:alert(1)', 'data:text/html,<b>x</b>',
            '/api/auth/oidc/login', '//idp.example/auth', 'https://user:pw@idp.example/auth',
            'https://idp.example:99999/auth', 'https://idp.example\x00.evil.example/auth',
            'https://localhost/api/auth/oidc/authorize', '?client_id=pegaprox-client']


# --- the JSON route ---------------------------------------------------------------------

def test_a_usable_endpoint_is_still_handed_out(api):
    _configure(ENTRA)
    r = _open(api, AUTHORIZE, redirect_after='/portal')
    assert r.status_code == 200
    assert list(r.get_json()) == ['auth_url']
    assert r.get_json()['auth_url'].split('?')[0] == ENTRA_AUTHORIZE
    assert _state_cookie(r)[0].split(':')[3] == '/portal'


@pytest.mark.parametrize('endpoint', UNUSABLE)
def test_an_unusable_endpoint_is_not_handed_out(api, monkeypatch, endpoint):
    _configure(KEYCLOAK, {'authorization_endpoint': endpoint}, monkeypatch)
    r = _open(api, AUTHORIZE)
    assert r.status_code == 400
    assert r.get_json() == NOT_CONFIGURED
    assert _state_cookie(r) is None
    # the login link answers alike for the same setup
    link = _open(api)
    assert link.status_code == 302 and link.headers['Location'] == '/'
