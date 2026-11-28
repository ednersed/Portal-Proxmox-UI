"""The views of Modern over every cluster, in the Cloud layout.

All Guests (one table of the guests of every cluster, with the search expressions and the bulk
actions), the replication overview (every job of every cluster and the cross-cluster ones, CSV
and PDF) and Multi-Cluster EVPN (#612) were reachable from the sidebar of Modern only. The
dashboard hands Cloud the same components (cloudActions.pages) and Cloud gives each a page: All
Guests under Compute, where a guest opens on the VMs page of its cluster; the overview under
Data protection; EVPN under Network once there are two clusters, as in Modern. All Guests holds
back its actions on a standby itself, and EVPN gets can(), which a standby limits (#625). LW
"""
from test_ha_ui import _read


def test_the_dashboard_hands_over_the_three_views():
    dash = _read('web', 'src', 'dashboard.js')
    start = dash.index('            const cloudActions = {')
    block = dash[start:dash.index('\n            );\n', dash.index('\n            return (\n', start))]
    pages = block[block.index('pages: {'):]
    pages = pages[:pages.index('\n                },')]
    assert 'onOpenGuest={(cluster, guest) => openGuest(cluster.id, guest)}' in pages
    assert 'onBulkMigrate={handleBulkMigrate}' in pages
    assert 'replication: () => <ReplicationOverviewTab clusters={clusters} authFetch={authFetch} addToast={addToast} t={t} />,' in pages
    assert "canAdminSettings={can('admin.settings')} canManage={can('sdn.manage') && can('admin.settings')}" in pages


def test_cloud_has_a_page_for_each():
    cloud = _read('web', 'src', 'cloud.js')
    nav = cloud[cloud.index('function CloudSideNav('):cloud.index('function CloudTopbar(')]
    assert nav.index("{ id: 'vms',") < nav.index("{ id: 'allguests', label: t('allGuestsTitle'), icon: 'List' }")
    assert "...(clusterCount >= 2 ? [{ id: 'evpn', label: t('mcevpnTitle'), icon: 'Globe' }] : [])," in nav
    assert nav.index("{ id: 'replication',") < nav.index("{ id: 'replicationoverview', label: t('cloudNavReplOverview')")
    shell = cloud[cloud.index('function CloudShell('):]
    assert 'clusterCount={safeClusters.length}' in shell
    case = shell[shell.index("case 'allguests':"):]
    case = case[:case.index('break;')]
    for marker in ("case 'replicationoverview':", "case 'evpn':", 'allguests: () => actions.pages.allGuests(bpNav.openGuest),',
                   'replicationoverview: actions.pages.replication, evpn: actions.pages.evpn', 'data-cloud-page={section}'):
        assert marker in case, marker
    tr = _read('web', 'src', 'translations.js')
    assert "cloudNavReplOverview: 'Replication overview'," in tr and "cloudNavReplOverview: 'Сводка репликации'," in tr
