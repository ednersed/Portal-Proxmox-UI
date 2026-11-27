"""A replication job waits while a recovery plan has its guest failed over.

Each guest of a plan records where it is (site_recovery_vms.failed_over: '' at the
source, else the failover that moved it). The replica on the target is the running guest
then, and the next run would replace it with the old source, so the job of such a guest
waits for the failback: the scheduler passes it over, a run touches nothing, and a run by
hand is refused. The plan's other guests replicate as before.

Portal Proxmox UI runs no recovery plans (the module was removed); the marks only come
with a database carried over from PegaProx, and they keep holding its jobs.
MK Oct 2026
"""
import time
import types
from unittest.mock import MagicMock

import pytest

import pegaprox.api.vms as vms_api
import pegaprox.background.cross_cluster_replication as xcr
from pegaprox.core import ha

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


def _admin(api, seed):
    return api.as_user(seed.user('root', role='admin'))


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
