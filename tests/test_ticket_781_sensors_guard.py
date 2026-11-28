# #781 (Panxatony) - the node-sensors endpoint called a Proxmox-manager member without a
# guard and 500'd for a manager that has no get_node_sensors. It degrades gracefully now.
# (The XCP-ng half of #781 went with the XCP-ng cluster type.)

import types


def test_node_sensors_graceful_for_manager_without_sensors(api, seed):
    """A manager without get_node_sensors: the endpoint used to AttributeError → 500; it now
    returns a clear 'not available' 200 instead."""
    admin = seed.user('root', role='admin', tenant_id='default')
    # a manager WITHOUT get_node_sensors (SimpleNamespace, unlike a MagicMock which fakes any attr)
    fake = types.SimpleNamespace(cluster_id='cluster_1', is_connected=True)
    api.set_manager('cluster_1', fake)

    resp = api.as_user(admin).get('/api/clusters/cluster_1/nodes/node1/sensors')
    assert resp.status_code == 200, resp.get_data(as_text=True)
    assert 'not available' in (resp.get_json() or {}).get('error', '').lower()
