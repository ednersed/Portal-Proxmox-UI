"""The interface lock in the browser (#1189, #1167).

An admin pins the layout and/or the language for everyone under Settings > Server. The
server holds the line (tests/test_interface_lock_1189.py); the page follows the lock it
reads from GET /api/interface/lock: the login page shows the pinned language, a held
account opens in the pinned layout without the first-login picker, and every switch it
could not use is gone, with a line in My Profile that says who set it. Admins are exempt
unless the lock says otherwise.

A refused save brings the lock along, so a page whose own read failed (a proxy, the
timeout) follows it at the first refusal instead of refusing every pick without a word.
A failed read keeps what the page had.

Portal Proxmox UI draws Cloud only, so the lock holds the language (English or Russian);
the cases of a pinned layout, the first-login layout picker and the Corporate theme toggle
went with the other layouts.

The runtime tests drive the built bundle in headless Chromium against the fake server of
test_ha_ui.py, with the lock, the preferences and the settings save answered the way the
real routes answer them. They skip where Playwright is not installed.
LW Oct 2026
"""
import json
import os
import re

import pytest

from test_ha_ui import (  # noqa: F401  (browser is a fixture)
    BASE, LANGS, SRC, SSE_TOKEN, TOASTS_JS, _App, _FakeServer, _blocks, _classes, _read, browser)

# Portal Proxmox UI: the lock holds the language only, so the layout strings went and the
# description is the language one (uiLockDescLang)
KEYS = ('uiLockTitle', 'uiLockDescLang', 'uiLockLanguage', 'uiLockUsersChoose',
        'uiLockAdmins', 'uiLockAdminsHint', 'uiLanguageLockedHint')
HA_CHAIN = '// LW Oct 2026 (#625) - the banners of a group that fails over automatically, for every user'
CARD_START = '<div className="bg-proxmox-dark border border-proxmox-border rounded-xl p-4 space-y-4" data-ui-lock-card>'
CARD_END = '{/* Login Background - NS Mar 2026 */}'
CTX_START = '// LW Oct 2026 (#1189, #1167) - the language an admin pinned for everyone in'
CTX_END = 'function LanguageProvider({ children }) {'
DASHES = (chr(0x2014), chr(0x2013))


def _value(block, key):
    found = re.search(rf"^\s*{key}: '((?:[^'\\]|\\.)*)',$", block, re.M)
    assert found, key
    return found.group(1).replace("\\'", "'")


def _between(src, start, end):
    at = src.index(start)
    return src[at:src.index(end, at)]


@pytest.fixture(scope='module')
def card():
    return _between(_read('web', 'src', 'settings_modal.js'), CARD_START, CARD_END)


# --- source --------------------------------------------------------------------------------

@pytest.mark.parametrize('lang', LANGS)
def test_every_new_key_is_in_every_language_once(lang):
    block = _blocks()[lang]
    for key in KEYS:
        found = len(re.findall(rf'^\s*{key}:', block, re.M))
        assert found == 1, f'{key} is {found} times in {lang} - t() would show the raw key or the wrong one'


@pytest.mark.parametrize('lang', LANGS)
def test_the_new_keys_stay_out_of_the_pinned_ha_chain(lang):
    block = _blocks()[lang]
    chain = block.index(HA_CHAIN)
    for key in KEYS:
        assert block.index(f'{key}:') < chain, (lang, key)


@pytest.mark.parametrize('lang', LANGS)
def test_the_description_names_the_option_the_select_shows(lang):
    # "... once this is set to Users choose again": the words of the first option
    block = _blocks()[lang]
    assert _value(block, 'uiLockUsersChoose') in _value(block, 'uiLockDescLang'), lang


def test_the_cloud_rule_is_gone():
    """Cloud opens Users and Settings in place, so it holds admins like any other layout.
    The warning that said otherwise, and its key, are gone."""
    for name in sorted(os.listdir(SRC)):
        if name.endswith('.js'):
            assert 'uiLockCloudAdmins' not in _read('web', 'src', name), name
    cloud = _read('web', 'src', 'cloud.js')
    pick = _between(cloud, 'const selectSection = (id) => {', 'const openDetail')
    assert "if (id === 'settings' || id === 'users') { onOpenSettings && onOpenSettings(); return; }" in pick


def test_no_dash_in_what_this_change_added(card):
    src = _read('web', 'src', 'translations.js')
    added = card + _between(_read('web', 'src', 'contexts.js'), CTX_START, CTX_END) + ''.join(
        line for line in src.splitlines(True) if re.match(rf"^\s*({'|'.join(KEYS)}):", line))
    assert not [d for d in DASHES if d in added]


def test_every_class_is_in_the_static_tailwind_build(card):
    css = _read('static', 'css', 'tailwind.min.css') + _read('web', 'index.html.original')
    have = {m.group(1).replace('\\', '') for m in re.finditer(r'\.((?:\\.|[A-Za-z0-9_-])+)', css)}
    missing = sorted(n for n in _classes(card) if n not in have)
    assert not missing, f'not in static/css/tailwind.min.css: {missing}'


def test_the_bundle_was_rebuilt():
    built = _read('web', 'index.html')
    for needle in ('data-ui-lock-card', 'pegaprox-ui-lock', 'takeRefusedLock', 'uiLanguageLockedHint',
                   '/interface/lock'):
        assert needle in built, needle
    assert 'uiLockCloudAdmins' not in built


# --- runtime -------------------------------------------------------------------------------

NO_LOCK = {'layout': '', 'language': '', 'admins': False}
JSON_HEADERS = {'Content-Type': 'application/json'}
SETTINGS = {'domain': 'pegaprox-b.example', 'port': 5000, 'default_theme': 'proxmoxDark',
            'ui_layout_lock': '', 'ui_language_lock': '', 'ui_lock_admins': False}
# the page logs a refused save; for a UI_LOCKED that is the point of the test
REFUSAL_LOG = 'updatePreferences: Request failed'
# the login switcher's English button, or the English item of the profile menu of Cloud
SWITCHERS_JS = """() => {
  const trigger = document.querySelector('.cloud-topbar-actions .cloud-menu-trigger-plain');
  if (!trigger) return document.querySelectorAll('button[title="English"]').length;
  const wasOpen = !!document.querySelector('.cloud-menu');
  if (!wasOpen) trigger.click();
  return new Promise(done => setTimeout(() => {
    const n = document.querySelectorAll('.cloud-menu button[title="English"]').length;
    if (!wasOpen) trigger.click();
    setTimeout(() => done(n), 50);
  }, 50));
}"""


class _LockServer(_FakeServer):
    """The fake server plus the lock, the preferences and the settings save, answered the
    way api/settings.py and api/users.py answer them."""

    def __init__(self, lock=None, lock_fails=False, signed_in=True, layout_chosen=True,
                 theme='cloud', refuse_save=None, **kw):
        kw.setdefault('layout', 'cloud')
        kw.setdefault('language', 'ru')
        super().__init__(role='standalone', extra={**SSE_TOKEN, ('GET', '/api/plugins'): (200, [])}, **kw)
        self.lock = dict(NO_LOCK, **(lock or {}))
        self.lock_fails = lock_fails
        self.logged_out = not signed_in
        self.prefs = {'ui_layout': self.layout, 'language': self.language, 'theme': theme,
                      'layout_chosen': layout_chosen, 'taskbar_auto_expand': True, 'sidebar_show_vmid': False}
        self.puts = []
        self.settings = dict(SETTINGS, ui_layout_lock=self.lock['layout'],
                             ui_language_lock=self.lock['language'], ui_lock_admins=self.lock['admins'])
        self.saves = []
        self.refuse_save = refuse_save

    def binds(self):
        return bool(self.lock['layout'] or self.lock['language']) and (self.lock['admins'] or not self.admin)

    def handle(self, route):
        req = route.request
        path = re.sub(r'^https?://[^/]+', '', req.url).split('?')[0]
        if not req.url.startswith(BASE):
            return route.abort()

        def answer(data, status=200):
            self.calls.append((req.method, path))
            return route.fulfill(status=status, body=json.dumps(data), headers=JSON_HEADERS)

        if path == '/api/interface/lock':
            if self.lock_fails:
                self.calls.append((req.method, path))
                return route.abort()
            return answer(self.lock)
        if path == '/api/auth/check' and not self.logged_out:
            user = dict(self.prefs, username='admin' if self.admin else 'viewer',
                        role='admin' if self.admin else 'viewer', display_name='Pat',
                        permissions=[], enabled=True, auth_source='local')
            return answer({'authenticated': True, 'session_id': 'sid', 'user': user, 'ha': self.banner(),
                           'default_theme': 'proxmoxDark'})
        if path == '/api/user/preferences' and req.method == 'PUT':
            body = json.loads(req.post_data or '{}')
            if self.binds():
                for field, key in (('ui_layout', 'layout'), ('language', 'language')):
                    if self.lock[key] and field in body and body[field] != self.lock[key]:
                        self.puts.append((403, body))
                        return answer({'error': f'The {key} is set by your administrator', 'code': 'UI_LOCKED',
                                       'field': field, 'lock': self.lock}, 403)
            self.prefs.update(body)
            self.puts.append((200, body))
            return answer(dict(self.prefs, success=True, default_theme='proxmoxDark'))
        if path == '/api/settings/server' and req.method == 'GET':
            return answer(self.settings)
        if path == '/api/settings/server' and req.method == 'POST':
            form = dict(re.findall(r'name="([^"]+)"\r\n\r\n(.*?)\r\n--', req.post_data or '', re.S))
            self.saves.append(form)
            if self.refuse_save:
                return answer({'error': self.refuse_save}, 400)
            self.settings.update({k: form[k] for k in ('ui_layout_lock', 'ui_language_lock') if k in form})
            self.settings['ui_lock_admins'] = form.get('ui_lock_admins') == 'true'
            return answer({'success': True, 'restart_required': False})
        return super().handle(route)


class _Page(_App):
    """_App with a browser locale, a script before the page and the login page or the
    first-login picker as what to wait for."""

    def __init__(self, browser, server, locale='en-US', init_js='', wait='app'):  # noqa: F811
        self.server = server
        self.wait = wait
        self.ctx = browser.new_context(viewport={'width': 1600, 'height': 1000}, locale=locale)
        self.ctx.add_init_script("""try {
            for (const u of ['admin', 'viewer']) localStorage.setItem('pegaprox_sponsor_v2:' + u, String(Date.now() + 1e10));
            localStorage.setItem('pegaprox-shortcuts-hint-shown', '1');
        } catch (e) {}""" + init_js)
        self.page = self.ctx.new_page()
        self.errors = []
        self.loads = []
        self.page.on('pageerror', lambda e: self.errors.append(f'pageerror: {e}'))
        self.page.on('console', self._console)
        self.page.route('**/*', server.handle)
        self.page.goto(BASE + '/', wait_until='load')
        self.wait_for_app()

    def _console(self, msg):
        if REFUSAL_LOG in msg.text:
            return
        super()._console(msg)

    def wait_for_app(self):
        if self.wait == 'login':
            self.page.locator('input[autocomplete="username"]').wait_for(timeout=30000)
            self.page.wait_for_timeout(800)
        elif self.wait == 'picker':
            # LW Nov 2026 - more than one card carries the hook since Corporate Redesigned is offered there too
            self.page.locator('[data-layout-pick]').first.wait_for(timeout=30000)
            self.page.wait_for_timeout(300)
        else:
            super().wait_for_app()

    def layout(self):
        return self.page.evaluate("document.body.getAttribute('data-layout')")

    def switchers(self):
        """the language pickers on the page: the login page has a switcher, Cloud has the languages
        in the profile menu of the top bar. The menu is opened and closed by a script, so that a
        dialog over the page does not stand in the way."""
        return self.page.evaluate(SWITCHERS_JS)

    def wait_for_no_switcher(self, timeout=8000):
        waited = 0
        while self.switchers() and waited < timeout:
            self.page.wait_for_timeout(200)
            waited += 200
        assert self.switchers() == 0

    def speaks(self):
        """which language the side navigation is in"""
        nav = self.page.locator('.cloud-sidenav, .cloud-shell').first.inner_text()
        if 'Виртуальные машины' in nav:
            return 'ru'
        return 'en' if 'Virtual Machines' in nav else nav[:200]

    def profile(self):
        self.page.locator('.cloud-user-btn').first.click()
        self.page.locator('.cloud-menu-item', has_text=re.compile(r'^\s*(Profile & preferences|Профиль.*)\s*$')).first.click()
        self.page.get_by_text(re.compile(r'Time Format|Формат времени')).first.wait_for(timeout=5000)
        self.page.wait_for_timeout(300)

    def pick(self, title):
        self.page.locator('.cloud-user-btn').first.click()
        self.page.locator(f'.cloud-menu button[title="{title}"]').first.click()


@pytest.fixture
def open_page(browser):  # noqa: F811
    pages = []

    def _open(locale='en-US', init_js='', wait='app', **kw):
        page = _Page(browser, _LockServer(**kw), locale=locale, init_js=init_js, wait=wait)
        pages.append(page)
        return page
    yield _open
    for page in pages:
        page.ctx.close()


LOGIN_RU = 'Имя пользователя'
RUSSIAN_BROWSER = "try { localStorage.setItem('pegaprox-language', 'ru'); } catch (e) {}"


@pytest.mark.parametrize('pinned', [True, False], ids=['pinned', 'counter-check'])
def test_runtime_the_login_page_speaks_the_pinned_language(open_page, pinned):
    app = open_page(locale='ru-RU', init_js=RUSSIAN_BROWSER, wait='login', signed_in=False,
                    lock={'language': 'en'} if pinned else None)
    text = app.page.locator('body').inner_text()
    if pinned:
        assert 'Username' in text and LOGIN_RU not in text, text[:300]
        assert app.switchers() == 0
    else:
        assert LOGIN_RU in text, text[:300]
        assert app.switchers() == 1
    # the own choice stays stored for when the lock is lifted
    assert app.page.evaluate("localStorage.getItem('pegaprox-language')") == 'ru'
    assert not app.errors, app.errors


def test_runtime_a_held_account_opens_in_the_pin_without_a_switch(open_page):
    app = open_page(admin=False, language='ru', lock={'language': 'en'})
    assert app.layout() == 'cloud'
    assert app.speaks() == 'en'
    assert app.switchers() == 0
    app.profile()
    assert app.page.locator('[data-ui-lock="language"]').inner_text() == 'Set by your administrator'
    assert app.switchers() == 0
    assert app.server.puts == []
    assert not app.errors, app.errors


def test_runtime_an_admin_is_exempt_by_default(open_page):
    app = open_page(admin=True, language='ru', lock={'language': 'en'})
    assert app.speaks() == 'ru'
    assert app.switchers() == 1
    app.profile()
    assert app.page.locator('[data-ui-lock]').count() == 0
    assert not app.errors, app.errors


def test_runtime_an_admin_is_held_when_the_lock_says_so(open_page):
    app = open_page(admin=True, language='ru', lock={'language': 'en', 'admins': True})
    assert app.speaks() == 'en' and app.switchers() == 0
    assert not app.errors, app.errors


def test_runtime_a_pinned_language_says_so_in_the_profile(open_page):
    """The switcher is in the top bar, not in the profile. With the language pinned the top
    bar has none, so the profile says who set it."""
    app = open_page(admin=False, language='en', lock={'language': 'ru'})
    assert app.speaks() == 'ru'
    assert app.switchers() == 0
    app.profile()
    hint = app.page.locator('[data-ui-lock="language"]')
    hint.wait_for(timeout=5000)
    assert hint.inner_text() == 'Задано вашим администратором'
    assert app.page.locator('[data-ui-lock="layout"]').count() == 0
    assert not app.errors, app.errors


def test_runtime_without_a_pin_the_profile_has_no_language_row(open_page):
    # the counter-check: the row came with the pin, not for everyone
    app = open_page(admin=False, language='en')
    app.profile()
    assert app.page.locator('[data-ui-lock]').count() == 0
    assert app.page.get_by_text('Interface language for your account').count() == 0
    assert not app.errors, app.errors


def test_runtime_a_refused_pick_brings_the_lock_when_the_read_failed(open_page):
    """The lock read fails (a proxy, the timeout): the switcher shows. The first pick the
    server refuses brings the lock, and the switcher goes."""
    app = open_page(admin=False, language='en', lock={'language': 'en'}, lock_fails=True)
    assert app.speaks() == 'en' and app.switchers() == 1
    app.pick('Русский')
    app.wait_for_no_switcher()
    assert app.speaks() == 'en'
    assert [status for status, _ in app.server.puts] == [403]
    assert app.server.prefs['language'] == 'en'
    cached = json.loads(app.page.evaluate("localStorage.getItem('pegaprox-ui-lock')"))
    assert cached['language'] == 'en' and cached['admins'] is False, cached
    assert not app.errors, app.errors


def test_runtime_a_pick_without_a_lock_still_lands(open_page):
    # the counter-check: the same failed read with nothing pinned, the pick is saved
    app = open_page(admin=False, language='en', lock_fails=True)
    app.pick('Русский')
    app.page.wait_for_function('() => document.body.innerText.includes("Виртуальные машины")', timeout=8000)
    assert [status for status, _ in app.server.puts] == [200]
    assert app.server.prefs['language'] == 'ru'
    assert app.switchers() == 1
    assert not app.errors, app.errors


def test_runtime_a_language_pinned_after_the_page_loaded_takes_over_at_the_refusal(open_page):
    app = open_page(admin=False, language='ru')
    assert app.switchers() == 1 and app.speaks() == 'ru'
    app.server.lock = {'layout': '', 'language': 'ru', 'admins': False}
    app.pick('English')
    app.wait_for_no_switcher()
    assert app.speaks() == 'ru'
    assert [status for status, _ in app.server.puts] == [403]
    assert app.server.prefs['language'] == 'ru'
    assert not app.errors, app.errors


@pytest.mark.parametrize('cached', [True, False], ids=['cached', 'counter-check'])
def test_runtime_a_failed_read_keeps_the_last_lock(open_page, cached):
    last = json.dumps({'layout': '', 'language': 'en', 'admins': False})
    init = f"try {{ localStorage.setItem('pegaprox-ui-lock', '{last}'); }} catch (e) {{}}" if cached else ''
    app = open_page(admin=False, language='ru', lock_fails=True, init_js=init)
    assert ('/api/interface/lock' in [p for _, p in app.server.calls])
    if cached:
        assert app.speaks() == 'en' and app.switchers() == 0
    else:
        assert app.speaks() == 'ru' and app.switchers() == 1
    assert not app.errors, app.errors


def _to_server_tab(app):
    page = app.page
    app.open_settings()
    page.get_by_role('button', name=re.compile(r'^\s*(Server|Сервер)\s*$')).first.click()
    page.locator('[data-ui-lock-card]').wait_for(timeout=10000)
    page.wait_for_timeout(800)
    page.locator('[data-ui-lock-card]').scroll_into_view_if_needed()
    return page


def _save(app):
    before = len(app.server.saves)
    btn = app.page.locator('button.px-6').filter(has_text=re.compile(r'^\s*Save Settings\s*$')).last
    btn.scroll_into_view_if_needed()
    btn.click()
    for _ in range(50):
        if len(app.server.saves) > before:
            break
        app.page.wait_for_timeout(100)
    assert len(app.server.saves) > before, app.server.calls[-5:]
    app.page.wait_for_timeout(600)
    return app.server.saves[-1]


def test_runtime_the_card_shows_the_lock_and_saves_it(open_page):
    app = open_page(admin=True, language='en', lock={'language': 'en'})
    page = _to_server_tab(app)
    card = page.locator('[data-ui-lock-card]')
    assert 'Interface defaults' in card.inner_text() and 'Also apply to administrators' in card.inner_text()
    # the layout is no more to pin
    assert page.locator('#ui-layout-lock').count() == 0
    assert page.locator('#ui-language-lock').input_value() == 'en'
    assert not card.locator('input[type=checkbox]').is_checked()
    languages = page.locator('#ui-language-lock option').evaluate_all('os => os.map(o => o.value)')
    assert languages == ['', 'ru', 'en']

    page.locator('#ui-language-lock').select_option('ru')
    card.locator('input[type=checkbox]').check()
    sent = _save(app)
    assert (sent['ui_language_lock'], sent['ui_lock_admins']) == ('ru', 'true')
    assert 'ui_layout_lock' not in sent, sent
    # and back to users choose, admins off
    page.locator('#ui-language-lock').select_option('')
    card.locator('input[type=checkbox]').uncheck()
    sent = _save(app)
    assert (sent['ui_language_lock'], sent['ui_lock_admins']) == ('', 'false')
    assert not app.errors, app.errors


def test_runtime_the_card_shows_the_servers_refusal(open_page):
    refusal = 'ui_language_lock is empty or one of en, ru'
    app = open_page(admin=True, language='en', refuse_save=refusal)
    page = _to_server_tab(app)
    page.locator('#ui-language-lock').select_option('ru')
    _save(app)
    toasts = page.evaluate(TOASTS_JS)
    assert any(refusal in t for t in toasts), toasts
    assert not app.errors, app.errors
