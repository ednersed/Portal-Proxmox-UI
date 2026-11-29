"""Node interface comments in the network tab of the Cloud host dialog, using fixture API responses (#1162)."""

import pytest

from cloud_views import open_host
from test_ha_ui import CLUSTER, NODE_METRICS, NODE_PATH, NODE_READS, VM, _App, _FakeServer, browser

expect = pytest.importorskip('playwright.sync_api').expect


NETWORK = NODE_PATH + '/network'
COMMENT = 'Management <uplink> & storage; ' + 'rack 12 / migration fabric ' * 20
INTERFACES = [
    {'iface': 'vmbr0', 'type': 'bridge', 'cidr': '192.0.2.10/24', 'comments': COMMENT},
    {'iface': 'bond0', 'type': 'bond', 'comments': 'Storage fabric'},
    {'iface': 'eno1', 'type': 'eth', 'comments': ''},
    {'iface': 'vmbr0.316', 'type': 'vlan'},
]


@pytest.fixture
def network_app(browser):
    apps = []

    def open_app(role='active', interfaces=None):
        extra = dict(NODE_READS)
        extra[('GET', NETWORK)] = (200, INTERFACES if interfaces is None else interfaces)
        for method, path in [('PUT', NETWORK + '/vmbr0'), ('POST', NETWORK),
                             ('PUT', NETWORK), ('DELETE', NETWORK)]:
            extra[(method, path)] = (200, {'message': 'ok'})
        app = _App(browser, _FakeServer(role=role, layout='cloud', clusters=[CLUSTER],
                                       resources=[VM], metrics=NODE_METRICS, extra=extra))
        apps.append(app)
        page = app.page
        # the Network tab of the host dialog of pve1 (Manage host on its Cloud card)
        open_host(page, 'pve1', 'Network')
        return app

    yield open_app
    for app in apps:
        app.ctx.close()


def _field(page, label):
    return page.locator('label').filter(has_text=label).locator('..').locator('input[type="text"]')


def test_comment_survives_address_edit_apply_revert_and_can_be_changed(network_app):
    app = network_app()
    page = app.page
    # the comment of an interface shows with it
    expect(page.get_by_text('Storage fabric', exact=True).first).to_be_visible()
    edit = page.get_by_title('Edit', exact=True).first
    edit.click()
    expect(_field(page, 'Comment')).to_have_value(COMMENT)
    _field(page, 'IPv4/CIDR').fill('192.0.2.20/24')
    with page.expect_response(lambda r: r.request.method == 'GET' and r.url.endswith(NETWORK)):
        with page.expect_request(lambda r: r.method == 'PUT' and r.url.endswith(NETWORK + '/vmbr0')) as request:
            page.get_by_role('button', name='Save', exact=True).click()
    assert request.value.post_data_json['comments'] == COMMENT
    assert request.value.post_data_json['cidr'] == '192.0.2.20/24'
    # The existing Modern refresh keeps the editor open after saving.
    page.get_by_role('button', name='Cancel', exact=True).click()

    for name, method in [('Apply Configuration', 'PUT'),
                         ('Revert', 'DELETE')]:
        page.once('dialog', lambda dialog: dialog.accept())
        with page.expect_request(lambda r: r.method == method and r.url.endswith(NETWORK)):
            page.get_by_role('button', name=name, exact=True).click()
        # The refreshed fixture config still reaches the editor, without a comment rewrite.
        edit.click()
        expect(_field(page, 'Comment')).to_have_value(COMMENT)
        page.get_by_role('button', name='Cancel', exact=True).click()

    for comment in ['Management uplink', '']:
        edit.click()
        _field(page, 'Comment').fill(comment)
        with page.expect_response(lambda r: r.request.method == 'GET' and r.url.endswith(NETWORK)):
            with page.expect_request(lambda r: r.method == 'PUT' and r.url.endswith(NETWORK + '/vmbr0')) as request:
                page.get_by_role('button', name='Save', exact=True).click()
        assert request.value.post_data_json['comments'] == comment
        page.get_by_role('button', name='Cancel', exact=True).click()

    page.get_by_role('button', name='Create', exact=True).first.click()
    page.get_by_role('button', name='Linux Bridge', exact=True).click()
    _field(page, 'Name').fill('vmbr9')
    _field(page, 'Comment').fill('New storage bridge')
    with page.expect_request(lambda r: r.method == 'POST' and r.url.endswith(NETWORK)) as request:
        page.get_by_role('button', name='Create', exact=True).last.click()
    assert request.value.post_data_json['iface'] == 'vmbr9'
    assert request.value.post_data_json['comments'] == 'New storage bridge'
    assert not [e for e in app.errors if 'pageerror' in e], app.errors
