"""Tabs, card actions and tables that do not fit stay reachable at laptop widths.

The shell clips sideways (#727), so whatever runs past the edge of the window has no scrollbar to
reach it by. Upstream lost tabs, the actions of a resource card and the last column of the node
tables at 1366 and 1024 in its other layouts; the Cloud pages are held to the same rule: a control
of the page whose middle is out of the window sits in a box that scrolls sideways.

Drives the built bundle in headless Chromium with the fake of tests/cloud_views.py; skips where
Playwright is not installed.
"""
import pathlib

import pytest

from cloud_views import VIEW_READS, VIEW_RESOURCES, VIEW_STORAGE, VIEWS, _GuardApp, _GuardServer, browser, go  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUNDLE = ROOT / 'web' / 'index.html'
WIDTHS = [1366, 1280, 1024]

# a control is lost when its middle is out of the window and no box around it, itself inside the window, scrolls sideways
LOST = '''() => {
  const out = [];
  for (const n of document.querySelectorAll('.cloud-content button, .cloud-content a[href], .cloud-content input, .cloud-content select')) {
    const r = n.getBoundingClientRect();
    if (r.width < 4 || r.height < 4 || getComputedStyle(n).visibility === 'hidden') continue;
    const x = (r.left + r.right) / 2;
    if (x >= 0 && x <= innerWidth) continue;
    let scroller = false;
    for (let p = n.parentElement; p; p = p.parentElement) {
      const o = getComputedStyle(p).overflowX, q = p.getBoundingClientRect();
      if ((o === 'auto' || o === 'scroll') && p.scrollWidth > p.clientWidth + 1 && q.left >= -1 && q.right <= innerWidth + 1) { scroller = true; break; }
    }
    if (!scroller) out.push([(n.getAttribute('title') || n.textContent || n.tagName).trim().slice(0, 24), Math.round(r.left), Math.round(r.right)]);
  }
  return out;
}'''


@pytest.mark.parametrize('view', [v for v in VIEWS if v != 'settings'])
def test_runtime_nothing_in_the_page_runs_out_of_the_window(browser, view):  # noqa: F811
    server = _GuardServer(bundle=BUNDLE.read_bytes(), layout='cloud', extra=VIEW_READS.get(view), resources=VIEW_RESOURCES.get(view))
    app = _GuardApp(browser, server, storage=VIEW_STORAGE.get(view))
    try:
        go(app, view)
        page = app.page
        lost = {}
        for width in WIDTHS:
            page.set_viewport_size({'width': width, 'height': 700})
            page.wait_for_timeout(200)
            found = page.evaluate(LOST)
            if found:
                lost[width] = found
        assert not lost, lost
    finally:
        app.close()
