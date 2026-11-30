"""The overview of Cloud: what needs attention first, then the capacity of the cluster and its last day.

The redesign put a line on top of the overview with what needs a look (no quorum, clusters not
connected, hosts offline, failed tasks of the last day, full hosts, degraded hardware, hosts in
maintenance), each a link to the page that shows it, and a calm line when there is nothing. The
two gauges became the capacity of the cluster (CPU, memory, storage of the datacenter status) with
a chart of CPU and memory over the last day, from the samples PegaProx stores
(reports/summary?period=day). The tiles lost their gradients.

Drives the built bundle in headless Chromium with the fake server of tests/test_ha_ui.py; skips
where Playwright is not installed.
"""
import time

from cloud_nav import cloud_nav
from test_ha_ui import CLUSTER, NODE_METRICS, VM, _read, browser, open_app  # noqa: F401

REPORT = ('GET', '/api/clusters/c1/reports/summary')
DC = ('GET', '/api/clusters/c1/datacenter/status')
TASKS = ('GET', '/api/clusters/c1/tasks')
STAMPS = ['2026-11-29T%02d:00:00+00:00' % h for h in range(24)]
DAY = {'period': 'day', 'timestamps': STAMPS, 'cpu': {'samples': [10 + h for h in range(24)]},
       'memory': {'samples': [40.0] * 24}, 'vms_running': {'samples': []}}
STATUS = {'cluster': {'name': 'Testi', 'quorate': True, 'standalone': False}, 'nodes': {'online': 1, 'offline': 0, 'total': 1},
          'resources': {'cpu': {'total': 8, 'used': 2, 'percent': 25.0},
                        'memory': {'total': 32 * 2 ** 30, 'used': 8 * 2 ** 30, 'percent': 25.0},
                        'storage': {'total': 2 ** 40, 'used': 2 ** 39, 'percent': 50.0}}}


def _overview(open_app, metrics=NODE_METRICS, extra=None, clusters=(CLUSTER,)):
    reads = {REPORT: (200, DAY), DC: (200, STATUS), TASKS: (200, [])}
    reads.update(extra or {})
    app = open_app(role='standalone', layout='cloud', clusters=list(clusters), resources=[VM], metrics=metrics, extra=reads)
    cloud_nav(app.page, 'Overview')
    app.page.locator('[data-overview-attention]').wait_for(timeout=8000)
    return app, app.page


def _items(page):
    return page.locator('[data-overview-attention] [data-attention]').evaluate_all('(b) => b.map(x => x.dataset.attention)')


def test_the_shell_hands_the_overview_its_last_day():
    cloud = _read('web', 'src', 'cloud.js')
    assert "authFetch(`${API_URL}/clusters/${cid}/reports/summary?period=day`)" in cloud
    assert 'favorites={favCard} loadCapacity={loadCapacity} t={T} />;' in cloud
    # the gauges are gone, the gauge of the cluster health card keeps its own style
    assert 'function CloudGauge(' not in cloud
    html = _read('web', 'index.html.original')
    assert 'linear-gradient(135deg, color-mix(in srgb, var(--kpi-accent)' not in html


def test_runtime_nothing_to_look_at_says_so(open_app):
    app, page = _overview(open_app)
    assert _items(page) == []
    assert page.locator('[data-overview-attention="0"]').inner_text().strip() == 'Nothing needs attention'
    cap = page.locator('[data-overview-capacity]')
    text = cap.inner_text()
    assert '25% · 8 cores' in text and '8.0 GiB / 32.0 GiB' in text and 'Storage' in text, text
    assert not app.errors, app.errors


def test_runtime_what_needs_a_look_links_to_its_page(open_app):
    now = int(time.time())
    metrics = dict(NODE_METRICS,
                   pve2=dict(NODE_METRICS['pve1'], status='offline'),
                   pve3=dict(NODE_METRICS['pve1'], maintenance_mode=True),
                   pve4=dict(NODE_METRICS['pve1'], mem_percent=95.0))
    tasks = [{'upid': 'a', 'type': 'vzdump', 'status': 'job errors', 'node': 'pve1', 'starttime': now - 600},
             {'upid': 'b', 'type': 'qmstart', 'status': 'OK', 'node': 'pve1', 'starttime': now - 600},
             {'upid': 'c', 'type': 'qmstart', 'status': 'WARNINGS: 1', 'node': 'pve1', 'starttime': now - 600},
             {'upid': 'd', 'type': 'qmstart', 'status': 'running', 'node': 'pve1', 'starttime': now - 60},
             # a failure two days ago is no news of today
             {'upid': 'e', 'type': 'qmstart', 'status': 'failed', 'node': 'pve1', 'starttime': now - 2 * 86400}]
    status = dict(STATUS, cluster={'name': 'Testi', 'quorate': False, 'standalone': False})
    away = dict(CLUSTER, id='c2', name='Away', display_name='Away', connected=False)
    app, page = _overview(open_app, metrics=metrics, extra={TASKS: (200, tasks), DC: (200, status)}, clusters=(CLUSTER, away))
    page.locator('[data-attention="tasks"]').wait_for(timeout=5000)
    assert _items(page) == ['quorum', 'clusters', 'offline', 'tasks', 'full', 'maintenance'], _items(page)
    texts = page.locator('[data-overview-attention] [data-attention]').all_inner_texts()
    assert [x.strip() for x in texts] == ['The cluster has no quorum', 'Clusters not connected: 1', 'Hosts offline: 1',
                                          'Failed tasks in the last day: 1', 'Hosts at 90% CPU or memory: 1',
                                          'Hosts in maintenance: 1'], texts
    page.locator('[data-attention="offline"]').click()
    page.locator('[data-host-table]').wait_for(timeout=5000)
    assert not app.errors, app.errors


def test_runtime_the_last_day_is_a_chart(open_app):
    app, page = _overview(open_app)
    chart = page.locator('[data-overview-chart]')
    chart.wait_for(timeout=5000)
    assert chart.locator('svg path').count() == 2
    legend = chart.locator('.cloud-capacity-legend').inner_text()
    assert 'CPU' in legend and '33%' in legend and '40%' in legend and 'Last 24 hours' in legend, legend
    # the pointer at the start shows the first sample and its time
    box = chart.locator('svg').bounding_box()
    page.mouse.move(box['x'] + 1, box['y'] + box['height'] / 2)
    page.wait_for_function("() => document.querySelector('.cloud-capacity-legend').innerText.includes('10%')", timeout=3000)
    assert chart.locator('.cloud-capacity-cursor').count() == 1
    assert [c for c in app.server.calls if c == REPORT] and 'period=day' in [u for u in app.server.urls if 'reports/summary' in u][0]
    assert not app.errors, app.errors


def test_runtime_no_history_and_a_refused_read(open_app):
    app, page = _overview(open_app, extra={REPORT: (200, dict(DAY, timestamps=[], cpu={'samples': []}, memory={'samples': []}))})
    page.locator('[data-overview-chart-empty]').wait_for(timeout=5000)
    app2, page2 = _overview(open_app, extra={REPORT: (403, {'error': 'Permission denied'})})
    page2.wait_for_function("() => !document.querySelector('[data-overview-capacity] .cloud-capacity-empty')", timeout=5000)
    assert page2.locator('[data-overview-chart]').count() == 0
    # the bars stay
    assert '25% · 8 cores' in page2.locator('[data-overview-capacity]').inner_text()
