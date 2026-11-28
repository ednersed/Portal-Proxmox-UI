"""The world map and the resource diagram of Modern, in the Cloud layout.

Modern had a world map of the clusters (each location set there) and a diagram of the hosts
and guests of a cluster with its PBS servers and an export (#142). Cloud had neither. The
dashboard hands Cloud the same components (cloudActions.pages.worldMap and resourceMap): the
map is a page under Infrastructure, where a cluster picked on it opens on the overview, and the
diagram of the selected cluster a page under Network, next to the network topology. LW
"""
from test_ha_ui import _read


def test_the_dashboard_hands_over_both():
    dash = _read('web', 'src', 'dashboard.js')
    start = dash.index('            const cloudActions = {')
    pages = dash[start:]
    pages = pages[pages.index('pages: {'):]
    pages = pages[:pages.index('\n                },')]
    assert '<WorldMapView clusters={allClusters} fetchClusters={fetchClusters}' in pages
    assert 'resourceMap: () => selectedCluster ? (' in pages and '<TopologyView' in pages
    assert 'pbsServers={pbsServers}' in pages


def test_cloud_has_a_page_for_each():
    cloud = _read('web', 'src', 'cloud.js')
    nav = cloud[cloud.index('function CloudSideNav('):cloud.index('function CloudTopbar(')]
    assert nav.index("{ id: 'datacenter',") < nav.index("{ id: 'worldmap', label: t('worldMap'), icon: 'Globe' }") < nav.index("{ id: 'nodes',")
    assert nav.index("{ id: 'topology',") < nav.index("{ id: 'resourcemap', label: t('cloudNavResourceMap'), icon: 'Layers' }")
    shell = cloud[cloud.index('function CloudShell('):]
    assert "worldmap: () => actions.pages.worldMap((c) => { setSelectedCluster(c); selectSection('overview'); })," in shell
    assert 'resourcemap: actions.pages.resourceMap }[section];' in shell
    tr = _read('web', 'src', 'translations.js')
    assert "cloudNavResourceMap: 'Resource map'," in tr and "cloudNavResourceMap: 'Схема ресурсов'," in tr
