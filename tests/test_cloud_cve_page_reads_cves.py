"""The Cloud CVE page counts CVEs, not pending updates.

A node always has `packages` with its pending updates, and an empty list is true in JavaScript's `||` only by
being an array: `n.packages || n.cves` never reached the CVEs. A node with CVEs and nothing pending read
"0 vulnerabilities, no known vulnerabilities", and plain updates counted as vulnerabilities.

Drives the built bundle in headless Chromium with the fake server of tests/test_ha_ui.py.
"""
import re

import pytest

from test_ha_ui import CLUSTER, NODE_METRICS, SSE_TOKEN, VM, browser, _App, _FakeServer  # noqa: F401

CVE = {'cve': 'CVE-2026-1001', 'package': 'openssl', 'urgency': 'high', 'status': 'fixed', 'fixed': True}
PLAIN = {'name': 'curl', 'current': '8.14', 'available': '8.15', 'security': False, 'severity': 'low'}
SECURITY = {'name': 'libxml2', 'current': '2.9', 'available': '2.10', 'security': True, 'severity': 'critical'}


def _page(browser, node):  # noqa: F811
    app = _App(browser, _FakeServer(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM], metrics=NODE_METRICS, extra={
        **SSE_TOKEN, ('POST', '/api/clusters/c1/reports/cve-scan'): (200, {'results': [dict({'node': 'pve1'}, **node)]})}))
    page = app.page
    page.locator('.cloud-nav-item', has_text='CVE Scanner').first.click()
    page.locator('.cloud-btn-primary').first.click()
    page.locator('.cloud-kpi-grid').first.wait_for(timeout=5000)
    return app, page


@pytest.mark.parametrize('node,shown,hidden,clean', [
    ({'packages': [], 'cves': [CVE]}, ['CVE-2026-1001', 'openssl', 'high'], [], False),
    ({'packages': [PLAIN], 'cves': [CVE]}, ['CVE-2026-1001'], ['curl'], False),
    ({'packages': [PLAIN], 'cves': []}, [], ['curl'], True),
    ({'packages': [SECURITY, PLAIN], 'cves': []}, ['libxml2', 'critical', '2.9'], ['curl'], False),
    ({'packages': [SECURITY], 'cves': [], 'debsecan_available': True}, [], ['libxml2'], True),
    ({'packages': [], 'cves': []}, [], [], True),
], ids=['cves-and-nothing-pending', 'cves-and-updates', 'only-plain-updates', 'no-debsecan-security-update',
        'debsecan-found-none', 'clean'])
def test_runtime_what_a_node_reports(browser, node, shown, hidden, clean):  # noqa: F811
    app, page = _page(browser, node)
    try:
        text = page.locator('.cloud-body').first.inner_text()
        for word in shown:
            assert word in text, (word, text)
        for word in hidden:
            assert word not in text, (word, text)
        assert ('No known vulnerabilities' in text) is clean, text
        assert not app.errors, app.errors
    finally:
        app.ctx.close()


# the worst first, whatever order the scan sends; a level the table does not know beside medium
# (in the scan's order there), Debian's unimportant last
UNSORTED = [dict(CVE, cve='CVE-2026-2001', package='curl', urgency='low'),
            dict(CVE, cve='CVE-2026-2002', package='bash', urgency='unimportant'),
            dict(CVE, cve='CVE-2026-2003', package='openssl', urgency='medium'),
            dict(CVE, cve='CVE-2026-2004', package='openssh-server', urgency='high'),
            dict(CVE, cve='CVE-2026-2005', package='zlib1g', urgency='not yet assigned')]


def test_runtime_the_table_puts_the_worst_first_and_links_each_cve(browser):  # noqa: F811
    app, page = _page(browser, {'packages': [], 'cves': UNSORTED})
    try:
        rows = page.locator('.cloud-table tbody tr').evaluate_all(
            'rs => rs.map(r => [r.cells[2].textContent.trim(), r.cells[3].textContent.trim()])')
        assert rows == [['CVE-2026-2004', 'high'], ['CVE-2026-2003', 'medium'], ['CVE-2026-2005', 'not yet assigned'],
                        ['CVE-2026-2001', 'low'], ['CVE-2026-2002', 'unimportant']], rows
        links = page.locator('[data-cve-link]').evaluate_all('as => as.map(a => [a.href, a.target, a.rel])')
        assert links[0] == ['https://nvd.nist.gov/vuln/detail/CVE-2026-2004', '_blank', 'noopener noreferrer'], links
        assert len(links) == 5
        assert not app.errors, app.errors
    finally:
        app.ctx.close()


def test_runtime_the_report_saves_as_a_pdf(browser):  # noqa: F811
    app, page = _page(browser, {'packages': [], 'cves': UNSORTED})
    try:
        with page.expect_download(timeout=15000) as dl:
            page.locator('[data-cve-pdf]').click()
        name = dl.value.suggested_filename
        assert re.fullmatch(r'portal-proxmox-cve-Testi-\d{4}-\d{2}-\d{2}\.pdf', name), name
        assert not app.errors, app.errors
    finally:
        app.ctx.close()


def test_runtime_no_pdf_before_a_scan(browser):  # noqa: F811
    app = _App(browser, _FakeServer(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM],
                                    metrics=NODE_METRICS, extra=dict(SSE_TOKEN)))
    try:
        app.page.locator('.cloud-nav-item', has_text='CVE Scanner').first.click()
        app.page.get_by_text('No scan yet').first.wait_for(timeout=5000)
        assert app.page.locator('[data-cve-pdf]').count() == 0
    finally:
        app.ctx.close()
