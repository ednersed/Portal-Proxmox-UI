"""Portal Proxmox UI: PEGAPROX_WEBAUTHN_RP_ID pins the RP ID of security keys.

Without it each instance takes the host its request names: behind a proxy that reaches
the members of an HA group by their own names, a key registered on one is refused on
another. Pinned, every instance asks the browser for the same RP ID, and a standby hands
a registration over to the active like any other write.
"""
import importlib

import pytest

import pegaprox.api.webauthn as wa

CLIENT = {'REMOTE_ADDR': '203.0.113.9'}


@pytest.mark.parametrize('value,want', [
    ('', ''),
    ('portal.example.com', 'portal.example.com'),
    ('  Portal.Example.COM.  ', 'portal.example.com'),
    ('https://portal.example.com', ''),
    ('portal.example.com:443', ''),
    ('portal.example.com/x', ''),
    ('10.0.0.1', ''),
    ('::1', ''),
])
def test_only_a_bare_host_is_taken(monkeypatch, value, want):
    monkeypatch.setenv(wa.RP_ID_ENV, value)
    assert wa.pinned_rp_id() == want


def test_unset_the_host_of_the_request_decides(api, monkeypatch):
    monkeypatch.delenv(wa.RP_ID_ENV, raising=False)
    with api.app.test_request_context('/', headers={'Host': 'node-a.example.com'}, environ_base=CLIENT):
        rp, err = wa._get_rp_or_error()
    assert err is None and rp.id == 'node-a.example.com'


def test_pinned_every_host_gets_the_same_rp_id(api, monkeypatch):
    monkeypatch.setenv(wa.RP_ID_ENV, 'portal.example.com')
    for host in ('node-a.example.com', 'node-b.internal:5000', '10.0.0.5:5000'):
        with api.app.test_request_context('/', headers={'Host': host}, environ_base=CLIENT):
            rp, err = wa._get_rp_or_error()
        assert err is None and rp.id == 'portal.example.com', host


def test_registration_asks_for_the_pinned_rp_id(api, seed, monkeypatch):
    if not wa.FIDO2_AVAILABLE:
        pytest.skip('fido2 is not installed')
    monkeypatch.setenv(wa.RP_ID_ENV, 'portal.example.com')
    user = seed.user('keyuser', role='user')
    r = api.as_user(user).post('/api/webauthn/register/begin', json={},
                               headers={'Host': 'node-b.internal', 'Origin': 'http://node-b.internal'})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert r.get_json()['publicKey']['rp']['id'] == 'portal.example.com'


@pytest.mark.parametrize('host,usable,reason', [
    ('portal.example.com', True, None),
    ('eu.portal.example.com', True, None),
    ('node-b.internal', False, 'rp_id_mismatch'),
])
def test_available_says_whether_this_host_can_use_the_pinned_id(api, monkeypatch, host, usable, reason):
    monkeypatch.setenv(wa.RP_ID_ENV, 'portal.example.com')
    body = api.anon().get('/api/webauthn/available', headers={'Host': host}).get_json()
    assert body['host_usable'] is usable and body['host_reason'] == reason
    assert body['rp_id'] == 'portal.example.com'


def _standby_lists(monkeypatch, pinned):
    """create_app builds the standby lists once: a fresh app for each setting."""
    if pinned:
        monkeypatch.setenv(wa.RP_ID_ENV, 'portal.example.com')
    else:
        monkeypatch.delenv(wa.RP_ID_ENV, raising=False)
    import pegaprox.app as app_mod
    importlib.reload(app_mod)
    app = app_mod.create_app()
    gate = next(f for f in app.before_request_funcs[None] if f.__name__ == 'refuse_writes_on_standby')
    cells = dict(zip(gate.__code__.co_freevars, (c.cell_contents for c in gate.__closure__)))
    return cells['_STANDBY_NOT_FORWARDED']


@pytest.mark.parametrize('pinned', [False, True])
def test_a_standby_forwards_a_registration_only_with_a_pinned_rp_id(_integration_app, monkeypatch, pinned):
    refused = _standby_lists(monkeypatch, pinned)
    reg = {('POST', '/api/webauthn/register/begin'), ('POST', '/api/webauthn/register/finish')}
    assert (reg <= refused) is (not pinned)
