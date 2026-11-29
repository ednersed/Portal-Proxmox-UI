"""A refused IP set entry is said, not dropped.

The entry list of an IP set in a guest's firewall (IpsetEntries in vm_config.js) reports
a refused add or remove with addToast, but was never handed addToast: ConfigModal has it
and passed only t, authFetch and the rest. Adding a CIDR the server turned down threw
"addToast is not defined" inside the handler, its catch called addToast again and threw
once more, and the user saw nothing at all: no entry, no reason.

Drives the built bundle in headless Chromium with the fake server of tests/cloud_views.py;
skips where Playwright is not installed.
"""
import pytest

from cloud_views import _GuardApp, _GuardServer, browser, open_config  # noqa: F401

FW = '/api/clusters/c1/vms/pve1/qemu/100/firewall'
REFUSED = 'CIDR 10.0.0.300/24 is not a valid network'


@pytest.fixture
def open_app(browser):  # noqa: F811
    apps = []

    def _open():
        app = _GuardApp(browser, _GuardServer(layout='cloud'))
        apps.append(app)
        return app
    yield _open
    for app in apps:
        app.close()


def _firewall(app):
    app.server.extra.update({
        ('GET', f'{FW}/options'): (200, {'enable': 1}),
        ('GET', f'{FW}/rules'): (200, []),
        ('GET', f'{FW}/aliases'): (200, []),
        ('GET', f'{FW}/ipset'): (200, [{'name': 'blocklist', 'comment': ''}]),
        ('GET', f'{FW}/refs'): (200, []),
        ('GET', f'{FW}/ipset/blocklist'): (200, [{'cidr': '10.0.0.0/24'}]),
        ('POST', f'{FW}/ipset/blocklist'): (400, {'error': REFUSED}),
    })


def test_runtime_a_refused_cidr_is_said(open_app):
    app = open_app()
    _firewall(app)
    page = app.page
    open_config(page)
    page.locator('button', has_text='Firewall').last.click()
    page.locator('button', has_text='IP Sets').first.click()
    page.get_by_text('blocklist', exact=True).first.click()
    cidr = page.locator('input[placeholder="e.g. 10.0.0.0/24"]').first
    cidr.wait_for(timeout=5000)

    cidr.fill('10.0.0.300/24')
    cidr.press('Enter')
    page.wait_for_timeout(800)

    assert ('POST', f'{FW}/ipset/blocklist') in app.server.calls
    assert page.get_by_text(REFUSED).count() > 0, 'the refusal was not shown'
    assert not [e for e in app.errors if 'addToast' in e], app.errors
