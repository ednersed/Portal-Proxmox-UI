"""The VM list of Cloud asks no guest agent for addresses: it shows what the server's sweep sent.

The IP column of Modern's resource list asked the guest agent of every running VM on the page,
which held the browser's six connections to this server for half a minute on a lossy line, and
asked a guest without an address again on every render. Cloud asks none: the address is the
one the server's own sweep sent with the resources (ip, ip_addresses), on the list and on the
page of the guest.

Drives the built bundle in headless Chromium with the fake server of the pixel guard.
"""
import re

import pytest

from test_corp_redesigned_guard_ui import VM, _exact, _GuardApp, _GuardServer, browser  # noqa: F401

WAITING = [dict(VM, vmid=200 + i, name=f'app{i:02d}') for i in range(12)]
KNOWN = dict(VM, vmid=300, name='known01', ip='10.9.8.7', ip_addresses=['10.9.8.7', '10.9.8.8'])
NO_AGENT = dict(VM, vmid=301, name='plain01', agent_running=False)
GUESTS = [*WAITING, KNOWN, NO_AGENT]
INFO = re.compile(r'/api/clusters/c1/vms/[^/]+/qemu/\d+/(guest-info|agent/.*)')


class _CountingServer(_GuardServer):
    """Counts the reads of a guest agent."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.asked = []

    def handle(self, route):
        path = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        if INFO.fullmatch(path):
            self.asked.append(path)
        return super().handle(route)


@pytest.fixture
def opened(browser):  # noqa: F811
    apps = []

    def _open():
        app = _GuardApp(browser, _CountingServer(layout='cloud', resources=GUESTS))
        apps.append(app)
        app.page.locator('.cloud-nav-item', has_text=_exact('Virtual Machines')).first.click()
        app.page.get_by_text('known01').first.wait_for(timeout=8000)
        return app
    yield _open
    for app in apps:
        app.close()


def test_runtime_the_list_asks_no_agent(opened):
    app = opened()
    app.page.wait_for_timeout(2500)
    assert app.server.asked == []
    # the rest of the panel answers at once
    got = app.page.evaluate("""async () => { const t = performance.now();
        const r = await fetch('/api/clusters/c1/resources', {credentials: 'include'});
        return [r.status, performance.now() - t]; }""")
    assert got[0] == 200 and got[1] < 3000, got
    assert not app.errors, app.errors


def test_runtime_the_page_of_a_guest_shows_the_addresses_of_the_sweep(opened):
    app = opened()
    page = app.page
    page.get_by_text('known01').first.click()
    page.locator('.cloud-detail-actions').wait_for(timeout=5000)
    assert '10.9.8.7' in page.inner_text('.cloud-content')
    # every address on its Network tab
    page.locator('.cloud-content button', has_text=_exact('Network')).first.click()
    page.get_by_text('10.9.8.7, 10.9.8.8').first.wait_for(timeout=3000)
    page.wait_for_timeout(1000)
    assert app.server.asked == []
    assert not app.errors, app.errors
