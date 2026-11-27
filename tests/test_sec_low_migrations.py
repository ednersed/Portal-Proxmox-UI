# -*- coding: utf-8 -*-
"""Low findings on the migration paths, Oct 2026. NS

* (#984) confirm-cutover on a run started with remove_source asks vmware.vm.manage, the
  right the start asked for the deletion it sets off.
* (#1046) a config restore drops the cached tenants, so a cluster it takes away is gone
  at once and not after the next restart.
* (#1079) the PVE-to-XCP-ng runner destroys the source only while the VMID still names
  the guest it copied.
* the ESXi-to-XCP-ng runner checks the datastore and path parts of the VMDK backing like
  its ESXi-to-PVE twin does.
* (#1029, #1117, #1112, #1123, #1090) what the V2P engine leaves on the PVE node: the
  ESXi key and credential files, the datastore mount, the host-key policy of the node's
  ssh, the helper scripts it runs as root, and the ISO it loop-mounts.

The node side is driven with recording fakes. Commands that only write files run for
real in a sandbox where /tmp and /run are directories under tmp_path; nothing that would
reach a host runs.
"""

import pytest



# --------------------------------------------------------------------------- (#984)


def _operator(seed, name):
    """A co-operator: migrate on the ESXi guests of the tenant, no manage."""
    return seed.user(name, role='viewer', tenant_id='tenant_x',
                     permissions=['vmware.vm.migrate'])


# --------------------------------------------------------------------------- (#1046)

_ADMIN_PW = 'Restore-Admin-pw-42!'
_BACKUP_PW = 'backup-pw-1046'


def _admin_with_password(api, seed):
    from pegaprox.utils.auth import hash_password
    user = seed.user('root', role='admin')
    salt, pw_hash = hash_password(_ADMIN_PW)
    row = seed.db.get_user('root')
    row.update(password_salt=salt, password_hash=pw_hash)
    seed.db.save_user('root', row)
    return api.as_user(user)


def _restore(client, tenants, dry_run=False):
    import io
    import json
    import pegaprox.api.settings as settings_api
    data = {'version': 'test', 'export_date': '2026-10-06T10:00:00', 'tenants': tenants}
    blob = settings_api._encrypt_backup(json.dumps(data), _BACKUP_PW)
    r = client.post('/api/config/restore', content_type='multipart/form-data',
                    data={'user_password': _ADMIN_PW, 'backup_password': _BACKUP_PW,
                          'dry_run': 'true' if dry_run else 'false',
                          'backup_file': (io.BytesIO(blob), 'x.pegabackup')})
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()


def _clusters_of(user):
    from pegaprox.utils.rbac import get_user_clusters
    return set(get_user_clusters(user) or [])


def test_a_restore_that_takes_a_cluster_from_a_tenant_takes_it_at_once(api, seed):
    seed.tenant('acme', clusters=['c1', 'c2'])
    bob = seed.user('bob', role='user', tenant_id='acme')
    admin = _admin_with_password(api, seed)
    assert 'c2' in _clusters_of(bob)          # read once: the cache now holds acme

    res = _restore(admin, {'acme': {'name': 'acme', 'clusters': ['c1']}})

    assert res['restored']['tenants'] == 1
    assert _clusters_of(bob) == {'c1'}


def test_a_restore_that_gives_a_tenant_a_cluster_gives_it_at_once(api, seed):
    seed.tenant('acme', clusters=['c1'])
    bob = seed.user('bob', role='user', tenant_id='acme')
    admin = _admin_with_password(api, seed)
    assert _clusters_of(bob) == {'c1'}

    _restore(admin, {'acme': {'name': 'acme', 'clusters': ['c1', 'c3']}})

    assert _clusters_of(bob) == {'c1', 'c3'}


def test_a_dry_run_restore_changes_nothing(api, seed):
    seed.tenant('acme', clusters=['c1', 'c2'])
    bob = seed.user('bob', role='user', tenant_id='acme')
    admin = _admin_with_password(api, seed)

    _restore(admin, {'acme': {'name': 'acme', 'clusters': []}}, dry_run=True)

    assert _clusters_of(bob) == {'c1', 'c2'}


# --------------------------------------------------------------------------- (#1079)


# --------------------------------------------------------------------------- ESXi to XCP-ng


# --------------------------------------------------------------------------- the PVE node


# --------------------------------------------------------------------------- (#1090)

@pytest.mark.parametrize('path', [
    '/var/lib/vz/template/iso/virtio-win.iso',
    '/var/lib/vz/template/iso/virtio-win-0.1.262.iso',
    '/mnt/pve/iso store/template/iso/virtio-win (stable).ISO',
    '/var/lib/pegaprox/virtio-win.iso',
])
def test_an_iso_path_is_accepted(path):
    from pegaprox.utils.sanitization import validate_node_iso_path
    assert validate_node_iso_path(path)


@pytest.mark.parametrize('path', [
    '/var/lib/vz/images/101/vm-101-disk-0.raw', '/dev/pve/vm-101-disk-0', '/dev/sda',
    'virtio-win.iso', '../virtio-win.iso', '/var/lib/vz/../../etc/x.iso', '/x.iso\n',
    "/x.iso'; id; '", '/a/b.iso/..', '', None, ['/x.iso'], '/x.iso.raw',
], ids=repr)
def test_anything_else_is_not(path):
    from pegaprox.utils.sanitization import validate_node_iso_path
    assert not validate_node_iso_path(path)


