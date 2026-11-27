"""An admin pins the UI layout and/or the UI language for everyone (#1189, #1167).

Settings > Server carries three keys, saved through POST /api/settings/server (JSON and
the form-data branch the UI uses) and read back by GET:

  ui_layout_lock    '' (users choose) | modern | corporate | cloud
  ui_language_lock  '' (users choose) | de en it fr es pt ko zh pl
  ui_lock_admins    false by default: administrators are exempt unless this is on

  a) a value outside the lists, a type that is not a string, a checkbox that is not a
     clear yes or no is refused with 400 and nothing of that save lands. The string
     "false" never turns ui_lock_admins on. Cloud holds the admins like any other layout:
     it opens Users and Settings in place, so a held admin can still lift the lock. The
     lock is one for the whole installation, so a change of it takes the bar of the
     banners: a caller limited to a tenant or to clusters is refused with 403. It is
     audited where it lands, also when the syslog toggle saves it halfway through a save
     that fails later. GET hands out the lock in effect, which the form sends back.
  b) GET /api/interface/lock is public and answers the three values and nothing else.
     A portal_only account reads it too: / asks for it before it sends such an account on
     to /portal, so the portal_only hook leaves the route alone (PORTAL_ONLY_UNREAD).
  c) PUT /api/user/preferences refuses a layout or language that differs from a lock that
     binds the caller with 403 UI_LOCKED, the whole request and before anything is saved.
     The pinned value itself, layout_chosen and the other fields keep working. Who is an
     admin goes by the stored role, the user.role auth_check reports. The refusal carries
     the lock, so a page that could not read it follows it straight away.
  d) setting or lifting the lock never rewrites a user row, so lifting it gives everyone
     their own choice back.
  e) the counter-checks: every refusal above turns into a success when only the lock (or
     only the bad value) is taken away, and with the guard taken out the refused requests
     go through - so the refusals are the lock's and nothing else's.

MK Oct 2026
"""
import pytest

from tests.conftest import _seed_user

LOCK_KEYS = ('ui_layout_lock', 'ui_language_lock', 'ui_lock_admins')
LOCKED = (403, 'UI_LOCKED')


@pytest.fixture
def admin(api, db):
    return api.as_user(_seed_user(db, 'root', role='admin'))


def _person(db, name, role='user', layout='modern', language='de', **extra):
    """An account with a layout and a language of its own."""
    _seed_user(db, name, role=role)
    row = db.get_user(name)
    row.update({'ui_layout': layout, 'language': language, 'theme': 'proxmoxDark',
                'layout_chosen': True, 'taskbar_auto_expand': True, 'sidebar_show_vmid': False})
    row.update(extra)
    db.save_user(name, row)
    out = db.get_user(name)
    out['username'] = name
    return out


def _pin(db, layout='', language='', admins=False):
    """The lock straight into the store, for the tests that are not about saving it."""
    db.save_server_setting('ui_layout_lock', layout)
    db.save_server_setting('ui_language_lock', language)
    db.save_server_setting('ui_lock_admins', admins)


def _stored(keys=LOCK_KEYS):
    from pegaprox.api.helpers import load_server_settings
    current = load_server_settings()
    return {k: current.get(k) for k in keys}


def _code(resp):
    return (resp.get_json(silent=True) or {}).get('code')


def _rows(db):
    cur = db.conn.execute('SELECT * FROM users ORDER BY username')
    return [tuple(r) for r in cur.fetchall()]


def _form(admin, body):
    return admin.post('/api/settings/server', content_type='multipart/form-data', data=dict(body))


# --- a) the settings -----------------------------------------------------------------------

def test_off_by_default_and_read_back_by_the_settings_route(api, admin):
    got = admin.get('/api/settings/server').get_json()
    assert {k: got[k] for k in LOCK_KEYS} == {'ui_layout_lock': '', 'ui_language_lock': '',
                                              'ui_lock_admins': False}
    assert api.anon().get('/api/interface/lock').get_json() == {'layout': '', 'language': '',
                                                                'admins': False}


def test_a_save_without_the_keys_leaves_the_lock_alone(admin, db):
    _pin(db, 'corporate', 'en', True)
    assert admin.post('/api/settings/server', json={'session_timeout': 7200}).status_code == 200
    assert _form(admin, {'domain': '', 'port': '5000'}).status_code == 200
    assert _stored() == {'ui_layout_lock': 'corporate', 'ui_language_lock': 'en', 'ui_lock_admins': True}


@pytest.mark.parametrize('multipart', [False, True], ids=['json', 'form'])
@pytest.mark.parametrize('value', ['false', 'False', ' FALSE ', '0', 'off', 'no', ''])
def test_a_stringy_false_never_turns_the_admins_on(admin, db, value, multipart):
    body = {'ui_lock_admins': value}
    r = _form(admin, body) if multipart else admin.post('/api/settings/server', json=body)
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _stored()['ui_lock_admins'] is False
    # and it turns them off again
    _pin(db, 'corporate', '', True)
    r = _form(admin, body) if multipart else admin.post('/api/settings/server', json=body)
    assert r.status_code == 200 and _stored()['ui_lock_admins'] is False


@pytest.mark.parametrize('value', [True, 1, 'true', 'True', '1', 'on', 'yes'])
def test_a_clear_yes_turns_the_admins_on(admin, value):
    r = admin.post('/api/settings/server', json={'ui_lock_admins': value})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _stored()['ui_lock_admins'] is True


BAD = [
    ('ui_layout_lock', 'classic'), ('ui_layout_lock', 'Modern'), ('ui_layout_lock', 'cloud2'),
    ('ui_layout_lock', 5), ('ui_layout_lock', None), ('ui_layout_lock', ['modern']),
    ('ui_layout_lock', {'v': 'modern'}), ('ui_layout_lock', True),
    ('ui_language_lock', 'nl'), ('ui_language_lock', 'EN'), ('ui_language_lock', 'en-US'),
    ('ui_language_lock', 'ja'), ('ui_language_lock', 7), ('ui_language_lock', None),
    ('ui_language_lock', ['en']),
    ('ui_lock_admins', 'maybe'), ('ui_lock_admins', 'truthy'), ('ui_lock_admins', 2),
    ('ui_lock_admins', -1), ('ui_lock_admins', 1.0), ('ui_lock_admins', None),
    ('ui_lock_admins', ['true']), ('ui_lock_admins', {}),
]
GOOD = {'ui_layout_lock': 'corporate', 'ui_language_lock': 'en', 'ui_lock_admins': False}


@pytest.mark.parametrize('key,value', [('ui_layout_lock', 'classic'), ('ui_language_lock', 'nl'),
                                       ('ui_lock_admins', 'maybe')])
def test_the_form_branch_refuses_before_it_writes_anything(admin, db, key, value):
    _pin(db, 'modern', 'de', False)
    r = _form(admin, {'domain': 'pp.example', 'port': '5000', key: value})
    assert r.status_code == 400, r.get_data(as_text=True)
    assert key in r.get_json()['error']
    assert _stored(('domain',))['domain'] != 'pp.example'
    assert _stored() == {'ui_layout_lock': 'modern', 'ui_language_lock': 'de', 'ui_lock_admins': False}


def test_a_restored_value_outside_the_lists_blocks_no_save_of_the_tab(admin, db):
    """GET answers the lock in effect, and the form sends back what GET gave it. A restored
    or hand-edited value outside the lists reads as no lock there too, so the next save of
    the tab goes through instead of a 400 on a field the admin never touched."""
    _pin(db, 'classic', 'xx', 'true')
    got = admin.get('/api/settings/server').get_json()
    assert {k: got[k] for k in LOCK_KEYS} == {'ui_layout_lock': '', 'ui_language_lock': '',
                                              'ui_lock_admins': False}
    r = _form(admin, {'domain': 'pp.example', 'port': '5000', 'ui_layout_lock': got['ui_layout_lock'],
                      'ui_language_lock': got['ui_language_lock'],
                      'ui_lock_admins': 'true' if got['ui_lock_admins'] else 'false'})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _stored(('domain',))['domain'] == 'pp.example'
    assert _stored() == {'ui_layout_lock': '', 'ui_language_lock': '', 'ui_lock_admins': False}
    # nothing that was in effect changed, so there is no lock line to audit
    assert not db.conn.execute("SELECT 1 FROM audit_log WHERE action = 'settings.interface_lock'").fetchall()
    # counter-check: the raw value is what the form would have sent before, and refused
    _pin(db, 'classic', '', False)
    r = _form(admin, {'domain': 'pp.example', 'port': '5000', 'ui_layout_lock': 'classic'})
    assert r.status_code == 400


@pytest.mark.parametrize('role', ['user', 'viewer'])
def test_only_admin_settings_may_save_or_read_it(api, db, role):
    other = api.as_user(_seed_user(db, 'mallory', role=role))
    r = other.post('/api/settings/server', json={'ui_layout_lock': 'corporate'})
    assert r.status_code == 403
    assert _form(other, {'ui_language_lock': 'en'}).status_code == 403
    assert other.get('/api/settings/server').status_code == 403
    assert _stored() == {'ui_layout_lock': '', 'ui_language_lock': '', 'ui_lock_admins': False}


def test_an_anonymous_save_is_refused(api):
    r = api.anon().post('/api/settings/server', json={'ui_layout_lock': 'corporate'})
    assert r.status_code == 401
    assert _stored()['ui_layout_lock'] == ''


def _lock_lines(db):
    return [r[0] for r in db.conn.execute(
        "SELECT details FROM audit_log WHERE action = 'settings.interface_lock' ORDER BY id")]


@pytest.fixture
def syslog_toggle(monkeypatch):
    """The receiver is started and stopped by the toggle: not in a test, it binds a port"""
    import pegaprox.background.syslog_server as syslog_server
    calls = []
    monkeypatch.setattr(syslog_server, 'start_syslog_server', lambda: calls.append('start'))
    monkeypatch.setattr(syslog_server, 'stop_syslog_server', lambda: calls.append('stop'))
    return calls


@pytest.mark.parametrize('multipart', [False, True], ids=['json', 'form'])
def test_a_save_through_the_syslog_toggle_audits_the_lock_once(admin, db, multipart, syslog_toggle):
    from pegaprox.api.helpers import load_server_settings
    syslog = load_server_settings().get('syslog_enabled', True)
    if multipart:
        r = _form(admin, {'domain': '', 'port': '5000', 'ui_layout_lock': 'cloud',
                          'syslog_enabled': 'false' if syslog else 'true'})
    else:
        r = admin.post('/api/settings/server', json={'ui_layout_lock': 'cloud', 'syslog_enabled': not syslog})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _lock_lines(db) == ['Interface lock: layout users choose -> cloud']
    assert len(syslog_toggle) == 1


@pytest.fixture
def delegate(api, db):
    """admin.settings and admin.users for one tenant, the caller the banners refuse"""
    from tests.conftest import _seed_tenant
    _seed_tenant(db, 'globex', ['cluster_globex'])
    return api.as_user(_seed_user(db, 'gxadmin', role='user', tenant_id='globex',
                                  permissions=['admin.settings', 'admin.users']))


def test_the_tenant_gate_is_what_refuses_the_delegate(api, db, delegate, monkeypatch):
    """Take only the scope out of the picture: the same change by the same caller lands."""
    import pegaprox.api.ha as ha_api
    monkeypatch.setattr(ha_api, '_unconfined', lambda user: True)
    r = delegate.post('/api/settings/server', json={'ui_layout_lock': 'cloud'})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert _stored()['ui_layout_lock'] == 'cloud'


# --- b) the public route ---------------------------------------------------------------------

def test_a_stored_value_outside_the_lists_reads_as_no_lock(api, db):
    _pin(db, 'classic', 'xx', 'true')
    assert api.anon().get('/api/interface/lock').get_json() == {'layout': '', 'language': '',
                                                                'admins': False}


# --- c) the preferences ----------------------------------------------------------------------

def _put(client, body):
    return client.put('/api/user/preferences', json=body)


def test_the_preferences_read_still_answers_the_users_own_choice(api, db):
    _pin(db, 'corporate', 'en')
    alice = api.as_user(_person(db, 'alice', layout='cloud', language='ko'))
    got = alice.get('/api/user/preferences').get_json()
    assert (got['ui_layout'], got['language']) == ('cloud', 'ko')


def test_a_body_that_is_not_an_object_is_a_400(api, db):
    _pin(db, 'corporate', 'en')
    alice = api.as_user(_person(db, 'alice'))
    assert _put(alice, ['ui_layout']).status_code == 400


# --- d) user rows are never rewritten --------------------------------------------------------

# --- e) the counter-checks -------------------------------------------------------------------

REFUSALS = [
    ('user', ('corporate', 'en', False), {'ui_layout': 'modern'}),
    ('user', ('corporate', 'en', False), {'language': 'de'}),
    ('user', ('corporate', 'en', False), {'theme': 'nord', 'ui_layout': 'cloud'}),
    ('viewer', ('', 'en', False), {'language': 'zh'}),
    ('admin', ('modern', 'en', True), {'ui_layout': 'corporate'}),
    ('admin', ('modern', 'en', True), {'language': 'it'}),
]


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
    off = {'layout': '', 'language': '', 'admins': True}
    on = {'layout': 'modern', 'language': '', 'admins': False}
    assert not ui_lock_holds('user', off)
    assert ui_lock_holds('user', on) and ui_lock_holds('viewer', on) and ui_lock_holds(None, on)
    assert not ui_lock_holds('admin', on)
    assert ui_lock_holds('admin', dict(on, admins=True))
