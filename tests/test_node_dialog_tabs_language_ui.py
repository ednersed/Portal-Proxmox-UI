"""The tabs of the node dialog speak the user's language.

They were English text, so in Russian only Hardware and Timeline were translated. They use
the translations now, a new one for System; in English every tab reads as before. The
dialog opens from Manage host in the menu of a Cloud host card.

Drives the built bundle in headless Chromium with the fake server of the pixel guard; skips
where Playwright or the browser is not installed.
"""
import json
import os
import re

import pytest

from test_corp_redesigned_guard_ui import _GuardApp, _GuardServer, browser  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGLISH = ['Summary', 'Performance', 'Shell', 'Network', 'System', 'Hardware', 'Disks', 'Repositories', 'Tasks',
           'Timeline', 'Subscription', 'Ceph']
KEYS = ['summary', 'performance', 'shell', 'network', 'nodeTabSystem', 'hardware', 'disks', 'repositories', 'tasks',
        'tlTab', 'subscriptionInfo']
SYSTEM = {'ru': 'Система'}


def _words(language):
    if language == 'en':
        return dict(zip(KEYS, ENGLISH), **{'cloud.hosts': 'Hosts', 'cloud.manageHost': 'Manage host'})
    with open(os.path.join(ROOT, 'web', 'i18n', f'{language}.json'), encoding='utf-8') as fh:
        return dict(json.load(fh), nodeTabSystem=SYSTEM[language])


def test_the_new_label_is_in_every_language():
    with open(os.path.join(ROOT, 'web', 'src', 'translations.js'), encoding='utf-8') as fh:
        src = fh.read()
    assert len(re.findall(r'^\s*nodeTabSystem:', src, re.M)) == 2


@pytest.fixture
def cloud(browser):  # noqa: F811
    apps = []

    def _open(language):
        app = _GuardApp(browser, _GuardServer(layout='cloud', language=language),
                        storage={'pegaprox-language': language})
        apps.append(app)
        return app
    yield _open
    for app in apps:
        app.close()


# the row of the dialog's tabs: the one that holds its first and its last tab
TAB_LABELS = '''([first, last]) => {
  const row = [...document.querySelectorAll('button')].filter(b => b.innerText.trim() === first).map(b => b.parentElement)
    .find(p => [...p.children].some(b => b.innerText.trim() === last));
  return row ? [...row.children].map(b => b.innerText.trim()) : null;
}'''


@pytest.mark.parametrize('language', ['ru', 'en'])
def test_runtime_the_node_dialog_tabs_speak_the_language(cloud, language):
    app, words = cloud(language), _words(language)
    page = app.page
    page.locator('.cloud-nav-item').filter(has_text=re.compile(r'^\s*%s\s*$' % words['cloud.hosts'])).first.click()
    card = page.locator('.cloud-node-card').first
    card.wait_for(timeout=8000)
    card.locator('button[title="Actions"]').first.click()
    page.locator('.cloud-menu').first.get_by_text(words['cloud.manageHost'], exact=True).click()
    ends = [words['summary'], 'Ceph']
    page.wait_for_function(f'() => ({TAB_LABELS})({json.dumps(ends)})', timeout=8000)
    got = page.evaluate(TAB_LABELS, ends)
    assert got == [words[k] for k in KEYS] + ['Ceph'], got
    if language == 'en':
        assert got == ENGLISH, got
    else:
        assert not set(got) & {'Summary', 'Performance', 'Network', 'Disks', 'Subscription'}, got
    assert not app.errors, app.errors
