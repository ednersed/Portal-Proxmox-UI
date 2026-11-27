"""Portal Proxmox UI: the parts cut out of the fork stay out.

pegaprox/api/removed.py lists them. These tests hold that list against the real app:
a dropped module serves no route, a removed single route answers 404 without reaching
its handler, and container calls through the shared guest routes are refused.
"""
import os
import re

import pytest

from pegaprox.api import removed


@pytest.fixture
def flask_app(_integration_app):
    return _integration_app


def _rules(app):
    return {r.rule: r for r in app.url_map.iter_rules()}


def _blueprint_name(module):
    """The blueprint a dropped module declares, read from its source. Not imported:
    federation_relay adds a websocket route to the app as a side effect of its import."""
    path = os.path.join(os.path.dirname(removed.__file__), module + '.py')
    with open(path, encoding='utf-8') as fh:
        m = re.search(r"Blueprint\(\s*['\"]([^'\"]+)['\"]", fh.read())
    assert m, module
    return m.group(1)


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
    from pegaprox.core import federation_relay as relay
    assert relay.CONSOLE_PATH not in _rules(flask_app)


def test_every_removed_rule_exists_and_is_swapped(flask_app):
    rules = _rules(flask_app)
    missing = sorted(r for r in removed.REMOVED_RULES if r not in rules)
    assert not missing, f'removed.py names rules the app no longer has: {missing}'
    for rule in removed.REMOVED_RULES:
        assert flask_app.view_functions[rules[rule].endpoint] is removed._removed_view, rule


@pytest.mark.parametrize('path,method', [
    ('/api/pegaprox/check-update', 'get'),
    ('/api/pegaprox/update', 'post'),
    ('/api/pegaprox/changelog', 'get'),
    ('/api/syslog/events', 'get'),
])
def test_removed_routes_answer_404_even_for_an_admin(api, seed, path, method):
    admin = seed.user('root', role='admin', tenant_id='default')
    resp = getattr(api.as_user(admin), method)(path)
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


def test_no_upstream_update_poll():
    from pegaprox.background import alerts
    called = []
    import requests
    orig = requests.get
    requests.get = lambda *a, **k: called.append(a) or (_ for _ in ()).throw(AssertionError('network'))
    try:
        alerts.check_update_available_alert()
    finally:
        requests.get = orig
    assert called == []
