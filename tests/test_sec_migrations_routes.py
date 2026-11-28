# -*- coding: utf-8 -*-
"""Migration authorization + credential-flow fixes, end to end. NS Oct 2026.

Covers:
  #1048         - a PVE remote migrate that deletes the source needs vm.delete, not
                  vm.migrate alone. (The XCP-ng half of #1088 went with that cluster type.)
  #981          - an ESXi server's linked_clusters can only be narrowed by a non-admin, like
                  the PBS twin; an empty list opens the whole server.
  #1039         - XHM authorizes a standalone ESXi source through the ESXi VM-level check, not
                  the Proxmox vm.* check that falls through to the role permission.
"""
import json
from unittest.mock import MagicMock

import pytest

import pegaprox.globals as ppglobals


# =========================================================================== #1048
# The PVE per-node remote-migrate route: delete_source is a delete, so it needs vm.delete.

CID = 'cluster_1'
RMIG = f'/api/clusters/{CID}/vms/pve1/qemu/100/remote-migrate'
_RBODY = {'target_endpoint': 'apitoken=PVEAPIToken=x!y=z,host=h,fingerprint=f',
          'target_storage': 'local-lvm', 'target_bridge': 'vmbr0'}


def _pve_fake(api):
    return api.set_manager(CID, api.make_fake_manager(
        cluster_id=CID, cluster_type='proxmox',
        remote_migrate_vm={'success': True, 'task': 'UPID:pve1:rmig:'}))


def test_migrate_acl_user_without_vm_delete_cannot_delete_the_source(api, seed):
    """An ACL grants vm.migrate but never vm.delete (inherit_role set). delete_source=True
    on 8b36c2a went through on vm.migrate alone."""
    fake = _pve_fake(api)
    seed.tenant('t_a', clusters=[])        # reaches the cluster only via the ACL
    seed.vm_acl(CID, 100, ['acluser'], inherit_role=True)
    u = api.as_user(seed.user('acluser', role='user', tenant_id='t_a'))
    r = u.post(RMIG, json={**_RBODY, 'delete_source': True})
    assert r.status_code == 403, r.get_data(as_text=True)
    assert 'vm.delete' in r.get_data(as_text=True)
    fake.remote_migrate_vm.assert_not_called()


def test_the_same_user_may_migrate_without_deleting_the_source(api, seed):
    fake = _pve_fake(api)
    seed.tenant('t_a', clusters=[])
    seed.vm_acl(CID, 100, ['acluser'], inherit_role=True)
    u = api.as_user(seed.user('acluser', role='user', tenant_id='t_a'))
    r = u.post(RMIG, json={**_RBODY, 'delete_source': False})
    assert r.status_code == 200, r.get_data(as_text=True)
    fake.remote_migrate_vm.assert_called_once()


def test_an_admin_can_still_delete_the_source(api, seed):
    fake = _pve_fake(api)
    admin = api.as_user(seed.user('root', role='admin'))
    r = admin.post(RMIG, json={**_RBODY, 'delete_source': True})
    assert r.status_code == 200, r.get_data(as_text=True)
    fake.remote_migrate_vm.assert_called_once()


# =========================================================================== #981
# ESXi server linked_clusters: a non-admin may only narrow it.

VMW = '/api/vmware/vmw_shared'
_VVALID = {'host': 'esxi.example.com', 'port': 443, 'username': 'root',
           'password': '********', 'enabled': False}


@pytest.fixture
def linked_vmware(api, seed):
    from pegaprox.core.vmware import save_vmware_server
    ppglobals.vmware_managers.clear()
    seed.tenant('tenant_a', clusters=['cluster_1'])
    seed.tenant('tenant_b', clusters=['cluster_2'])
    save_vmware_server('vmw_shared', {
        'name': 'Shared ESXi', 'host': 'esxi.example.com', 'port': 443,
        'username': 'root', 'password': 'realpw', 'server_type': 'esxi',
        'linked_clusters': ['cluster_1', 'cluster_2'],
    })
    m = MagicMock()
    m.linked_clusters = ['cluster_1', 'cluster_2']
    m.host, m.port = 'esxi.example.com', 443
    m.password = ''        # the preserved-credential branch reads this back into `data`
    ppglobals.vmware_managers['vmw_shared'] = m
    try:
        yield m
    finally:
        ppglobals.vmware_managers.clear()


def _stored_vmw_links(seed):
    row = seed.db.conn.execute(
        "SELECT linked_clusters FROM vmware_servers WHERE id = ?", ('vmw_shared',)).fetchone()
    if row is None:
        return None
    return json.loads(row[0] or '[]')


@pytest.fixture
def tenant_a_vmware_admin(api, seed, linked_vmware):
    return api.as_user(seed.user('a_admin', role='user', tenant_id='tenant_a',
                                 permissions=['vmware.config', 'vmware.view']))


