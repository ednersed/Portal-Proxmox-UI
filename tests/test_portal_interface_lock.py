"""The interface lock of Portal Proxmox UI: one layout (cloud), two languages (en, ru).

Upstream pins one of four layouts and one of ten languages. This fork has one layout, so
the lock holds the language only (tests/test_interface_lock_1189.py has the whole of it).
The cases below are the ones this fork adds: its own lists, Russian as the pinned value,
and an API token held like the session.
"""
import pytest

from test_interface_lock_1189 import LOCKED, _code, _person, _pin, admin  # noqa: F401 (admin is a fixture)


def _put(client, body):
    return client.put('/api/user/preferences', json=body)


def _rows(db):
    return [tuple(r) for r in db.conn.execute('SELECT * FROM users ORDER BY username').fetchall()]


def test_the_list_is_this_forks():
    from pegaprox.api import helpers
    assert helpers.UI_LANGUAGE_LOCKS == ('en', 'ru')
    assert not hasattr(helpers, 'UI_LAYOUT_LOCKS')


def test_a_lock_on_russian_lands_and_reads_back(api, admin):
    r = admin.post('/api/settings/server', json={'ui_language_lock': 'ru', 'ui_lock_admins': True})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert api.anon().get('/api/interface/lock').get_json() == {'language': 'ru', 'admins': True}


@pytest.mark.parametrize('body', [{'ui_language_lock': 'de'}, {'ui_language_lock': 'fr'}])
def test_a_language_this_fork_does_not_have_is_refused(api, admin, db, body):
    before = _rows(db)
    r = admin.post('/api/settings/server', json=body)
    assert r.status_code == 400, r.get_data(as_text=True)
    assert api.anon().get('/api/interface/lock').get_json() == {'language': '', 'admins': False}
    assert _rows(db) == before


@pytest.mark.parametrize('role', ['user', 'viewer'])
def test_a_held_user_cannot_leave_the_pinned_language_and_nothing_is_saved(api, db, role):
    _pin(db, 'ru')
    alice = api.as_user(_person(db, 'alice', role=role, language='ru'))
    before = _rows(db)
    r = _put(alice, {'language': 'en'})
    assert (r.status_code, _code(r)) == LOCKED, r.get_data(as_text=True)
    assert _rows(db) == before
    # the pinned value itself and the other fields go through
    assert _put(alice, {'language': 'ru', 'taskbar_auto_expand': False}).status_code == 200


def test_an_admin_is_exempt_by_default_and_held_when_the_lock_says_so(api, db):
    _pin(db, 'ru')
    root = api.as_user(_person(db, 'root', role='admin', language='ru'))
    assert _put(root, {'language': 'en'}).status_code == 200
    _pin(db, 'ru', admins=True)
    assert _put(root, {'language': 'ru'}).status_code == 200
    r = _put(root, {'language': 'en'})
    assert (r.status_code, _code(r)) == LOCKED


def test_an_api_token_is_held_like_the_session(api, db):
    from pegaprox.utils.auth import create_api_token
    _pin(db, 'ru')
    _person(db, 'alice', language='ru')
    token = create_api_token('alice', 'ci')['token']
    r = api.anon().put('/api/user/preferences', json={'language': 'en'},
                       headers={'Authorization': f'Bearer {token}'})
    assert (r.status_code, _code(r)) == LOCKED, r.get_data(as_text=True)


def test_without_a_language_lock_the_language_is_the_users(api, db):
    _pin(db, '')
    alice = api.as_user(_person(db, 'alice', language='ru'))
    assert _put(alice, {'language': 'en'}).status_code == 200
    assert alice.get('/api/user/preferences').get_json()['language'] == 'en'
