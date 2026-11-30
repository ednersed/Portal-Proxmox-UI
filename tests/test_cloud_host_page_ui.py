"""The hosts of Cloud: a table you can sort, the cards on request, and the page of a host.

The redesign made the Hosts page a table (name, state, CPU, memory, disk, load, uptime) sorted by a
click on a column, with the cards of before one click away; the choice is kept per browser. A host
opens its page: its name, state and menu on top, then the tabs of the host window (NodeModal with
`embedded`) on the page. Manage host stays in the menus of the list and opens the window.

Drives the built bundle in headless Chromium with the fake server of tests/test_ha_ui.py; skips
where Playwright is not installed.
"""
import pytest

from cloud_nav import cloud_nav
from test_ha_ui import CLUSTER, NODE_METRICS, VM, _read, browser, open_app  # noqa: F401

METRICS = dict(NODE_METRICS, pve2=dict(NODE_METRICS['pve1'], cpu_percent=61.0, mem_percent=35.0,
                                       loadavg=[2.5, 2.0, 1.0], uptime=3600))
SUMMARY = ('GET', '/api/clusters/c1/nodes/pve1/summary')
SUMMARY_DATA = {'status': 'online', 'uptime': 86400, 'cpu': 0.05, 'loadavg': ['0.10', '0.20', '0.30'],
                'memory': {'used': 1, 'total': 2}, 'rootfs': {'used': 1, 'total': 2},
                'kversion': 'Linux 6.14.8-2-pve', 'pveversion': 'pve-manager/9.0.3', 'cpuinfo': {'model': 'EPYC'}}
TABS = ['summary', 'performance', 'shell', 'network', 'system', 'hardware', 'disks', 'repos', 'tasks', 'timeline',
        'subscription', 'ceph']


def _hosts(open_app, role='standalone'):
    app = open_app(role=role, layout='cloud', clusters=[CLUSTER], resources=[VM], metrics=METRICS,
                   extra={SUMMARY: (200, SUMMARY_DATA)})
    cloud_nav(app.page, 'Hosts')
    app.page.locator('[data-host-table] tr[data-host]').first.wait_for(timeout=8000)
    return app, app.page


def _order(page):
    return page.locator('[data-host-table] tr[data-host]').evaluate_all('(rows) => rows.map(r => r.dataset.host)')


def test_the_shell_draws_the_host_window_on_the_page():
    cloud = _read('web', 'src', 'cloud.js')
    assert ("renderNode={(n) => <NodeModal key={`${cid}:${n}`} node={n} clusterId={cid} addToast={addToast} "
            "onClose={() => {}} embedded />} />") in cloud
    assert 'onOpen={setDetailNode} t={T} />' in cloud
    node = _read('web', 'src', 'node_modals.js')
    assert 'function NodeModal({ node, clusterId, onClose, addToast, embedded = false }) {' in node
    assert '<div className="cloud-tabs" role="tablist" data-host-tabs>' in node


def test_runtime_the_hosts_are_a_table_that_sorts(open_app):
    app, page = _hosts(open_app)
    assert _order(page) == ['pve1', 'pve2']
    heads = page.locator('[data-host-table] thead th').evaluate_all('(ths) => ths.map(th => th.textContent.trim())')
    assert heads[:7] == ['Name ▲', 'Status', 'CPU', 'Memory', 'Disk', 'Load', 'Uptime'], heads
    row = page.locator('[data-host-table] tr[data-host="pve2"]')
    assert '61%' in row.inner_text() and '2.5' in row.inner_text()
    # a figure sorts the busiest first, a second click turns it round
    page.locator('th[data-host-sort="cpu"]').click()
    assert _order(page) == ['pve2', 'pve1']
    page.locator('th[data-host-sort="cpu"]').click()
    assert _order(page) == ['pve1', 'pve2']
    page.locator('th[data-host-sort="uptime"]').click()
    assert _order(page) == ['pve1', 'pve2']
    assert not app.errors, app.errors


def test_runtime_the_cards_are_one_click_away_and_stay(open_app):
    app, page = _hosts(open_app)
    page.locator('[data-host-view-pick="cards"]').click()
    page.locator('.cloud-node-card[data-host="pve1"]').wait_for(timeout=3000)
    assert page.locator('[data-host-table]').count() == 0
    assert page.evaluate("() => localStorage.getItem('pegaprox-cloud-hosts-view')") == 'cards'
    # another page and back: still the cards
    cloud_nav(page, 'Virtual Machines')
    cloud_nav(page, 'Hosts')
    page.locator('.cloud-node-card[data-host="pve2"]').wait_for(timeout=5000)
    page.locator('[data-host-view-pick="table"]').click()
    page.locator('[data-host-table]').wait_for(timeout=3000)
    assert not app.errors, app.errors


@pytest.mark.parametrize('view', ['table', 'cards'])
def test_runtime_a_host_opens_its_page_with_the_tabs(open_app, view):
    app, page = _hosts(open_app)
    if view == 'cards':
        page.locator('[data-host-view-pick="cards"]').click()
    page.locator('[data-host="pve1"]').click()
    host = page.locator('[data-host-page="pve1"]')
    host.wait_for(timeout=5000)
    assert page.locator('.cloud-breadcrumb-leaf').inner_text().strip() == 'pve1'
    tabs = page.locator('[data-host-tabs] [data-host-tab]').evaluate_all('(b) => b.map(x => x.dataset.hostTab)')
    assert tabs == TABS, tabs
    # the tabs are on the page, not in a window over it
    assert page.locator('[data-node-embedded]').count() == 1
    assert page.locator('.modal-backdrop').count() == 0
    host.get_by_text('Linux 6.14.8-2-pve').wait_for(timeout=5000)
    page.locator('[data-host-tab="tasks"]').click()
    assert page.locator('[data-host-tab="tasks"]').get_attribute('aria-selected') == 'true'
    # its menu: no Manage host (the tabs are here), the rest of the host menu is
    host.locator('button[title="Actions"]').first.click()
    items = [x.strip() for x in page.locator('.cloud-menu').first.inner_text().split('\n') if x.strip()]
    assert 'Manage host' not in items and 'Maintenance mode' in items, items
    page.keyboard.press('Escape')
    # back to the list
    host.locator('.cloud-back-btn').click()
    page.locator('[data-host="pve2"]').wait_for(timeout=3000)
    assert page.locator('[data-host-page]').count() == 0
    assert not app.errors, app.errors


def test_runtime_the_list_menu_still_opens_the_window(open_app):
    app, page = _hosts(open_app)
    page.locator('[data-host-table] tr[data-host="pve1"] button[title="Actions"]').click()
    page.locator('.cloud-menu').first.get_by_text('Manage host').first.click()
    page.get_by_text('Proxmox Node').first.wait_for(timeout=5000)
    # the menu opened the window, not the page of the host
    assert page.locator('[data-host-page]').count() == 0
    assert page.locator('[data-node-embedded]').count() == 0
    assert not app.errors, app.errors


def test_runtime_on_a_standby_the_page_of_a_host_changes_nothing(open_app):
    app, page = _hosts(open_app, role='standby')
    page.locator('[data-host="pve1"]').click()
    page.locator('[data-host-page="pve1"] [data-host-tabs]').wait_for(timeout=5000)
    menu = page.locator('[data-host-page="pve1"] button[title="Actions"]')
    if menu.count():
        menu.first.click()
        items = page.locator('.cloud-menu').first.inner_text()
        assert not {'Maintenance mode', 'Reboot Node', 'Shutdown Node', 'Manage host'} & set(items.split('\n')), items
    assert not [c for c in app.server.calls if c[0] != 'GET' and '/nodes/' in c[1]], app.server.calls
    assert not app.errors, app.errors
