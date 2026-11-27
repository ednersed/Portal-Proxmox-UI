"""Site Recovery guest by guest: an emergency failover or a failback of single guests.

POST /emergency and /failback take an optional body {"vmids": [...]}. Without it they
take the whole plan as before. Each guest of a plan records where it is
(site_recovery_vms.failed_over: '' at the source, else the failover that moved it), and
what runs later goes by that:

  * a failover passes over the guests failed over already, a failback the ones that are
    not; the plan shows 'none', 'partial' or 'all'
  * the replication job of a failed-over guest waits: its replica on the target is the
    running guest now, and the next run would replace it with the old source. The plan's
    other guests replicate as before, and the job runs again after the failback
  * the auto-failover heartbeat weighs only the guests still at the source, and a DR
    drill reads a held replication as a warning, not as an RPO breach
  * a database from before replays the state from its failover events once

The picks are validated (a list of the plan's guests, a body that is not JSON refused
rather than read as "every guest"), behind the same gates as before: admin, a user
without site_recovery.failover, a confined admin, another tenant, a pool user whose
pool does not hold the whole plan, and a standby.
MK Oct 2026
"""
import json
import time
import types
from unittest.mock import MagicMock

import gevent
import pytest

import pegaprox.api.site_recovery as srapi
import pegaprox.api.vms as vms_api
import pegaprox.background.cross_cluster_replication as xcr
import pegaprox.background.site_recovery as srw
import pegaprox.utils.rbac as rbac
from pegaprox.core import ha
from pegaprox.core.db import _replay_sr_failover_state

from test_ha_api import ha_env, _standby_of_active  # noqa: F401 (ha_env is a fixture)

SRC, TGT = 'cluster_1', 'cluster_2'
GUESTS = ((100, 'web01'), (101, 'db01'), (102, 'app01'))


def _mgr(cid, connected=True):
    m = MagicMock(name=f'mgr[{cid}]')
    m.cluster_id = cid
    m.is_connected = connected
    m.host, m.api_port = '192.0.2.10', 8006
    m.get_node_status.return_value = {'n1': {'status': 'online'}}
    m.get_storage_list.return_value = []
    m.get_network_list.return_value = []
    return m


def _plan(db, plan_id='p1', guests=GUESTS, status='ready', moved=(), links=None, **plan_cols):
    cols = {'auto_failover': 0, 'failover_timeout': 120}
    cols.update(plan_cols)
    db.execute("INSERT INTO site_recovery_plans (id, group_id, name, source_cluster, target_cluster, status, "
               "auto_failover, failover_timeout) VALUES (?, 'g1', ?, ?, ?, ?, ?, ?)",
               (plan_id, f'Plan {plan_id}', SRC, TGT, status, cols['auto_failover'], cols['failover_timeout']))
    for vmid, name in guests:
        db.execute("INSERT INTO site_recovery_vms (id, plan_id, vmid, vm_name, vm_type, boot_group, boot_delay, "
                   "replication_job_id, failed_over, failed_over_at) VALUES (?, ?, ?, ?, 'qemu', 0, 0, ?, ?, ?)",
                   (f'{plan_id}-{vmid}', plan_id, vmid, name, (links or {}).get(vmid, ''),
                    'emergency' if vmid in moved else '', '2026-10-07T08:00:00' if vmid in moved else ''))


def _state(db, plan_id='p1'):
    return {r['vmid']: r['failed_over'] for r in db.query(
        'SELECT vmid, failed_over FROM site_recovery_vms WHERE plan_id = ?', (plan_id,))}


@pytest.fixture
def site(api, seed, monkeypatch):
    """Plan p1 (100, 101, 102) from cluster_1 to cluster_2 of tenant_a, and a recorder for
    what the worker would do on the clusters."""
    seed.tenant('tenant_a', clusters=[SRC, TGT])
    seed.tenant('tenant_b', clusters=['cluster_9'])
    _plan(seed.db)
    api.set_manager(SRC, _mgr(SRC))
    api.set_manager(TGT, _mgr(TGT))
    did = types.SimpleNamespace(started=[], migrated=[])
    monkeypatch.setattr(srw, '_source_vm_is_running', lambda mgr, vmid: (False, True))
    monkeypatch.setattr(srw, '_start_replicated_vm',
                        lambda mgr, vmid, vtype='qemu': did.started.append(vmid) or (True, ''))
    monkeypatch.setattr(srw, '_migrate_vm_cross_cluster',
                        lambda src, tgt, vmid, *a: did.migrated.append((src.cluster_id, vmid)) or (True, ''))
    monkeypatch.setattr(srw, '_target_vmid_exists', lambda mgr, vmid: False)
    monkeypatch.setattr(srw, '_broadcast_progress', lambda *a, **kw: None)
    monkeypatch.setattr(srw, '_fire_webhook', lambda *a, **kw: None)
    seed.did = did
    return seed


def _admin(api, seed):
    return api.as_user(seed.user('root', role='admin'))


def _done(db, kind, plan_id='p1', n=1, timeout=10):
    """The latest event of this kind once the worker finished the n-th one."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        rows = db.query('SELECT * FROM site_recovery_events WHERE plan_id = ? AND event_type = ? '
                        'ORDER BY started_at DESC', (plan_id, kind))
        if len(rows) >= n and rows[0]['status'] != 'running':
            ev = dict(rows[0])
            ev['details'] = json.loads(ev['details'] or '{}')
            return ev
        gevent.sleep(0.05)
    raise AssertionError(f'the {kind} run did not finish')


def _audit(db, action):
    return [r['details'] for r in db.query('SELECT details FROM audit_log WHERE action = ?', (action,))]


# --- the main scenario ---------------------------------------------------------------------

# --- the body ------------------------------------------------------------------------------

def test_the_worker_holds_to_the_pick_and_to_the_approval(db, site):
    """A guest picked but never approved is not touched, nor one approved but not picked."""
    srw.execute_failover('p1', 'emergency', [100, 101], [101, 102])
    assert site.did.started == [101]
    assert _state(db) == {100: '', 101: 'emergency', 102: ''}


# --- who may ---------------------------------------------------------------------------------

def _pool_membership(cluster_id, mapping):
    data = {f"{vmid}:qemu": pool for vmid, pool in mapping.items()}
    with rbac._pool_cache_lock:
        rbac._pool_membership_cache[cluster_id] = {'data': data, 'timestamp': time.time(), 'refreshing': False}


@pytest.mark.parametrize('route', ['emergency', 'failback'])
def test_a_standby_fails_over_and_back_nothing(ha_env, seed, monkeypatch, route):  # noqa: F811
    api = ha_env.api
    seed.tenant('tenant_a', clusters=[SRC, TGT])
    _plan(seed.db, moved=(100,))
    api.set_manager(SRC, _mgr(SRC))
    api.set_manager(TGT, _mgr(TGT))
    spawned = []
    monkeypatch.setattr(srapi, '_safe_spawn_failover', lambda *a: spawned.append(a))
    c = api.as_user(seed.user('root', role='admin'))
    _standby_of_active(ha_env)
    r = c.post(f'/api/site-recovery/plans/p1/{route}', json={'vmids': [101] if route == 'emergency' else [100]})
    assert r.status_code == 409 and r.get_json()['code'] == 'HA_STANDBY', r.get_data(as_text=True)
    assert spawned == []
    assert _state(seed.db) == {100: 'emergency', 101: '', 102: ''}


# --- replication of a failed-over guest ------------------------------------------------------

def _job(db, job_id, vmid, src=SRC, tgt=TGT, mode='full'):
    db.execute("INSERT INTO cross_cluster_replications (id, source_cluster, target_cluster, vmid, enabled, "
               "schedule, last_run, mode, created_at) VALUES (?, ?, ?, ?, 1, '0 */6 * * *', '', ?, '2026-10-01')",
               (job_id, src, tgt, vmid, mode))


class _Stop(Exception):
    pass


def _tick(monkeypatch):
    """One pass of the replication scheduler; returns the ids of the jobs it started."""
    started = []

    class _Thread:
        def __init__(self, target=None, args=(), daemon=None):
            self.job = args[1]

        def start(self):
            started.append(self.job['id'])
            xcr._release_job(self.job['id'])

    def nap(seconds):
        raise _Stop()
    monkeypatch.setattr(xcr, 'time', types.SimpleNamespace(sleep=nap, time=time.time))
    monkeypatch.setattr(xcr, 'threading', types.SimpleNamespace(Thread=_Thread))
    monkeypatch.setattr(ha, 'is_active', lambda: True)
    monkeypatch.setattr(ha, 'confirm_step', lambda *a, **kw: True)
    monkeypatch.setattr(xcr, '_xcrepl_running', False)
    with pytest.raises(_Stop):
        xcr._xcrepl_loop()
    return sorted(started)


def test_the_scheduler_holds_only_the_job_of_the_failed_over_guest(db, monkeypatch):
    _plan(db, moved=(100,), links={101: 'jlinked'})
    _job(db, 'j100', 100)
    _job(db, 'j101', 101)
    _job(db, 'j102', 102)
    # the same VMID between other clusters is another guest
    _job(db, 'j100-elsewhere', 100, tgt='cluster_9')
    # linked by id: held whatever its clusters say
    _job(db, 'jlinked', 101, tgt='cluster_8')
    assert _tick(monkeypatch) == ['j100-elsewhere', 'j101', 'j102', 'jlinked']

    db.execute("UPDATE site_recovery_vms SET failed_over = 'planned' WHERE vmid = 101")
    db.execute("UPDATE cross_cluster_replications SET last_run = ''")
    assert _tick(monkeypatch) == ['j100-elsewhere', 'j102']

    # failed back: both run again
    db.execute("UPDATE site_recovery_vms SET failed_over = ''")
    db.execute("UPDATE cross_cluster_replications SET last_run = ''")
    assert _tick(monkeypatch) == ['j100', 'j100-elsewhere', 'j101', 'j102', 'jlinked']


def test_a_replication_run_of_a_failed_over_guest_touches_nothing(db, monkeypatch):
    _plan(db, moved=(100,))
    ran = []
    monkeypatch.setattr(vms_api, '_execute_replication_incremental', lambda job: ran.append(job['id']) or True)
    for vmid in (100, 101):
        _job(db, f'j{vmid}', vmid, mode='incremental')
        job = dict(db.query_one('SELECT * FROM cross_cluster_replications WHERE id = ?', (f'j{vmid}',)))
        vms_api._execute_replication(job)
    assert ran == ['j101']
    held = db.query_one("SELECT last_run, last_status FROM cross_cluster_replications WHERE id = 'j100'")
    assert (held['last_run'], held['last_status']) == ('', '')


def test_running_the_job_of_a_failed_over_guest_by_hand_is_refused(api, seed, monkeypatch):
    seed.tenant('tenant_a', clusters=[SRC, TGT])
    _plan(seed.db, moved=(100,))
    _job(seed.db, 'j100', 100)
    _job(seed.db, 'j101', 101)
    api.set_manager(SRC, _mgr(SRC))
    api.set_manager(TGT, _mgr(TGT))
    monkeypatch.setattr(xcr, '_claim_job', lambda job_id: False)
    c = _admin(api, seed)
    r = c.post('/api/cross-cluster-replications/j100/run', json={})
    assert r.status_code == 409 and r.get_json()['code'] == 'SR_FAILED_OVER', r.get_data(as_text=True)
    # the other guest only meets the in-flight guard the test put in its way
    r = c.post('/api/cross-cluster-replications/j101/run', json={})
    assert r.status_code == 409 and 'code' not in r.get_json()


# --- the heartbeat --------------------------------------------------------------------------

@pytest.fixture
def heartbeat(db, monkeypatch):
    import pegaprox.globals as ppglobals
    monkeypatch.setattr(srw, '_last_fail_times', {})
    monkeypatch.setattr(srw, '_cooldowns', {})
    monkeypatch.setitem(ppglobals.cluster_managers, SRC, _mgr(SRC, connected=False))
    monkeypatch.setitem(ppglobals.cluster_managers, TGT, _mgr(TGT))
    spawned = []
    monkeypatch.setattr(srapi, '_safe_spawn_failover', lambda func, plan_id, *a: spawned.append((plan_id,) + a))
    return spawned


def _beat(times=2):
    for _ in range(times):
        srw._heartbeat_check()


def test_the_heartbeat_weighs_only_the_guests_still_at_the_source(db, heartbeat):
    _plan(db, guests=((100, 'web01'), (101, 'db01')), moved=(100,), links={100: 'j100', 101: 'j101'},
          auto_failover=1, failover_timeout=0)
    _job(db, 'j100', 100)
    _job(db, 'j101', 101)
    # held since the failover, so its last word is whatever it was then
    db.execute("UPDATE cross_cluster_replications SET last_status = 'error' WHERE id = 'j100'")
    db.execute("UPDATE cross_cluster_replications SET last_status = 'ok' WHERE id = 'j101'")
    _beat()
    assert heartbeat == [('p1', 'emergency')]


def test_the_heartbeat_leaves_a_plan_with_every_guest_failed_over(db, heartbeat):
    _plan(db, guests=((100, 'web01'),), moved=(100,), links={100: 'j100'}, auto_failover=1, failover_timeout=0)
    _job(db, 'j100', 100)
    _beat(3)
    assert heartbeat == []
    assert db.query_one("SELECT status FROM site_recovery_plans WHERE id = 'p1'")['status'] == 'ready'


# --- a DR drill -------------------------------------------------------------------------------

def test_a_drill_does_not_read_a_held_replication_as_an_rpo_breach(db):
    from datetime import datetime
    import pegaprox.api.dr_drill as drill
    _plan(db, guests=((100, 'web01'), (101, 'db01')), moved=(100,), links={100: 'j100', 101: 'j101'})
    _job(db, 'j100', 100)
    _job(db, 'j101', 101)
    db.execute("UPDATE cross_cluster_replications SET last_status = 'error', last_run = '2026-09-01T00:00:00' "
               "WHERE id = 'j100'")
    db.execute("UPDATE cross_cluster_replications SET last_status = 'ok', last_run = ? WHERE id = 'j101'",
               (datetime.now().isoformat(),))
    db.execute("INSERT INTO dr_drills (id, plan_id, plan_name, started_at, status, started_by) "
               "VALUES ('d1', 'p1', 'Plan p1', ?, 'running', 'root')", (datetime.now().isoformat(),))
    drill._execute_drill('d1')
    row = db.query_one("SELECT status, detail FROM dr_drill_checks WHERE drill_id = 'd1' "
                       "AND name = 'freshness_per_vm'")
    assert row['status'] == 'warn', dict(row)
    assert 'vmid 100: failed over, replication waits for its failback' in row['detail']
    assert 'vmid 101: last sync 0 min ago' in row['detail']


# --- a database from before -------------------------------------------------------------------

def _event(db, event_id, kind, started, results, completed=True):
    db.execute("INSERT INTO site_recovery_events (id, plan_id, event_type, status, started_at, completed_at, "
               "details) VALUES (?, 'p1', ?, 'completed', ?, ?, ?)",
               (event_id, kind, started, started if completed else None, json.dumps(results)))


def test_the_state_is_replayed_from_the_failover_events(db):
    _plan(db, guests=((100, 'a'), (101, 'b'), (102, 'c'), (103, 'd')))
    ok = {'success': True, 'error': ''}
    _event(db, 'e1', 'emergency', '2026-10-01T10:00:00', {'100': ok, '101': ok, '102': {'success': False}})
    _event(db, 'e2', 'failback', '2026-10-02T10:00:00', {'100': ok, '101': {'success': False}})
    _event(db, 'e3', 'test', '2026-10-03T10:00:00', {'results': {'103': ok}})
    _event(db, 'e4', 'planned', '2026-10-04T10:00:00', {'preflight_issues': [], 'aborted': 'before any VM moved'})
    _event(db, 'e5', 'planned', '2026-10-05T10:00:00', {'103': ok})
    # still running when the process went: moved nobody yet
    _event(db, 'e6', 'emergency', '2026-10-06T10:00:00', {'102': ok}, completed=False)
    cur = db.conn.cursor()
    assert _replay_sr_failover_state(cur) == 2
    db.conn.commit()
    assert _state(db) == {100: '', 101: 'emergency', 102: '', 103: 'planned'}
    at = db.query_one("SELECT failed_over_at FROM site_recovery_vms WHERE vmid = 101")['failed_over_at']
    assert at == '2026-10-01T10:00:00'


def test_an_old_database_gets_the_columns_and_its_state_once(db):
    c = db.conn
    c.execute('DROP TABLE site_recovery_vms')
    c.execute("CREATE TABLE site_recovery_vms (id TEXT PRIMARY KEY, plan_id TEXT NOT NULL, vmid INTEGER NOT NULL, "
              "vm_name TEXT DEFAULT '', vm_type TEXT DEFAULT 'qemu', boot_group INTEGER DEFAULT 0, "
              "boot_delay INTEGER DEFAULT 30, replication_job_id TEXT DEFAULT '', target_vmid INTEGER, "
              "notes TEXT DEFAULT '')")
    c.execute("INSERT INTO site_recovery_plans (id, group_id, name, source_cluster, target_cluster, status) "
              "VALUES ('p1', 'g1', 'Plan p1', ?, ?, 'completed')", (SRC, TGT))
    for vmid in (100, 101):
        c.execute("INSERT INTO site_recovery_vms (id, plan_id, vmid) VALUES (?, 'p1', ?)", (f'r{vmid}', vmid))
    _event(db, 'e1', 'emergency', '2026-10-01T10:00:00', {'100': {'success': True}, '101': {'success': False}})
    c.commit()

    db._init_db()
    cols = {r[1] for r in c.execute('PRAGMA table_info(site_recovery_vms)').fetchall()}
    assert {'failed_over', 'failed_over_at'} <= cols
    # the events are this instance's own (#625): replayed once it acts, not at the start
    assert _state(db) == {100: '', 101: ''}
    assert srw.replay_failover_state() == 1
    assert _state(db) == {100: 'emergency', 101: ''}
    # once: the failback the operator ran since stays, in this process and after a start
    c.execute("UPDATE site_recovery_vms SET failed_over = '' WHERE vmid = 100")
    c.commit()
    assert srw.replay_failover_state() is None
    db._init_db()
    assert srw.replay_failover_state() is None
    assert _state(db) == {100: '', 101: ''}


def _until(cond, seconds=5.0):
    import gevent
    deadline = time.time() + seconds
    while not cond():
        assert time.time() < deadline, 'timed out'
        gevent.sleep(0.02)


def test_a_finishing_worker_leaves_the_next_ones_entry_and_stop():
    from gevent.event import Event
    a_in, a_out, b_in, b_out = Event(), Event(), Event(), Event()
    seen = {}

    def worker(kind, entered, leave):
        with srw._running('px', kind):
            entered.set()
            leave.wait(5)
            seen[kind] = srw._stopping('px')
    ga = gevent.spawn(worker, 'emergency', a_in, a_out)
    a_in.wait(5)
    gb = gevent.spawn(worker, 'failback', b_in, b_out)
    b_in.wait(5)
    assert srw.ask_to_stop('px')
    a_out.set()
    ga.join(5)
    # the one that ran first has gone; what runs now is still known, and its stop holds
    assert srw.run_alive('px') == 'failback' and seen['emergency'] is False
    b_out.set()
    gb.join(5)
    assert seen['failback'] is True and srw.run_alive('px') is None


def test_a_worker_holds_its_plan_from_the_start_not_from_its_first_turn():
    """The plan went into the registry when the worker got its first turn. Until then a
    cancel found nothing running and wrote 'ready' under it, and a cleanup started beside
    it. Nothing here yields, so the worker has not run yet when the checks come."""
    from gevent.event import Event
    gate, seen = Event(), {}

    @srw._on_the_plan('cleanup')
    def work(plan_id):
        gate.wait(5)
        seen['stop'] = srw._stopping(plan_id)

    srapi._safe_spawn_failover(work, 'pq')
    assert srw.run_alive('pq') == 'cleanup'
    assert srapi._safe_spawn_failover(work, 'pq') is False
    assert srw.ask_to_stop('pq')              # a cancel in that window reaches the worker
    gate.set()
    _until(lambda: srw.run_alive('pq') is None)
    assert seen == {'stop': True}
    # counterproof: once it is through, the next one is held and runs
    gate.clear()
    seen.clear()
    assert srapi._safe_spawn_failover(work, 'pq') is True
    gate.set()
    _until(lambda: srw.run_alive('pq') is None)
    assert seen == {'stop': False}


def test_a_worker_that_dies_before_its_first_turn_lets_go_of_the_plan():
    worker = []
    real = gevent.spawn
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(gevent, 'spawn', lambda run: worker.append(real(run)) or worker[-1])
        srapi._safe_spawn_failover(lambda plan_id: None, 'pk')
    assert srw.run_alive('pk')
    worker[0].kill()
    _until(lambda: srw.run_alive('pk') is None)


