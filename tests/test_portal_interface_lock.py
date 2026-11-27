"""The interface lock of Portal Proxmox UI: one layout (cloud), two languages (en, ru).

Upstream's tests (tests/test_interface_lock_1189.py) pin one of four layouts and one of ten
languages and move a user between them. This fork has one layout, so what is left to hold
is the language, and a layout lock can only name cloud. The cases below are upstream's,
on the values this fork has.
"""
import pytest

from test_interface_lock_1189 import LOCKED, _code, _person, _pin, _rows, admin  # noqa: F401 (admin is a fixture)


def _put(client, body):
    return client.put('/api/user/preferences', json=body)


def test_the_lists_are_this_forks():
    from pegaprox.api.helpers import UI_LANGUAGE_LOCKS, UI_LAYOUT_LOCKS
    assert UI_LAYOUT_LOCKS == ('cloud',)
    assert UI_LANGUAGE_LOCKS == ('en', 'ru')


def test_a_lock_on_cloud_and_russian_lands_and_reads_back(api, admin):
    r = admin.post('/api/settings/server', json={'ui_layout_lock': 'cloud', 'ui_language_lock': 'ru',
                                                 'ui_lock_admins': True})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert api.anon().get('/api/interface/lock').get_json() == {'layout': 'cloud', 'language': 'ru',
                                                                'admins': True}


@pytest.mark.parametrize('body', [{'ui_layout_lock': 'modern'}, {'ui_layout_lock': 'corporate'},
                                  {'ui_language_lock': 'de'}, {'ui_language_lock': 'fr'}])
def test_a_layout_or_language_this_fork_does_not_have_is_refused(api, admin, db, body):
    before = _rows(db)
    r = admin.post('/api/settings/server', json=body)
    assert r.status_code == 400, r.get_data(as_text=True)
    assert api.anon().get('/api/interface/lock').get_json() == {'layout': '', 'language': '', 'admins': False}
    assert _rows(db) == before


@pytest.mark.parametrize('role', ['user', 'viewer'])
def test_a_held_user_cannot_leave_the_pinned_language_and_nothing_is_saved(api, db, role):
    _pin(db, 'cloud', 'ru')
    alice = api.as_user(_person(db, 'alice', role=role, layout='cloud', language='ru'))
    before = _rows(db)
    r = _put(alice, {'language': 'en'})
    assert (r.status_code, _code(r)) == LOCKED, r.get_data(as_text=True)
    assert _rows(db) == before
    # the pinned value itself and the other fields go through
    assert _put(alice, {'language': 'ru', 'theme': 'nord'}).status_code == 200


def test_an_admin_is_exempt_by_default_and_held_when_the_lock_says_so(api, db):
    _pin(db, 'cloud', 'ru')
    root = api.as_user(_person(db, 'root', role='admin', layout='cloud', language='ru'))
    assert _put(root, {'language': 'en'}).status_code == 200
    _pin(db, 'cloud', 'ru', admins=True)
    r = _put(root, {'language': 'ru'})
    assert r.status_code == 200
    r = _put(root, {'language': 'en'})
    assert (r.status_code, _code(r)) == LOCKED


def test_an_api_token_is_held_like_the_session(api, db):
    from pegaprox.utils.auth import create_api_token
    _pin(db, 'cloud', 'ru')
    _person(db, 'alice', layout='cloud', language='ru')
    token = create_api_token('alice', 'ci')['token']
    r = api.anon().put('/api/user/preferences', json={'language': 'en'},
                       headers={'Authorization': f'Bearer {token}'})
    assert (r.status_code, _code(r)) == LOCKED, r.get_data(as_text=True)


def test_without_a_language_lock_the_language_is_the_users(api, db):
    _pin(db, 'cloud', '')
    alice = api.as_user(_person(db, 'alice', layout='cloud', language='ru'))
    assert _put(alice, {'language': 'en'}).status_code == 200
    assert alice.get('/api/user/preferences').get_json()['language'] == 'en'
