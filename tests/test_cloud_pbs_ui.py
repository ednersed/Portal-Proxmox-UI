"""Proxmox Backup Server management in the Cloud layout.

The Backup Servers page of Cloud listed the servers and nothing more; the PBS view (dashboard,
datastores with their groups and snapshots, tasks, jobs, reports) and the dialogs to add or
edit a server, make an encryption key, set the auto-verify schedule and restore a snapshot were
in Modern alone. The dashboard now draws them through renderPbsView and renderPbsDialogs, which
Modern and Cloud both call. In Cloud a card opens the view, a back link returns to the list,
and leaving the page closes the view so its 30 s polling stops. The list is the one the
dashboard polls. Adding a server is for admins on the active instance (#625). LW
"""
from test_ha_ui import _read


def _shell_block(dash):
    """From the bundle handed to the Cloud shell to the end of the return that mounts it."""
    start = dash.index('            const cloudActions = {')
    return dash[start:dash.index('\n            );\n', dash.index('\n            return (\n', start))]


def _dash():
    return _read('web', 'src', 'dashboard.js')


def _cloud():
    return _read('web', 'src', 'cloud.js')


def test_the_helpers_sit_before_the_bundle_of_the_cloud_shell():
    dash = _dash()
    cloud_at = dash.index('            const cloudActions = {')
    view = dash.index('const renderPbsView = () => (')
    dialogs = dash.index('const renderPbsDialogs = () => (')
    assert view < dialogs < cloud_at
    block = _shell_block(dash)
    assert 'renderView: renderPbsView,' in block and '{renderPbsDialogs()}' in block
    for marker in ('{/* LW: Feb 2026 - add/edit PBS server modal */}', '<EncryptionKeyModal', '<VerifyScheduleModal',
                   '<BackupRestoreWizard', '<BackupProgressPane'):
        assert dash.count(marker) == 1, marker
        assert dialogs < dash.index(marker) < cloud_at, marker
    body = dash[view:dialogs]
    for marker in ("{ id: 'datastores', label: t('datastores')", "{ id: 'jobs', label: t('pbsJobsTab')",
                   "{ id: 'reports', label: t('reports')", 'setShowEncryptionKeyModal(true)', 'setShowVerifyScheduleModal(true)',
                   'setShowRestoreWizard({'):
        assert marker in body, marker


def test_the_bundle_hands_over_the_list_the_view_and_a_gated_add():
    dash = _dash()
    block = dash[dash.index('                pbs: {'):]
    block = block[:block.index('\n                },')]
    assert 'servers: pbsServers,' in block and 'selected: selectedPBS,' in block
    assert 'refresh: fetchPBSServers,' in block
    assert "open: (p) => { setSelectedPBS(p); setPbsActiveTab('dashboard'); setPbsSelectedStore(null); }," in block
    assert 'close: () => setSelectedPBS(null),' in block
    assert 'add: isAdmin && !haReadOnly ? () => { setEditingPBS(null); setShowAddPBS(true); } : undefined,' in block


def test_the_page_opens_the_view_and_closes_it_on_leaving():
    cloud = _cloud()
    page = cloud[cloud.index('function CloudPBS('):cloud.index('function CloudCeph(')]
    assert "useCloudData('/api/pbs')" not in page
    assert 'if (p_.selected && p_.renderView) {' in page
    assert '<div className="cloud-mounted">{p_.renderView()}</div>' in page
    assert 'onClick={p_.close}' in page
    assert '{p_.add && <button' in page and 'data-cloud-add-pbs' in page
    assert 'onClick={() => p_.open && p_.open(p)}' in page and "e.key === 'Enter' || e.key === ' '" in page
    shell = cloud[cloud.index('function CloudShell('):]
    assert "React.useEffect(() => { if (section !== 'pbs' && pbsOpen) actions.pbs.close(); }, [section, pbsOpen]);" in shell
    assert 'body = <CloudPBS pbs={actions?.pbs} t={T} />;' in shell
