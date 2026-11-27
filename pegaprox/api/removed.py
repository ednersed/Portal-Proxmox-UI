"""Portal Proxmox UI: what this fork does not serve.

Portal Proxmox UI manages Proxmox VE clusters and their virtual machines. Upstream
PegaProx also ships containers, other hypervisors, a federation of instances,
plugins, a self-updater and more. Those parts are cut out of the request surface
here, in one place, instead of being deleted file by file: their modules still hold
helpers that the kept code imports, and a smaller diff keeps upstream security
fixes easy to carry over.

Two levels:
  * DROPPED_BLUEPRINTS - whole API modules whose blueprint is never registered, so
    none of their routes exist. Their background workers are not started either
    (pegaprox/api/__init__.py, pegaprox/app.py).
  * REMOVED_RULES / LXC guard - single routes inside modules that stay. Their view
    is swapped for one that answers 404, so they cannot run, while the URL map that
    other code and tests enumerate keeps its shape.

tests/test_portal_removed_features.py holds the lists against the running app.
"""

from flask import jsonify, request

# api module name -> what it was
DROPPED_BLUEPRINTS = {
    'vmware': 'VMware ESXi management and ESXi -> Proxmox migration',
    'xhm': 'cross-hypervisor migration (XCP-ng, ESXi)',
    'site_recovery': 'site recovery between instances',
    'dr_drill': 'disaster recovery drills',
    'plugins': 'plugins (client portal, status page, ...)',
    'insights': 'insights',
    'oci_catalog': 'OCI application containers',
    'push': 'browser push notifications',
    'costs': 'cost reports',
    'drift': 'configuration drift scanner',
    'power': 'power management (BMC power actions)',
    'auto_install': 'Proxmox auto-install ISO builder',
    'federation': 'federation of instances',
    'federation_relay': 'federation relay',
    'whatif': 'what-if planner',
    'qnetd': 'QDevice / corosync-qnetd sidecar',
}

# exact rule strings (as Flask prints them) answered with 404
REMOVED_RULES = frozenset({
    # self-updater: it pulls PegaProx code from upstream servers and would overwrite
    # this fork. Portal Proxmox UI is updated by replacing the container image.
    '/api/pegaprox/check-update',
    '/api/pegaprox/update',
    '/api/pegaprox/update/rollback',
    '/api/pegaprox/changelog',
    # containers (LXC)
    '/api/clusters/<cluster_id>/vms/<node>/lxc/<int:vmid>/features',
    '/api/clusters/<cluster_id>/nodes/<node>/lxc',
    # syslog receiver (never started, see pegaprox/app.py)
    '/api/syslog/events',
})

REMOVED_MESSAGE = 'Not available in Portal Proxmox UI'


def _removed_view(*args, **kwargs):
    return jsonify({'error': REMOVED_MESSAGE, 'code': 'REMOVED'}), 404


def _lxc_guard():
    """Every guest route takes <vm_type> as qemu or lxc: containers are refused."""
    va = request.view_args or {}
    for key in ('vm_type', 'guest_type', 'vmtype'):
        if str(va.get(key, '')).lower() == 'lxc':
            return _removed_view()
    return None


def dropped_rules():
    """The rule strings this fork does not serve: every route of DROPPED_BLUEPRINTS and
    REMOVED_RULES. Lists of routes kept from upstream (the HA gate, the forwarded reads)
    may still name them; the tests use this to tell those apart from a typo. Read from
    the source, not by importing: a dropped module may register a route on the running
    app at import time (federation_relay does)."""
    import os
    import re
    here = os.path.dirname(os.path.abspath(__file__))
    rules = set(REMOVED_RULES)
    for module in DROPPED_BLUEPRINTS:
        with open(os.path.join(here, module + '.py'), encoding='utf-8') as fh:
            rules.update(re.findall(r"""\.route\(\s*['"]([^'"]+)['"]""", fh.read()))
    return rules


def apply(app):
    """Swap the views of REMOVED_RULES for a 404 and install the container guard.
    Returns the set of rule strings that were found and removed."""
    hit = set()
    for rule in app.url_map.iter_rules():
        if rule.rule in REMOVED_RULES:
            app.view_functions[rule.endpoint] = _removed_view
            hit.add(rule.rule)
    app.before_request(_lxc_guard)
    return hit
