"""What Portal Proxmox UI does with what an older install kept of the features it removed.

The tables of those features are dropped when the database opens (db.REMOVED_FEATURE_TABLES),
and the names of their permissions that a saved role still carries are dropped when it is
saved again (permissions.drop_removed), instead of a 400 for the whole role.
"""
from pegaprox.core import db as dbmod
from pegaprox.core import ha
from pegaprox.models.permissions import PERMISSIONS, REMOVED_PERMISSIONS, drop_removed


def _tables(db):
    return {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def test_the_tables_of_a_removed_feature_go_when_the_database_opens(db):
    db.conn.execute('CREATE TABLE vmware_servers (id TEXT PRIMARY KEY, pass_encrypted TEXT)')
    db.conn.execute("INSERT INTO vmware_servers VALUES ('esxi1', 'sealed')")
    db.conn.execute('CREATE TABLE qnetd_hosts (id TEXT PRIMARY KEY)')
    db.conn.commit()
    assert {'vmware_servers', 'qnetd_hosts'} <= _tables(db)

    db._init_db()

    assert not _tables(db) & set(dbmod.REMOVED_FEATURE_TABLES)
    # the plans of Site Recovery stay: the replication jobs they hold are read through them
    assert {'site_recovery_plans', 'site_recovery_vms', 'users', 'clusters'} <= _tables(db)


def test_no_table_this_release_keeps_is_on_the_list():
    gone = set(dbmod.REMOVED_FEATURE_TABLES)
    assert len(gone) == len(dbmod.REMOVED_FEATURE_TABLES)
    assert not gone & set(ha.SYNC_TABLES) and not gone & set(ha.LOCAL_TABLES)
    assert not gone & {'site_recovery_plans', 'site_recovery_vms'}


def test_the_removed_permissions_are_no_permissions_any_more():
    assert not REMOVED_PERMISSIONS & set(PERMISSIONS)
    assert drop_removed(['vm.view', 'vmware.view', 'plugins.manage']) == ['vm.view']
    # anything that is not a list goes on to the check behind it as it came
    assert drop_removed('vmware.view') == 'vmware.view' and drop_removed(None) is None


def test_a_role_saved_with_a_removed_permission_keeps_the_rest(api, seed):
    root = api.as_user(seed.user('root', role='admin'))
    r = root.post('/api/roles', json={'id': 'ops', 'name': 'Ops',
                                      'permissions': ['vm.view', 'vmware.vm.power', 'xapi.view']})
    assert r.status_code == 200, r.get_data(as_text=True)
    from pegaprox.utils.rbac import get_custom_roles
    assert get_custom_roles()['global']['ops']['permissions'] == ['vm.view']
    # a permission that never existed is still refused
    r = root.post('/api/roles', json={'id': 'ops2', 'permissions': ['vm.view', 'vm.fly']})
    assert r.status_code == 400
