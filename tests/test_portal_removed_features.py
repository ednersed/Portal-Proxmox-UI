"""Portal Proxmox UI: the parts cut out of the fork stay out.

pegaprox/api/removed.py lists them. These tests hold that list against the real app:
a dropped module serves no route, a removed single route answers 404 without reaching
its handler, and container calls through the shared guest routes are refused.

What an older install kept of those features goes too: the tables of them are dropped when
the database opens (db.REMOVED_FEATURE_TABLES), and the names of their permissions that a
saved role still carries are dropped when it is saved again (permissions.drop_removed),
instead of a 400 for the whole role.
"""
import pytest

from pegaprox.api import removed
from pegaprox.core import db as dbmod
from pegaprox.core import ha
from pegaprox.models.permissions import PERMISSIONS, REMOVED_PERMISSIONS, drop_removed


@pytest.fixture
def flask_app(_integration_app):
    return _integration_app


def _rules(app):
    return {r.rule: r for r in app.url_map.iter_rules()}


def _blueprint_name(module):
    """Every dropped module named its blueprint after itself."""
    return module


@pytest.mark.parametrize('name', sorted(removed.DROPPED_BLUEPRINTS))
def test_dropped_blueprints_are_not_registered(flask_app, name):
    bp_name = _blueprint_name(name)
    assert bp_name not in flask_app.blueprints, f'{name} is registered again'
    endpoints = {r.endpoint for r in flask_app.url_map.iter_rules()}
    assert not any(e.startswith(bp_name + '.') for e in endpoints), name


def test_no_route_runs_code_of_a_dropped_module(flask_app):
    """Also the routes added outside a blueprint (flask_sock adds them to the app)."""
    dropped = {f'pegaprox.api.{n}' for n in removed.DROPPED_BLUEPRINTS}
    hits = sorted(r.rule for r in flask_app.url_map.iter_rules()
                  if getattr(flask_app.view_functions.get(r.endpoint), '__module__', '') in dropped)
    assert not hits, hits
    # flask_sock wraps the handler in its own function, so name the one it would add
    assert '/api/federation/console' not in _rules(flask_app)


def test_no_route_of_a_dropped_module_is_served(flask_app):
    served = set(_rules(flask_app))
    assert not sorted(removed.DROPPED_ROUTES & served)


def test_every_removed_rule_exists_and_is_swapped(flask_app):
    rules = _rules(flask_app)
    missing = sorted(r for r in removed.REMOVED_RULES if r not in rules)
    assert not missing, f'removed.py names rules the app no longer has: {missing}'
    for rule in removed.REMOVED_RULES:
        assert flask_app.view_functions[rules[rule].endpoint] is removed._removed_view, rule


@pytest.mark.parametrize('path,method', [
    ('/api/pegaprox/check-update', 'get'),
    ('/api/pegaprox/update', 'post'),
    ('/api/pegaprox/update/rollback', 'post'),
    ('/api/pegaprox/changelog', 'get'),
])
def test_the_self_updater_is_gone_even_for_an_admin(api, seed, path, method):
    """It pulled PegaProx code from upstream servers. Its routes and its code are gone, and
    so is the daily version poll of the alert loop."""
    admin = seed.user('root', role='admin', tenant_id='default')
    resp = getattr(api.as_user(admin), method)(path)
    assert resp.status_code in (404, 405)


def test_a_removed_rule_answers_404_even_for_an_admin(api, seed):
    admin = seed.user('root', role='admin', tenant_id='default')
    resp = api.as_user(admin).post('/api/clusters/cluster_1/nodes/pve1/lxc', json={})
    assert resp.status_code == 404
    assert resp.get_json()['code'] == 'REMOVED'


def test_container_guest_routes_are_refused(api, seed):
    admin = seed.user('root', role='admin', tenant_id='default')
    api.set_manager('cluster_1', api.make_fake_manager(
        cluster_id='cluster_1',
        get_vm_config={'success': True, 'config': {'name': 'ct', 'cores': 1}},
    ))
    resp = api.as_user(admin).get('/api/clusters/cluster_1/vms/pve1/lxc/100/config')
    assert resp.status_code == 404
    assert resp.get_json()['code'] == 'REMOVED'
    # the same route for a VM still works
    ok = api.as_user(admin).get('/api/clusters/cluster_1/vms/pve1/qemu/100/config')
    assert ok.status_code == 200, ok.get_data(as_text=True)


def test_nothing_asks_upstream_servers_for_code():
    """No URL of upstream PegaProx's repository or update mirror is left in the code."""
    import glob
    import json
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = glob.glob(os.path.join(root, 'pegaprox', '**', '*.py'), recursive=True)
    files += [os.path.join(root, n) for n in ('update.sh', 'deploy.sh')]
    texts = {}
    for f in files:
        with open(f, encoding='utf-8') as fh:
            texts[os.path.relpath(f, root)] = fh.read()
    # version.json: the fields the scripts read. Its changelog text is history and may name
    # upstream's image.
    with open(os.path.join(root, 'version.json'), encoding='utf-8') as fh:
        manifest = json.load(fh)
    texts['version.json'] = json.dumps({k: v for k, v in manifest.items() if 'changelog' not in k})
    hits = []
    for name, text in texts.items():
        for needle in ('updates.pegaprox.com', 'PegaProx/project-pegaprox', 'pegaprox/pegaprox'):
            if needle in text:
                hits.append((name, needle))
    assert hits == []
    from pegaprox.background import alerts
    assert not hasattr(alerts, 'check_update_available_alert')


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
