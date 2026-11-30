"""The timeline in the UI: a tab of the cluster, a tab of the node, a tab or section of the guest.

One list from GET /api/timeline, newest first, filtered by kind, severity and time range on
the server, a page at a time, worded in the reader's language from what the server stored.
What happened shortly before an alert, a failed task, a node going offline or a failed
backup opens under it and says it is correlation, not cause. A page of the Cloud layout, a tab of the host dialog and of the guest in Cloud
(Modern's cluster tab and guest panel went with Modern); a standby shows it as well (it only
reads), and says so when the leader that keeps the rows does not answer.
Runtime tests drive the built bundle in headless Chromium against the fake server of
tests/test_ha_ui.py; they skip where Playwright is not installed.
LW Oct 2026
"""
import calendar
import os
import re
import time
from urllib.parse import parse_qs, urlparse

import pytest

from cloud_views import _cloud_nav, _exact, open_host
from test_ha_ui import (CLUSTER, LANGS, NODE_METRICS, SSE_TOKEN, VM, _App, _FakeServer, _blocks,  # noqa: F401
                        _classes, browser)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROUTE = '/api/timeline'

KEYS = ['tlTab', 'tlTitle', 'tlDesc', 'tlDescNode', 'tlDescGuest', 'tlFilterRange', 'tlFilterKind',
        'tlFilterSeverity', 'tlAllKinds', 'tlAllSeverities', 'tlRange1h', 'tlRange24h', 'tlRange7d', 'tlRange30d',
        'tlKindAudit', 'tlKindAlert', 'tlKindMigration', 'tlKindBalancer', 'tlKindTask', 'tlKindBackup',
        'tlKindBackupVerify', 'tlKindNode', 'tlKindRollingUpdate', 'tlSevCritical', 'tlSevWarning', 'tlSevInfo',
        'tlNone', 'tlNoMatch',
        'tlLoadMore', 'tlLoadError', 'tlHidden', 'tlOpenView', 'tlShortlyBefore', 'tlShortlyBeforeNote',
        'tlMinBefore', 'tlSecBefore', 'tlNodeOffline', 'tlNodeOnline', 'tlNodeUnknown', 'tlNodeMaintenance',
        'tlNodeMaintenanceEnd', 'tlNodeNoQuorum', 'tlNodeQuorate', 'tlInMaintenance', 'tlAlertFired',
        'tlAlertResolved', 'tlMigrated', 'tlBalancerMoved', 'tlBalancerDryRun', 'tlMigrationFailed',
        'tlVerifyPassed', 'tlVerifyFailed', 'tlVerifyRunning', 'tlRollingStarted', 'tlRollingEnded']


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


def _component():
    src = _read('web', 'src', 'dashboard.js')
    start = src.index('// LW Oct 2026 - the flight recorder: what happened on a cluster')
    return src[start:src.index('// NS May 2026', start)]


def _between(src, start, end):
    at = src.index(start)
    return src[at:src.index(end, at)]


def _mounts():
    nodes = _read('web', 'src', 'node_modals.js')
    cloud = _read('web', 'src', 'cloud.js')
    return [
        _between(nodes, "{ id: 'timeline', label: t('tlTab')", '\n'),
        _between(nodes, "{activeTab === 'timeline' && (", "{activeTab === 'subscription' && ("),
        _between(cloud, "renderTimeline && { id: 'timeline', label: t('tlTab') },", '\n'),
        _between(cloud, "{tab === 'timeline' && renderTimeline && (", "// a figure of the guest page"),
        _between(cloud, "// LW Oct 2026 - the flight recorder of the selected cluster", '] },'),
        _between(cloud, "case 'timeline':", 'break;'),
    ]


def _all():
    return _component() + ''.join(_mounts())


# -- source -------------------------------------------------------------------------------------

def test_every_new_key_exists_once_per_language():
    for lang, block in _blocks().items():
        for key in KEYS:
            assert len(re.findall(r'^ +%s:' % key, block, re.M)) == 1, (lang, key)


def test_the_keys_sit_together_after_the_balancer_history():
    for lang, block in _blocks().items():
        lines = block.splitlines()
        at = next(i for i, line in enumerate(lines) if re.match(r'^ +balHistFailedWith:', line))
        assert [re.match(r'^ +(\w+):', line).group(1) for line in lines[at + 1:at + 1 + len(KEYS)]] == KEYS, lang


def test_every_new_key_is_used_and_nothing_else_is_new():
    used = set(re.findall(r"'(tl[A-Z]\w*)'", _all()))
    assert used == set(KEYS)


def test_placeholders_survive_translation():
    blocks = _blocks()
    for key in KEYS:
        en = re.search(r"^ +%s: '(.*)',$" % key, blocks['en'], re.M).group(1)
        for lang, block in blocks.items():
            value = re.search(r"^ +%s: '(.*)',$" % key, block, re.M).group(1)
            assert sorted(re.findall(r'\{\w+\}', value)) == sorted(re.findall(r'\{\w+\}', en)), (lang, key)


def test_no_dash_in_what_this_change_added():
    lines = [line for block in _blocks().values() for line in block.splitlines()
             if re.match(r'^ +(%s):' % '|'.join(KEYS), line)]
    assert len(lines) == len(KEYS) * len(LANGS)
    for text in [_all()] + lines:
        assert '\u2014' not in text and '\u2013' not in text


def test_every_class_is_in_the_static_tailwind_build():
    css = _read('static', 'css', 'tailwind.min.css') + _read('web', 'index.html.original')
    have = {m.group(1).replace('\\', '') for m in re.finditer(r'\.((?:\\.|[A-Za-z0-9_-])+)', css)}
    names = _classes(_all())
    missing = sorted(n for n in names if n not in have)
    assert not missing, f'not in static/css/tailwind.min.css: {missing}'


def test_the_icons_exist():
    icons = _read('web', 'src', 'icons.js')
    used = set(re.findall(r'Icons\.(\w+)', _all())) | set(re.findall(r"icon: '(\w+)'", _mounts()[-2]))
    assert {'Clock', 'Bell', 'Server', 'Monitor'} <= used
    for name in used:
        assert re.search(r'^ +%s: \(' % name, icons, re.M), name


def test_the_timeline_only_reads_and_is_never_locked():
    nodes = _read('web', 'src', 'node_modals.js')
    assert "!['summary', 'performance', 'tasks', 'timeline'].includes(activeTab)" in nodes
    # nothing in it writes
    assert 'method:' not in _component() and "method: 'POST'" not in _component()


def test_the_bundle_carries_it():
    bundle = _read('web', 'index.html')
    for needle in ('function TimelineView(', '/timeline?', 'data-tl-row', 'tlShortlyBeforeNote', 'data-vm-timeline'):
        assert needle in bundle, needle


# -- runtime ------------------------------------------------------------------------------------

NOW = time.time()


def _iso(sec_ago):
    return time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime(NOW - sec_ago))


def _ev(eid, kind, sec_ago, severity='info', what=None, title='', node=None, guest=None, guest_name='',
        details='', params=None, links=(), anchor=False):
    return {'id': eid, 'kind': kind, 'time': _iso(sec_ago), 'severity': severity, 'cluster': 'c1', 'node': node,
            'guest': guest, 'guest_name': guest_name, 'title': title, 'details': details, 'what': what or kind,
            'params': params or {}, 'source': {'route': '', 'id': eid}, 'anchor': anchor,
            'shortly_before': list(links)}


CHANGE = _ev('audit:1', 'audit', 300, 'warning', title='memory changed', guest=100, guest_name='web01',
             params={'action': 'vm.config', 'user': 'root'})
MOVE = _ev('migration:7', 'migration', 480, what='migration', node='pve1', guest=100, guest_name='web01',
           params={'status': 'success', 'source': 'pve2', 'target': 'pve1'})


def _link(ev, seconds):
    return {k: ev[k] for k in ('id', 'kind', 'time', 'severity', 'title', 'what', 'params', 'node', 'guest',
                               'guest_name')} | {'seconds_before': seconds}


EVENTS = [
    _ev('alert:a1', 'alert', 60, 'critical', 'alert.fired', 'web01 CPU above 90%', guest=100, guest_name='web01',
        links=[_link(CHANGE, 240), _link(MOVE, 420)], anchor=True),
    _ev('node:3', 'node', 120, 'critical', 'node.offline', node='pve1', params={'node': 'pve1', 'previous': 'online'},
        anchor=True),
    CHANGE, MOVE,
    _ev('task:u1', 'task', 600, 'warning', 'task', 'qmstart 100', node='pve1', guest=100, guest_name='web01',
        details='start failed: no space', params={'type': 'qmstart', 'status': 'start failed'}, anchor=True),
    _ev('audit:5', 'audit', 900, title='vm.config', details='Updated config of VM 100', guest=100,
        guest_name='web01', params={'action': 'vm.config', 'user': 'root'}),
    _ev('balancer:9', 'balancer', 1000, what='migration', node='pve2', guest=100, guest_name='web01',
        params={'status': 'dry_run', 'source': 'pve1', 'target': 'pve2', 'trigger': 'balance'}),
] + [_ev(f'audit:{100 + i}', 'audit', 2000 + i * 60, title=f'user.login {i}', params={'action': 'user.login'})
     for i in range(60)]


class _TimelineServer(_FakeServer):
    """The timeline route as the server pages it: filtered, newest first, PAGE rows at a time."""

    events = EVENTS
    hidden = ()
    # pages the filters emptied before the first with rows, each with a cursor below it
    emptied = 0

    def handle(self, route):
        req = route.request
        parsed = urlparse(req.url)
        if parsed.path == ROUTE and ('GET', ROUTE) not in self.fixed:
            q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if q.get('before', '').endswith('|:'):
                q.pop('before')
            if self.emptied and not q.get('before'):
                self.emptied -= 1
                self.extra[('GET', ROUTE)] = (200, {'events': [], 'next_before': f'{_iso(0)}|:', 'sources': {},
                                                    'correlation': {'window_minutes': 10, 'note': ''}})
                return super().handle(route)
            rows = [e for e in self.events
                    if (not q.get('kinds') or e['kind'] in q['kinds'].split(','))
                    and (not q.get('severity') or e['severity'] in q['severity'].split(','))
                    and (not q.get('vmid') or e['guest'] == int(q['vmid']))
                    and (not q.get('node') or e['node'] == q['node'])]
            if q.get('before'):
                at = next(i for i, e in enumerate(rows) if f"{e['time']}|{e['id']}" == q['before'])
                rows = rows[at + 1:]
            limit = int(q.get('limit', 50))
            page = rows[:limit]
            sources = {k: {'shown': k not in self.hidden, 'why': 'permission' if k in self.hidden else '',
                           'capped': False, 'count': 0}
                       for k in ('audit', 'alert', 'backup', 'node', 'rolling_update')}
            nxt = f"{page[-1]['time']}|{page[-1]['id']}" if len(rows) > limit else None
            self.extra[('GET', ROUTE)] = (200, {'events': page, 'next_before': nxt, 'sources': sources,
                                                'correlation': {'window_minutes': 10, 'note': ''}})
        return super().handle(route)


@pytest.fixture
def open_app(browser):
    apps = []

    def _open(events=None, hidden=(), emptied=0, **kw):
        extra = dict(SSE_TOKEN)
        extra.update(kw.pop('extra', {}))
        kw.setdefault('role', 'standalone')
        kw.setdefault('layout', 'cloud')
        kw.setdefault('metrics', NODE_METRICS)
        server = _TimelineServer(clusters=[CLUSTER], resources=[VM], extra=extra, **kw)
        server.fixed = set(extra)
        if events is not None:
            server.events = events
        server.hidden = hidden
        server.emptied = emptied
        app = _App(browser, server)
        apps.append(app)
        return app
    yield _open
    for app in apps:
        app.ctx.close()


def _wait_for(page, fn, seconds=5):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if fn():
            return True
        page.wait_for_timeout(100)
    return fn()


def _reads(app):
    return [parse_qs(urlparse(u).query) for u in app.server.urls if urlparse(u).path == ROUTE]


def _open_cluster_timeline(app, name='Timeline', rows=True):
    """The Timeline page of the Cloud navigation, for the selected cluster."""
    page = app.page
    _cloud_nav(page, name)
    page.locator('[data-timeline="cluster"]').wait_for(timeout=5000)
    if rows:
        page.locator('[data-tl-row]').first.wait_for(timeout=5000)
    return page


def _open_guest_timeline(app, name='web01', tab='Timeline'):
    """The Timeline tab of a guest's Cloud page."""
    page = app.page
    _cloud_nav(page, 'Virtual Machines')
    page.locator('.cloud-table-row', has_text=name).first.click()
    page.locator('.cloud-tab', has_text=tab).click()
    page.locator('[data-timeline="guest"]').wait_for(timeout=5000)
    return page


def _row(page, eid):
    return page.locator(f'[data-tl-row="{eid}"]')


def test_runtime_the_cluster_timeline_with_what_happened_shortly_before(open_app):
    app = open_app(hidden=('backup', 'rolling_update'))
    page = _open_cluster_timeline(app)
    assert page.locator('[data-timeline] h3').inner_text().strip() == 'Timeline'
    assert page.locator('[data-tl-row]').count() == 50
    first = _reads(app)[0]
    assert first['cluster'] == ['c1'] and first['limit'] == ['50'] and 'node' not in first and 'vmid' not in first
    since = calendar.timegm(time.strptime(first['from'][0][:19], '%Y-%m-%dT%H:%M:%S'))
    assert abs((time.time() - since) - 24 * 3600) < 120
    alert = _row(page, 'alert:a1').inner_text()
    assert 'Fired: web01 CPU above 90%' in alert and 'Alert' in alert and 'web01 (100)' in alert
    assert _row(page, 'alert:a1').locator('[data-tl-sev="critical"]').count() == 1
    assert 'Node pve1 went offline' in _row(page, 'node:3').inner_text()
    assert 'web01 (100) migrated from pve2 to pve1' in _row(page, 'migration:7').inner_text()
    assert 'The balancer would have moved web01 (100) from pve1 to pve2 (dry run)' in \
        _row(page, 'balancer:9').inner_text()
    assert 'start failed: no space' in _row(page, 'task:u1').inner_text()
    # the row names its node and its guest as links (the tests below follow them)
    assert 'pve1' in _row(page, 'node:3').inner_text()
    assert _row(page, 'node:3').locator('[data-tl-open-node="pve1"]').count() == 1
    assert _row(page, 'task:u1').locator('[data-tl-open-guest="100"]').count() == 1
    # what the account may not read is named, not silently missing
    assert page.locator('[data-tl-hidden]').inner_text().strip() == 'Not shown for your account: Backup, Rolling update'
    # the links open on demand and say what they are
    assert page.locator('[data-tl-links]').count() == 0
    toggle = _row(page, 'alert:a1').locator('[data-tl-links-toggle]')
    assert toggle.inner_text().strip() == '2 happened shortly before'
    toggle.click()
    links = _row(page, 'alert:a1').locator('[data-tl-links]')
    links.wait_for(timeout=3000)
    assert 'This is correlation, not cause.' in links.locator('[data-tl-links-note]').inner_text()
    assert '4 min before' in links.locator('[data-tl-link="audit:1"]').inner_text()
    assert 'memory changed' in links.locator('[data-tl-link="audit:1"]').inner_text()
    assert '7 min before' in links.locator('[data-tl-link="migration:7"]').inner_text()
    # one read on opening, no polling
    page.wait_for_timeout(2000)
    assert len(_reads(app)) == 1
    assert not app.errors, app.errors


def test_runtime_filters_range_and_older_pages_ask_the_server(open_app):
    app = open_app()
    page = _open_cluster_timeline(app)
    page.locator('[data-tl-more]').click()
    assert _wait_for(page, lambda: 'before' in _reads(app)[-1])
    assert _reads(app)[-1]['before'] == [f"{EVENTS[49]['time']}|{EVENTS[49]['id']}"]
    assert _reads(app)[-1]['from'] == _reads(app)[0]['from']
    _wait_for(page, lambda: page.locator('[data-tl-row]').count() == len(EVENTS))
    assert page.locator('[data-tl-row]').count() == len(EVENTS)
    assert page.locator('[data-tl-more]').count() == 0

    page.locator('[data-tl-filter-kind]').select_option('alert')
    assert _wait_for(page, lambda: _reads(app)[-1].get('kinds') == ['alert'])
    page.locator('[data-tl-row="node:3"]').wait_for(state='detached', timeout=5000)
    assert page.locator('[data-tl-row]').count() == 1
    page.locator('[data-tl-filter-severity]').select_option('info')
    assert _wait_for(page, lambda: _reads(app)[-1].get('severity') == ['info'])
    page.locator('[data-tl-empty]').wait_for(timeout=5000)
    assert page.locator('[data-tl-empty]').inner_text().strip() == 'No event matches this filter.'
    page.locator('[data-tl-range]').select_option('168')
    assert _wait_for(page, lambda: len(_reads(app)) >= 5)
    since = calendar.timegm(time.strptime(_reads(app)[-1]['from'][0][:19], '%Y-%m-%dT%H:%M:%S'))
    assert abs((time.time() - since) - 7 * 86400) < 120
    assert not app.errors, app.errors


def test_runtime_a_page_the_filters_emptied_goes_on_by_itself(open_app):
    """The newest rows the server read were all dropped by the filter, and more wait below:
    the list asks for the next page itself instead of saying nothing matches."""
    app = open_app(emptied=2)
    page = _open_cluster_timeline(app)
    _wait_for(page, lambda: page.locator('[data-tl-row]').count() == 50)
    assert page.locator('[data-tl-row]').count() == 50 and page.locator('[data-tl-empty]').count() == 0
    reads = _reads(app)
    assert len(reads) == 3 and 'before' not in reads[0]
    assert all(r['before'][0].endswith('|:') and r['from'] == reads[0]['from'] for r in reads[1:])
    assert not app.errors, app.errors


def test_runtime_it_follows_a_few_empty_pages_then_lets_the_reader_go_on(open_app):
    app = open_app(emptied=20)
    page = _open_cluster_timeline(app, rows=False)
    page.locator('[data-tl-more]').wait_for(timeout=5000)
    page.wait_for_timeout(1000)
    assert len(_reads(app)) == 5 and page.locator('[data-tl-row]').count() == 0
    page.locator('[data-tl-more]').click()
    assert _wait_for(page, lambda: len(_reads(app)) == 10)
    assert not app.errors, app.errors


def test_runtime_nothing_happened(open_app):
    app = open_app(events=[])
    page = _open_cluster_timeline(app, rows=False)
    page.locator('[data-tl-empty]').wait_for(timeout=5000)
    assert page.locator('[data-tl-empty]').inner_text().strip() == 'Nothing happened in this time range.'
    assert not app.errors, app.errors


def test_runtime_a_row_of_the_cluster_timeline_opens_its_host(open_app):
    # a row names its node as a link: the host dialog of that node, here on its own timeline
    app = open_app()
    page = _open_cluster_timeline(app)
    page.locator('[data-tl-row="node:3"] [data-tl-open-node="pve1"]').click()
    page.locator('button', has_text=_exact('Timeline')).last.click()
    page.locator('[data-timeline="node"]').wait_for(timeout=5000)
    page.locator('[data-timeline="node"] [data-tl-row]').first.wait_for(timeout=5000)
    assert [r.get('node') for r in _reads(app) if r.get('node')][-1] == ['pve1']
    assert not app.errors, app.errors


def test_runtime_a_row_of_the_cluster_timeline_opens_its_guest(open_app):
    # and its guest as a link: the guest's page, whose tabs include its own timeline
    app = open_app()
    page = _open_cluster_timeline(app)
    page.locator('[data-tl-row="task:u1"] [data-tl-open-guest="100"]').click()
    page.locator('.cloud-tab', has_text='Timeline').first.wait_for(timeout=5000)
    page.locator('.cloud-tab', has_text='Timeline').first.click()
    page.locator('[data-vm-timeline] [data-tl-row]').first.wait_for(timeout=5000)
    assert [r.get('vmid') for r in _reads(app) if r.get('vmid')][-1] == ['100']
    assert not app.errors, app.errors


def test_runtime_a_guest_that_left_the_list_says_so(open_app):
    # a guest the cluster no longer lists: a note, the page stays where it is
    app = open_app(events=[_ev('audit:7', 'audit', 60, title='vm.delete', guest=555, guest_name='gone01',
                               params={'action': 'vm.delete'})])
    page = _open_cluster_timeline(app)
    page.locator('[data-tl-open-guest="555"]').click()
    page.get_by_text('Guest 555 is not in the list of this cluster').first.wait_for(timeout=5000)
    assert page.locator('[data-timeline="cluster"]').count() == 1
    assert not app.errors, app.errors


def test_runtime_the_host_dialog_has_the_nodes_timeline(open_app):
    app = open_app()
    page = app.page
    open_host(page, 'pve1', 'Timeline')
    page.locator('[data-timeline="node"]').wait_for(timeout=5000)
    page.locator('[data-tl-row="node:3"]').wait_for(timeout=5000)
    assert _reads(app)[-1]['node'] == ['pve1']
    assert 'Everything that happened on this node, newest first.' in page.locator('[data-timeline="node"]').inner_text()
    # the node is the page: its rows carry no chip to itself
    assert page.locator('[data-timeline="node"] [data-tl-open-node]').count() == 0
    assert not app.errors, app.errors


def test_runtime_the_guest_page_has_a_timeline_tab_read_on_demand(open_app):
    app = open_app()
    page = app.page
    _cloud_nav(page, 'Virtual Machines')
    page.locator('.cloud-table-row', has_text='web01').first.click()
    page.locator('.cloud-tab', has_text='Timeline').wait_for(timeout=5000)
    assert not [r for r in _reads(app) if 'vmid' in r]
    page = _open_guest_timeline(app)
    page.locator('[data-timeline="guest"] [data-tl-row="alert:a1"]').wait_for(timeout=5000)
    assert _reads(app)[-1]['vmid'] == ['100']
    text = page.locator('[data-timeline="guest"]').inner_text()
    assert 'Everything that happened to this guest and its host, newest first.' in text
    # the guest is the page: no chip back to itself
    assert page.locator('[data-timeline="guest"] [data-tl-open-guest]').count() == 0
    assert not app.errors, app.errors


def test_runtime_the_cluster_page_reads_the_selected_cluster(open_app):
    app = open_app()
    page = _open_cluster_timeline(app)
    page.locator('[data-timeline="cluster"] [data-tl-row="alert:a1"]').wait_for(timeout=5000)
    assert _reads(app)[-1]['cluster'] == ['c1']
    assert not app.errors, app.errors


def test_runtime_a_standby_shows_it_and_names_a_leader_that_does_not_answer(open_app):
    away = {'error': 'The active instance does not answer', 'code': 'HA_ACTIVE_UNREACHABLE'}
    app = open_app(role='standby', extra={('GET', ROUTE): (503, away)})
    page = _open_cluster_timeline(app, rows=False)
    page.locator('[data-tl-leader-away]').wait_for(timeout=5000)
    assert 'Only the leader' in page.locator('[data-tl-leader-away]').inner_text()
    assert page.locator('[data-tl-error]').count() == 0
    assert not app.errors, app.errors


def test_runtime_a_standby_reads_it_through_its_active(open_app):
    app = open_app(role='standby')
    page = _open_cluster_timeline(app)
    assert page.locator('[data-tl-row]').count() == 50
    assert not app.errors, app.errors


def test_runtime_a_failed_read_says_so(open_app):
    app = open_app(extra={('GET', ROUTE): (500, {'error': 'boom'})})
    page = _open_cluster_timeline(app, rows=False)
    page.locator('[data-tl-error]').wait_for(timeout=5000)
    assert page.locator('[data-tl-error]').inner_text().strip() == 'The timeline could not be loaded.'


def test_runtime_it_speaks_russian(open_app):
    app = open_app(language='ru')
    page = _open_cluster_timeline(app, name='Хронология')
    assert 'Нода pve1 ушла из сети' in _row(page, 'node:3').inner_text()
    _row(page, 'alert:a1').locator('[data-tl-links-toggle]').click()
    note = _row(page, 'alert:a1').locator('[data-tl-links-note]').inner_text()
    assert 'корреляция, а не причина' in note
    assert not app.errors, app.errors
