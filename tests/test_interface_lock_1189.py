"""An admin pins the UI language for everyone (#1189, #1167).

Settings > Server carries two keys, saved through POST /api/settings/server (JSON and
the form-data branch the UI uses) and read back by GET:

  ui_language_lock  '' (users choose) | en | ru
  ui_lock_admins    false by default: administrators are exempt unless this is on

Portal Proxmox UI has one layout, so the layout lock of upstream is gone: a ui_layout_lock
an older install stored, or an older page still sends, is ignored and handed out by nobody.

  a) a value outside the list, a type that is not a string, a checkbox that is not a
     clear yes or no is refused with 400 and nothing of that save lands. The string
     "false" never turns ui_lock_admins on. The lock is one for the whole installation,
     so a change of it takes the bar of the banners: a caller limited to a tenant or to
     clusters is refused with 403. It is audited where it lands. GET hands out the lock
     in effect, which the form sends back.
  b) GET /api/interface/lock is public and answers the two values and nothing else.
  c) PUT /api/user/preferences refuses a language that differs from a lock that binds the
     caller with 403 UI_LOCKED, the whole request and before anything is saved. The
     pinned value itself and the other fields keep working. Who is an admin goes by the
     stored role. The refusal carries the lock, so a page that could not read it follows
     it straight away.

MK Oct 2026
"""
import pytest

from tests.conftest import _seed_user

LOCK_KEYS = ('ui_language_lock', 'ui_lock_admins')
LOCKED = (403, 'UI_LOCKED')


@pytest.fixture
def admin(api, db):
    return api.as_user(_seed_user(db, 'root', role='admin'))


def _person(db, name, role='user', language='en', **extra):
    """An account with a language of its own."""
    _seed_user(db, name, role=role)
    row = db.get_user(name)
    row.update({'ui_layout': 'cloud', 'language': language, 'theme': 'cloud',
                'layout_chosen': True, 'taskbar_auto_expand': True, 'sidebar_show_vmid': False})
    row.update(extra)
    db.save_user(name, row)
    out = db.get_user(name)
    out['username'] = name
    return out


def _pin(db, language='', admins=False):
    """The lock straight into the store, for the tests that are not about saving it."""
    db.save_server_setting('ui_language_lock', language)
    db.save_server_setting('ui_lock_admins', admins)


def _stored(keys=LOCK_KEYS):
    from pegaprox.api.helpers import load_server_settings
    current = load_server_settings()
    return {k: current.get(k) for k in keys}


def _code(resp):
    return (resp.get_json(silent=True) or {}).get('code')


def _form(admin, body):
    return admin.post('/api/settings/server', content_type='multipart/form-data', data=dict(body))


def _lock_lines(db):
    return [r[0] for r in db.conn.execute(
        "SELECT details FROM audit_log WHERE action = 'settings.interface_lock' ORDER BY id")]


# --- a) the settings -----------------------------------------------------------------------

def test_off_by_default_and_read_back_by_the_settings_route(api, admin):
    got = admin.get('/api/settings/server').get_json()
    assert {k: got[k] for k in LOCK_KEYS} == {'ui_language_lock': '', 'ui_lock_admins': False}
    assert 'ui_layout_lock' not in got
    assert api.anon().get('/api/interface/lock').get_json() == {'language': '', 'admins': False}


def test_a_save_without_the_keys_leaves_the_lock_alone(admin, db):
    _pin(db, 'ru', True)
    assert admin.post('/api/settings/server', json={'session_timeout': 7200}).status_code == 200
    assert _form(admin, {'domain': '', 'port': '5000'}).status_code == 200
    assert _stored() == {'ui_language_lock': 'ru', 'ui_lock_admins': True}


@pytest.mark.parametrize('multipart', [False, True], ids=['json', 'form'])
@pytest.mark.parametrize('value', ['false', 'False', ' FALSE ', '0', 'off', 'no', ''])
def test_a_stringy_false_never_turns_the_admins_on(admin, db, value, multipart):
    body = {'ui_lock_admins': value}
    r = _form(admin, body) if multipart else admin.post('/api/settings/server', json=body)
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _stored()['ui_lock_admins'] is False
    # and it turns them off again
    _pin(db, 'ru', True)
    r = _form(admin, body) if multipart else admin.post('/api/settings/server', json=body)
    assert r.status_code == 200 and _stored()['ui_lock_admins'] is False


@pytest.mark.parametrize('value', [True, 1, 'true', 'True', '1', 'on', 'yes'])
def test_a_clear_yes_turns_the_admins_on(admin, value):
    r = admin.post('/api/settings/server', json={'ui_lock_admins': value})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _stored()['ui_lock_admins'] is True


BAD = [
    ('ui_language_lock', 'de'), ('ui_language_lock', 'EN'), ('ui_language_lock', 'en-US'),
    ('ui_language_lock', 'ja'), ('ui_language_lock', 7), ('ui_language_lock', None),
    ('ui_language_lock', ['en']),
    ('ui_lock_admins', 'maybe'), ('ui_lock_admins', 'truthy'), ('ui_lock_admins', 2),
    ('ui_lock_admins', -1), ('ui_lock_admins', 1.0), ('ui_lock_admins', None),
    ('ui_lock_admins', ['true']), ('ui_lock_admins', {}),
]


@pytest.mark.parametrize('key,value', BAD)
def test_a_bad_value_is_a_400_and_nothing_of_the_save_lands(admin, db, key, value):
    _pin(db, 'en', False)
    body = {'session_timeout': 7777, 'ui_language_lock': 'ru', 'ui_lock_admins': True, key: value}
    r = admin.post('/api/settings/server', json=body)
    assert r.status_code == 400, r.get_data(as_text=True)
    assert key in r.get_json()['error']
    assert _stored(('session_timeout',))['session_timeout'] != 7777
    assert _stored() == {'ui_language_lock': 'en', 'ui_lock_admins': False}
    # counter-check: the same save without the bad value lands
    body.pop(key)
    assert admin.post('/api/settings/server', json=body).status_code == 200


@pytest.mark.parametrize('key,value', [('ui_language_lock', 'de'), ('ui_lock_admins', 'maybe')])
def test_the_form_branch_refuses_before_it_writes_anything(admin, db, key, value):
    _pin(db, 'ru', False)
    r = _form(admin, {'domain': 'pp.example', 'port': '5000', key: value})
    assert r.status_code == 400, r.get_data(as_text=True)
    assert key in r.get_json()['error']
    assert _stored(('domain',))['domain'] != 'pp.example'
    assert _stored() == {'ui_language_lock': 'ru', 'ui_lock_admins': False}


@pytest.mark.parametrize('multipart', [False, True], ids=['json', 'form'])
def test_a_layout_lock_from_an_older_page_is_ignored(admin, db, multipart):
    """Upstream pinned a layout too. A page or a script of that time may still send the key:
    the save goes through, the key is not handed out and no lock line is written for it."""
    db.save_server_setting('ui_layout_lock', 'corporate')
    if multipart:
        r = _form(admin, {'domain': '', 'port': '5000', 'ui_layout_lock': 'modern'})
    else:
        r = admin.post('/api/settings/server', json={'ui_layout_lock': 'modern'})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert 'ui_layout_lock' not in admin.get('/api/settings/server').get_json()
    assert _lock_lines(db) == []


def test_a_restored_value_outside_the_list_blocks_no_save_of_the_tab(admin, db):
    """GET answers the lock in effect, and the form sends back what GET gave it. A restored
    or hand-edited value outside the list reads as no lock there too, so the next save of
    the tab goes through instead of a 400 on a field the admin never touched."""
    _pin(db, 'xx', 'true')
    got = admin.get('/api/settings/server').get_json()
    assert {k: got[k] for k in LOCK_KEYS} == {'ui_language_lock': '', 'ui_lock_admins': False}
    r = _form(admin, {'domain': 'pp.example', 'port': '5000',
                      'ui_language_lock': got['ui_language_lock'],
                      'ui_lock_admins': 'true' if got['ui_lock_admins'] else 'false'})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _stored(('domain',))['domain'] == 'pp.example'
    assert _stored() == {'ui_language_lock': '', 'ui_lock_admins': False}
    # nothing that was in effect changed, so there is no lock line to audit
    assert _lock_lines(db) == []
    # counter-check: the raw value is what the form would have sent before, and refused
    _pin(db, 'xx', False)
    r = _form(admin, {'domain': 'pp.example', 'port': '5000', 'ui_language_lock': 'xx'})
    assert r.status_code == 400


def test_a_change_is_audited_once(admin, db):
    r = admin.post('/api/settings/server', json={'ui_language_lock': 'ru', 'ui_lock_admins': True})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _lock_lines(db) == ['Interface lock: language users choose -> ru, administrators included']
    # the same values again change nothing
    assert admin.post('/api/settings/server', json={'ui_language_lock': 'ru'}).status_code == 200
    assert len(_lock_lines(db)) == 1


@pytest.mark.parametrize('role', ['user', 'viewer'])
def test_only_admin_settings_may_save_or_read_it(api, db, role):
    other = api.as_user(_seed_user(db, 'mallory', role=role))
    r = other.post('/api/settings/server', json={'ui_language_lock': 'ru'})
    assert r.status_code == 403
    assert _form(other, {'ui_language_lock': 'en'}).status_code == 403
    assert other.get('/api/settings/server').status_code == 403
    assert _stored() == {'ui_language_lock': '', 'ui_lock_admins': False}


def test_an_anonymous_save_is_refused(api):
    r = api.anon().post('/api/settings/server', json={'ui_language_lock': 'ru'})
    assert r.status_code == 401
    assert _stored()['ui_language_lock'] == ''


@pytest.fixture
def delegate(api, db):
    """admin.settings and admin.users for one tenant, the caller the banners refuse"""
    from tests.conftest import _seed_tenant
    _seed_tenant(db, 'globex', ['cluster_globex'])
    return api.as_user(_seed_user(db, 'gxadmin', role='user', tenant_id='globex',
                                  permissions=['admin.settings', 'admin.users']))


def test_a_caller_limited_to_a_tenant_may_not_change_it(delegate):
    r = delegate.post('/api/settings/server', json={'ui_language_lock': 'ru'})
    assert r.status_code == 403, r.get_data(as_text=True)
    assert _stored()['ui_language_lock'] == ''


def test_the_tenant_gate_is_what_refuses_the_delegate(api, db, delegate, monkeypatch):
    """Take only the scope out of the picture: the same change by the same caller lands."""
    import pegaprox.api.ha as ha_api
    monkeypatch.setattr(ha_api, '_unconfined', lambda user: True)
    r = delegate.post('/api/settings/server', json={'ui_language_lock': 'ru'})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _stored()['ui_language_lock'] == 'ru'


# --- b) the public route ---------------------------------------------------------------------

def test_a_stored_value_outside_the_list_reads_as_no_lock(api, db):
    _pin(db, 'xx', 'true')
    db.save_server_setting('ui_layout_lock', 'corporate')
    assert api.anon().get('/api/interface/lock').get_json() == {'language': '', 'admins': False}


def test_the_public_route_answers_the_lock_in_effect(api, db):
    _pin(db, 'ru', True)
    r = api.anon().get('/api/interface/lock')
    assert r.get_json() == {'language': 'ru', 'admins': True}
    assert r.headers['Cache-Control'] == 'no-store'


# --- c) the preferences ----------------------------------------------------------------------

def _put(client, body):
    return client.put('/api/user/preferences', json=body)


def test_the_preferences_read_still_answers_the_users_own_choice(api, db):
    _pin(db, 'en')
    alice = api.as_user(_person(db, 'alice', language='ru'))
    got = alice.get('/api/user/preferences').get_json()
    assert (got['ui_layout'], got['language']) == ('cloud', 'ru')


def test_a_body_that_is_not_an_object_is_a_400(api, db):
    _pin(db, 'en')
    alice = api.as_user(_person(db, 'alice'))
    assert _put(alice, ['language']).status_code == 400


@pytest.mark.parametrize('role,admins', [('user', False), ('viewer', False), ('admin', True)])
def test_a_held_account_may_not_change_its_language(api, db, role, admins):
    _pin(db, 'en', admins)
    who = api.as_user(_person(db, 'alice', role=role, language='en'))
    r = _put(who, {'language': 'ru', 'taskbar_auto_expand': False})
    assert (r.status_code, _code(r)) == LOCKED, r.get_data(as_text=True)
    assert r.get_json()['lock'] == {'language': 'en', 'admins': admins}
    row = db.get_user('alice')
    # the whole request is refused, the other field too
    assert row['language'] == 'en' and row['taskbar_auto_expand'] in (True, 1)
    # the pinned value itself and the other fields keep working
    assert _put(who, {'language': 'en', 'taskbar_auto_expand': False}).status_code == 200
    assert _put(who, {'ui_layout': 'cloud'}).status_code == 200


def test_an_exempt_admin_and_a_lifted_lock_pick_their_own(api, db):
    _pin(db, 'en', False)
    boss = api.as_user(_person(db, 'boss', role='admin'))
    assert _put(boss, {'language': 'ru'}).status_code == 200
    # counter-check: with the lock lifted the refused request goes through
    _pin(db, '', False)
    alice = api.as_user(_person(db, 'alice'))
    assert _put(alice, {'language': 'ru'}).status_code == 200
    assert db.get_user('alice')['language'] == 'ru'


# --- d) user rows are never rewritten --------------------------------------------------------

def test_setting_and_lifting_the_lock_leaves_the_user_rows_alone(api, admin, db):
    _person(db, 'alice', language='ru')
    before = db.get_user('alice')
    assert admin.post('/api/settings/server', json={'ui_language_lock': 'en'}).status_code == 200
    assert admin.post('/api/settings/server', json={'ui_language_lock': ''}).status_code == 200
    after = db.get_user('alice')
    assert after['language'] == before['language'] == 'ru'


# --- the helpers on their own ----------------------------------------------------------------

def test_the_languages_are_the_ones_the_ui_ships():
    """A language added to contexts.js is one the lock can pin, and the lock pins none the UI
    does not ship."""
    import os
    import re
    from pegaprox.api.helpers import UI_LANGUAGE_LOCKS
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, 'web', 'src', 'contexts.js'), encoding='utf-8') as fh:
        found = re.search(r"SUPPORTED_LANGS = \[([^\]]*)\]", fh.read())
    assert found
    assert set(re.findall(r"'(\w+)'", found.group(1))) == set(UI_LANGUAGE_LOCKS)


def test_ui_lock_holds():
    from pegaprox.api.helpers import ui_lock_holds
    off = {'language': '', 'admins': True}
    on = {'language': 'en', 'admins': False}
    assert not ui_lock_holds('user', off)
    assert ui_lock_holds('user', on) and ui_lock_holds('viewer', on) and ui_lock_holds(None, on)
    assert not ui_lock_holds('admin', on)
    assert ui_lock_holds('admin', dict(on, admins=True))
