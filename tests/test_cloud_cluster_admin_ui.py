"""Cluster management and cluster settings in the Cloud layout.

Portal Proxmox UI renders the Cloud layout only. Adding, renaming, re-configuring, checking,
grouping and deleting clusters, and the settings tab of a cluster (balancing, excluded guests,
HA with its split-brain dialog, API token, transfer network, SMBIOS), were in Modern alone.
The dashboard now draws them through two helpers, renderClusterSettings and
renderClusterDialogs, which Modern and Cloud both call: the Clusters page of Cloud has the add
button, the groups and a menu on each card, and a Cluster Settings page shows the settings of
the selected cluster without the Update Manager and Proxmox HA, which have pages of their own
there. A standby gets none of the actions (#625). The dialog adds Proxmox VE clusters and PBS
only: XCP-ng and ESXi are gone from the server, and Exit Cloud led to a layout that is not
drawn any more. LW
"""
import re

from test_ha_ui import _read


def _dash():
    return _read('web', 'src', 'dashboard.js')


def _cloud():
    return _read('web', 'src', 'cloud.js')


def _cloud_block(dash):
    start = dash.index('            if (isCloud) {')
    return dash[start:dash.index('\n            }\n', start)]


def test_the_helpers_are_defined_before_the_cloud_shell_and_used_by_both_layouts():
    dash = _dash()
    cloud_at = dash.index('            if (isCloud) {')
    settings = dash.index('const renderClusterSettings = (cloud) => (')
    dialogs = dash.index('const renderClusterDialogs = () => (')
    assert settings < dialogs < cloud_at
    block = _cloud_block(dash)
    assert 'renderClusterSettings={() => renderClusterSettings(true)}' in block
    assert '{renderClusterDialogs()}' in block
    modern = dash[dash.index('\n            }\n', cloud_at):]
    assert '{renderClusterSettings(false)}' in modern
    assert modern.count('{renderClusterDialogs()}') == 1
    # each dialog is drawn once, inside the helper
    for marker in ('<AddClusterModal', '{/* Group Manager Modal */}', '{/* Assign Group Modal */}',
                   '<ConnectionCheckModal cluster={connCheckCluster}', '{renamingCluster && (',
                   '<NodeLoginsAfterAddModal', '{nodeCredsNotice && (', '{reconfigureCluster && (',
                   '<GroupSettingsModal', '{/* HA Split-Brain Prevention Settings Modal */}',
                   '<HaNodeDisableReport report={haDisableReport}'):
        assert dash.count(marker) == 1, marker
        assert dialogs < dash.index(marker) < cloud_at, marker


def test_cloud_leaves_out_what_has_a_page_of_its_own():
    dash = _dash()
    start = dash.index('const renderClusterSettings = (cloud) => (')
    body = dash[start:dash.index('const renderClusterDialogs', start)]
    lines, skipped = body.split('\n'), []
    for i, line in enumerate(lines):
        if line.strip() == '{!cloud && (':
            pad = line[:len(line) - len(line.lstrip())]
            end = lines.index(pad + ')}', i)
            skipped.append('\n'.join(lines[i:end + 1]))
    assert len(skipped) == 2
    assert 'data-update-manager' in skipped[1] and '<UpdateManagerSection' in skipped[1]
    assert "{t('proxmoxNativeHa')}" in skipped[0] and '<ProxmoxHaSection clusterId={selectedCluster.id} />' in skipped[0]
    for part in skipped:
        assert 'Balanc' not in part and 'Smbios' not in part
    # the balancing, the history and SMBIOS are drawn in both
    for marker in ("{t('balancingConfig')}", '<ExcludedVMsList', '<BalancerHistory', '<SmbiosAutoConfigSection',
                   'onClick={handleBalanceNow}', 'setShowHaSettings(true)'):
        assert marker in body, marker
    # the theme of Modern is not a cluster setting
    assert 'PEGAPROX_THEMES' not in body


def test_the_actions_go_with_their_gates_and_not_to_a_standby():
    block = _cloud_block(_dash())
    admin = block[block.index('clusterAdmin: {'):block.index('\n                    },', block.index('clusterAdmin: {'))]
    for name in ('add', 'reconfigure', 'check', 'assignGroup', 'groups'):
        assert re.search(rf'\n\s+{name}: isAdmin \? ', admin), name
    assert 'rename: (c) => { setRenamingCluster(c); setRenameValue(' in admin
    assert 'del: (c) => handleDeleteCluster(c.id),' in admin
    readonly = block[block.index('if (haReadOnly) {'):]
    assert "'startUpdate', 'clusterAdmin', 'hostAdmin']" in readonly[:readonly.index('.forEach')]


def test_the_clusters_page_and_the_settings_page():
    cloud = _cloud()
    nav = cloud[cloud.index('function CloudSideNav('):cloud.index('function CloudTopbar(')]
    assert nav.index("{ id: 'clusters',") < nav.index("{ id: 'clustersettings', label: t('clusterSettings')") < nav.index("{ id: 'nodes',")
    page = cloud[cloud.index('function CloudClusters('):cloud.index('function CloudNodes(')]
    for item in ("t('clusterSettings')", "t('renameCluster')", "t('reconfigureCluster')", "t('connCheckTitle')",
                 "t('assignToGroup')", "t('delete')"):
        assert item in page, item
    assert 'data-cloud-add-cluster' in page and 'data-cloud-cluster-groups' in page
    assert '.fed' not in page
    shell = cloud[cloud.index('function CloudShell('):]
    assert "admin={actions?.clusterAdmin}" in shell
    case = shell[shell.index("case 'clustersettings':"):]
    case = case[:case.index('break;')]
    assert 'selectedCluster && renderClusterSettings ?' in case and '{renderClusterSettings()}' in case


def test_no_way_out_to_modern_and_no_launcher():
    cloud, dash = _cloud(), _dash()
    for gone in ('onExitCloud', 'CloudClassicLauncher', "t('cloud.exit')"):
        assert gone not in cloud, gone
    assert 'onExitCloud' not in dash
    assert "ui_layout: 'modern'" not in dash


def test_the_dialog_adds_proxmox_and_pbs_only():
    src = _read('web', 'src', 'create_modals.js')
    modal = src[src.index('function AddClusterModal('):src.index('\n        }\n', src.index('const handleSubmit', src.index('function AddClusterModal(')))]
    for gone in ('xcpng', 'vmware', 'onAddVMware', 'XCP-ng', 'ESXi'):
        assert gone not in modal, gone
    assert "{ id: 'proxmox', label: 'Proxmox VE'" in src and "{ id: 'pbs', label: 'PBS'" in src
    assert 'emptyXcpConfig' not in src and 'emptyVmwareConfig' not in src
    dash = _dash()
    assert "{ id: 'xcpng'" not in dash and "{ id: 'vmware', label: 'ESXi'" not in dash
    assert 'onAddVMware' not in dash


def test_the_dialogs_beside_the_shell_take_the_text_colour():
    html = _read('web', 'index.html.original')
    assert 'body[data-layout="cloud"] { color:var(--color-text, #e6f1f8); }' in html
