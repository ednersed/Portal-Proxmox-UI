"""The buttons at the end of a row of a page stay on the screen of a phone.

The shell clips sideways (#727), so what runs past the edge has no scrollbar to reach it by. Upstream
lost Configure and Actions of a guest, Scan now and Refresh, the export buttons and the longer time
ranges that way on a phone; the Cloud pages are held to the same rule with the side navigation
folded: a control of the page whose middle is out of the window sits in a box that scrolls sideways.

Drives the built bundle in headless Chromium with the fake of tests/cloud_views.py; skips where
Playwright is not installed.
"""
import pathlib

import pytest

from cloud_views import VIEW_READS, VIEW_RESOURCES, VIEW_STORAGE, VIEWS, _GuardApp, _GuardServer, browser, go  # noqa: F401

BUNDLE = pathlib.Path(__file__).resolve().parent.parent / 'web' / 'index.html'
WIDTHS = [600, 412]

# a control is lost when its middle is out of the window and no box around it, itself inside the window, scrolls sideways
LOST = '''() => {
  const out = [];
  for (const n of document.querySelectorAll('.cloud-content button, .cloud-content input, .cloud-content select, .cloud-content a[href]')) {
    if (n.closest('.cloud-topbar')) continue;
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


# the pages, not the dialogs that settings, the configuration and the metrics of a guest open over them
PAGES = [v for v in VIEWS if v not in ('settings', 'vmperf') and not v.startswith('config')]


@pytest.mark.parametrize('view', PAGES)
def test_runtime_nothing_in_the_page_runs_off_a_phone(browser, view):  # noqa: F811
    server = _GuardServer(bundle=BUNDLE.read_bytes(), layout='cloud', extra=VIEW_READS.get(view), resources=VIEW_RESOURCES.get(view))
    app = _GuardApp(browser, server, storage=VIEW_STORAGE.get(view))
    try:
        go(app, view)
        page = app.page
        page.locator('.cloud-nav-collapse').click()
        lost = {}
        for width in WIDTHS:
            page.set_viewport_size({'width': width, 'height': 800})
            page.wait_for_timeout(200)
            found = page.evaluate(LOST)
            if found:
                lost[width] = found
        assert not lost, lost
    finally:
        app.close()
