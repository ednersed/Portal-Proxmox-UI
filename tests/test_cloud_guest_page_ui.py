"""The page of a guest in Cloud: an overview with its charts, then its configuration on the page.

The redesign made the page of a guest what the config window and the metrics window were: the
Overview tab shows what the guest uses and its charts (VmMetricsModal, embedded), and the tabs of
the config window (General to Options) are tabs of the page, drawn by one embedded ConfigModal so
that what is typed survives a change of tab. The window stays for the Edit entry of the menus.

Drives the built bundle in headless Chromium with the fake server of tests/test_ha_ui.py; skips
where Playwright is not installed.
"""
import pytest

from test_ha_ui import CLUSTER, VM, VM_CONFIG, _open_guest, _read, browser, open_app  # noqa: F401

CONFIG = ('GET', '/api/clusters/c1/vms/pve1/qemu/100/config')
RRD = {'timestamps': [1, 2], 'metrics': {'cpu': [1, 2], 'memory': [10, 20], 'disk_read': [0, 0], 'disk_write': [0, 0],
                                         'net_in': [0, 0], 'net_out': [0, 0]}}
TABS = ['Overview', 'General', 'Hardware', 'Disks', 'Network', 'Snapshots', 'Backups', 'Replication', 'History',
        'Firewall', 'Options', 'Timeline']


def _page(open_app, role='standalone'):
    app = open_app(role=role, layout='cloud', clusters=[CLUSTER], resources=[VM],
                   extra={CONFIG: (200, VM_CONFIG), ('GET', '/api/clusters/c1/vms/pve1/qemu/100/rrd/day'): (200, RRD)})
    _open_guest(app)
    return app, app.page


def _tab(page, tab_id):
    page.locator(f'[data-guest-tab="{tab_id}"]').click()


def _config_reads(app):
    return [c for c in app.server.calls if c == CONFIG]


def test_the_guest_page_draws_the_config_window_embedded():
    cloud = _read('web', 'src', 'cloud.js')
    assert ("renderConfig={(r, tab) => <ConfigModal key={`${r._clusterId}:${r.vmid}`} vm={r} clusterId={r._clusterId} "
            "allClusters={safeClusters}") in cloud
    assert 'embedded tab={tab} />} />;' in cloud
    assert 'renderMetrics={(r) => <VmMetricsModal key={`${r._clusterId}:${r.vmid}`} vm={r} clusterId={r._clusterId} embedded />}' in cloud
    config = _read('web', 'src', 'vm_config.js')
    assert "React.useLayoutEffect(() => { if (embedded && tab) setActiveTab(tab); }, [embedded, tab]);" in config
    assert "{(!embedded || hasChanges) && (" in config


def test_runtime_the_overview_has_the_figures_and_the_charts(open_app):
    app, page = _page(open_app)
    tabs = [x.strip() for x in page.locator('[data-guest-tabs] [data-guest-tab]').all_inner_texts()]
    assert tabs == TABS, tabs
    meters = page.locator('[data-guest-meters] .cloud-guest-meter')
    assert meters.count() == 3
    assert '25%' in meters.nth(1).inner_text() and '1.0 GiB / 4.0 GiB' in meters.nth(1).inner_text()
    page.locator('[data-vm-metrics] canvas').first.wait_for(timeout=8000)
    # on the page, not in a window over it
    assert page.locator('[data-vm-metrics].fixed').count() == 0
    # the configuration is read when one of its tabs opens, not before
    assert _config_reads(app) == []
    assert not app.errors, app.errors


def test_runtime_the_config_tabs_are_one_form_on_the_page(open_app):
    app, page = _page(open_app)
    _tab(page, 'general')
    name = page.locator('[data-guest-config] input[value="web01"]').first
    name.wait_for(timeout=8000)
    # no window: no backdrop, no tab bar or close button of its own, and no Save until there is something to save
    assert page.locator('[data-config-embedded]').count() == 1
    assert page.locator('.modal-backdrop').count() == 0
    assert page.locator('[data-guest-config] button', has_text='Save').count() == 0
    name.fill('web01-new')
    save = page.locator('[data-guest-config] button', has_text='Save')
    save.wait_for(timeout=3000)
    # another tab of the page and back: what was typed is still there, and the config was read once
    _tab(page, 'hardware')
    page.locator('[data-guest-config]').get_by_text('CPU Cores').first.wait_for(timeout=5000)
    _tab(page, 'overview')
    page.locator('[data-guest-meters]').wait_for(timeout=3000)
    _tab(page, 'general')
    assert page.locator('[data-guest-config] input[value="web01-new"]').count() == 1
    assert len(_config_reads(app)) == 1, app.server.calls
    # Discard drops the change and the bar goes
    page.locator('[data-guest-config] button', has_text='Discard').click()
    page.locator('[data-guest-config] input[value="web01"]').first.wait_for(timeout=3000)
    assert page.locator('[data-guest-config] button', has_text='Save').count() == 0
    assert not [c for c in app.server.calls if c[0] != 'GET' and '/qemu/100/' in c[1]]
    assert not app.errors, app.errors


def test_runtime_a_save_on_the_page_sends_the_change(open_app):
    app, page = _page(open_app)
    app.server.extra[('PUT', '/api/clusters/c1/vms/pve1/qemu/100/config')] = (200, {'success': True})
    _tab(page, 'general')
    name = page.locator('[data-guest-config] input[value="web01"]').first
    name.wait_for(timeout=8000)
    name.fill('web02')
    page.locator('[data-guest-config] button', has_text='Save').click()
    page.wait_for_timeout(800)
    assert [c for c in app.server.calls if c[0] == 'PUT' and c[1].endswith('/qemu/100/config')], app.server.calls
    assert not app.errors, app.errors


@pytest.mark.parametrize('role', ['standby', 'active'])
def test_runtime_on_a_standby_the_tabs_read_and_change_nothing(open_app, role):
    app, page = _page(open_app, role=role)
    standby = role == 'standby'
    _tab(page, 'general')
    name = page.locator('[data-guest-config] input[value="web01"]').first
    name.wait_for(timeout=8000)
    assert name.is_disabled() == standby
    assert (page.locator('[data-guest-config] fieldset[data-ha-locked]').count() == 1) == standby
    assert not app.errors, app.errors
