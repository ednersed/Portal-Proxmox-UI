"""A rolling update's own wait counts a node as back only once it really restarted.

The wait looked 120 s for an offline and then took the first "online". A node that had not gone
down yet said that. After a slow host outlasted the update task's wait, the next host was pulled
about two minutes later while this one was still down.

Portal Proxmox UI dropped the XCP-ng cluster type: the tests of its update task's own wait and of
its look at a host went with it, the waits of the run are asked of a Proxmox VE node.
"""
import threading
import time

import pytest

from pegaprox.core.manager import UpdateTask

OLD_UPTIME = 3_000_000


class _Clock:
    """settings.time with sleeps that pass at once, on the real time line of the run's state."""
    def __init__(self):
        self.offset = 0.0

    def __getattr__(self, name):
        return getattr(time, name)

    def time(self):
        return time.time() + self.offset

    def sleep(self, seconds):
        self.offset += seconds
        time.sleep(0.001)   # the run spins otherwise and starves the hub


def _rebooted_task(waited=0):
    t = UpdateTask('blade1', reboot=True)
    t.status, t.phase = 'completed', 'done'
    t.reboot_issued, t.back_online = True, False
    t.reboot_waited = waited
    return t


def _run(api, seed, monkeypatch, row, task_waited=0):
    """row(seconds since the task finished) is the node as the status read says, None for a read
    without its row; a run with its node's answers, up to where it stops or holds."""
    import pegaprox.api.settings as settings_mod
    clock = _Clock()
    monkeypatch.setattr(settings_mod, 'time', clock)
    fake = api.make_fake_manager()
    start = time.time()

    def answer(*_):
        got = row(time.time() + clock.offset - start)
        if isinstance(got, Exception):
            raise got
        return got
    # the route and the quorum gate read it before the reboot too: nothing is going on yet
    def rows():
        got = answer() if fake.start_node_update.called else _up(OLD_UPTIME)
        return {'blade1': got} if got else {'blade2': _up(OLD_UPTIME)}
    fake.get_node_status.side_effect = rows
    fake._ha_cluster_status.return_value = [{'type': 'cluster', 'quorate': 1}] + [
        {'type': 'node', 'name': n, 'online': 1} for n in ('blade1', 'blade2', 'blade3')]
    fake.get_ceph_health_summary.return_value = None
    fake.start_node_update.return_value = _rebooted_task(task_waited)
    fake.exit_maintenance_mode.return_value = False
    fake.nodes_in_maintenance = {}
    fake.maintenance_lock = threading.Lock()
    fake._rolling_update = None
    api.set_manager('cluster_1', fake)
    r = api.as_user(seed.user('root', role='admin')).post('/api/clusters/cluster_1/updates/rolling', json={
        'include_reboot': True, 'skip_up_to_date': False, 'skip_evacuation': True, 'reboot_timeout': 600})
    assert r.status_code == 200, r.data
    deadline = time.time() + 20
    while time.time() < deadline and fake._rolling_update.get('status') == 'running':
        time.sleep(0.01)
    state = fake._rolling_update
    logs = '\n'.join(state['logs'])
    state['status'] = 'cancelled'
    return state, logs, clock


def _up(uptime):
    return {'status': 'online', 'uptime': uptime}


def _held_for_the_reboot(state, logs):
    assert state.get('paused_reason') == 'reboot_timeout', logs
    assert 'back online (' not in logs, logs


def test_a_node_that_never_went_down_is_not_back(api, seed, monkeypatch):
    state, logs, _ = _run(api, seed, monkeypatch, lambda t: _up(OLD_UPTIME + t))
    _held_for_the_reboot(state, logs)
    assert 'not seen restarting' in state['paused_details']['message']


def test_online_after_seen_down_counts(api, seed, monkeypatch):
    state, logs, clock = _run(api, seed, monkeypatch,
                              lambda t: {'status': 'offline', 'uptime': 0} if t < 300 else _up(0))
    assert state.get('paused_reason') is None, logs
    assert 'blade1 is now offline' in logs and 'blade1 back online' in logs, logs
    assert clock.offset >= 300


def test_a_slow_shutdown_is_waited_out(api, seed, monkeypatch):
    # still up past the 120 s look for an offline, then down, then back
    def row(t):
        if t < 200:
            return _up(OLD_UPTIME + t)
        return {'status': 'offline', 'uptime': 0} if t < 400 else _up(0)
    state, logs, clock = _run(api, seed, monkeypatch, row)
    assert state.get('paused_reason') is None, logs
    assert 'did not go offline within 120s' in logs and 'blade1 back online' in logs, logs
    assert clock.offset >= 400


def test_a_restart_between_two_looks_shows_in_the_uptime(api, seed, monkeypatch):
    state, logs, clock = _run(api, seed, monkeypatch, lambda t: _up(OLD_UPTIME + t) if t < 60 else _up(t - 55))
    assert state.get('paused_reason') is None, logs
    assert 'blade1 back online' in logs, logs
    assert 'did not go offline' not in logs, logs
    assert clock.offset >= 60


def test_no_answer_is_not_the_node_going_down(api, seed, monkeypatch):
    # the API read failing says nothing about this node, and its old uptime says it never left
    def row(t):
        return ConnectionError('api gone') if t < 100 else _up(OLD_UPTIME + t)
    state, logs, _ = _run(api, seed, monkeypatch, row)
    _held_for_the_reboot(state, logs)
    assert 'is now offline' not in logs, logs


def test_a_partial_read_is_not_the_node_going_down(api, seed, monkeypatch):
    # get_node_status drops a node whose details ran out of time; this one never left
    state, logs, _ = _run(api, seed, monkeypatch, lambda t: None if t < 100 else _up(OLD_UPTIME + t))
    _held_for_the_reboot(state, logs)
    assert 'is now offline' not in logs, logs


@pytest.mark.parametrize('status', ['unknown', 'maintenance'])
def test_only_offline_says_the_node_went_down(api, seed, monkeypatch, status):
    state, logs, _ = _run(api, seed, monkeypatch,
                          lambda t: {'status': status, 'uptime': 0} if t < 100 else _up(OLD_UPTIME + t))
    _held_for_the_reboot(state, logs)
    assert 'is now offline' not in logs, logs


def test_a_node_that_left_the_list_is_back_by_its_uptime(api, seed, monkeypatch):
    state, logs, clock = _run(api, seed, monkeypatch, lambda t: None if t < 100 else _up(t - 90))
    assert state.get('paused_reason') is None, logs
    assert 'blade1 back online' in logs, logs
    assert clock.offset >= 100


def test_a_host_the_task_already_waited_for_holds_at_once(api, seed, monkeypatch):
    # the whole reboot timeout went by in the task, a second one only keeps the operator waiting
    state, logs, clock = _run(api, seed, monkeypatch, lambda t: {'status': 'offline', 'uptime': 0}, task_waited=600)
    _held_for_the_reboot(state, logs)
    assert clock.offset < 60, logs


def test_the_run_waits_what_the_task_left_of_the_timeout(api, seed, monkeypatch):
    state, logs, clock = _run(api, seed, monkeypatch, lambda t: {'status': 'offline', 'uptime': 0}, task_waited=300)
    _held_for_the_reboot(state, logs)
    assert 300 <= clock.offset < 360, logs


def test_a_host_that_returns_in_what_is_left_goes_on(api, seed, monkeypatch):
    state, logs, clock = _run(api, seed, monkeypatch,
                              lambda t: {'status': 'offline', 'uptime': 0} if t < 200 else _up(20), task_waited=300)
    assert state.get('paused_reason') is None, logs
    assert 'blade1 back online' in logs, logs
    assert clock.offset >= 200
