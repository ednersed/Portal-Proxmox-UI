"""The favorites of the user in the Cloud layout.

The route behind them is tested in tests/test_favorites.py. Modern starred guests, hosts and
clusters from its sidebar and the global search dropdown; both went with Modern, and so did
the runtime tests that clicked the stars of that dropdown. Cloud has them now: a card on the
overview that opens and unstars them, the star in the head of a guest, and an entry in the
menus of a guest, a host and a cluster. These read the source and the bundle.

Two things the page got wrong next to the server, still held: a container row says 'ct',
which the server refuses, and a refused toggle said nothing at all.
LW
"""
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


@pytest.fixture(scope='module')
def dash():
    return _read('web', 'src', 'dashboard.js')


@pytest.fixture(scope='module')
def cloud():
    return _read('web', 'src', 'cloud.js')


def _arrow(src, name):
    start = src.index(f'const {name} = ')
    return src[start:src.index('\n            };', start)]


# -- the dashboard: the list and the toggle --------------------------------------------------

def test_a_container_row_is_a_vm_favorite(dash):
    toggle = _arrow(dash, 'toggleFavorite')
    normalized = toggle.index("if (type === 'ct') type = 'vm';")
    # before the list is read and before the body is built
    assert normalized < toggle.index("favorites[type + 's']") < toggle.index(
        "const body = { action: starred ? 'remove' : 'add', type, cluster_id: clusterId };")


def test_a_vm_star_compares_the_id_as_text(dash, cloud):
    """The server answers numbers, a list may hold text: both sides go by the text of the id."""
    assert "currentFavs.some(f => f.cluster_id === clusterId && String(f.vmid) === String(vmid))" in dash
    assert "String(f.vmid) === String(r && r.vmid)" in cloud
    assert 'f.vmid === vmid' not in dash


def test_only_a_node_favorite_sends_a_node(dash):
    toggle = _arrow(dash, 'toggleFavorite')
    assert "if (nodeName && type === 'node') body.node = nodeName;" in toggle
    assert 'if (nodeName) body.node' not in toggle


def test_a_refused_toggle_says_why(dash):
    toggle = _arrow(dash, 'toggleFavorite')
    assert "} else if (response) {" in toggle
    assert "addToast(await PegaProxApiErrors.message(response, t('actionFailed')), 'error');" in toggle


def test_they_load_with_the_user_and_reach_the_shell(dash):
    assert "useEffect(() => { if (user) loadFavorites(); }, [user]);" in dash
    # a standby lists them and stars nothing
    assert "favorites: { list: favorites, toggle: haReadOnly ? undefined : toggleFavorite }," in dash


# -- Cloud: the card, the star and the menus -------------------------------------------------

def test_the_shell_reads_the_stars_and_toggles_only_when_handed_the_toggle(cloud):
    shell = cloud[cloud.index('function CloudShell('):]
    assert "can: typeof toggle === 'function'," in shell
    assert "vm: (r) => toggle && toggle('vm', (r && r._clusterId) || cid, r.vmid, r.type === 'lxc' ? 'lxc' : 'qemu')," in shell
    assert "node: (n, c) => toggle && toggle('node', c || cid, null, null, n)," in shell
    assert "cluster: (c) => toggle && toggle('cluster', c)," in shell
    assert 'fav: favApi,' in shell


def test_the_overview_card_opens_and_unstars(cloud):
    shell = cloud[cloud.index('function CloudShell('):]
    card = shell[shell.index('const favCard = (() => {'):shell.index('})();', shell.index('const favCard = (() => {'))]
    # what this user may still see; a starred container is left out, as the shell shows VMs only
    assert "if (!c || f.type === 'lxc') return;" in card
    assert "bpNav.openGuest(row.fav.cluster_id, { vmid: Number(row.fav.vmid), type: 'qemu' });" in card
    assert "if (row.kind === 'node') { if (toCluster(row.fav.cluster_id)) selectSection('nodes'); return; }" in card
    assert 'favorites={favCard}' in shell
    fav = cloud[cloud.index('function CloudFavorites('):cloud.index('function CloudColumnPicker(')]
    assert 'data-cloud-favorites' in fav and 'data-fav-row={row.key}' in fav
    assert '{can && (' in fav and 'data-unstar={row.key}' in fav
    dash = cloud[cloud.index('function CloudDashboard('):]
    assert '{favorites && favorites.rows.length > 0 && <CloudFavorites {...favorites} t={t} />}' in dash


def test_a_guest_a_host_and_a_cluster_carry_the_star(cloud):
    items = cloud[cloud.index('function cloudVmActionItems('):]
    assert ("act.fav && act.fav.can && { label: act.fav.isVm(r) ? t('favRemove') : t('favAdd'), icon: 'Star', "
            "onClick: () => act.fav.vm(r) },") in items
    detail = cloud[cloud.index('function CloudInstanceDetail('):]
    assert '{act.fav && (act.fav.can || act.fav.isVm(r)) && (' in detail and 'data-cloud-fav-guest' in detail
    nodes = cloud[cloud.index('function cloudHostInfo('):]
    assert "act.fav && act.fav.can && { label: starred ? t('favRemove') : t('favAdd'), icon: 'Star', onClick: () => act.fav.node(name) }," in nodes
    clusters = cloud[cloud.index('function CloudClusters('):]
    assert "fav && fav.can && { label: fav.isCluster(c.id) ? t('favRemove') : t('favAdd'), icon: 'Star', onClick: () => fav.cluster(c.id) }," in clusters
    assert 'fav={favApi}' in cloud


def test_the_strings_and_the_style():
    tr = _read('web', 'src', 'translations.js')
    for key in ('favoritesGroup', 'favAdd', 'favRemove'):
        assert len(re.findall(rf"^ +{key}: '[^']+',$", tr, re.M)) == 2, key
    html = _read('web', 'index.html.original')
    assert '.cloud-fav-mark svg, .cloud-fav-btn.is-on svg { fill:#facc15; stroke:#facc15; color:#facc15; }' in html


def test_the_fallback_is_translated_everywhere():
    """t() hands back the key itself on a miss; the fallback has to exist in every language."""
    tr = _read('web', 'src', 'translations.js')
    assert len(re.findall(r"^ +actionFailed: '[^']+',$", tr, re.M)) == 2


def test_no_em_dash_in_the_new_lines(dash, cloud):
    assert '—' not in _arrow(dash, 'toggleFavorite')
    assert '—' not in cloud[cloud.index('function CloudFavorites('):cloud.index('function CloudColumnPicker(')]


def test_the_bundle_was_rebuilt():
    """web/index.html is generated from web/src; a source-only change ships nothing."""
    bundle = _read('web', 'index.html')
    for needle in ("if(type==='ct')type='vm';", "if(nodeName&&type==='node')body.node=nodeName;",
                   "addToast(await PegaProxApiErrors.message(response,t('actionFailed')),'error');",
                   'data-cloud-favorites', 'data-cloud-fav-guest'):
        assert needle in bundle, needle
