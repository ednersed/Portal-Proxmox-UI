"""A slow answer for the object shown before must never land on the one shown now (#828).

Select A, select B, B's answer arrives, then A's: A's answer is right for A and still
wrong to apply to B's view. useCloudData let it replace the data, set an error or end
the load of the next cluster's section, and the initial task fetch of the cluster before
merged its tasks into the next cluster's list. (The tests of the Corporate node and VM
views went with them.)

These drive the built bundle in headless Chromium with the fake server of
test_ha_ui.py. The answers for the object shown before are held back and released only
after the next object has loaded: as a success, as an HTTP error and as a failed
request. They skip where Playwright is not installed.
LW
"""
import json
import re
import time

import pytest

from test_ha_ui import CLUSTER, NODE_METRICS, VM, _App, _FakeServer, _read, browser  # noqa: F401

C2 = dict(CLUSTER, id='c2', name='Other', display_name='Other', host='10.0.0.2')
VM_B = dict(VM, vmid=101, name='db01')
NODES = {'pve1': dict(NODE_METRICS['pve1']), 'pve2': dict(NODE_METRICS['pve1'])}
N = '/api/clusters/c1/nodes'
G = '/api/clusters/c1/vms/pve1/qemu'


class _SlowServer(_FakeServer):
    """The fake of test_ha_ui.py, plus answers by path and requests held back until
    the test lets them go."""

    def __init__(self, answers=None, hold=(), **kw):
        super().__init__(**kw)
        self.answers = dict(answers or {})
        self.holding = set(hold)
        self.waiting = {}

    def handle(self, route):
        req = route.request
        path = re.sub(r'^https?://[^/]+', '', req.url).split('?')[0]
        if path in self.holding or path in self.answers:
            self.calls.append((req.method, path))
            self.urls.append(req.url)
        if path in self.holding:
            self.waiting.setdefault(path, []).append(route)
            return None
        if path in self.answers:
            return self._answer(route, *self.answers[path])
        return super().handle(route)

    @staticmethod
    def _answer(route, status, body):
        if status is None:
            return route.abort('failed')
        return route.fulfill(status=status, body=json.dumps(body), headers={'Content-Type': 'application/json'})

    def let_go(self, path, status, body=None):
        for route in self.waiting.pop(path, []):
            self._answer(route, status, body)


@pytest.fixture
def open_slow(browser):
    apps = []

    def _open(**kw):
        kw.setdefault('role', 'standalone')
        app = _App(browser, _SlowServer(**kw))
        apps.append(app)
        return app
    yield _open
    for app in apps:
        app.ctx.close()


def _until(app, check, timeout=8.0, what='condition'):
    end = time.time() + timeout
    while time.time() < end:
        if check():
            return
        app.page.wait_for_timeout(100)
    raise AssertionError(f'timed out waiting for {what}')


def _held(app, path):
    _until(app, lambda: app.server.waiting.get(path), what=f'a request to {path}')


def _see(app, text):
    app.page.get_by_text(text).first.wait_for(timeout=8000)


def _count(app, text):
    return app.page.get_by_text(text).count()


def _errors(app):
    # a request released as a failure is logged by the page's fetch helpers on purpose
    return [e for e in app.errors if 'Failed to fetch' not in e]


def _settle(app):
    """Long enough for a released answer to be parsed and rendered."""
    app.page.wait_for_timeout(700)


LATE = [pytest.param(200, id='success'), pytest.param(500, id='http-error'), pytest.param(None, id='failure')]


# -- cloud: useCloudData -------------------------------------------------------------------

def _jobs(cid):
    return [{'id': f'job-{cid}', 'schedule': f'sched-of-{cid}', 'storage': f'store-{cid}', 'enabled': 1}]


def _cloud_backups(open_slow, hold):
    app = open_slow(layout='cloud', clusters=[CLUSTER, C2], resources=[VM], hold=hold,
                    answers={'/api/clusters/c1/datacenter/backup': (200, _jobs('c1')),
                             '/api/clusters/c2/datacenter/backup': (200, _jobs('c2')),
                             # the restore test card of the same page (core/recovery.py)
                             '/api/clusters/c1/recovery-report': (200, {'guests': [], 'summary': {}}),
                             '/api/clusters/c2/recovery-report': (200, {'guests': [], 'summary': {}})})
    app.page.get_by_text('Backups').first.click()
    return app


@pytest.mark.parametrize('status', LATE)
def test_runtime_cloud_a_late_answer_of_the_previous_cluster_never_lands(open_slow, status):
    app = _cloud_backups(open_slow, hold={'/api/clusters/c1/datacenter/backup'})
    _held(app, '/api/clusters/c1/datacenter/backup')

    app.page.locator('.cloud-cluster-select').select_option('c2')
    _see(app, 'sched-of-c2')
    app.server.let_go('/api/clusters/c1/datacenter/backup', status, _jobs('c1'))
    _settle(app)
    assert _count(app, 'sched-of-c2') > 0, "the current cluster's jobs are gone"
    assert _count(app, 'sched-of-c1') == 0
    assert _count(app, 'Could not load') == 0
    assert not _errors(app), _errors(app)


def test_runtime_cloud_a_late_answer_does_not_end_the_next_load(open_slow):
    app = _cloud_backups(open_slow, hold={'/api/clusters/c1/datacenter/backup',
                                          '/api/clusters/c2/datacenter/backup'})
    _held(app, '/api/clusters/c1/datacenter/backup')
    app.page.locator('.cloud-cluster-select').select_option('c2')
    _held(app, '/api/clusters/c2/datacenter/backup')

    app.server.let_go('/api/clusters/c1/datacenter/backup', 200, _jobs('c1'))
    _settle(app)
    assert _count(app, 'sched-of-c1') == 0
    assert app.page.locator('.cloud-empty', has_text='Loading').count() > 0
    app.server.let_go('/api/clusters/c2/datacenter/backup', 200, _jobs('c2'))
    _see(app, 'sched-of-c2')
    assert not _errors(app), _errors(app)


def test_runtime_cloud_a_change_that_finishes_after_the_switch_reloads_nothing_here(open_slow):
    """The reload a mutation kept from c1 must not fetch c1's jobs into c2's section."""
    toggle = '/api/clusters/c1/datacenter/backup/job-c1'
    app = _cloud_backups(open_slow, hold={toggle})
    _see(app, 'sched-of-c1')
    app.page.locator('button[title="Disable"]').first.click()
    _held(app, toggle)

    app.page.locator('.cloud-cluster-select').select_option('c2')
    _see(app, 'sched-of-c2')
    asked = app.server.calls.count(('GET', '/api/clusters/c1/datacenter/backup'))
    app.server.let_go(toggle, 200, {})
    _settle(app)
    assert app.server.calls.count(('GET', '/api/clusters/c1/datacenter/backup')) == asked
    assert _count(app, 'sched-of-c2') > 0
    assert _count(app, 'sched-of-c1') == 0
    assert not _errors(app), _errors(app)


def test_runtime_cloud_a_reload_of_the_same_cluster_keeps_working(open_slow):
    """Normal operation: the newest answer for the same path still lands."""
    app = _cloud_backups(open_slow, hold=())
    _see(app, 'sched-of-c1')
    app.server.answers['/api/clusters/c1/datacenter/backup'] = (200, _jobs('c1-again'))
    app.page.locator('.cloud-link-btn', has_text='Refresh').first.click()
    _see(app, 'sched-of-c1-again')
    assert not _errors(app), _errors(app)


# -- the cluster task list -----------------------------------------------------------------

def _task(cid):
    return [{'upid': f'UPID:{cid}:1', 'node': f'node-of-{cid}', 'type': 'qmstart', 'status': 'OK',
             'starttime': 1700000000, 'user': 'root@pam'}]


def test_runtime_a_late_initial_task_list_of_the_previous_cluster_never_merges(open_slow):
    app = open_slow(layout='cloud', clusters=[CLUSTER, C2], resources=[VM],
                    hold={'/api/clusters/c1/tasks'},
                    answers={'/api/clusters/c2/tasks': (200, _task('c2'))})
    page = app.page
    _held(app, '/api/clusters/c1/tasks')
    page.locator('.cloud-cluster-select').select_option('c2')
    _until(app, lambda: ('GET', '/api/clusters/c2/tasks') in app.server.calls, what='the tasks of c2')
    page.wait_for_timeout(300)

    app.server.let_go('/api/clusters/c1/tasks', 200, _task('c1'))
    _settle(app)
    page.locator('.cloud-nav-item').filter(has_text=re.compile(r'^\s*Tasks\s*$')).first.click()
    _see(app, 'node-of-c2')
    assert _count(app, 'node-of-c1') == 0, "the previous cluster's task merged into this list"
    assert not _errors(app), _errors(app)


# -- bundle --------------------------------------------------------------------------------

def test_the_bundle_was_rebuilt():
    bundle = _read('web', 'index.html')
    # (navGenRef, slotSeqRef, snapSeqRef and metricsSeqRef were the Corporate views', removed with them)
    for needle in ('taskFetchGen',):
        assert needle in bundle, needle
