"""The cluster report (Reports > Summary) in the Cloud layout.

The summary of a cluster (live gauges, the history of the period, the busiest guests by CPU and
by memory, PNG and PDF export) was in Modern alone. The dashboard draws it through
renderReportSummary, which Modern and Cloud both call. Cloud has a page for it under Reports and
tells the dashboard when it is shown (cloudReport), so the summary and both top lists load for
it as they do for the reports tab of Modern. The page only reads and exports. LW
"""
from test_ha_ui import _read


def _shell_block(dash):
    """From the bundle handed to the Cloud shell to the end of the return that mounts it."""
    start = dash.index('            const cloudActions = {')
    return dash[start:dash.index('\n            );\n', dash.index('\n            return (\n', start))]


def _dash():
    return _read('web', 'src', 'dashboard.js')


def test_the_helper_sits_before_the_bundle_of_the_cloud_shell():
    dash = _dash()
    cloud_at = dash.index('            const cloudActions = {')
    helper = dash.index('const renderReportSummary = () => (')
    assert helper < cloud_at
    body = dash[helper:dash.index('\n            );\n', helper)]
    for marker in ('id="report-summary-content"', 'data-report-unread="summary"', 'generatePegaProxPDF({',
                   'onClick={() => setReportPeriod(p)}', "loadTopVms('memory')"):
        assert marker in body, marker
    assert dash.count('id="report-summary-content"') == 1
    block = _shell_block(dash)
    assert 'report: { show: setCloudReport, render: renderReportSummary },' in block


def test_the_loads_run_for_the_cloud_page():
    dash = _dash()
    assert 'const [cloudReport, setCloudReport] = useState(false);' in dash
    load = dash[dash.index("if (cloudReport && selectedCluster?.id) {"):]
    load = load[:load.index('}, [cloudReport, reportPeriod, selectedCluster?.id]);')]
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
