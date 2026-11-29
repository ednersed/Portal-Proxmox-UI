"""The selected cluster's reads of a hidden tab, and while the live stream is up, at runtime.

Portal Proxmox UI reads nothing for a tab nobody looks at, and reads the nodes and guests of
the selected cluster once a minute instead of every 15 s while the live stream brings them.
Drives the built bundle (web/index.html) in headless Chromium against the fake server of
tests/test_ha_ui.py, with Playwright's clock. Skips where Playwright is not installed.
"""
import json

import pytest

from test_ha_ui import _FakeServer, _App, browser, CLUSTER, VM  # noqa: F401

RESOURCES = '/api/clusters/c1/resources'
# only the poll of the selected cluster reads its node metrics; the guests are read by the
# 30 s round of all clusters as well
METRICS = '/api/clusters/c1/metrics'
CLUSTERS = '/api/clusters'


class _Streaming(_FakeServer):
    """Hands out a stream token, and every stream it opens brings one frame of the cluster's
    guests and ends. The browser opens the next one a second later."""

    def handle(self, route):
        if '/api/sse/updates' in route.request.url:
            self.calls.append(('GET', '/api/sse/updates'))
            frame = json.dumps({'type': 'resources', 'cluster_id': 'c1', 'data': [VM]})
            return route.fulfill(status=200, body=f'retry: 300\ndata: {frame}\n\n',
                                 headers={'Content-Type': 'text/event-stream'})
        if route.request.url.endswith('/api/sse/token'):
            self.calls.append(('POST', '/api/sse/token'))
            return route.fulfill(status=200, body=json.dumps({'token': 'tok'}),
                                 headers={'Content-Type': 'application/json'})
        return super().handle(route)


def _open(browser, server):  # noqa: F811
    a = _App(browser, server, clock=True)
    a.page.wait_for_function('() => !!window.pegaproxVmList', timeout=15000)
    return a


@pytest.fixture
def app(browser):  # noqa: F811
    a = _open(browser, _FakeServer(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM]))
    yield a
    a.ctx.close()


@pytest.fixture
def streaming(browser):  # noqa: F811
    a = _open(browser, _Streaming(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM]))
    yield a
    a.ctx.close()


def _count(app, path):
    return sum(1 for _, p in app.server.calls if p == path)


def _hide(page, hidden):
    page.evaluate('''(h) => {
        Object.defineProperty(document, 'hidden', {configurable: true, get: () => h});
        Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => h ? 'hidden' : 'visible'});
        document.dispatchEvent(new Event('visibilitychange'));
    }''', hidden)


def _settle(page):
    # let the reads the timers started reach the fake server
    for _ in range(4):
        page.wait_for_timeout(250)


def test_runtime_a_visible_tab_without_the_stream_reads_every_15_s(app):
    for _ in range(3):
        before = _count(app, METRICS)
        app.page.clock.run_for(15000)
        _settle(app.page)
        assert _count(app, METRICS) > before
    assert not app.errors, app.errors


def test_runtime_a_hidden_tab_reads_nothing_and_everything_when_it_shows(app):
    page = app.page
    _hide(page, True)
    _settle(page)
    before, clusters = _count(app, METRICS), _count(app, CLUSTERS)
    page.clock.run_for(65000)
    _settle(page)
    assert _count(app, METRICS) == before
    assert _count(app, CLUSTERS) == clusters
    _hide(page, False)
    _settle(page)
    assert _count(app, METRICS) > before
    assert not app.errors, app.errors


def test_runtime_the_live_stream_leaves_a_read_a_minute(streaming):
    page = streaming.page
    deadline = 40
    while _count(streaming, '/api/sse/updates') < 2 and deadline:
        page.wait_for_timeout(250)
        deadline -= 1
    assert _count(streaming, '/api/sse/updates') >= 2, 'the stream did not open'
    reads = []
    for _ in range(8):
        before = _count(streaming, METRICS)
        page.wait_for_timeout(500)  # a frame arrives
        page.clock.run_for(15000)
        _settle(page)
        reads.append(_count(streaming, METRICS) - before)
    # every 4th tick of 15 s reads the nodes and guests, the others leave them to the stream
    assert sum(1 for r in reads if r) == 2, reads
    # each fake stream ends after its frame, which the page logs as a stream error
    assert not [e for e in streaming.errors if 'SSE error' not in e], streaming.errors
