"""Mapped passthrough in the VM configuration modal, at runtime.

Drives the built bundle (web/index.html) in headless Chromium against the fake server of
tests/test_ha_ui.py; the routes behind it are tested in test_lxc_features_passthrough.py.
Portal Proxmox UI manages VMs only and has the Cloud layout only, so the container-features
cards are gone and Cloud takes the scenarios. Skips where Playwright is not installed.
LW Oct 2026
"""
import os

import pytest

from test_ha_ui import _FakeServer, _App, browser, CLUSTER, VM_CONFIG, _read, LANGS  # noqa: F401

SHOTS = os.environ.get('PP_FEATURE_SHOTS', '')

VM = {'vmid': 100, 'name': 'web01', 'type': 'qemu', 'status': 'stopped', 'node': 'pve1',
      'cpu': 0, 'cpu_percent': 0, 'maxcpu': 2, 'mem': 0, 'maxmem': 4294967296,
      'mem_percent': 0, 'disk': 0, 'maxdisk': 34359738368, 'uptime': 0}
TOKEN = {'via': 'token', 'root': False, 'fresh_ticket': False, 'reason': 'token'}
MINTED = {'via': 'token', 'root': True, 'fresh_ticket': True, 'reason': None}


MAPPINGS = [
    {'id': 'gpu0', 'description': 'RTX 4000', 'nodes': ['pve1', 'pve2'],
     'entries': [{'node': 'pve1', 'path': '0000:01:00.0', 'id': '10de:1b80', 'description': ''},
                 {'node': 'pve2', 'path': '0000:41:00.0', 'id': '10de:1b80', 'description': ''}],
     'on_node': True, 'mdev': False, 'live_migration': False, 'checks': []},
    {'id': 'nic3', 'description': 'X710 on pve3', 'nodes': ['pve3'],
     'entries': [{'node': 'pve3', 'path': '0000:05:00.0', 'id': '8086:1572', 'description': ''}],
     'on_node': False, 'mdev': False, 'live_migration': False, 'checks': []},
]
VM_URL = '/api/clusters/c1/vms/pve1/qemu/100'


def _vm_extra(access, mappings=MAPPINGS, devices=None):
    return {('GET', f'{VM_URL}/config'): (200, dict(VM_CONFIG, status={'status': 'stopped'})),
            ('GET', f'{VM_URL}/passthrough'): (200, devices or {'pci': [], 'usb': [], 'serial': []}),
            ('GET', '/api/clusters/c1/nodes/pve1/hardware/pci'): (200, [
                {'id': '0000:01:00.0', 'vendor_name': 'NVIDIA', 'device_name': 'RTX 4000', 'iommugroup': 12}]),
            ('GET', '/api/clusters/c1/nodes/pve1/hardware/usb'): (200, []),
            ('GET', f'{VM_URL}/passthrough/mappings'): (200, {'kind': 'pci', 'node': 'pve1', 'mappings': mappings,
                                                              'raw_allowed': access['root'], 'access': access}),
            ('POST', f'{VM_URL}/passthrough/pci'): (200, {'message': 'PCI device added at hostpci0', 'slot': 0,
                                                          'mapping': 'gpu0', 'nodes': ['pve1', 'pve2'],
                                                          'covers_node': True})}


@pytest.fixture
def open_app(browser):
    apps = []

    def _open(**kw):
        app = _App(browser, _FakeServer(**kw))
        apps.append(app)
        return app
    yield _open
    for app in apps:
        app.ctx.close()


def _shot(app, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        app.page.screenshot(path=os.path.join(SHOTS, f'{name}.png'))


def _open_config(app, name, layout='modern'):
    page = app.page
    if layout == 'cloud':
        page.get_by_text('Containers' if name == 'ct101' else 'Virtual Machines').first.click()
        page.get_by_text(name).first.wait_for(timeout=5000)
        page.get_by_text(name).first.click()
        page.locator('.cloud-detail-actions button', has_text='Actions').click()
        page.get_by_text('Edit', exact=True).first.click()
    else:
        page.get_by_text('Testi').first.click()
        page.locator('button', has_text='Resources').first.click()
        page.get_by_text(name).first.wait_for(timeout=5000)
        page.wait_for_timeout(300)
        page.locator('button[title="Configuration"]').first.click()
    _tab(app, 'Options').wait_for(timeout=8000)


def _tab(app, label):
    # the modal comes last in the page, after the views behind it
    return app.page.get_by_role('button', name=label, exact=True).last


# --- container features -----------------------------------------------------------------
# Portal Proxmox UI manages virtual machines only: the container features card is not reached
# (pegaprox/api/removed.py refuses the container calls), so its runtime scenarios went.


# --- passthrough ------------------------------------------------------------------------------

def _open_add_pci(app, layout='modern'):
    page = app.page
    _open_config(app, 'web01', layout=layout)
    _tab(app, 'Hardware').click()
    page.locator('button', has_text='Add PCI').last.click()
    page.locator('[data-pt-mode="mapping"]').wait_for(timeout=5000)


def test_runtime_the_pci_dialog_offers_mappings_first(open_app):
    app = open_app(role='standalone', layout='modern', clusters=[CLUSTER], resources=[VM], extra=_vm_extra(TOKEN))
    page = app.page
    _open_add_pci(app)
    page.locator('[data-pt-mapping-select="pci"]').wait_for(timeout=5000)
    assert 'bg-proxmox-orange' in page.locator('[data-pt-mode="mapping"]').get_attribute('class')
    add = page.locator('[data-pt-add="pci"]')
    assert add.is_disabled()
    options = page.locator('[data-pt-mapping-select="pci"] option').all_inner_texts()
    assert any(o.startswith('gpu0 - RTX 4000') for o in options), options
    assert any('nic3' in o and 'not on this node' in o for o in options), options

    page.select_option('[data-pt-mapping-select="pci"]', 'nic3')
    assert 'This mapping has no device on pve1' in page.locator('[data-pt-mapping-detail="nic3"]').inner_text()
    page.select_option('[data-pt-mapping-select="pci"]', 'gpu0')
    detail = page.locator('[data-pt-mapping-detail="gpu0"]').inner_text()
    assert 'Available on: pve1, pve2' in detail and '0000:01:00.0' in detail
    assert 'starts and migrates only on the nodes the mapping covers' in page.locator('body').inner_text()
    _shot(app, 'pt_mapping_modern')
    add.click()
    page.get_by_text('Device added').first.wait_for(timeout=3000)
    assert app.server.bodies[f'{VM_URL}/passthrough/pci'][-1] == {'mapping': 'gpu0', 'pcie': True, 'rombar': True}

    # a raw device needs root@pam, which a token cluster is not
    page.locator('button', has_text='Add PCI').last.click()
    page.locator('[data-pt-mode="raw"]').click()
    refused = page.locator('[data-pt-raw-refused="token"]')
    refused.wait_for(timeout=3000)
    assert 'only root@pam attach or remove a raw device' in refused.inner_text()
    assert page.locator('[data-pt-add="pci"]').is_disabled()
    _shot(app, 'pt_raw_refused_modern')
    assert not app.errors, app.errors


def test_runtime_no_mapping_and_root_opens_on_the_raw_device(open_app):
    app = open_app(role='standalone', layout='modern', clusters=[CLUSTER], resources=[VM],
                   extra=_vm_extra(MINTED, mappings=[]))
    page = app.page
    _open_add_pci(app)
    page.locator('select', has_text='RTX 4000').first.wait_for(timeout=5000)
    assert 'bg-proxmox-orange' in page.locator('[data-pt-mode="raw"]').get_attribute('class')
    assert 'Done through a root@pam login of its own' in page.locator('body').inner_text()
    page.locator('[data-pt-mode="mapping"]').click()
    assert 'No PCI resource mappings in this cluster yet' in page.locator('[data-pt-no-mappings]').inner_text()
    assert not app.errors, app.errors


def test_runtime_an_attached_mapping_names_its_nodes(open_app):
    devices = {'pci': [{'slot': '0', 'key': 'hostpci0', 'value': 'mapping=gpu0,pcie=1',
                        'parsed': {'device': None, 'mapping': 'gpu0', 'options': {'pcie': '1'}}}],
               'usb': [], 'serial': []}
    app = open_app(role='standalone', layout='modern', clusters=[CLUSTER], resources=[VM],
                   extra=_vm_extra(TOKEN, devices=devices))
    page = app.page
    _open_config(app, 'web01')
    _tab(app, 'Hardware').click()
    line = page.locator('[data-pt-mapped="gpu0"]')
    line.wait_for(timeout=5000)
    page.wait_for_function('() => document.querySelector("[data-pt-mapped=gpu0]").innerText.includes("pve2")', timeout=5000)
    assert 'Available on: pve1, pve2' in line.inner_text()
    assert not app.errors, app.errors


def test_runtime_the_pci_dialog_in_corporate(open_app):
    app = open_app(role='standalone', layout='corporate', clusters=[CLUSTER], resources=[VM], extra=_vm_extra(TOKEN))
    page = app.page
    _open_add_pci(app, layout='corporate')
    page.select_option('[data-pt-mapping-select="pci"]', 'gpu0')
    page.locator('[data-pt-mapping-detail="gpu0"]').wait_for(timeout=3000)
    # the corporate modal fades in; a shot taken at once caught an empty frame
    page.wait_for_timeout(400)
    _shot(app, 'pt_mapping_corporate')
    page.locator('[data-pt-add="pci"]').click()
    page.wait_for_timeout(600)
    assert app.server.bodies[f'{VM_URL}/passthrough/pci'][-1]['mapping'] == 'gpu0'
    assert not app.errors, app.errors


def test_runtime_a_standby_adds_no_device(open_app):
    app = open_app(role='standby', layout='modern', clusters=[CLUSTER], resources=[VM], extra=_vm_extra(MINTED))
    page = app.page
    _open_config(app, 'web01')
    _tab(app, 'Hardware').click()
    add = page.locator('button', has_text='Add PCI').last
    add.wait_for(timeout=5000)
    assert add.is_disabled()
    assert not [c for c in app.server.calls if c[0] != 'GET' and '/qemu/100/' in c[1]]
    assert not app.errors, app.errors


# --- the source --------------------------------------------------------------------------------

def test_every_new_string_is_in_all_nine_languages():
    import re
    tr = _read('web', 'src', 'translations.js')
    src = _read('web', 'src', 'vm_config.js')
    # every quoted key of the two features, wherever t() gets it from
    keys = set(re.findall(r"'((?:ctFeat|pveRoot|pt[A-Z])\w+)'", src))
    assert len(keys) >= 35, sorted(keys)
    for key in keys:
        assert len(re.findall(r'^\s*' + key + r':', tr, re.M)) == len(LANGS), key


def test_the_bundle_carries_both_features():
    bundle = _read('web', 'index.html')
    for needle in ('data-ct-features-apply', 'data-pt-mapping-select', '/passthrough/mappings?kind=', 'ptRawRootOnly'):
        assert needle in bundle, needle
