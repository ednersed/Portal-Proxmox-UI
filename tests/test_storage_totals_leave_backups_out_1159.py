"""The storage figure of a cluster is the room for VM and CT disks (#1159).

A PBS datastore or a share that only takes backups, ISOs and templates was added to the
storage total of a cluster like any other storage: an 80 TB PBS next to 4 TB of guest storage
showed up as 84 TB. Only a storage whose content names images or rootdir counts now. Two
places add storage up: GET /api/clusters/<id>/datacenter/status (the All Clusters overview,
the cluster group view, the Datacenter summary and the Cloud dashboard read it), which also
counted a shared storage once per node, and the Cluster Storage card of the Corporate cluster
overview (removed with Corporate, and its runtime test with it). Lists of storages and the
per-storage Prometheus series keep every storage.
"""
import os
import types

import pytest

from pegaprox.api.helpers import guest_storage_totals, holds_guest_disks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GiB = 1024 ** 3
CID = 'c1'


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


# --- the rule ----------------------------------------------------------------------------------

@pytest.mark.parametrize('content,counts', [
    ('images,rootdir', True),
    ('rootdir', True),
    ('backup,images,iso,vztmpl', True),      # the 'local' dir of a default install
    (['images'], True),
    ('backup', False),                       # what a PBS datastore always says
    ('backup,iso,vztmpl,snippets,import', False),
    ('iso', False),
    ('none', False),                         # the iSCSI target under a shared LVM
    ('', False),
    (None, False),
])
def test_only_a_storage_for_guest_disks_counts(content, counts):
    assert holds_guest_disks({'storage': 's', 'content': content}) is counts


def test_the_totals_add_up_the_guest_storages_only():
    rows = [{'storage': 'ceph-vm', 'content': 'images,rootdir', 'used': 3, 'total': 10},
            {'storage': 'pbs', 'content': 'backup', 'used': 20, 'total': 80},
            {'storage': 'local', 'content': 'iso,vztmpl', 'used': 1, 'total': 1},
            {'storage': 'odd', 'used': 5, 'total': 5}]
    assert guest_storage_totals(rows) == (3, 10)


# --- GET /api/clusters/<id>/datacenter/status ------------------------------------------------

def _stor(node, storage, used, total, plugintype, content, shared=0, status='available'):
    return {'id': f'storage/{node}/{storage}', 'type': 'storage', 'node': node, 'storage': storage,
            'status': status, 'plugintype': plugintype, 'shared': shared, 'content': content,
            'disk': used * GiB, 'maxdisk': total * GiB}


def _node(name, online=True):
    return {'id': f'node/{name}', 'type': 'node', 'node': name, 'status': 'online' if online else 'offline',
            'maxcpu': 8, 'cpu': 0.1, 'maxmem': 64 * GiB, 'mem': 16 * GiB}


# pve3 is down: pvestatd keeps its last figures and says unknown
RESOURCES = [_node('pve1'), _node('pve2'), _node('pve3', online=False)]
for _n in ('pve1', 'pve2', 'pve3'):
    _st = 'available' if _n != 'pve3' else 'unknown'
    RESOURCES += [
        _stor(_n, 'ceph-vm', 300, 1000, 'rbd', 'images,rootdir', shared=1, status=_st),
        _stor(_n, 'san-lvm', 100, 500, 'lvm', 'images,rootdir', shared=1, status=_st),
        _stor(_n, 'pbs-backup', 2000, 8000, 'pbs', 'backup', shared=1, status=_st),
        _stor(_n, 'nfs-backup', 1000, 4000, 'nfs', 'backup,iso,vztmpl', shared=1, status=_st),
    ]
RESOURCES += [
    _stor('pve1', 'local-lvm', 50, 200, 'lvmthin', 'images,rootdir'),
    _stor('pve1', 'local', 10, 100, 'dir', 'backup,import,iso,vztmpl'),
    _stor('pve2', 'local-lvm', 70, 200, 'lvmthin', 'images,rootdir'),
    _stor('pve2', 'local', 20, 100, 'dir', 'backup,images,iso,vztmpl'),
    _stor('pve3', 'local-lvm', 99, 200, 'lvmthin', 'images,rootdir', status='unknown'),
    _stor('pve3', 'local', 99, 100, 'dir', 'backup,images,iso,vztmpl', status='unknown'),
]
STATUS = [{'type': 'cluster', 'name': 'Testi', 'quorate': 1, 'version': 3},
          {'type': 'node', 'name': 'pve1', 'online': 1}, {'type': 'node', 'name': 'pve2', 'online': 1},
          {'type': 'node', 'name': 'pve3', 'online': 0}]
# ceph-vm and san-lvm once, local-lvm of pve1 and pve2, the local dir of pve2 (it takes images)
GUEST_USED, GUEST_TOTAL = (300 + 100 + 50 + 70 + 20) * GiB, (1000 + 500 + 200 + 200 + 100) * GiB


class _Resp:
    def __init__(self, data):
        self.status_code, self._data = 200, data

    def json(self):
        return {'data': self._data}


class _Session:
    def __init__(self, paths):
        self.paths = paths

    def get(self, url, timeout=None, **kw):
        return _Resp(self.paths[url.split('/api2/json', 1)[1]])


class _Pve:
    host, api_port, cluster_type = 'pve.example', 8006, 'proxmox'
    is_connected = True

    def __init__(self, resources):
        self.config = types.SimpleNamespace(name='Testi')
        self.paths = {'/cluster/status': STATUS, '/cluster/resources': resources}

    def _create_session(self):
        return _Session(self.paths)

    def _mark_host_failure(self, host):
        raise AssertionError('both reads answered')


def _status(api, seed, manager):
    api.set_manager(CID, manager)
    r = api.as_user(seed.user('root', role='admin')).get(f'/api/clusters/{CID}/datacenter/status')
    assert r.status_code == 200, r.get_json()
    return r.get_json()['resources']['storage']


def test_the_cluster_total_leaves_backup_storage_out_and_counts_shared_storage_once(api, seed):
    storage = _status(api, seed, _Pve(RESOURCES))
    assert storage == {'used': GUEST_USED, 'total': GUEST_TOTAL, 'percent': 27.0}


def test_a_cluster_with_backup_storage_only_has_no_room_for_guests(api, seed):
    rows = [r for r in RESOURCES if r['type'] == 'node' or r.get('content', '').startswith('backup,import')
            or r.get('plugintype') in ('pbs', 'nfs')]
    storage = _status(api, seed, _Pve(rows))
    assert storage == {'used': 0, 'total': 0, 'percent': 0}


# --- the source and the bundle ---------------------------------------------------------------

def test_no_em_dash_in_the_new_code():
    # (the frontend half, holdsGuestDisks and guestStorageTotals, served only the Corporate card)
    helpers = _read('pegaprox', 'api', 'helpers.py')
    start = helpers.index('# MK Oct 2026 (#1159)')
    block = helpers[start:helpers.index('def node_shell_address(', start)]
    assert '\u2014' not in block and '\u2013' not in block
