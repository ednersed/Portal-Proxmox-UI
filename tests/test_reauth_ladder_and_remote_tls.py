"""A finding from the autofix bot's open pile that held up under checking.

  #869  the re-auth gate for sensitive operations (/api/auth/verify-password) probes
        webauthn_credentials to decide which rung of the OIDC ladder applies. The probe
        swallowed its own error into "no key enrolled", and the bottom rung accepts on
        session validity alone - so a database hiccup turned re-auth into a no-op for
        precisely the admins who had secured themselves with a security key. The login
        path had the same bug and was fixed earlier this month; this is its twin.

  (#854, the TLS setting of the XCP-ng remote migration, went with that cluster type.)

MK
"""

import pytest


# --------------------------------------------------------------------------- #869
def _oidc_admin(db, name='sso-admin'):
    db.save_user(name, {'role': 'admin', 'enabled': True, 'auth_source': 'oidc'})
    return {'username': name, 'role': 'admin'}


def test_the_bottom_rung_still_accepts_when_nothing_is_enrolled(api, db):
    """Positive control: this is the documented behaviour and must not change."""
    u = _oidc_admin(db)
    r = api.as_user(u).post('/api/auth/verify-password', json={})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert r.get_json()['success'] is True


def test_an_unreadable_enrolment_table_does_not_become_an_open_door(api, db, monkeypatch):
    import pegaprox.api.auth as apiauth

    u = _oidc_admin(db, 'key-admin')

    class _ProbeFails:
        def query(self, *a, **k):
            raise RuntimeError('database is locked')
        def __getattr__(self, name):
            return getattr(db, name)
    monkeypatch.setattr(apiauth, 'get_db', lambda: _ProbeFails())

    r = api.as_user(u).post('/api/auth/verify-password', json={})

    assert r.status_code != 200, "session validity alone passed the re-auth gate"
    assert r.status_code == 503
    assert r.get_json()['code'] == 'MFA_STATE_UNAVAILABLE'


def test_a_working_probe_still_demands_the_proof(api, db, monkeypatch):
    """The refusal above must not be the only thing standing between a key-holder and
    the gate - with a readable table the WebAuthn rung still applies."""
    import pegaprox.api.auth as apiauth

    u = _oidc_admin(db, 'has-key')

    class _OneKey:
        def query(self, *a, **k):
            return [{'n': 1}]
        def __getattr__(self, name):
            return getattr(db, name)
    monkeypatch.setattr(apiauth, 'get_db', lambda: _OneKey())

    r = api.as_user(u).post('/api/auth/verify-password', json={})
    assert r.status_code == 401
    assert r.get_json().get('requires_webauthn') is True
