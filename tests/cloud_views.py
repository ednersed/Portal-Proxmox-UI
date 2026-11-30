"""The fake of the Cloud browser tests: a server with three guests on two nodes, tasks and the
reads of many pages, an app with a frozen clock, and go(), which opens a page the way a user
does in the Cloud navigation.

It was the pixel guard of the Corporate Redesigned preview (test_corp_redesigned_guard_ui.py),
which went with Corporate and Modern; the tests that drove the pages with its fake keep it here.
LW Oct 2026, Nov 2026
"""
import calendar
import datetime
import json
import os
import re
import time

import pytest

from cloud_nav import cloud_nav

from test_ha_ui import BASE, NODE_METRICS, VM, VM_CONFIG
from test_hardening_custom_profiles_ui import _ProfileServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 2026-10-30 09:00:00 UTC, what Date.now() says in every guarded page
FIXED = calendar.timegm((2026, 10, 30, 9, 0, 0))

CT = dict(VM, vmid=101, name='ct01', type='lxc', cpu=0.02, cpu_percent=2, maxcpu=1, mem=268435456,
          maxmem=1073741824, mem_percent=25, maxdisk=8589934592)
VM_OFF = dict(VM, vmid=102, name='db01', node='pve2', status='stopped', cpu=0, cpu_percent=0, mem=0,
              mem_percent=0, uptime=0)
RESOURCES = [VM, CT, VM_OFF]
METRICS = {'pve1': dict(NODE_METRICS['pve1']),
           'pve2': dict(NODE_METRICS['pve1'], cpu_percent=12.0, mem_percent=35.0, score=55.0)}


def _upid(node, n, kind, vmid, user='root@pam'):
    return f'UPID:{node}:{n:08X}:00000000:{FIXED:08X}:{kind}:{vmid}:{user}:'


# one per state the task bar knows. The running one started long ago, so the rule of #738
# (open the bar for a task the user just started) stays out of it
TASKS = [
    {'upid': _upid('pve1', 1, 'qmigrate', 100), 'node': 'pve1', 'type': 'qmigrate', 'vmid': '100',
     'status': 'running', 'starttime': FIXED - 600, 'user': 'root@pam', 'pegaprox_user': 'admin'},
    {'upid': _upid('pve2', 2, 'vzdump', 102), 'node': 'pve2', 'type': 'vzdump', 'vmid': '102',
     'status': 'stopped', 'exitstatus': 'OK', 'starttime': FIXED - 3600, 'endtime': FIXED - 3300,
     'user': 'root@pam'},
    {'upid': _upid('pve1', 3, 'vzstart', 101), 'node': 'pve1', 'type': 'vzstart', 'vmid': '101',
     'status': 'stopped', 'exitstatus': 'command failed', 'starttime': FIXED - 7200,
     'endtime': FIXED - 7195, 'user': 'root@pam'},
    {'upid': _upid('pve1', 4, 'qmsnapshot', 100, 'admin@pve'), 'node': 'pve1', 'type': 'qmsnapshot',
     'vmid': '100', 'status': 'error', 'starttime': FIXED - 9000, 'endtime': FIXED - 8990,
     'user': 'admin@pve'},
]

# the three reads of the drift sub tab, in the shapes pegaprox/api/drift.py answers (times are
# naive server time). Round 3 builds the preview's drift page on DriftTab, so the classic one is
# guarded too
GUARD_READS = {
    ('GET', '/api/clusters/c1/tasks'): (200, TASKS),
    ('GET', '/api/clusters/c1/vms/pve1/qemu/100/config'): (200, VM_CONFIG),
}

# the Storage Balancing sub tab of the Datastore tab: the datastore list, two storage clusters as
# pegaprox/api/storage.py lists them and the status of the first (an imbalance with one move).
# Round 3 builds the preview's balancing page on this tab, so the classic one is guarded too. Only
# the balancing view is served these, the other views keep the reads they always had
_GIB = 1024 ** 3


def _sb_store(name, kind, total, used, **kw):
    s = {'storage': name, 'type': kind, 'content': 'images,rootdir', 'total': total * _GIB, 'used': used * _GIB,
         'avail': (total - used) * _GIB, 'active': 1, 'enabled': 1, 'shared': True,
         'active_on': ['pve1', 'pve2'], 'inactive_on': []}
    s.update(kw)
    return s


SB_DATASTORES = {'shared': [_sb_store('ceph-a', 'rbd', 1000, 820), _sb_store('ceph-b', 'rbd', 1000, 415),
                            _sb_store('nfs-1', 'nfs', 500, 100), _sb_store('nfs-2', 'nfs', 500, 300)],
                 'local': {'pve1': [], 'pve2': []}, 'nodes': ['pve1', 'pve2'], 'offline_nodes': []}
SB_GROUPS = [
    {'id': 'a1b2c3d4', 'name': 'Ceph pools', 'storages': ['ceph-a', 'ceph-b'], 'threshold': 20, 'enabled': True,
     'auto_balance': True, 'max_concurrent': 1, 'check_interval': 3600, 'last_auto_run': '2026-10-30T08:00:00.000000',
     'created': '2026-10-01T10:00:00.000000', 'type': 'ceph', 'nodes': []},
    {'id': 'e5f6a7b8', 'name': 'NFS shares', 'storages': ['nfs-1', 'nfs-2'], 'threshold': 15, 'enabled': False,
     'auto_balance': False, 'max_concurrent': 1, 'check_interval': 3600, 'last_auto_run': None,
     'created': '2026-10-02T10:00:00.000000', 'type': 'ceph', 'nodes': []},
]
SB_STATUS = {'id': 'a1b2c3d4', 'name': 'Ceph pools', 'enabled': True, 'imbalance': 40.5, 'threshold': 20,
             'storages': [{'storage': 'ceph-a', 'type': 'rbd', 'total': 1000 * _GIB, 'used': 820 * _GIB,
                           'avail': 180 * _GIB, 'usage_percent': 82.0},
                          {'storage': 'ceph-b', 'type': 'rbd', 'total': 1000 * _GIB, 'used': 415 * _GIB,
                           'avail': 585 * _GIB, 'usage_percent': 41.5}],
             'recommendations': [{'type': 'move_disk', 'vmid': 100, 'vm_name': 'web01', 'vm_status': 'running',
                                  'disk': 'scsi0', 'source': 'ceph-a', 'target': 'ceph-b', 'disk_size': 32 * _GIB,
                                  'reason': 'Balance: ceph-a (82.0%) → ceph-b (41.5%)'}],
             '_stats': {'rate_limiter': {}, 'cache': {}, 'cache_hit': False}}
BALANCE_READS = {
    ('GET', '/api/clusters/c1/datastores'): (200, SB_DATASTORES),
    ('GET', '/api/clusters/c1/storage-clusters'): (200, SB_GROUPS),
    ('GET', '/api/clusters/c1/storage-clusters/a1b2c3d4/status'): (200, SB_STATUS),
}

# Round 11 draws Restore tests anew in Corporate Redesigned (Datastore sub tab), so the classic panel is
# guarded with every read it makes: the report, the assurance, the settings and the weekly run,
# in the shapes pegaprox/api/pbs.py answers (times fixed to FIXED)


def _rt_row(vmid, name, state, **kw):
    r = {'vmid': vmid, 'name': name, 'type': 'qemu', 'node': 'pve1', 'tags': [], 'state': state,
         'last_test_at': None, 'last_result': None, 'last_success_at': None, 'last_success_age_days': None,
         'tested_backup_at': None, 'tested_backup_age_hours': None, 'measured_seconds': None, 'rto_seconds': None,
         'rto_state': 'none', 'newest_backup_at': '2026-10-30T02:00:00', 'newest_backup_age_hours': 7.0,
         'backup_count': 4, 'sla_hours': 24, 'rpo_state': 'ok', 'last_failure_at': None, 'last_failure_cause': None,
         'cluster_id': 'c1', 'cluster_name': 'Testi'}
    r.update(kw)
    return r


RT_ROWS = [
    _rt_row(101, 'db01', 'failing', tags=['critical'], last_test_at='2026-10-29T04:10:00', last_result='failed',
            last_failure_at='2026-10-29T04:10:00', last_failure_cause='port 5432: nothing listens',
            rpo_state='breached', newest_backup_age_hours=30.0),
    _rt_row(102, 'mail01', 'never', rpo_state='no_backup', backup_count=0, newest_backup_at=None,
            newest_backup_age_hours=None),
    _rt_row(100, 'web01', 'ok', tags=['critical', 'web'], last_test_at='2026-10-28T16:05:00',
            last_success_at='2026-10-28T16:05:00', last_success_age_days=1.7, tested_backup_at='2026-10-28T02:00:00',
            tested_backup_age_hours=55.0, measured_seconds=245.0, rto_seconds=600, rto_state='met', last_result='passed'),
]
RT_REPORT = {'cluster_id': 'c1', 'cluster_name': 'Testi', 'backups_read_at': '2026-10-30T08:55:00', 'backups_state': 'ok',
             'sla_hours': 24, 'stale_days': 30, 'guests': RT_ROWS,
             'summary': {'ok': 1, 'stale': 0, 'failing': 1, 'never': 1, 'rto_missed': 0, 'total': 3, 'rpo_breached': 1,
                         'no_backup': 1},
             'settings': {'rto_minutes': 10, 'isolation': 'link_down', 'test_bridge': '', 'test_storage': '',
                          'boot_timeout': 180, 'agent': 'auto', 'ports': [], 'command': ''}}
RT_SETTINGS = {'cluster': {'rto_minutes': 10, 'agent': 'auto', 'ports': [22], 'command': '', 'isolation': 'link_down',
                           'test_bridge': '', 'test_storage': '', 'boot_timeout': 180, 'critical_tags': ['critical']},
               'guests': [{'scope': 'guest', 'scope_key': '101', 'rto_minutes': 5, 'agent': None, 'ports': [5432],
                           'command': 'pg_isready', 'updated_at': '2026-10-29T10:00:00', 'updated_by': 'admin'}],
               'tags': [{'scope': 'tag', 'scope_key': 'web', 'rto_minutes': None, 'agent': 'require', 'ports': [443],
                         'command': None, 'updated_at': '2026-10-29T10:00:00', 'updated_by': 'admin'}],
               'can_edit': True, 'limits': {}}
RT_GUESTS = [dict(r, critical='critical' in r['tags'], agent_ok=r['vmid'] == 100, app_ok=False,
                  proof='not_proven', confirmation=None,
                  missing=['application_check'] if r['vmid'] == 100 else ['restore_test', 'agent_check', 'application_check'],
                  gaps={100: ['no_app_checks'], 101: ['app_failing', 'backup_old'], 102: ['no_backup']}[r['vmid']])
             for r in RT_ROWS]
RT_GUESTS[1]['confirmation'] = {'id': '0123456789abcdef', 'vmid': 102, 'text': 'Restored by hand', 'confirmed_by': 'admin',
                                'confirmed_at': '2026-10-29T10:00:00', 'expires_at': '2026-11-29T10:00:00',
                                'revoked_at': None, 'revoked_by': None, 'active': True}
RT_ASSURANCE = {'cluster_id': 'c1', 'cluster_name': 'Testi', 'stale_days': 30, 'backups_state': 'ok',
                'critical_tags': ['critical'],
                'coverage': {'critical': {'total': 2, 'proven': 0, 'not_proven': 2, 'percent': 0.0},
                             'all': {'total': 3, 'proven': 0, 'not_proven': 3, 'percent': 0.0}},
                'gap_counts': {'app_failing': 1, 'no_app_checks': 1, 'backup_old': 1, 'no_backup': 1},
                'gaps': [{'kind': k, 'vmid': g['vmid'], 'name': g['name'], 'critical': g['critical'], 'cluster_id': 'c1',
                          'cluster_name': 'Testi'} for g in RT_GUESTS for k in g['gaps']],
                'plan_gaps': [], 'gaps_truncated': False, 'guests': RT_GUESTS}
RT_POLICY = {'enabled': True, 'weekly_count': 5, 'day': 'sun', 'hour': 4, 'scope': 'latest_per_vm', 'max_age_days': 30,
             'max_backup_gb': 32, 'confirmed_at': FIXED - 30 * 86400}
RT_STATUS = {'policy': RT_POLICY, 'next_run': '2026-11-01T04:00:00', 'running': False, 'timezone': 'Europe/Vienna',
             'last_run': {'slot': '2026-10-25T04:00:00', 'state': 'done', 'started_at': FIXED - 5 * 86400 - 18000,
                          'finished_at': FIXED - 5 * 86400 - 16200, 'reason': '',
                          'picked': [{'cluster_id': 'c1', 'vmid': 101, 'volid': 'pbs:backup/vm/101/a'},
                                     {'cluster_id': 'c1', 'vmid': 100, 'volid': 'pbs:backup/vm/100/a'}],
                          'results': [{'cluster_id': 'c1', 'vmid': 103, 'name': 'big01', 'status': 'skipped',
                                       'reason': 'too_large', 'size': 80 * _GIB, 'limit_gb': 32, 'cause': ''},
                                      {'cluster_id': 'c1', 'vmid': 101, 'name': 'db01', 'status': 'failed',
                                       'cause': 'port 5432: nothing listens', 'task_id': 't1', 'measured_seconds': None},
                                      {'cluster_id': 'c1', 'vmid': 100, 'name': 'web01', 'status': 'passed', 'cause': '',
                                       'task_id': 't2', 'measured_seconds': 245.0, 'rto_met': True}],
                          'counts': {'picked': 2, 'passed': 1, 'failed': 1, 'skipped': 1}}}
RT_READS = {
    ('GET', '/api/clusters/c1/datastores'): (200, SB_DATASTORES),
    ('GET', '/api/clusters/c1/storage-clusters'): (200, []),
    ('GET', '/api/clusters/c1/recovery-report'): (200, RT_REPORT),
    ('GET', '/api/clusters/c1/recovery-assurance'): (200, RT_ASSURANCE),
    ('GET', '/api/clusters/c1/recovery-settings'): (200, RT_SETTINGS),
    ('GET', '/api/pbs/verify-schedule/status'): (200, RT_STATUS),
    ('GET', '/api/pbs/verify-schedule'): (200, RT_POLICY),
}

# Round 11 draws Backup SLA anew in Corporate Redesigned (Datastore sub tab), so the classic sub tab is
# guarded with its read in the shape pegaprox/api/clusters.py answers: one guest per state (expired,
# missing, at risk, compliant), ages on the fixed clock


def _sla_vm(vmid, name, status, age, source='pbs', vtype='vm', node='pve1', power='running'):
    ts = FIXED - int(age * 3600) if age is not None else 0
    return {'vmid': str(vmid), 'type': vtype, 'name': name, 'node': node, 'status': power, 'last_backup_ts': ts,
            'age_hours': age, 'sla_status': status, 'backup_source': source if age is not None else None}


SLA_VMS = [_sla_vm(101, 'db01', 'breached', 30.0), _sla_vm(102, 'mail01', 'no-backup', None, node='pve2', power='stopped'),
           _sla_vm(103, 'proxy01', 'warning', 20.5, source='local', vtype='ct'), _sla_vm(100, 'web01', 'ok', 7.0)]
SLA_REPORT = {'enabled': True, 'max_age_hours': 24, 'now': FIXED, 'cluster_id': 'c1',
              'summary': {'total': 4, 'ok': 1, 'warning': 1, 'breached': 1, 'no_backup': 1, 'disabled': 0,
                          'compliance_pct': 25.0},
              'vms': SLA_VMS}
SLA_READS = {
    ('GET', '/api/clusters/c1/datastores'): (200, SB_DATASTORES),
    ('GET', '/api/clusters/c1/storage-clusters'): (200, []),
    ('GET', '/api/clusters/c1/backup-sla'): (200, SLA_REPORT),
}

# Round 11 draws ISO Sync anew in Corporate Redesigned (Datastore sub tab), so the classic sub tab is
# guarded with its read in the shape get_content_sync_status (pegaprox/core/manager.py) answers: the
# online nodes, one file on every node, one missing on a node, one on a second storage
SYNC_STATUS = {'nodes': ['pve1', 'pve2'],
               'files': [{'name': 'debian-12.7.0-amd64-netinst.iso', 'storage': 'local', 'size': 658505728},
                         {'name': 'ubuntu-24.04.1-live-server-amd64.iso', 'storage': 'local', 'size': 2773874688},
                         {'name': 'virtio-win-0.1.262.iso', 'storage': 'isos', 'size': 739573760}],
               'matrix': {'local:debian-12.7.0-amd64-netinst.iso': {'pve1': True, 'pve2': True},
                          'local:ubuntu-24.04.1-live-server-amd64.iso': {'pve1': True, 'pve2': False},
                          'isos:virtio-win-0.1.262.iso': {'pve1': False, 'pve2': True}}}
# the storages of each node as /datastores lists them (pegaprox/api/vms.py): 'local' on both nodes,
# 'isos' on pve2 only, one shared storage with images
def _sync_local(name, content='iso,vztmpl,backup', **kw):
    return dict({'storage': name, 'type': 'dir', 'content': content, 'total': 100 * _GIB, 'used': 40 * _GIB,
                 'avail': 60 * _GIB, 'used_fraction': 0.4, 'active': 1, 'enabled': 1, 'shared': False,
                 'path': f'/var/lib/{name}', 'nodes': ''}, **kw)


SYNC_DATASTORES = {'shared': [_sb_store('nfs-iso', 'nfs', 500, 100, content='iso,images')],
                   'local': {'pve1': [_sync_local('local')], 'pve2': [_sync_local('local'), _sync_local('isos', 'iso')]},
                   'nodes': ['pve1', 'pve2'], 'offline_nodes': []}
SYNC_READS = {
    ('GET', '/api/clusters/c1/datastores'): (200, SYNC_DATASTORES),
    ('GET', '/api/clusters/c1/storage-clusters'): (200, []),
    ('GET', '/api/clusters/c1/iso-sync/status'): (200, SYNC_STATUS),
    ('GET', '/api/clusters/c1/iso-sync/last-result'): (200, {}),
}


TOP_VMS = [{'vmid': 100, 'name': 'web01', 'node': 'pve1', 'type': 'qemu', 'cpu': 0.05, 'mem': 1073741824,
            'maxmem': 4294967296, 'mem_percent': 25.0},
           {'vmid': 101, 'name': 'ct01', 'node': 'pve1', 'type': 'lxc', 'cpu': 0.02, 'mem': 268435456,
            'maxmem': 1073741824, 'mem_percent': 25.0}]
ALERT_STATUS = {'cluster': {'name': 'testi', 'quorate': True, 'standalone': False, 'version': 4},
                'nodes': {'online': 1, 'offline': 1, 'total': 2},
                'guests': {'vms': {'running': 1, 'stopped': 1, 'total': 2}, 'containers': {'running': 1, 'stopped': 0, 'total': 1}},
                'resources': {'cpu': {'total': 16, 'used': 2.4, 'percent': 15.0},
                              'memory': {'total': 64 * _GIB, 'used': 20 * _GIB, 'percent': 31.2},
                              'storage': {'total': 1024 * _GIB, 'used': 300 * _GIB, 'percent': 29.3}},
                'hardware': {'health': 'warning', 'degraded': 1, 'checked': 2}}
ALERT_READS = {
    ('GET', '/api/clusters/c1/ha/status'): (200, {'nodes': {
        'pve1': {'status': 'online', 'last_seen': '2026-10-30T08:59:50', 'consecutive_failures': 0},
        'pve2': {'status': 'offline', 'last_seen': '2026-10-30T08:55:00', 'consecutive_failures': 3}}}),
    ('GET', '/api/clusters/c1/datacenter/status'): (200, ALERT_STATUS),
}


# round 4: the Timeline tab of a cluster. The preview opens it with a kind and a severity picked, so
# the classic one is guarded with rows drawn (times relative to the frozen clock, server shapes of
# pegaprox/api/timeline.py)
def _tl_time(sec_ago):
    return datetime.datetime.fromtimestamp(FIXED - sec_ago, tz=datetime.timezone.utc).isoformat()


def _tl_event(eid, kind, sec_ago, severity, what, title='', node=None, guest=None, guest_name='', params=None):
    return {'id': eid, 'kind': kind, 'time': _tl_time(sec_ago), 'severity': severity, 'cluster': 'c1', 'node': node,
            'guest': guest, 'guest_name': guest_name, 'title': title, 'details': '', 'what': what,
            'params': params or {}, 'source': {'route': '', 'id': eid}, 'anchor': False, 'shortly_before': []}


TIMELINE_READS = {('GET', '/api/timeline'): (200, {
    'events': [_tl_event('node:3', 'node', 300, 'critical', 'node.offline', node='pve2',
                         params={'node': 'pve2', 'previous': 'online'}),
               _tl_event('alert:a1', 'alert', 900, 'warning', 'alert.fired', 'web01 CPU above 80%', guest=100,
                         guest_name='web01'),
               _tl_event('task:u1', 'task', 1800, 'info', 'task', 'qmstart 100', node='pve1', guest=100,
                         guest_name='web01', params={'type': 'qmstart', 'status': 'OK'})],
    'next_before': None, 'sources': {}, 'correlation': {'window_minutes': 10, 'note': ''}})}


# round 4: the Update Manager of the cluster Settings tab, expanded with the package list of pve1 open.
# Its last check is in the browser's copy (updateCheck_<id>, an hour old), so the section shows it and
# fires no check of its own; the status poll answers no run, the schedule its default row (shapes of
# pegaprox/api/settings.py and schedules.py). The preview puts a link card there and draws the Update
# Manager as an Automation sub tab, so the classic one is guarded as it opens
UPD_PKGS = [{'Package': 'pve-manager', 'OldVersion': '9.0.3', 'Version': '9.0.10', 'Origin': 'Proxmox', 'Section': 'admin'},
            {'Package': 'proxmox-kernel-6.14', 'OldVersion': '6.14.8-2', 'Version': '6.14.11-1', 'Origin': 'Proxmox', 'Section': 'kernel'},
            {'Package': 'libssl3', 'OldVersion': '3.0.15-1~deb12u1', 'Version': '3.0.17-1~deb12u2', 'Origin': 'Debian', 'Section': 'libs'}]
UPD_SUMMARY = {'total_updates': 3, 'nodes_with_updates': 1, 'nodes_failed': 0, 'total_nodes': 2, 'pbs_with_updates': 0,
               'total_pbs': 0, 'checked_at': '2026-10-30 08:00:00'}
UPD_NODES = {'pve1': {'success': True, 'updates': UPD_PKGS, 'count': 3, 'retries': 0, 'channel': 'no-subscription',
                      'repo_warnings': 0, 'subscription': 'notfound'},
             'pve2': {'success': True, 'updates': [], 'count': 0, 'retries': 0, 'channel': 'no-subscription',
                      'repo_warnings': 0, 'subscription': 'notfound'}}
UPD_READS = {
    ('GET', '/api/clusters/c1/updates/status'): (200, {'success': True, 'rolling_update': None, 'last_check': '2026-10-30 08:00:00'}),
    ('GET', '/api/clusters/c1/updates/schedule'): (200, {
        'enabled': False, 'schedule_type': 'recurring', 'day': 'sunday', 'time': '03:00', 'include_reboot': True,
        'skip_evacuation': False, 'skip_up_to_date': True, 'evacuation_timeout': 1800, 'migrate_templates': False,
        'relax_anti_affinity': False, 'last_run': None, 'next_run': None}),
    ('GET', '/api/alert-channels'): (200, []),
}
UPD_STORAGE = {'updateCheck_c1': json.dumps({'time': '2026-10-30T08:00:00.000Z', 'summary': UPD_SUMMARY, 'nodes': UPD_NODES})}

# round 4: the performance charts of a node and a guest with their RRD answered (70 slots of the hour
# preset as PVE gives them, a stretch without samples, the two newest slots still empty, the PSI series of
# PVE 9; shapes of get_node_rrddata / get_vm_rrd in pegaprox/core/manager.py). The preview adds options to
# the shared LineChart, so the classic charts are guarded drawn: classic Corporate node Monitor and guest
# summary, the Modern node dialog and metrics dialog, the Cloud metrics dialog
_PERF_TS = [FIXED - 60 * (71 - i) for i in range(70)]


def _perf_wave(base, spread, gap=(30, 34)):
    vals = [round(base + spread * (((i * 7) % 11) / 10.0), 2) for i in range(70)]
    return [None if gap[0] <= i < gap[1] or i >= 68 else v for i, v in enumerate(vals)]


_PERF_PSI = {'pressurecpusome': _perf_wave(1, 2), 'pressurecpufull': _perf_wave(0, 0.5),
             'pressurememorysome': _perf_wave(0.5, 1), 'pressurememoryfull': _perf_wave(0, 0.3),
             'pressureiosome': _perf_wave(2, 3), 'pressureiofull': _perf_wave(1, 2)}
PERF_NODE_RRD = {'timeframe': 'hour', 'node': 'pve1', 'timestamps': _PERF_TS, 'metrics': dict({
    'cpu': _perf_wave(8, 20), 'memory': _perf_wave(40, 6), 'swap': _perf_wave(2, 0.5), 'iowait': _perf_wave(0.5, 3),
    'loadavg': _perf_wave(0.4, 1.2), 'net_in': _perf_wave(120, 80), 'net_out': _perf_wave(60, 50),
    'rootfs': _perf_wave(31, 0.2)}, **_PERF_PSI)}
PERF_GUEST_RRD = {'timeframe': 'hour', 'vmid': 100, 'node': 'pve1', 'type': 'qemu', 'timestamps': _PERF_TS, 'metrics': dict({
    'cpu': _perf_wave(4, 30), 'memory': _perf_wave(45, 10), 'disk_read': _perf_wave(20000, 90000),
    'disk_write': _perf_wave(50000, 120000), 'net_in': _perf_wave(3000, 9000), 'net_out': _perf_wave(1500, 4000)}, **_PERF_PSI)}
PERF_READS = {('GET', '/api/clusters/c1/nodes/pve1/rrddata'): (200, PERF_NODE_RRD)}
PERF_READS.update({('GET', f'/api/clusters/c1/vms/pve1/qemu/100/rrd/{tf}'): (200, PERF_GUEST_RRD)
                   for tf in ('hour', 'day', 'week', 'month', 'year')})

NODE_IP = {'ip': '10.0.0.11', 'node': 'pve1', 'source': 'corosync'}


CFG_RAW = {'name': 'web01', 'tags': 'prod;web', 'description': 'Web front end\n\n**behind** the proxy',
           'cores': 2, 'sockets': 2, 'cpu': 'x86-64-v2-AES,flags=+aes;-pcid', 'memory': '8192', 'balloon': '2048',
           'numa': 1, 'bios': 'ovmf', 'machine': 'pc-q35-8.1', 'scsihw': 'virtio-scsi-single', 'vga': 'std',
           'efidisk0': 'local-lvm:vm-100-disk-1,efitype=4m,pre-enrolled-keys=1,size=4M',
           'scsi0': 'local-lvm:vm-100-disk-0,iothread=1,size=32G', 'ide2': 'none,media=cdrom',
           'net0': 'virtio=BC:24:11:AA:BB:CC,bridge=vmbr0,firewall=1', 'onboot': 1, 'protection': 0,
           'agent': '1,fstrim_cloned_disks=1', 'hotplug': 'network,disk,usb', 'ostype': 'l26',
           'boot': 'order=scsi0;ide2;net0', 'cpuunits': 200, 'startup': 'order=2,up=30', 'tablet': 0,
           'meta': 'creation-qemu=8.1.5,ctime=1700000000', 'digest': 'x'}
CFG_RICH = {
    'general': {'name': 'web01', 'description': CFG_RAW['description'], 'tags': CFG_RAW['tags'], 'vmgenid': ''},
    'hardware': {'cores': 2, 'sockets': 2, 'cpu': CFG_RAW['cpu'], 'memory': '8192', 'balloon': '2048', 'numa': 1,
                 'vga': 'std', 'machine': 'pc-q35-8.1', 'bios': 'ovmf', 'scsihw': 'virtio-scsi-single'},
    'disks': [{'id': 'scsi0', 'value': CFG_RAW['scsi0'], 'storage': 'local-lvm', 'size': '32G', 'format': '', 'cache': '',
               'iothread': 1, 'ssd': 0, 'volume': 'vm-100-disk-0'},
              {'id': 'efidisk0', 'value': CFG_RAW['efidisk0'], 'storage': 'local-lvm', 'size': '4M', 'format': '',
               'cache': '', 'iothread': 0, 'ssd': 0, 'volume': 'vm-100-disk-1'},
              {'id': 'ide2', 'value': CFG_RAW['ide2'], 'storage': '', 'size': '', 'media': 'cdrom', 'volume': 'none'}],
    'networks': [{'id': 'net0', 'value': CFG_RAW['net0'], 'bridge': 'vmbr0', 'firewall': 1, 'tag': '', 'rate': '',
                  'mtu': '', 'queues': '', 'link_down': False, 'model': 'virtio', 'macaddr': 'BC:24:11:AA:BB:CC'}],
    'options': {'onboot': 1, 'boot': CFG_RAW['boot'], 'bootdisk': '', 'ostype': 'l26', 'agent': CFG_RAW['agent'],
                'protection': 0, 'tablet': 0, 'hotplug': CFG_RAW['hotplug'], 'acpi': 1, 'kvm': 1, 'smbios1': ''},
    'unused_disks': [], 'raw': CFG_RAW, 'status': {'status': 'running', 'cpu': 0.031, 'mem': 3 * 1024 ** 3},
    'vmid': 100, 'node': 'pve1', 'type': 'qemu', 'lock': {'locked': False}}
CFG_READS = {('GET', '/api/clusters/c1/vms/pve1/qemu/100/config'): (200, CFG_RICH)}
# the tab each configuration view shows, and a text that is on it once it is drawn
CFG_TABS = {'config': ('Hardware', 'Sockets'), 'config_general': (None, 'behind'),
            'config_hardware': ('Hardware', 'Sockets'), 'config_options': ('Options', 'Boot Order'),
            # round 5, B3: the Disks and the Network tab with the rich config
            'config_disks': ('Disks', 'vm-100-disk-0'), 'config_network': ('Network', 'BC:24:11:AA:BB:CC')}

# the pages go() opens, and the reads each of them needs on top of GUARD_READS
VIEWS = ['dashboard', 'settings', 'node', 'vms', 'vm', 'compliance', 'balancing', 'recovery', 'sla', 'sync',
         *CFG_TABS, 'topology', 'tasks', 'timeline', 'updates', 'vmperf']
VIEW_READS = {**{v: CFG_READS for v in CFG_TABS},
              'balancing': BALANCE_READS, 'recovery': RT_READS, 'sla': SLA_READS, 'sync': SYNC_READS,
              'timeline': TIMELINE_READS, 'updates': UPD_READS, 'vmperf': PERF_READS}
# the guest list with names long enough to make the table wider than the page at 1280 px (#1225)
VIEW_RESOURCES = {'vms': [dict(VM, vmid=200 + i, name=f'web-server-with-a-longer-name-{i:02d}', id=f'qemu/{200 + i}')
                          for i in range(4)] + [VM_OFF]}
VIEW_STORAGE = {'updates': UPD_STORAGE}


class _GuardServer(_ProfileServer):
    """The profile fake (hardening, compliance) with more guests, two nodes, tasks, and the
    bundle under test at /."""

    def __init__(self, bundle=None, extra=None, resources=None, metrics=None, **kw):
        reads = dict(GUARD_READS)
        reads.update(extra or {})
        super().__init__(extra=reads, **kw)
        self.resources = list(RESOURCES if resources is None else resources)
        self.metrics = dict(METRICS if metrics is None else metrics)
        self.bundle = bundle

    def handle(self, route):
        path = re.sub(r'^https?://[^/]+', '', route.request.url).split('?')[0]
        if self.bundle is not None and route.request.url.startswith(BASE) and path in ('/', '/index.html'):
            return route.fulfill(status=200, body=self.bundle, headers={'Content-Type': 'text/html; charset=utf-8'})
        return super().handle(route)


class _GuardApp:
    """_App of test_ha_ui with a frozen clock and a theme picked before the first paint."""

    def __init__(self, browser, server, corp_theme='', storage=None, viewport=(1600, 1000)):
        self.server = server
        self.ctx = browser.new_context(viewport={'width': viewport[0], 'height': viewport[1]})
        # a number would be read as seconds here, a datetime is unambiguous
        self.ctx.clock.set_fixed_time(datetime.datetime.fromtimestamp(FIXED, tz=datetime.timezone.utc))
        seed = {'pegaprox-shortcuts-hint-shown': '1'}
        if corp_theme:
            seed['corp-theme'] = corp_theme
        seed.update(storage or {})
        self.ctx.add_init_script("""(() => { try {
            if (sessionStorage.getItem('guard-seeded')) return;
            sessionStorage.setItem('guard-seeded', '1');
            for (const u of ['admin', 'viewer']) localStorage.setItem('pegaprox_sponsor_v2:' + u, String(Date.now() + 1e10));
            const seed = %s;
            for (const k of Object.keys(seed)) localStorage.setItem(k, seed[k]);
        } catch (e) {} })();""" % json.dumps(seed))
        self.page = self.ctx.new_page()
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(f'pageerror: {e}'))
        self.page.on('console', self._console)
        self.page.route('**/*', server.handle)
        self.page.goto(BASE + '/', wait_until='load')
        self.wait_for_app()
        # no transitions: an element that grows (the task bar, 300 ms) must not leave a row
        # half a pixel off when a busy machine renders it mid-way. Rest states are untouched
        self.page.add_style_tag(content='*, *::before, *::after { transition: none !important; }')
        self.ready = time.time()

    def _console(self, msg):
        if msg.type == 'error' and 'Failed to load resource' not in msg.text and 'net::ERR' not in msg.text:
            self.errors.append(f'console: {msg.text[:300]}')

    def wait_for_app(self):
        self.page.wait_for_function(
            '() => document.querySelector("header") || document.querySelector(".cloud-shell")', timeout=30000)
        self.page.wait_for_timeout(500)

    def open_settings(self):
        self.page.evaluate('document.activeElement && document.activeElement.blur()')
        self.page.keyboard.press('g')
        self.page.keyboard.press(',')
        self.page.get_by_text('Portal Proxmox UI Settings').first.wait_for(timeout=5000)

    def close(self):
        self.ctx.close()


# the fake answers no event stream, and ConnectionLostBanner (ui.js) shows 4 s after that is
# known: every shot waits for it, so no view is taken a moment before or after it appears
BANNER_AFTER = 5.0


def _settle(app, tries=14):
    """The screenshot once two in a row agree: every fetch answered and every list drawn."""
    page = app.page
    page.mouse.move(0, 0)
    wait = BANNER_AFTER - (time.time() - app.ready)
    if wait > 0:
        page.wait_for_timeout(int(wait * 1000))
    prev = None
    for _ in range(tries):
        page.wait_for_timeout(300)
        png = page.screenshot(animations='disabled', caret='hide')
        if png == prev:
            return png
        prev = png
    return prev


# Chromium decodes images and rasters tiles off the main thread by default; then a flag image
# or a gradient edge can land a few anti-aliased pixels apart from one load to the next. These
# switches make it draw everything on the spot, the same way every time
DETERMINISTIC = ['--disable-gpu', '--disable-partial-raster', '--disable-checker-imaging',
                 '--disable-skia-runtime-opts', '--force-color-profile=srgb', '--disable-lcd-text',
                 '--run-all-compositor-stages-before-draw', '--disable-threaded-animation',
                 '--disable-threaded-scrolling', '--disable-image-animation-resync']


@pytest.fixture(scope='module')
def browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip('Playwright is not installed')
    try:
        pw = sync_playwright().start()
    except Exception as e:
        pytest.skip(f'Playwright does not start here: {e}')
    try:
        br = pw.chromium.launch(headless=True, args=DETERMINISTIC)
    except Exception as e:
        pw.stop()
        pytest.skip(f'no Chromium for Playwright: {e}')
    yield br
    br.close()
    pw.stop()


# --- the views ---------------------------------------------------------------------------------

def _exact(text):
    return re.compile(r'^\s*' + re.escape(text) + r'\s*$')


def _settled(locator, tries=20):
    """The element once it stays put. A click scrolls it into view, and a page that is still
    laying itself out (a busy machine) would be scrolled to a different spot for each bundle."""
    locator.wait_for(timeout=8000)
    prev = None
    for _ in range(tries):
        box = locator.bounding_box()
        if box is not None and box == prev:
            break
        prev = box
        locator.page.wait_for_timeout(150)
    return locator


def _cloud_nav(page, label):
    cloud_nav(page, _exact(label))


def _cloud_menu_item(page, label):
    # not a mouse click: a base bundle from before the menu moved to the body cuts it off inside the
    # card, and Playwright scrolls the card to reach it, whose scroll event then closes the menu
    page.locator('.cloud-menu-item', has_text=_exact(label)).first.dispatch_event('click')


def _balancing_drawn(page):
    # the classic sub tab with the first storage cluster open: its toggles, bars and the one move
    page.locator('button', has_text=_exact('Storage Balancing')).first.click()
    page.get_by_text('NFS shares').first.wait_for(timeout=8000)
    page.locator('div.cursor-pointer', has=page.locator('span', has_text=_exact('Ceph pools'))).first.click()
    page.get_by_text('40.5%').first.wait_for(timeout=8000)
    page.get_by_text('Balance: ceph-a').first.wait_for(timeout=8000)


def _recovery_drawn(page):
    # round 11: the classic Restore tests sub tab with every read answered: the weekly run, the
    # assurance tiles, the settings with their rules and the guest table
    page.locator('[data-rtest-tab]').first.click()
    page.locator('[data-rtest-row="100"]').first.wait_for(timeout=8000)
    page.locator('[data-rasr-tile="critical"]').first.wait_for(timeout=8000)
    page.locator('[data-rtest-rule="tag:web"]').first.wait_for(timeout=8000)
    page.locator('[data-rtest-skip="103"]').first.wait_for(timeout=8000)


def _sla_drawn(page):
    # round 11: the classic Backup SLA sub tab with its read answered: the target, the five tiles and
    # one guest per state
    page.locator('button', has_text=_exact('Backup SLA')).first.click()
    page.get_by_text('no-backup', exact=True).first.wait_for(timeout=8000)
    page.get_by_text('proxy01', exact=True).first.wait_for(timeout=8000)
    page.get_by_text('25%', exact=True).first.wait_for(timeout=8000)


def _sync_drawn(page):
    # round 11: the classic ISO Sync sub tab with its read answered: the node columns, a file on every
    # node, one missing on each node
    page.locator('button', has_text=_exact('ISO Sync')).first.click()
    page.get_by_text('virtio-win-0.1.262.iso', exact=True).first.wait_for(timeout=8000)
    page.get_by_text('ubuntu-24.04.1-live-server-amd64.iso', exact=True).first.wait_for(timeout=8000)


def _config_drawn(page, view='config'):
    # the guest's configuration dialog on its hardware tab. Round 3 lets the preview open it on
    # a tab of its choice, so the classic dialog is guarded as it opens and as it switches.
    # Round 5: the General tab as it opens and the Options tab, with the rich config
    tab, mark = CFG_TABS[view]
    page.locator('input[value="web01"]').first.wait_for(timeout=8000)
    if tab:
        page.locator('button', has_text=_exact(tab)).last.click()
    page.get_by_text(mark).first.wait_for(timeout=8000)


def _timeline_drawn(page):
    # round 4: the cluster's Timeline tab with its three rows
    page.locator('[data-tl-row="node:3"]').first.wait_for(timeout=8000)
    page.locator('[data-tl-row="task:u1"]').first.wait_for(timeout=8000)


def _updates_drawn(page):
    # round 4: the Update Manager section opened, with the package list of pve1 under its card
    head = page.locator('h3', has_text=_exact('Update Manager')).first
    head.wait_for(timeout=8000)
    page.get_by_text('3 Updates available', exact=False).first.wait_for(timeout=8000)
    card = page.locator('div.bg-proxmox-card', has=head).first
    _settled(head).click()
    _settled(card.locator('span', has_text=_exact('pve1')).first).click()
    card.get_by_text('proxmox-kernel-6.14').first.wait_for(timeout=8000)
    head.scroll_into_view_if_needed()


def _charts_drawn(page, n):
    # round 4: n Chart.js charts drawn on their canvases
    page.wait_for_function('(n) => [...document.querySelectorAll("canvas")].filter(c => window.Chart && window.Chart.getChart(c)).length >= n',
                           arg=n, timeout=10000)


def go(app, view):
    """Open a view the way a user would, in the Cloud navigation."""
    page = app.page
    if view == 'dashboard':
        return
    if view == 'settings':
        page.locator('button[title="Settings"]').first.click()
        page.get_by_text('Portal Proxmox UI Settings').first.wait_for(timeout=5000)
        return
    if view == 'node':
        _cloud_nav(page, 'Hosts')
    elif view == 'vms':
        _cloud_nav(page, 'Virtual Machines')
        page.locator('.cloud-table-row').first.wait_for(timeout=8000)
    elif view == 'vm':
        _cloud_nav(page, 'Virtual Machines')
        page.locator('.cloud-table-row', has_text='web01').first.click()
    elif view == 'compliance':
        _cloud_nav(page, 'Compliance')
        page.get_by_text('pve1', exact=True).first.wait_for(timeout=8000)
    elif view == 'balancing':
        _cloud_nav(page, 'Storage Config')
        _balancing_drawn(page)
    elif view == 'recovery':
        _cloud_nav(page, 'Storage Config')
        _recovery_drawn(page)
    elif view == 'sla':
        _cloud_nav(page, 'Storage Config')
        _sla_drawn(page)
    elif view == 'sync':
        _cloud_nav(page, 'Storage Config')
        _sync_drawn(page)
    elif view in CFG_TABS:
        _cloud_nav(page, 'Virtual Machines')
        page.locator('.cloud-table-row', has_text='web01').first.locator('button').last.click()
        _cloud_menu_item(page, 'Edit')
        _config_drawn(page, view)
    elif view == 'topology':
        _cloud_nav(page, 'Topology')
    elif view == 'tasks':
        _cloud_nav(page, 'Tasks')
    elif view == 'timeline':
        _cloud_nav(page, 'Timeline')
        _timeline_drawn(page)
    elif view == 'updates':
        _cloud_nav(page, 'Update Manager')
        _updates_drawn(page)
    elif view == 'vmperf':
        _cloud_nav(page, 'Virtual Machines')
        page.locator('.cloud-table-row', has_text='web01').first.locator('button').last.click()
        _cloud_menu_item(page, 'Metrics')
        _charts_drawn(page, 9)
    else:
        raise ValueError(f'no way to {view} in Cloud')


def open_config(page, name='web01'):
    """The configuration dialog of a guest: its Cloud page, then Actions, Edit."""
    _cloud_nav(page, 'Virtual Machines')
    page.locator('.cloud-table-row', has_text=name).first.click()
    page.locator('.cloud-detail-actions button[title="Actions"]').click()
    _cloud_menu_item(page, 'Edit')
    page.locator(f'input[value="{name}"]').first.wait_for(timeout=8000)


def open_host(page, node='pve1', tab=None):
    """The host dialog of a node: its card on the Hosts page, Actions, Manage host; then a tab of it."""
    _cloud_nav(page, 'Hosts')
    card = page.locator('.cloud-node-card', has_text=node).first
    card.wait_for(timeout=8000)
    card.locator('button[title="Actions"]').first.click()
    _cloud_menu_item(page, 'Manage host')
    if tab:
        page.locator('button', has_text=_exact(tab)).last.click()
