"""What Portal Proxmox UI shows of the Proxmox HA resources of a cluster: the HA page of
Cloud and the Proxmox Native HA table of the Datacenter page.

The restart and relocate limits are the resource's own (0 is a real value in PVE), a limit
the resource does not state is PVE's default and says "Default", and a list that could not
be read (the route's 502 included) is "unknown", never "no guests". The add form keeps a 0.

The per-guest HA card, lock status and guest agent lists of the Modern compact panel and
the Corporate detail view went with those layouts, and their tests with them: the Cloud
guest page reads none of the three.

They drive the built bundle with the fake server of test_ha_ui.py and skip where
Playwright is missing.
NS
"""
import re
import time

import pytest

from test_ha_ui import CLUSTER, NODE_METRICS, VM, _App, _FakeServer, _read
from test_ha_node_ui import _NodeHaServer

HA = '/api/clusters/c1/proxmox-ha/resources'


@pytest.fixture(scope='module')
def engines():
    """One Playwright for the module, a browser per engine on first use."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip('Playwright is not installed')
    try:
        pw = sync_playwright().start()
    except Exception as e:
        pytest.skip(f'Playwright does not start here: {e}')
    started = {}

    def get(name):
        if name not in started:
            try:
                started[name] = getattr(pw, name).launch(headless=True)
            except Exception as e:
                pytest.skip(f'no {name} for Playwright: {e}')
        return started[name]
    yield get
    for br in started.values():
        br.close()
    pw.stop()


def _crashes(app):
    return [e for e in app.errors if 'pageerror' in e]


def test_the_unread_list_key_is_in_every_language_once():
    src = _read('web', 'src', 'translations.js')
    starts = [(m.start(), m.group(1)) for m in re.finditer(r'^            ([a-z]{2}): \{$', src, re.M)]
    ends = [at for at, _ in starts[1:]] + [len(src)]
    blocks = {lang: src[at:end] for (at, lang), end in zip(starts, ends)}
    assert list(blocks) == ['en', 'ru']
    seen = set()
    for lang, block in blocks.items():
        found = re.findall(r"^\s+haResourcesUnread: '((?:[^'\\]|\\.)*)',$", block, re.M)
        assert len(found) == 1, lang
        assert '\u2014' not in found[0] and '\u2013' not in found[0], lang
        # next to the empty-list text it stands in for, not at the pinned end of the block
        lines = block.split('\n')
        at = next(i for i, line in enumerate(lines) if 'haResourcesUnread:' in line)
        assert 'noVmsWithHa:' in lines[at - 1], lang
        seen.add(found[0])
    assert len(seen) == 2


def test_the_default_label_of_an_unstated_limit_is_in_every_language():
    """The HA cards and the Datacenter table reuse 'default' for a limit PVE fills in."""
    src = _read('web', 'src', 'translations.js')
    starts = [(m.start(), m.group(1)) for m in re.finditer(r'^            ([a-z]{2}): \{$', src, re.M)]
    ends = [at for at, _ in starts[1:]] + [len(src)]
    for (at, lang), end in zip(starts, ends):
        assert re.search(r"^\s+default: '[^']+',$", src[at:end], re.M), lang
    for name in ('vm_modals.js', 'datacenter.js'):
        assert "t('default'))" in _read('web', 'src', name), name


# -- the cluster's HA list (the Cloud HA page) ------------------------------------------------

def _native_ha(app):
    page = app.page
    page.get_by_text('High Availability', exact=True).first.click()
    page.locator('.cloud-mounted').first.wait_for(timeout=5000)
    return page.locator('.cloud-mounted').first


@pytest.fixture
def open_ha_list(engines):
    apps = []

    def _open(answer):
        app = _App(engines('chromium'), _NodeHaServer(layout='cloud', extra={('GET', HA): answer}))
        apps.append(app)
        return app, _native_ha(app)
    yield _open
    for app in apps:
        app.ctx.close()


def test_runtime_the_cluster_list_shows_a_restart_limit_of_zero(open_ha_list):
    app, box = open_ha_list((200, [{'sid': 'vm:100', 'max_restart': 0}, {'sid': 'ct:101'}]))
    box.get_by_text('VM 100').first.wait_for(timeout=5000)
    text = re.sub(r'\s+', ' ', box.inner_text())
    assert 'VM 100 Max Restart: 0' in text, text
    assert 'CT 101 Max Restart: Default' in text, text
    assert not _crashes(app), app.errors


@pytest.mark.parametrize('status', [502, 500])
def test_runtime_an_unread_cluster_list_does_not_say_no_guests(open_ha_list, status):
    app, box = open_ha_list((status, {'error': 'nope'}))
    box.get_by_text('The Proxmox HA resources could not be read').first.wait_for(timeout=5000)
    text = box.inner_text()
    assert 'No VMs configured with Proxmox HA' not in text, text
    assert '0 VMs/CTs with Proxmox HA' not in text, text


# -- the Datacenter HA table and its add form (datacenter.js) -------------------------------

@pytest.fixture
def open_dc_ha(engines):
    apps = []

    def _open(rows):
        server = _FakeServer(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM],
                             metrics=NODE_METRICS,
                             extra={('GET', HA): (200, rows), ('POST', HA): (200, {'success': True}),
                                    ('GET', '/api/clusters/c1/resources'): (200, [VM])})
        app = _App(engines('chromium'), server)
        apps.append(app)
        page = app.page
        page.locator('.cloud-nav-item', has_text=re.compile(r'^\s*Datacenter\s*$')).first.click()
        page.locator('.cloud-content').get_by_text('Proxmox Native HA').first.click()
        table = page.locator('table', has=page.locator('th', has_text='Max Relocate')).first
        table.wait_for(timeout=8000)
        return app, table
    yield _open
    for app in apps:
        app.ctx.close()


def _dc_row(table, sid):
    row = table.locator('tr', has=table.page.locator('td', has_text=sid)).first
    row.wait_for(timeout=5000)
    cells = [c.strip() for c in row.locator('td').all_inner_texts()]
    return cells[3], cells[4]


def test_runtime_the_datacenter_table_shows_a_zero_and_the_default(open_dc_ha):
    app, table = open_dc_ha([{'sid': 'vm:100', 'state': 'started', 'max_restart': 0, 'max_relocate': 2},
                             {'sid': 'ct:101', 'state': 'started'}])
    assert _dc_row(table, 'vm:100') == ('0', '2')
    # left out: PVE's default, the same wording as the VM cards (not a 1 nobody read)
    assert _dc_row(table, 'ct:101') == ('Default', 'Default')
    assert not _crashes(app), app.errors


def test_runtime_the_datacenter_add_form_keeps_a_zero(open_dc_ha):
    app, table = open_dc_ha([])
    page = app.page
    # the Add of the Resources card the table sits in (the groups card has its own)
    table.locator("xpath=ancestor::div[contains(@class, 'rounded-xl')][1]//button[normalize-space()='Add']").click()
    form = page.locator('div.fixed', has_text='Add: Resource').first
    form.wait_for(timeout=5000)
    restart = form.locator("xpath=.//label[normalize-space()='Max. Restart:']/following-sibling::input")
    relocate = form.locator("xpath=.//label[normalize-space()='Max. Relocate:']/following-sibling::input")
    # a new resource starts at 1/1 as before
    assert (restart.input_value(), relocate.input_value()) == ('1', '1')
    restart.fill('0')
    relocate.fill('0')
    assert (restart.input_value(), relocate.input_value()) == ('0', '0')
    form.locator('select').first.select_option('vm:100')
    form.locator('button', has_text=re.compile(r'^Add$')).click()
    deadline = time.time() + 5
    while time.time() < deadline and not [b for b in app.server.bodies.get(HA, []) if b]:
        page.wait_for_timeout(100)
    posted = [b for b in app.server.bodies.get(HA, []) if b]
    assert posted and posted[-1]['max_restart'] == 0 and posted[-1]['max_relocate'] == 0, posted
    assert posted[-1]['sid'] == 'vm:100'
