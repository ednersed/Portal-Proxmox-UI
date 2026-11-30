"""The host menu of Modern, in the Cloud layout.

The node cards of Modern had a guests menu (start, stop or migrate all the guests of a host,
each as the user may) and, for a host in maintenance, moving it to another cluster or removing
it from its cluster. The Hosts page of Cloud had none of these. The dashboard draws the dialogs
through renderHostDialogs, which both layouts call, and hands Cloud the openers
(cloudActions.hostAdmin): the guest actions as can() allows them, move and remove for admins.
A standby gets none of them (#625). LW
"""
from test_ha_ui import _read


def _shell_block(dash):
    """From the bundle handed to the Cloud shell to the end of the return that mounts it."""
    start = dash.index('            const cloudActions = {')
    return dash[start:dash.index('\n            );\n', dash.index('\n            return (\n', start))]


def test_the_dialogs_are_drawn_by_one_helper():
    dash = _read('web', 'src', 'dashboard.js')
    cloud_at = dash.index('            const cloudActions = {')
    helper = dash.index('const renderHostDialogs = () => (')
    assert helper < cloud_at
    for marker in ('<RemoveNodeConfirmModal', '<MoveNodeModal', '<NodeGuestsModal'):
        assert dash.count(marker) == 1 and helper < dash.index(marker) < cloud_at, marker
    block = _shell_block(dash)
    assert '{renderHostDialogs()}' in block


def test_the_openers_go_with_their_gates_and_not_to_a_standby():
    dash = _read('web', 'src', 'dashboard.js')
    start = dash.index('            const cloudActions = {')
    block = dash[start:dash.index('\n            );\n', dash.index('\n            return (\n', start))]
    host = block[block.index('hostAdmin: {'):]
    host = host[:host.index('\n                },')]
    assert ".filter(([, perm]) => can(perm)).map(([a]) => a)," in host
    assert 'move: isAdmin ? (node) => { setNodeToMoveDash(node); setShowMoveNodeDash(true); } : undefined,' in host
    assert 'remove: isAdmin ? (node) => { setNodeToRemoveDash({ name: node }); setShowRemoveNodeDash(true); } : undefined,' in host
    readonly = block[block.index('if (haReadOnly) {'):]
    assert "'hostAdmin']" in readonly[:readonly.index('.forEach')]


def test_the_hosts_page_offers_them():
    cloud = _read('web', 'src', 'cloud.js')
    info = cloud[cloud.index('function cloudHostInfo('):cloud.index('function CloudNodes(')]
    assert '...(maint && host && host.move ? [{ divider: true },' in info
    assert "onClick: () => host.guests(name, a)," in info
    page = cloud[cloud.index('function CloudNodes('):cloud.index('function CloudHostDetail(')]
    assert 'function CloudNodes({ metrics, act, isAdmin, host, onOpen, t }) {' in page
    assert "const rows = names.map(name => ({ name, ...cloudHostInfo(name, map[name], act, isAdmin, host, t) }));" in page
    assert '{r.menu.length > 0 && <CloudActionMenu items={r.menu} />}' in page
    assert '{menu.length > 0 && <span onClick={(e) => e.stopPropagation()}><CloudActionMenu items={menu} /></span>}' in page
    assert '<CloudNodes metrics={clusterMetrics} act={act} isAdmin={isAdmin} host={actions?.hostAdmin} onOpen={setDetailNode} t={T} />' in cloud
