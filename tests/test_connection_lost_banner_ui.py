"""The "Live updates disconnected" banner leaves the Cloud top bar usable.

It came up as a bar over the whole width of the top edge, 4 s after the live updates
stream dropped, and took the clicks meant for what lies under it: the user menu (the
API reference, the profile, sign out), the search and the settings of the Cloud top
bar could not be reached for as long as the stream was down. Now it is a pill in the
middle of the top edge that takes no clicks, and it still says what it said.

Drives the built bundle in headless Chromium against the fake server of
tests/test_ha_ui.py, which answers no event stream. Skips where Playwright is not
installed.
"""
from test_ha_ui import _App, _FakeServer, _read, browser  # noqa: F401


def test_the_banner_takes_no_clicks_in_the_source():
    src = _read('web', 'src', 'ui.js')
    banner = src[src.index('function ConnectionLostBanner('):src.index('function downloadCsv(')]
    assert "pointerEvents: 'none'" in banner and "width: 'fit-content'" in banner
    assert 'w-full' not in banner


def test_runtime_the_user_menu_opens_while_the_stream_is_down(browser):  # noqa: F811
    app = _App(browser, _FakeServer(role='standalone'), clock=True)
    try:
        page = app.page
        page.clock.run_for(5000)
        banner = page.locator('[data-connection-lost]')
        banner.wait_for(timeout=5000)
        assert 'Live updates disconnected' in banner.inner_text()
        box = banner.bounding_box()
        assert box['width'] < 800, box
        # what lies under the top edge gets the click: the user menu at its right end
        user = page.locator('.cloud-user-btn').first
        ub = user.bounding_box()
        hit = page.evaluate('([x, y]) => !!document.elementFromPoint(x, y)?.closest(".cloud-user-btn")',
                            [ub['x'] + ub['width'] / 2, ub['y'] + ub['height'] / 2])
        assert hit
        user.click(timeout=3000)
        page.locator('.cloud-menu-item', has_text='API reference').first.wait_for(timeout=3000)
        # and a click on the pill itself reaches the page under it
        assert page.evaluate('([x, y]) => !document.elementFromPoint(x, y)?.closest("[data-connection-lost]")',
                             [box['x'] + box['width'] / 2, box['y'] + box['height'] / 2])
        assert not [e for e in app.errors if 'pageerror' in e], app.errors
    finally:
        app.ctx.close()
