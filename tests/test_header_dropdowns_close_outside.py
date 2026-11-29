"""A click anywhere outside a dropdown of the header closes it, also below the header.

The dropdowns of Modern's header put a fixed inset-0 catcher behind themselves, and a backdrop-filter
on that header made the header, not the window, what fixed measures from: a click on the page
reached the page and left the menu open. The header of Cloud is the only one left; its user menu
sits on the body and closes on a press outside it. (The search results, Add Cluster, notifications
and the drawer toggle were in Modern's and Corporate's headers and went with them; Cloud's search
opens the command palette.)

Drives the built bundle with a real mouse in headless Chromium and Firefox with the fake server
of tests/test_ha_ui.py; skips where Playwright or the browser is not installed.
"""
import pytest

from test_ha_ui import CLUSTER, NODE_METRICS, SSE_TOKEN, VM, _App, _FakeServer

ENGINES = ['chromium', 'firefox']
USER_MENU = '.cloud-topbar-actions .cloud-menu-trigger-plain'


@pytest.fixture(scope='module')
def browsers():
    state, started = {'pw': None}, {}

    def get(name):
        if name in started:
            return started[name]
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            pytest.skip('Playwright is not installed')
        if state['pw'] is None:
            try:
                state['pw'] = sync_playwright().start()
            except Exception as e:
                pytest.skip(f'Playwright does not start here: {e}')
        try:
            started[name] = getattr(state['pw'], name).launch(headless=True)
        except Exception as e:
            pytest.skip(f'no {name} for Playwright: {e}')
        return started[name]
    yield get
    for br in started.values():
        br.close()
    if state['pw'] is not None:
        state['pw'].stop()


@pytest.fixture
def open_app(browsers):
    apps = []

    def _open(engine, clusters=(CLUSTER,)):
        app = _App(browsers(engine), _FakeServer(role='standalone', layout='cloud', clusters=list(clusters), resources=[VM],
                                                 metrics=NODE_METRICS, extra=dict(SSE_TOKEN)))
        apps.append(app)
        return app
    yield _open
    for app in apps:
        app.ctx.close()


def _click_the_page(page):
    # low on the page, well below the header and below any dropdown
    page.mouse.click(800, 900)
    page.wait_for_timeout(200)


def _open_user_menu(page):
    page.locator(USER_MENU).first.click()
    menu = page.locator('.cloud-menu-fixed')
    menu.wait_for(timeout=5000)
    assert menu.locator('.cloud-menu-item').count() > 0
    return menu


@pytest.mark.parametrize('engine', ENGINES)
def test_runtime_the_user_menu_closes_on_a_click_on_the_page(open_app, engine):
    app = open_app(engine)
    page = app.page
    page.set_viewport_size({'width': 1600, 'height': 1000})
    menu = _open_user_menu(page)
    _click_the_page(page)
    assert menu.count() == 0, 'the menu stayed open'
    assert not app.errors, app.errors


@pytest.mark.parametrize('engine', ENGINES)
def test_runtime_a_click_elsewhere_in_the_header_closes_it_too(open_app, engine):
    app = open_app(engine)
    page = app.page
    page.set_viewport_size({'width': 1600, 'height': 1000})
    menu = _open_user_menu(page)
    box = page.locator('.cloud-topbar').bounding_box()
    page.mouse.click(box['x'] + 200, box['y'] + box['height'] / 2)
    page.wait_for_timeout(200)
    assert menu.count() == 0, 'the menu stayed open'
    assert not app.errors, app.errors


@pytest.mark.parametrize('engine', ENGINES)
def test_runtime_the_trigger_closes_what_it_opened(open_app, engine):
    app = open_app(engine)
    page = app.page
    menu = _open_user_menu(page)
    page.locator(USER_MENU).first.click()
    page.wait_for_timeout(200)
    assert menu.count() == 0, 'the menu stayed open'
    assert not app.errors, app.errors


@pytest.mark.parametrize('engine', ENGINES)
@pytest.mark.parametrize('width', [1600, 600])
def test_runtime_everything_in_the_header_can_be_clicked(open_app, engine, width):
    """Nothing of the page or of a layer of the header lies over a control of it."""
    app = open_app(engine)
    page = app.page
    page.set_viewport_size({'width': width, 'height': 900})
    page.wait_for_timeout(300)
    covered = page.evaluate('''() => {
      const out = [];
      for (const n of document.querySelectorAll('.cloud-topbar button, .cloud-topbar a, .cloud-topbar input, .cloud-topbar select')) {
        const r = n.getBoundingClientRect();
        if (!r.width || !r.height) continue;
        const top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
        if (!top || !(n === top || n.contains(top))) out.push([n.tagName, String(n.className).slice(0, 40), top && String(top.className).slice(0, 40)]);
      }
      return out;
    }''')
    assert covered == [], covered
    assert not app.errors, app.errors
