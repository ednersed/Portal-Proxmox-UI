# -*- coding: utf-8 -*-
"""
Portal Proxmox UI Permissions & Roles - Layer 0
No pegaprox imports allowed.
"""

# User roles
ROLE_ADMIN = 'admin'
ROLE_USER = 'user'
ROLE_VIEWER = 'viewer'

# Builtin roles - cannot be deleted
BUILTIN_ROLES = [ROLE_ADMIN, ROLE_USER, ROLE_VIEWER]

PERMISSIONS = {
    # vm stuff
    'vm.view': 'View VMs and containers',
    'vm.start': 'Start VMs and containers',
    'vm.stop': 'Stop VMs and containers',
    'vm.restart': 'Restart VMs and containers',
    'vm.console': 'Access VM console',
    'vm.migrate': 'Migrate VMs between nodes',
    'vm.clone': 'Clone VMs',
    'vm.delete': 'Delete VMs and containers',
    'vm.create': 'Create new VMs and containers',
    'vm.config': 'Modify VM configuration',
    'vm.snapshot': 'Create/delete snapshots',
    'vm.backup': 'Backup VMs',
    'vm.template': 'Convert to/from template',

    # Cluster permissions
    'cluster.view': 'View cluster info',
    'cluster.add': 'Add new clusters',
    'cluster.delete': 'Remove clusters',
    'cluster.config': 'Modify cluster settings',
    'cluster.join': 'Join nodes to cluster',
    'cluster.admin': 'Full cluster administration (join/remove nodes)',

    # Node permissions
    'node.view': 'View node status',
    'node.shell': 'Access node shell',
    'node.maintenance': 'Toggle maintenance mode',
    'node.update': 'Update node packages',
    'node.reboot': 'Reboot nodes',
    'node.network': 'Modify network config',
    'node.config': 'Change node options',
    'node.certificate': 'Manage SSL certificates',
    'node.power': 'Shutdown/wake nodes',

    # Storage permissions
    'storage.view': 'View storage',
    'storage.upload': 'Upload files to storage',
    'storage.delete': 'Delete files from storage',
    'storage.config': 'Modify storage config',
    'storage.create': 'Add new storage',
    'storage.download': 'Download ISOs/templates',

    # Backup permissions
    'backup.view': 'View backups',
    'backup.create': 'Create backups',
    'backup.restore': 'Restore from backup',
    'backup.delete': 'Delete backups',
    'backup.schedule': 'Manage backup schedules',
    'backup.config': 'Configure backup storage',

    # HA permissions
    'ha.view': 'View HA status',
    'ha.config': 'Configure HA settings',
    'ha.groups': 'Manage HA groups',
    'ha.resources': 'Add/remove HA resources',

    # Firewall permissions
    'firewall.view': 'View firewall rules',
    'firewall.edit': 'Modify firewall rules',
    'firewall.aliases': 'Manage aliases/IPsets',

    # Pool/Resource permissions
    'pool.view': 'View resource pools',
    'pool.manage': 'Create/delete pools',
    'pool.assign': 'Assign VMs to pools',

    # Replication
    'replication.view': 'View replication jobs',
    'replication.manage': 'Create/delete replication',

    # Ceph
    'ceph.manage': 'Manage Ceph OSD, pools, monitors, MDS',

    # SDN
    'sdn.manage': 'Manage SDN zones, vnets, subnets, controllers',

    # Alerts
    'alert.manage': 'Create, edit, delete alert rules',

    # Site Recovery - NS Mar 2026
    # Portal Proxmox UI runs no recovery plans; a database carried over keeps them, and this
    # still decides who sees their gaps in the recovery evidence (api/pbs.py _site_gaps)
    'site_recovery.view': 'View recovery plans and events',

    # Admin permissions
    'admin.users': 'Manage users',
    'admin.roles': 'Manage custom roles',
    'admin.tenants': 'Manage tenants',
    'admin.groups': 'Manage cluster groups',
    'admin.settings': 'Modify system settings',
    'admin.scripts': 'Manage and execute custom scripts',
    'admin.audit': 'View audit logs',
    'admin.api': 'Manage API tokens',

    # Security permissions (MK 2026-06-10: RBAC-ification of admin-only endpoints)
    'security.lockout.view': 'View IP / user brute-force lockouts',
    'security.lockout.manage': 'Clear IP / user lockouts and reset password expiry',
    'security.settings.manage': 'Edit security settings (IP whitelist, CORS, key rotation, compliance)',
    'update.manage': 'Run and configure the in-app updater',

    # PBS permissions
    'pbs.view': 'View PBS servers and datastores',
    'pbs.config': 'Modify PBS server settings',
    'pbs.datastore.view': 'View datastore details and snapshots',
    'pbs.datastore.create': 'Create new datastores on PBS',
    'pbs.datastore.modify': 'Modify datastore configuration',
    'pbs.datastore.delete': 'Delete datastores from PBS',
    'pbs.datastore.gc': 'Run garbage collection on datastores',
    'pbs.datastore.verify': 'Run verification on datastores',
    'pbs.datastore.prune': 'Prune snapshots from datastores',
    'pbs.snapshot.delete': 'Delete individual snapshots',
    'pbs.snapshot.protect': 'Toggle snapshot protection',
    'pbs.snapshot.notes': 'Edit snapshot/group notes',
    'pbs.snapshot.browse': 'Browse and download snapshot files',
    'pbs.jobs.view': 'View sync/verify/prune jobs',
    'pbs.jobs.run': 'Manually trigger jobs',
    'pbs.tasks.view': 'View PBS tasks',
    'pbs.tasks.stop': 'Stop running PBS tasks',
    'pbs.jobs.create': 'Create sync/verify/prune jobs',
    'pbs.jobs.modify': 'Modify existing jobs',
    'pbs.jobs.delete': 'Delete jobs',
    'pbs.notifications.view': 'View notification config',
    'pbs.notifications.manage': 'Create/modify/delete notifications',
    'pbs.traffic.view': 'View traffic control config',
    'pbs.traffic.manage': 'Create/modify/delete traffic controls',
    'pbs.disks.view': 'View disk information',
    'pbs.disks.smart': 'View disk SMART data',
    'pbs.subscription.view': 'View subscription status',
    'pbs.subscription.set': 'Set subscription key',

    # Telemetry - MK Sep 2026 (#818)
    'metrics.view': 'Scrape the Prometheus endpoint (/api/metrics)',

    # Change Guardian - NS Oct 2026
    'changes.view': 'View planned changes and their approval state',
    'changes.request': 'Draft, submit and cancel change plans',
    'changes.approve': 'Approve or reject change plans (never the ones one requested)',
}

# MK Sep 2026 (#818) - permissions whose scope is wider than their name suggests.
# The UI shows this next to the checkbox, because the moment somebody ticks it is
# the moment they need to know. Keep these short and factual: an alarming tone on a
# permission people legitimately need gets read as boilerplate and then ignored.
PERMISSION_WARNINGS = {
    'metrics.view': (
        'Not tenant-scoped. /api/metrics emits gauges for EVERY cluster this '
        'installation knows - node status, quorum, CPU, VM counts - regardless of '
        'which clusters or tenants the holder is otherwise limited to. Grant it to '
        'a dedicated monitoring account, not to a tenant role.'
    ),
    'changes.approve': (
        'Four eyes: whoever requested a plan never approves it, with any account or token of '
        'theirs. A holder who is not an administrator approves only plans for guests they '
        'can reach themselves, never the ones that change nodes, storage, network, firewall, '
        'HA, backup jobs, access or cluster options.'
    ),
    'update.manage': (
        'Not tenant-scoped. Updating or rolling back replaces and restarts this whole '
        'installation, for every tenant on it. Only takes effect for accounts that see '
        'every cluster.'
    ),
}

# Portal Proxmox UI: the permissions of the features this fork removed (VMware/ESXi, XCP-ng,
# the plugins, automated installs, running recovery plans). An account, a role or a tenant
# override saved before still names them: a list that is checked drops them instead of
# refusing the whole save (drop_removed), and no route asks for one any more.
REMOVED_PERMISSIONS = frozenset((
    'site_recovery.manage', 'site_recovery.failover',
    'plugins.view', 'plugins.manage',
    'vmware.view', 'vmware.config', 'vmware.vm.view', 'vmware.vm.power', 'vmware.vm.snapshot',
    'vmware.vm.migrate', 'vmware.host.view', 'vmware.datastore.view', 'vmware.network.view',
    'vmware.vm.manage', 'vmware.cluster.manage',
    'xapi.view', 'xapi.config', 'xapi.vm.view', 'xapi.vm.power', 'xapi.vm.create',
    'xapi.vm.config', 'xapi.vm.delete', 'xapi.vm.clone', 'xapi.vm.migrate', 'xapi.vm.snapshot',
    'xapi.host.view', 'xapi.storage.view', 'xapi.network.view', 'xapi.pool.manage',
    'xapi.template.view', 'xapi.template.manage',
    'autoinstall.view', 'autoinstall.manage',
))


def drop_removed(perms):
    """`perms` without the names of REMOVED_PERMISSIONS; anything that is not a list as it is,
    for the check after it to refuse."""
    if not isinstance(perms, list):
        return perms
    return [p for p in perms if p not in REMOVED_PERMISSIONS]


# Default permissions per role
ROLE_PERMISSIONS = {
    ROLE_ADMIN: list(PERMISSIONS.keys()),
    ROLE_USER: [
        'vm.view', 'vm.start', 'vm.stop', 'vm.restart', 'vm.console', 'vm.migrate',
        'vm.clone', 'vm.config', 'vm.snapshot', 'vm.backup',
        'cluster.view',
        'node.view',
        'storage.view', 'storage.upload', 'storage.download',
        'backup.view', 'backup.create', 'backup.restore', 'backup.delete',
        'ha.view',
        'firewall.view',
        'pool.view', 'pool.assign',
        'replication.view',
        'site_recovery.view',
        'pbs.view', 'pbs.datastore.view', 'pbs.datastore.gc', 'pbs.datastore.verify',
        'pbs.snapshot.notes', 'pbs.snapshot.browse',
        'pbs.jobs.view', 'pbs.tasks.view',
        'pbs.notifications.view', 'pbs.traffic.view', 'pbs.disks.view', 'pbs.subscription.view',
    ],
    ROLE_VIEWER: [
        'vm.view', 'vm.console',
        'cluster.view',
        'node.view',
        'storage.view',
        'backup.view',
        'ha.view',
        'firewall.view',
        'pool.view',
        'replication.view',
        'site_recovery.view',
        'pbs.view', 'pbs.datastore.view', 'pbs.jobs.view', 'pbs.tasks.view',
        'pbs.notifications.view', 'pbs.traffic.view', 'pbs.disks.view', 'pbs.subscription.view',
    ],
}
