"""Portal Proxmox UI: what this fork does not serve.

Portal Proxmox UI manages Proxmox VE clusters and their virtual machines. Upstream
PegaProx also ships containers, other hypervisors, a federation of instances,
plugins, a self-updater and more. Those parts are cut out of the request surface
here, in one place. The API modules of DROPPED_BLUEPRINTS are being deleted from the
tree step by step (the ones the kept code still imports helpers from go last);
DROPPED_ROUTES keeps the list of what they served.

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
    # containers (LXC)
    '/api/clusters/<cluster_id>/vms/<node>/lxc/<int:vmid>/features',
    '/api/clusters/<cluster_id>/nodes/<node>/lxc',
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


# Every route of the modules in DROPPED_BLUEPRINTS, as upstream 1.5.1 declared them.
# The modules themselves are deleted from this fork; lists kept from upstream (the HA gate,
# the forwarded reads) may still name these routes, and the tests use this list to tell
# those apart from a typo.
DROPPED_ROUTES = frozenset({
    # the self-updater (settings.py): it pulled PegaProx code from upstream servers and would
    # have overwritten this fork. Portal Proxmox UI is updated by replacing the container image
    '/api/pegaprox/check-update',
    '/api/pegaprox/update',
    '/api/pegaprox/update/rollback',
    '/api/pegaprox/changelog',
    # the syslog receiver and its viewer (reports.py), gone from the fork
    '/api/syslog/events',
    '/api/auto-install/answer',
    '/api/auto-install/compose',
    '/api/auto-install/password-hash',
    '/api/auto-install/profiles',
    '/api/auto-install/profiles/<profile_id>',
    '/api/auto-install/profiles/<profile_id>/token',
    '/api/auto-install/progress',
    '/api/auto-install/runs',
    '/api/auto-install/runs/<run_id>',
    '/api/auto-install/validate',
    '/api/clusters/<cluster_id>/console-token',
    '/api/clusters/<cluster_id>/costs/per-vm',
    '/api/clusters/<cluster_id>/costs/summary',
    '/api/clusters/<cluster_id>/drift/baseline',
    '/api/clusters/<cluster_id>/drift/events',
    '/api/clusters/<cluster_id>/drift/policy',
    '/api/clusters/<cluster_id>/drift/scan',
    '/api/clusters/<cluster_id>/drift/status',
    '/api/clusters/<cluster_id>/insights/forecast',
    '/api/clusters/<cluster_id>/insights/history',
    '/api/clusters/<cluster_id>/insights/right-sizing',
    '/api/clusters/<cluster_id>/insights/rollups',
    '/api/clusters/<cluster_id>/insights/top-talkers',
    '/api/clusters/<cluster_id>/migration-target',
    '/api/clusters/<cluster_id>/oci/deploy',
    '/api/clusters/<cluster_id>/oci/jobs',
    '/api/clusters/<cluster_id>/oci/nodes',
    '/api/clusters/<cluster_id>/power/hosts',
    '/api/clusters/<cluster_id>/power/hosts/<node>',
    '/api/clusters/<cluster_id>/power/per-vm',
    '/api/clusters/<cluster_id>/power/summary',
    '/api/clusters/<cluster_id>/qdevice/plan',
    '/api/clusters/<cluster_id>/qdevice/preflight',
    '/api/clusters/<cluster_id>/qdevice/remove',
    '/api/clusters/<cluster_id>/qdevice/setup',
    '/api/clusters/<cluster_id>/whatif',
    '/api/clusters/<cluster_id>/whatif/options',
    '/api/clusters/<cluster_id>/whatif/ranking',
    '/api/cost/rates',
    '/api/cost/rates/<cluster_id>',
    '/api/dr-drills/<drill_id>',
    '/api/drift/events/<int:eid>/acknowledge',
    '/api/drift/events/<int:eid>/incident',
    '/api/federation/clusters',
    '/api/federation/clusters/<cluster_id>/adopt',
    '/api/federation/clusters/<cluster_id>/enroll',
    '/api/federation/clusters/<cluster_id>/release',
    '/api/federation/clusters/<cluster_id>/renew',
    '/api/federation/clusters/<cluster_id>/takeover',
    '/api/federation/clusters/<cluster_id>/unenroll',
    '/api/federation/console',
    '/api/federation/dr',
    '/api/federation/identity-map',
    '/api/federation/join',
    '/api/federation/leases',
    '/api/federation/leave',
    '/api/federation/linked',
    '/api/federation/linked/self',
    '/api/federation/members',
    '/api/federation/members/<instance_id>/remove',
    '/api/federation/members/<instance_id>/takeover',
    '/api/federation/migrate',
    '/api/federation/pairing-code',
    '/api/federation/peer/assert-renew',
    '/api/federation/peer/clusters',
    '/api/federation/peer/end-taken',
    '/api/federation/peer/field-key',
    '/api/federation/peer/identities',
    '/api/federation/peer/join',
    '/api/federation/peer/lease-vote',
    '/api/federation/peer/member-update',
    '/api/federation/peer/membership',
    '/api/federation/peer/migration-drop',
    '/api/federation/peer/relay',
    '/api/federation/peer/relay/stream',
    '/api/federation/peer/relay/upload',
    '/api/federation/peer/sign-in',
    '/api/federation/peer/status',
    '/api/federation/peer/view',
    '/api/federation/reconcile',
    '/api/federation/status',
    '/api/federation/switch',
    '/api/federation/sync',
    '/api/insights/force-snapshot',
    '/api/oci/catalog',
    '/api/plugins',
    '/api/plugins/<plugin_id>',
    '/api/plugins/<plugin_id>/api/<path:subpath>',
    '/api/plugins/<plugin_id>/clusters',
    '/api/plugins/<plugin_id>/config',
    '/api/plugins/<plugin_id>/disable',
    '/api/plugins/<plugin_id>/enable',
    '/api/plugins/<plugin_id>/reload',
    '/api/plugins/rescan',
    '/api/power/rates',
    '/api/power/rates/<cluster_id>',
    '/api/push/inbox',
    '/api/push/inbox/clear',
    '/api/push/subscribe',
    '/api/push/subscriptions',
    '/api/push/test',
    '/api/push/unsubscribe',
    '/api/push/vapid-key',
    '/api/qnetd/hosts',
    '/api/qnetd/hosts/<host_id>',
    '/api/qnetd/hosts/<host_id>/bulk-setup',
    '/api/qnetd/hosts/<host_id>/check',
    '/api/qnetd/hosts/<host_id>/status',
    '/api/qnetd/jobs',
    '/api/qnetd/jobs/<job_id>',
    '/api/site-recovery/plans',
    '/api/site-recovery/plans/<plan_id>',
    '/api/site-recovery/plans/<plan_id>/cancel',
    '/api/site-recovery/plans/<plan_id>/drill',
    '/api/site-recovery/plans/<plan_id>/drills',
    '/api/site-recovery/plans/<plan_id>/emergency',
    '/api/site-recovery/plans/<plan_id>/events',
    '/api/site-recovery/plans/<plan_id>/events/<event_id>/screenshots/<int:vmid>',
    '/api/site-recovery/plans/<plan_id>/failback',
    '/api/site-recovery/plans/<plan_id>/failover',
    '/api/site-recovery/plans/<plan_id>/readiness',
    '/api/site-recovery/plans/<plan_id>/test',
    '/api/site-recovery/plans/<plan_id>/test/cleanup',
    '/api/site-recovery/plans/<plan_id>/vms',
    '/api/site-recovery/plans/<plan_id>/vms/<vm_id>',
    '/api/tenants/<tenant_id>/chargeback',
    '/api/vmware',
    '/api/vmware/<vmware_id>',
    '/api/vmware/<vmware_id>/bulk-migrate',
    '/api/vmware/<vmware_id>/clusters',
    '/api/vmware/<vmware_id>/clusters/<cluster_id>',
    '/api/vmware/<vmware_id>/clusters/<cluster_id>/drs',
    '/api/vmware/<vmware_id>/clusters/<cluster_id>/ha',
    '/api/vmware/<vmware_id>/content-libraries',
    '/api/vmware/<vmware_id>/datacenters',
    '/api/vmware/<vmware_id>/datastores',
    '/api/vmware/<vmware_id>/datastores/<ds_id>',
    '/api/vmware/<vmware_id>/diagnose',
    '/api/vmware/<vmware_id>/folders',
    '/api/vmware/<vmware_id>/health',
    '/api/vmware/<vmware_id>/hosts',
    '/api/vmware/<vmware_id>/networks',
    '/api/vmware/<vmware_id>/resource-pools',
    '/api/vmware/<vmware_id>/storage-policies',
    '/api/vmware/<vmware_id>/summary',
    '/api/vmware/<vmware_id>/vms',
    '/api/vmware/<vmware_id>/vms/<vm_id>',
    '/api/vmware/<vmware_id>/vms/<vm_id>/boot-order',
    '/api/vmware/<vmware_id>/vms/<vm_id>/clone',
    '/api/vmware/<vmware_id>/vms/<vm_id>/config',
    '/api/vmware/<vmware_id>/vms/<vm_id>/console',
    '/api/vmware/<vmware_id>/vms/<vm_id>/migrate',
    '/api/vmware/<vmware_id>/vms/<vm_id>/migration-plan',
    '/api/vmware/<vmware_id>/vms/<vm_id>/network',
    '/api/vmware/<vmware_id>/vms/<vm_id>/performance',
    '/api/vmware/<vmware_id>/vms/<vm_id>/power/<action>',
    '/api/vmware/<vmware_id>/vms/<vm_id>/rename',
    '/api/vmware/<vmware_id>/vms/<vm_id>/snapshots',
    '/api/vmware/<vmware_id>/vms/<vm_id>/snapshots/<snapshot_id>',
    '/api/vmware/<vmware_id>/vms/<vm_id>/watch',
    '/api/vmware/bulk-migrate',
    '/api/vmware/bulk-migrate/<run_id>',
    '/api/vmware/bulk-migrate/<run_id>/cancel',
    '/api/vmware/migrations',
    '/api/vmware/migrations/<mid>',
    '/api/vmware/migrations/<mid>/cancel-cutover',
    '/api/vmware/migrations/<mid>/confirm-cutover',
    '/api/vmware/test-connection',
    '/api/xhm/migrate',
    '/api/xhm/migrations',
    '/api/xhm/migrations/<mid>',
    '/api/xhm/plan',
})


def dropped_rules():
    """The rule strings this fork does not serve: every route of DROPPED_BLUEPRINTS and
    REMOVED_RULES."""
    return set(DROPPED_ROUTES) | set(REMOVED_RULES)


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
