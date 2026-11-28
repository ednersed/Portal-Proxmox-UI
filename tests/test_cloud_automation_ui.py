"""Tags, alert rules, affinity rules and node hardening in the Cloud layout.

These four sub-tabs of the automation tab were in Modern alone. The dashboard draws them through
renderAutomation(sub), with their dialogs in renderAutomationDialogs, and Modern and Cloud both
call them. Cloud has a page for each under Automation, and tells the dashboard which one is
shown (cloudAutomation), so the loads that ran for the automation tab of Modern run for it
too: the tags, alert rules, active alerts, mutes, affinity rules, and the hardening profiles.
What acts on these pages is held back on a standby inside them, as in Modern (#625). LW
"""
import re

from test_ha_ui import _read


def _dash():
    return _read('web', 'src', 'dashboard.js')


def test_the_helpers_sit_before_the_cloud_shell_and_both_layouts_call_them():
    dash = _dash()
    cloud_at = dash.index('            if (isCloud) {')
    pages = dash.index('const renderAutomation = (sub) => (')
    dialogs = dash.index('const renderAutomationDialogs = () => (')
    assert pages < dialogs < cloud_at
    body = dash[pages:dialogs]
    assert re.findall(r"\{sub === '(\w+)' && \(", body) == ['tags', 'alerts', 'affinity', 'hardening']
    assert 'automationSubTab' not in body
    for marker in ('{/* Alert Modal - NS Jan 2026', '{/* Affinity Rule Modal - NS Jan 2026 */}'):
        assert dash.count(marker) == 1 and dialogs < dash.index(marker) < cloud_at, marker
    block = dash[cloud_at:dash.index('\n            }\n', cloud_at)]
    assert 'automation: { show: setCloudAutomation, render: renderAutomation },' in block
    assert '{renderAutomationDialogs()}' in block
    modern = dash[dash.index('\n            }\n', cloud_at):]
    assert '{renderAutomation(automationSubTab)}' in modern and modern.count('{renderAutomationDialogs()}') == 1


def test_the_loads_run_for_the_page_cloud_shows():
    dash = _dash()
    assert 'const [cloudAutomation, setCloudAutomation] = useState(null);' in dash
    assert ("if ((activeTab === 'automation' && automationSubTab === 'hardening') || cloudAutomation === 'hardening') "
            "loadHardenProfiles();\n            }, [activeTab, automationSubTab, cloudAutomation]);") in dash
    load = dash[dash.index("if ((activeTab === 'automation' || cloudAutomation) && selectedCluster?.id) {"):]
    load = load[:load.index('}, [activeTab, cloudAutomation, selectedCluster?.id]);')]
    for call in ('loadClusterTags(', 'loadClusterAlerts(', 'loadActiveAlerts(', 'loadAlertMutes(', 'loadClusterAffinityRules('):
        assert call in load, call


def test_cloud_has_a_page_each_and_says_which_is_shown():
    cloud = _read('web', 'src', 'cloud.js')
    nav = cloud[cloud.index('function CloudSideNav('):cloud.index('function CloudTopbar(')]
    for item in ("{ id: 'alertrules', label: t('cloudNavAlertRules')", "{ id: 'tags', label: t('tagsLabels')",
                 "{ id: 'affinity', label: t('affinityRules')", "{ id: 'hardening', label: t('hardenNode')"):
        assert item in nav, item
    shell = cloud[cloud.index('function CloudShell('):]
    assert "const AUTOMATION = { alertrules: 'alerts', tags: 'tags', affinity: 'affinity', hardening: 'hardening' };" in shell
    assert 'React.useEffect(() => { actions?.automation?.show?.(AUTOMATION[section] || null); }, [section]);' in shell
    assert '{actions.automation.render(AUTOMATION[section])}' in shell
    tr = _read('web', 'src', 'translations.js')
    assert "cloudNavAlertRules: 'Alert rules'," in tr and "cloudNavAlertRules: 'Правила оповещений'," in tr
