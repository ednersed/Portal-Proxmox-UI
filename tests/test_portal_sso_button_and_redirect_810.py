"""The client portal's SSO button and the way into the portal (#810).

  * The portal took its "Sign in with ..." button from /api/auth/check, which carries
    oidc_enabled only in its 401. A browser signed in to the main window got a 200 and
    no button. It now reads GET /api/auth/oidc/config, the public endpoint the flag
    already came from: /api/auth/check is unchanged, and an anonymous caller learns
    nothing it did not learn before.
  * A portal_only account that opened / was signed out. It is sent to /portal now, and
    the portal takes over the session it arrives with (also the one an SSO sign-in
    started from the portal comes back with), where it used to show the login form
    again. Another account's session at /portal is left alone.
  * What keeps a portal account out of the main API was its permissions alone when this
    was written; the server holds portal_only itself now, see
    test_portal_only_is_enforced_on_the_server.py.

Portal Proxmox UI ships no Client Portal (plugins removed): what stays here is the
server side and the main page's own branch for such an account.

MK Oct 2026
"""
import os

import pytest

from test_ha_ui import ROOT

PASSWORD = 'C0rrect!horse9'
BUTTON = 'Sign in with Contoso'
OIDC_ON = {'oidc_enabled': True, 'oidc_provider': 'entra', 'oidc_client_id': 'pegaprox-client',
           'oidc_tenant_id': 'contoso-tenant', 'oidc_button_text': BUTTON,
           'oidc_redirect_uri': 'https://pegaprox.example/oidc/callback'}

# what /api/auth/check answered before this change, signed in and not. federation_enabled
# came later (#1372), in the 200 only: the dashboard asks for the linked sites by it
CHECK_401_KEYS = {'authenticated', 'initialized', 'ldap_enabled', 'oidc_enabled',
                  'oidc_button_text', 'login_background', 'ha_role'}
CHECK_200_KEYS = {'authenticated', 'session_id', 'user', 'password_expiry', 'requires_2fa_setup',
                  'reverse_proxy_enabled', 'air_gap_mode', 'default_theme', 'ha',
                  'federation_enabled'}
CHECK_200_USER_KEYS = {'username', 'role', 'display_name', 'email', 'avatar_url', 'auth_source',
                       'tenant_id', 'permissions', 'theme', 'language', 'ui_layout',
                       'taskbar_auto_expand', 'sidebar_show_vmid', 'totp_enabled',
                       'layout_chosen', 'portal_only'}


def _src(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


@pytest.fixture
def oidc_on(api):
    from pegaprox.api.helpers import load_server_settings, save_server_settings
    s = load_server_settings()
    s.update(OIDC_ON)
    save_server_settings(s)
    return api


def _account(db, name, role='user', portal_only=False):
    from pegaprox.utils.auth import hash_password
    salt, pw_hash = hash_password(PASSWORD)
    db.save_user(name, {'password_salt': salt, 'password_hash': pw_hash, 'role': role,
                        'enabled': True, 'auth_source': 'local', 'language': 'en',
                        'layout_chosen': True, 'portal_only': portal_only})
    user = db.get_user(name)
    user['username'] = name
    return user


# ── what the server answers ──────────────────────────────────────────────────

def test_the_public_oidc_config_answers_alike_signed_in_or_not(oidc_on, db):
    admin = oidc_on.as_user(_account(db, 'boss', role='admin'))

    anon = oidc_on.anon().get('/api/auth/oidc/config')
    signed_in = admin.get('/api/auth/oidc/config')

    assert anon.status_code == signed_in.status_code == 200
    assert anon.get_json() == signed_in.get_json() == {
        'enabled': True, 'provider': 'entra', 'button_text': BUTTON}


def test_it_says_what_the_401_of_auth_check_said(oidc_on):
    """The portal now reads this instead of the 401: the two fields it uses carry the same
    values, and the endpoint has no field beyond the three it always had (no client id,
    tenant, issuer or secret)."""
    check = oidc_on.anon().get('/api/auth/check')
    config = oidc_on.anon().get('/api/auth/oidc/config').get_json()

    assert check.status_code == 401
    assert config['enabled'] == check.get_json()['oidc_enabled']
    assert config['button_text'] == check.get_json()['oidc_button_text']
    assert set(config) == {'enabled', 'provider', 'button_text'}


def test_auth_check_answers_what_it_answered_before(oidc_on, db):
    """No field was added to either answer: the 401 keeps its login page fields, and the
    200 carries nothing beyond those and the fields it already had."""
    anon = oidc_on.anon().get('/api/auth/check')
    signed_in = oidc_on.as_user(_account(db, 'cust', portal_only=True)).get('/api/auth/check')

    assert anon.status_code == 401 and set(anon.get_json()) == CHECK_401_KEYS
    body = signed_in.get_json()
    assert signed_in.status_code == 200
    assert set(body) <= CHECK_401_KEYS | CHECK_200_KEYS, set(body) - CHECK_200_KEYS
    assert set(body) == CHECK_200_KEYS
    assert set(body['user']) == CHECK_200_USER_KEYS
    assert not {'oidc_enabled', 'oidc_button_text', 'ldap_enabled'} & set(body)


@pytest.mark.parametrize('route', ['/api/users', '/api/settings/server'])
def test_a_portal_account_is_refused_by_the_main_api(api, db, route):
    """Counter-checks: the same account without portal_only is refused alike (the
    permissions refuse it, the flag is UI routing), and an admin is let in, so the 403
    is the permission check and not a broken route."""
    portal = api.as_user(_account(db, 'cust', portal_only=True))
    plain = api.as_user(_account(db, 'other'))
    admin = api.as_user(_account(db, 'boss', role='admin'))

    assert portal.get(route).status_code == 403
    assert plain.get(route).status_code == 403
    assert admin.get(route).status_code == 200


# ── the source ───────────────────────────────────────────────────────────────

def test_the_main_page_sends_a_portal_account_on_instead_of_signing_it_out():
    src = _src('web', 'src', 'contexts.js')
    restore = src[src.index('d.user?.portal_only'):][:400]
    login = src[src.index('if (data.portal_only'):][:500]

    assert "window.location.replace('/portal')" in restore
    assert 'logout()' not in restore.split('return;')[0]
    assert "window.location.replace('/portal')" in login
