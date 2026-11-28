"""The cluster report (Reports > Summary) in the Cloud layout.

The summary of a cluster (live gauges, the history of the period, the busiest guests by CPU and
by memory, PNG and PDF export) was in Modern alone. The dashboard draws it through
renderReportSummary, which Modern and Cloud both call. Cloud has a page for it under Reports and
tells the dashboard when it is shown (cloudReport), so the summary and both top lists load for
it as they do for the reports tab of Modern. The page only reads and exports. LW
"""
from test_ha_ui import _read


def _dash():
    return _read('web', 'src', 'dashboard.js')


def test_the_helper_sits_before_the_cloud_shell_and_both_layouts_call_it():
    dash = _dash()
    cloud_at = dash.index('            if (isCloud) {')
    helper = dash.index('const renderReportSummary = () => (')
    assert helper < cloud_at
    body = dash[helper:dash.index('\n            );\n', helper)]
    for marker in ('id="report-summary-content"', 'data-report-unread="summary"', 'generatePegaProxPDF({',
                   'onClick={() => setReportPeriod(p)}', "loadTopVms('memory')"):
        assert marker in body, marker
    assert dash.count('id="report-summary-content"') == 1
    block = dash[cloud_at:dash.index('\n            }\n', cloud_at)]
    assert 'report: { show: setCloudReport, render: renderReportSummary },' in block
    modern = dash[dash.index('\n            }\n', cloud_at):]
    assert "{reportSubTab === 'summary' && renderReportSummary()}" in modern


def test_the_loads_run_for_the_cloud_page():
    dash = _dash()
    assert 'const [cloudReport, setCloudReport] = useState(false);' in dash
    load = dash[dash.index("if ((activeTab === 'reports' || cloudReport) && selectedCluster?.id) {"):]
    load = load[:load.index('}, [activeTab, cloudReport, reportPeriod, selectedCluster?.id]);')]
    for call in ('loadReportSummary(reportPeriod, selectedCluster.id);', "loadTopVms('cpu', 10, selectedCluster.id);",
                 "loadTopVms('memory', 10, selectedCluster.id);"):
        assert call in load, call


def test_cloud_has_the_page_and_says_when_it_is_shown():
    cloud = _read('web', 'src', 'cloud.js')
    nav = cloud[cloud.index('function CloudSideNav('):cloud.index('function CloudTopbar(')]
    assert nav.index("{ id: 'clusterreport', label: t('reportSummary'), icon: 'BarChart' }") < nav.index("{ id: 'apihealth',")
    shell = cloud[cloud.index('function CloudShell('):]
    assert "React.useEffect(() => { actions?.report?.show?.(section === 'clusterreport'); }, [section]);" in shell
    case = shell[shell.index("case 'clusterreport':"):]
    case = case[:case.index('break;')]
    assert 'data-cloud-report' in case and '{actions.report.render()}' in case
    assert "clusterreport: T('reportSummary') || 'Summary'," in shell
