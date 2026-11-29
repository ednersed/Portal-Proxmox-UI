"""A datacenter status that Proxmox did not give is not an empty standalone node.

GET /api/clusters/<id>/datacenter/status reads /cluster/status and /cluster/resources. When
one of them came back with anything but 200 (a 401 after the ticket ran out, a 403 for a
token without Sys.Audit, a 500 from pmxcfs), its list was taken as empty and the route
answered 200 with zero nodes, zero guests, 0 % everywhere and standalone: true. The All
Clusters overview, the cluster group view, the cluster cards and the Datacenter summary all
showed that as the real state of the cluster, with a fresh "updated" time. A read that failed
answers 502 now, and every poller keeps what it had. The Datacenter summary, which kept
whatever it had shown last (another cluster's figures after a switch), says the status was
not read.

A status list with several nodes and no cluster entry is incomplete too, and the 502 carries
what Proxmox answered (upstream_status, code UPSTREAM_AUTH for its 401/403). On the overviews a
cluster that was never read shows no figures and no health and stays out of the averages, its
card on the Clusters page guesses no quorum, and a 502 that names the unread reads does not
back the poll off.

The runtime tests feed what this route answers into the built bundle (headless Chromium,
the fake server of tests/test_ha_ui.py) and skip where Playwright is not installed.
"""
import os
import types

import pytest

from cloud_views import _cloud_nav
from test_ha_ui import CLUSTER, SSE_TOKEN, VM, _App, _FakeServer, browser  # noqa: F401

CID = 'c1'
SHOTS = os.environ.get('PEGAPROX_SHOTS', '')
GiB = 1024 ** 3
# the node rows of /metrics the runtime tests draw with
_M = {'status': 'online', 'cpu_percent': 5.0, 'mem_percent': 20.0, 'disk_percent': 10.0, 'score': 42.0,
      'uptime': 86400, 'loadavg': [0.1, 0.2, 0.3], 'netin': 0, 'netout': 0, 'mem_used': 8 * GiB,
      'mem_total': 32 * GiB, 'disk_used': 10 * GiB, 'disk_total': 100 * GiB, 'pveversion': 'pve-manager/9.0.3',
      'kversion': 'Linux 6.14.8-2-pve', 'cpuinfo': {'cpus': 8, 'cores': 4, 'sockets': 1},
      'maintenance_mode': False, 'is_updating': False}
NODE_ROWS = {'pve1': dict(_M), 'pve2': dict(_M)}

NODES = [{'id': f'node/{n}', 'type': 'node', 'node': n, 'status': 'online',
          'maxcpu': 8, 'cpu': 0.25, 'maxmem': 64 * GiB, 'mem': 16 * GiB} for n in ('pve1', 'pve2')]
GUESTS = [{'id': 'qemu/100', 'type': 'qemu', 'vmid': 100, 'node': 'pve1', 'status': 'running'},
          {'id': 'qemu/101', 'type': 'qemu', 'vmid': 101, 'node': 'pve2', 'status': 'stopped'},
          {'id': 'lxc/200', 'type': 'lxc', 'vmid': 200, 'node': 'pve1', 'status': 'running'}]
STORAGE = [{'id': 'storage/pve1/local-lvm', 'type': 'storage', 'node': 'pve1', 'storage': 'local-lvm',
            'status': 'available', 'plugintype': 'lvmthin', 'shared': 0, 'content': 'images,rootdir',
            'disk': 50 * GiB, 'maxdisk': 200 * GiB}]
CLUSTER_STATUS = [{'type': 'cluster', 'name': 'Testi', 'quorate': 1, 'version': 4},
                  {'type': 'node', 'name': 'pve1', 'online': 1},
                  {'type': 'node', 'name': 'pve2', 'online': 1}]
RESOURCES = NODES + GUESTS + STORAGE


class _Resp:
    def __init__(self, code, data):
        self.status_code, self._data = code, data

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


class _Session:
    def __init__(self, answers):
        self.answers = answers

    def get(self, url, timeout=None, **kw):
        answer = self.answers[url.split('/api2/json', 1)[1]]
        if isinstance(answer, Exception):
            raise answer
        return answer


class _Pve:
    host, api_port, cluster_type = 'pve.example', 8006, 'proxmox'
    is_connected = True

    def __init__(self, status=None, resources=None):
        self.config = types.SimpleNamespace(name='Testi')
        self.answers = {
            '/cluster/status': status if status is not None else _Resp(200, {'data': CLUSTER_STATUS}),
            '/cluster/resources': resources if resources is not None else _Resp(200, {'data': RESOURCES}),
        }
        self.cold, self.reconnects = [], 0

    def _create_session(self):
        return _Session(self.answers)

    def _mark_host_failure(self, host):
        self.cold.append(host)

    def connect_to_proxmox(self):
        self.reconnects += 1


def _get(api, seed, manager, cid=CID):
    api.set_manager(cid, manager)
    return api.as_user(seed.user('root', role='admin')).get(f'/api/clusters/{cid}/datacenter/status')


def _refused(code, message=None):
    return _Resp(code, {'data': None, 'message': message or f'error {code}'})


def test_a_normal_answer_is_read_as_it_was_given(api, seed):
    pve = _Pve()
    r = _get(api, seed, pve)
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body['cluster'] == {'name': 'Testi', 'quorate': True, 'standalone': False, 'version': 4}
    assert body['nodes'] == {'online': 2, 'offline': 0, 'total': 2}
    assert body['guests']['vms'] == {'running': 1, 'stopped': 1, 'total': 2}
    assert body['guests']['containers'] == {'running': 1, 'stopped': 0, 'total': 1}
    assert body['resources']['cpu'] == {'total': 16, 'used': 4.0, 'percent': 25.0}
    assert body['resources']['storage']['total'] == 200 * GiB
    assert pve.cold == [] and pve.reconnects == 0


@pytest.mark.parametrize('code', [401, 403, 500, 596])
def test_a_cluster_status_proxmox_refused_is_no_standalone_node(api, seed, code):
    pve = _Pve(status=_refused(code))
    r = _get(api, seed, pve)
    body = r.get_json()
    assert r.status_code == 502, body
    assert 'cluster/status' in body['error'] and str(code) in body['error']
    # nothing of the answer can be taken for the cluster: no zeros, no standalone
    assert 'cluster' not in body and 'nodes' not in body and 'guests' not in body
    assert body['unread'] == ['cluster/status']


@pytest.mark.parametrize('code', [401, 403, 500])
def test_cluster_resources_proxmox_refused_are_no_empty_cluster(api, seed, code):
    pve = _Pve(resources=_refused(code))
    r = _get(api, seed, pve)
    body = r.get_json()
    assert r.status_code == 502, body
    assert 'cluster/resources' in body['error'] and str(code) in body['error']
    assert 'guests' not in body and 'resources' not in body and 'nodes' not in body
    assert body['unread'] == ['cluster/resources']


def test_both_reads_refused_name_both(api, seed):
    r = _get(api, seed, _Pve(status=_refused(500), resources=_refused(403)))
    body = r.get_json()
    assert r.status_code == 502, body
    assert body['unread'] == ['cluster/status', 'cluster/resources']
    assert '500' in body['error'] and '403' in body['error']


def test_a_status_list_without_any_node_is_not_read_as_standalone(api, seed):
    # a 200 whose list names no node at all is no answer about this cluster either
    for data in ({'data': []}, {'data': None}, {}):
        r = _get(api, seed, _Pve(status=_Resp(200, data)))
        body = r.get_json()
        assert r.status_code == 502, (data, body)
        assert 'cluster' not in body and body['unread'] == ['cluster/status']


def test_several_nodes_without_a_cluster_entry_are_no_standalone_node(api, seed):
    # rolling_runs.quorum_facts reads the same list as status_incomplete: the entry that
    # carries the name and the quorum is missing, so there is nothing to say about either
    nodes_only = [s for s in CLUSTER_STATUS if s['type'] == 'node']
    r = _get(api, seed, _Pve(status=_Resp(200, {'data': nodes_only})))
    body = r.get_json()
    assert r.status_code == 502, body
    assert body['unread'] == ['cluster/status']
    assert 'cluster/status (several nodes but no cluster entry)' in body['error']
    assert 'cluster' not in body and 'nodes' not in body and 'guests' not in body


@pytest.mark.parametrize('status, resources, upstream, code', [
    (_refused(401), None, 401, 'UPSTREAM_AUTH'),
    (_refused(403), None, 403, 'UPSTREAM_AUTH'),
    (_refused(500), None, 500, None),
    (None, _refused(596), 596, None),
    (None, _refused(401), 401, 'UPSTREAM_AUTH'),
    # the refused credentials are what the admin has to fix, whichever read they came with
    (_refused(500), _refused(403), 403, 'UPSTREAM_AUTH'),
    (_Resp(200, {'data': []}), _refused(500), 500, None),
    # Proxmox answered, with a list that said too little
    (_Resp(200, {'data': []}), None, 200, None),
])
def test_the_502_says_what_proxmox_answered(api, seed, status, resources, upstream, code):
    r = _get(api, seed, _Pve(status=status, resources=resources))
    body = r.get_json()
    # still a 502 for every one of them: a Proxmox 401 is no lost PegaProx session (#1142)
    assert r.status_code == 502, body
    assert body['upstream_status'] == upstream, body
    assert body.get('code') == code, body
    assert body['error'].startswith('Proxmox did not answer ')


def test_a_sub_read_that_raises_is_unreachable_and_rolls_over_to_another_host(api, seed):
    import requests
    for which in ('status', 'resources'):
        pve = _Pve(**{which: requests.exceptions.ConnectionError('refused')})
        r = _get(api, seed, pve)
        body = r.get_json()
        assert r.status_code == 503 and body['offline'] is True, body
        assert 'cluster' not in body and 'nodes' not in body
        assert pve.cold == ['pve.example'] and pve.reconnects == 1


def test_an_answer_that_is_no_json_is_an_error_not_a_cluster(api, seed):
    r = _get(api, seed, _Pve(resources=_Resp(200, ValueError('Expecting value'))))
    assert r.status_code == 500
    assert 'cluster' not in r.get_json()


def test_a_real_standalone_node_is_still_standalone(api, seed):
    status = [{'type': 'node', 'name': 'pve-solo', 'online': 1, 'local': 1}]
    resources = [dict(NODES[0], id='node/pve-solo', node='pve-solo')] + [GUESTS[0]] + STORAGE
    r = _get(api, seed, _Pve(status=_Resp(200, {'data': status}), resources=_Resp(200, {'data': resources})))
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body['cluster'] == {'name': 'pve-solo', 'quorate': None, 'standalone': True, 'version': 0}
    assert body['nodes'] == {'online': 1, 'offline': 0, 'total': 1}
    assert body['guests']['vms'] == {'running': 1, 'stopped': 0, 'total': 1}


def test_a_cluster_with_an_offline_node_counts_it(api, seed):
    status = CLUSTER_STATUS[:2] + [{'type': 'node', 'name': 'pve2', 'online': 0}]
    r = _get(api, seed, _Pve(status=_Resp(200, {'data': status})))
    assert r.status_code == 200
    assert r.get_json()['nodes'] == {'online': 1, 'offline': 1, 'total': 2}
    assert r.get_json()['cluster']['standalone'] is False


# --- runtime: what the pages make of the answer -------------------------------------------------

BRANCH = dict(CLUSTER, id='c2', name='Branch', display_name='Branch', host='10.0.0.2')
NOT_READ = 'The cluster status could not be read. No figures are shown until a read succeeds.'
NOT_READ_RU = 'Не удалось прочитать состояние кластера. Показатели не отображаются, пока чтение не пройдёт успешно.'


def _dc(cid):
    return ('GET', f'/api/clusters/{cid}/datacenter/status')


@pytest.fixture
def answers(api, seed):
    """What the route answers for a cluster PVE gave its status and for one it refused it to."""
    def _one(pve, cid):
        r = _get(api, seed, pve, cid)
        return r.status_code, r.get_json()
    ok = _one(_Pve(), 'c1')
    refused = _one(_Pve(status=_refused(403)), 'c2')
    assert ok[0] == 200, ok
    return {'ok': ok, 'refused': refused}


@pytest.fixture
def open_app(browser):
    apps = []

    def _open(status, clusters=(CLUSTER,), clock=False, also=None, **kw):
        extra = dict(SSE_TOKEN)
        extra.update(also or {})
        extra.update({_dc(cid): answer for cid, answer in status.items()})
        app = _App(browser, _FakeServer(role='standalone', clusters=list(clusters), resources=[VM],
                                        extra=extra, **kw), clock=clock)
        apps.append(app)
        return app
    yield _open
    for app in apps:
        app.ctx.close()


def _shot(page, name):
    if SHOTS:
        os.makedirs(SHOTS, exist_ok=True)
        page.screenshot(path=os.path.join(SHOTS, name), full_page=False)


def _summary(app):
    # the Datacenter page of the selected cluster opens on its summary
    page = app.page
    _cloud_nav(page, 'Datacenter')
    page.locator('[data-cloud-datacenter]').wait_for(timeout=8000)
    page.wait_for_function('() => !document.body.innerText.includes("Loading datacenter data")', timeout=10000)
    page.wait_for_timeout(300)
    return page


def _calls(app, cid):
    return [c for c in app.server.calls if c == _dc(cid)]


def test_runtime_the_datacenter_summary_shows_a_read_status(open_app, answers):
    app = open_app({'c1': answers['ok']})
    page = _summary(app)
    page.get_by_text('Testi | Quorate: Yes').first.wait_for(timeout=5000)
    assert page.get_by_text(NOT_READ).count() == 0
    _shot(page, 'dc_summary_ok.png')
    assert not app.errors, app.errors


def test_runtime_the_datacenter_summary_says_a_status_was_not_read(open_app, answers):
    app = open_app({'c1': answers['refused']})
    page = _summary(app)
    page.get_by_text(NOT_READ).first.wait_for(timeout=5000)
    text = page.locator('body').inner_text()
    assert 'Proxmox did not answer cluster/status (HTTP 403)' in text
    assert 'Standalone Node' not in text and 'Quorate:' not in text
    _shot(page, 'dc_summary_refused.png')
    assert _calls(app, 'c1') and not app.errors, app.errors


def test_runtime_the_datacenter_summary_says_so_in_russian(open_app, answers):
    app = open_app({'c1': answers['refused']}, language='ru')
    page = app.page
    _cloud_nav(page, 'Датацентр')
    page.locator('[data-cloud-datacenter]').wait_for(timeout=8000)
    page.get_by_text(NOT_READ_RU).first.wait_for(timeout=10000)
    assert NOT_READ not in page.locator('body').inner_text()
    assert not app.errors, app.errors


def test_runtime_a_switch_to_a_cluster_whose_status_failed_shows_none_of_the_last_one(open_app, answers):
    app = open_app({'c1': answers['ok'], 'c2': answers['refused']}, clusters=(CLUSTER, BRANCH))
    page = _summary(app)
    page.get_by_text('Testi | Quorate: Yes').first.wait_for(timeout=5000)
    before = len(_calls(app, 'c2'))
    page.locator('select.cloud-cluster-select').select_option('c2')
    page.wait_for_function(f'() => document.body.innerText.includes({NOT_READ!r})', timeout=10000)
    assert len(_calls(app, 'c2')) > before
    text = page.locator('body').inner_text()
    assert 'Testi | Quorate: Yes' not in text and 'Standalone Node' not in text
    _shot(page, 'dc_summary_switched.png')
    assert not app.errors, app.errors


# a cluster on the Clusters page: its card with the hosts it counts and its chips
CARD_JS = '''(name) => {
    const card = Array.from(document.querySelectorAll('.cloud-cluster-card'))
        .find(c => c.querySelector('.cloud-cluster-name').textContent.trim() === name);
    if (!card) return null;
    return {hosts: card.querySelector('.cloud-cluster-stat-num').textContent.trim(), text: card.innerText};
}'''


def _card(page, name='Testi'):
    return page.evaluate(CARD_JS, name)


def _clusters_page(app):
    page = app.page
    _cloud_nav(page, 'Clusters')
    page.locator('.cloud-cluster-card').first.wait_for(timeout=8000)
    return page


def test_runtime_a_failed_poll_keeps_the_last_reading_on_the_clusters_page(open_app, answers):
    app = open_app({'c1': answers['ok']}, clock=True)
    page = _clusters_page(app)
    page.wait_for_function(f'() => {{ const c = ({CARD_JS})("Testi"); return c && c.hosts === "2/2"; }}',
                           timeout=10000)
    # the next poll finds the status refused
    app.server.extra[_dc('c1')] = answers['refused']
    before = len(_calls(app, 'c1'))
    page.clock.run_for(31000)
    deadline = 40
    while len(_calls(app, 'c1')) == before and deadline:
        page.wait_for_timeout(250)
        deadline -= 1
    assert len(_calls(app, 'c1')) > before, 'no second status poll'
    page.wait_for_timeout(500)
    card = _card(page)
    assert card['hosts'] == '2/2' and 'Quorate' in card['text'], card
    assert 'Standalone' not in page.locator('body').inner_text()
    _shot(page, 'clusters_after_failed_poll.png')
    assert not app.errors, app.errors


def test_runtime_a_status_never_read_is_nowhere_a_standalone_node(open_app, answers):
    app = open_app({'c1': answers['refused']}, metrics=NODE_ROWS)
    page = app.page
    deadline = 40
    while not _calls(app, 'c1') and deadline:
        page.wait_for_timeout(250)
        deadline -= 1
    assert _calls(app, 'c1'), 'the overview did not poll the status'
    _clusters_page(app)
    page.wait_for_timeout(300)
    card = _card(page)
    # nothing was read: no hosts, no quorum guessed, no standalone
    assert card['hosts'] == '\u2014', card
    for chip in ('Standalone', 'Quorate', 'No quorum'):
        assert chip not in card['text'], card['text']
    assert 'Standalone' not in page.locator('body').inner_text()
    _shot(page, 'never_read.png')
    assert not app.errors, app.errors


def test_runtime_a_read_status_reaches_the_cluster_card(open_app, answers):
    app = open_app({'c1': answers['ok']})
    page = _clusters_page(app)
    page.wait_for_function(f'() => {{ const c = ({CARD_JS})("Testi"); '
                           'return c && c.hosts === "2/2" && c.text.includes("Quorate"); }', timeout=10000)
    assert 'Standalone' not in _card(page)['text']
    assert not app.errors, app.errors


def test_runtime_a_read_status_without_quorate_claims_no_quorum_either_way(open_app, answers):
    # an answer with quorate None was read, it just says nothing about the quorum: the card
    # shows its figures and neither chip
    code, body = answers['ok']
    body = dict(body, cluster={'name': 'Testi', 'quorate': None, 'standalone': False, 'version': 0})
    app = open_app({'c1': (code, body)}, metrics=NODE_ROWS)
    page = _clusters_page(app)
    page.wait_for_function(f'() => {{ const c = ({CARD_JS})("Testi"); return c && c.hosts === "2/2"; }}',
                           timeout=10000)
    text = _card(page)['text']
    assert 'Quorate' not in text and 'No quorum' not in text and 'Standalone' not in text, text
    assert not app.errors, app.errors


GROUPS = [{'id': 'g1', 'name': 'Production', 'color': '#E86F2D', 'sort_order': 0, 'collapsed': 0}]

# the CPU and RAM averages over the clusters: the gauges over the cards of the overview
AVERAGES_JS = '''() => {
    const out = {};
    for (const lbl of document.querySelectorAll('div.text-sm.font-bold.text-white')) {
        const sub = lbl.nextElementSibling;
        if (!sub || sub.textContent.trim() !== 'Average') continue;
        const v = lbl.closest('.rounded-xl') && lbl.closest('.rounded-xl').querySelector('span.text-xs.font-bold');
        if (v) out[lbl.textContent.trim()] = v.textContent.trim();
    }
    return out;
}'''

# a cluster on the All clusters page: its card
ENTRY_JS = '''(name) => {
    const card = Array.from(document.querySelectorAll('[data-cloud-page="allclusters"] h3'))
        .filter(x => x.textContent.trim() === name).map(x => x.closest('.group'))
        .find(c => c && c.innerText.includes('Updated:'));
    return card ? {text: card.innerText, figures: !!card.querySelector('.grid-cols-5')} : null;
}'''


@pytest.mark.parametrize('view', ['all', 'group'])
def test_runtime_a_cluster_never_read_has_no_figures_and_no_share_in_the_averages(open_app, answers, view):
    clusters = (dict(CLUSTER, group_id='g1'), dict(BRANCH, group_id='g1'))
    app = open_app({'c1': answers['ok'], 'c2': answers['refused']}, clusters=clusters,
                   also={('GET', '/api/cluster-groups'): (200, GROUPS)})
    page = app.page
    _cloud_nav(page, 'All clusters')
    page.locator('[data-cloud-page="allclusters"]').wait_for(timeout=8000)
    if view == 'group':
        page.locator('[data-cloud-group-pick] button', has_text='Production').first.click()
    page.wait_for_function(f'() => {{ const e = ({ENTRY_JS})("Testi"); '
                           'return e && e.text.includes("2/2"); }', timeout=10000)
    assert _calls(app, 'c2'), 'the overview did not poll the refused cluster'
    page.wait_for_timeout(300)
    branch = page.evaluate(ENTRY_JS, 'Branch')
    assert branch and not branch['figures'], branch
    assert 'No data available' in branch['text'], branch['text']
    # no 0/0, no 0 %, no green 100 % health
    assert '%' not in branch['text'] and '0/0' not in branch['text'], branch['text']
    testi = page.evaluate(ENTRY_JS, 'Testi')
    assert testi['figures'] and '25%' in testi['text'], testi
    # the average is the one cluster that was read (25 %), not half of it
    averages = page.evaluate(AVERAGES_JS)
    assert averages.get('CPU') == '25%' and averages.get('RAM') == '25%', averages
    _shot(page, f'never_read_{view}.png')
    assert not app.errors, app.errors


@pytest.mark.parametrize('kind', ['unread', 'other'])
def test_runtime_a_read_proxmox_refused_does_not_back_the_poll_off(open_app, answers, kind):
    # a 502 that names the unread reads came straight back; any other 502 still backs off
    failed = answers['refused'] if kind == 'unread' else (502, {'error': 'Bad gateway'})
    app = open_app({'c1': failed}, clock=True)
    page = app.page
    listing, guests = ('GET', '/api/clusters'), ('GET', '/api/clusters/c1/resources')
    deadline = 40
    while not _calls(app, 'c1') and deadline:
        page.wait_for_timeout(250)
        deadline -= 1
    page.wait_for_timeout(700)
    polls, reads = len(_calls(app, 'c1')), app.server.calls.count(guests)
    rounds = 6
    for _ in range(rounds):
        before = app.server.calls.count(listing)
        page.clock.run_for(31000)
        deadline = 40
        while app.server.calls.count(listing) == before and deadline:
            page.wait_for_timeout(250)
            deadline -= 1
        assert app.server.calls.count(listing) > before, 'no poll round'
        page.wait_for_timeout(700)
    polled = len(_calls(app, 'c1')) - polls
    if kind == 'unread':
        assert polled == rounds, polled
        # and its guests were read every round, so Top Guests never drops them (Cloud reads
        # the guests of the selected cluster on its own poll too, so at least once a round)
        assert app.server.calls.count(guests) - reads >= rounds
    else:
        assert polled < rounds, polled
    assert not app.errors, app.errors
