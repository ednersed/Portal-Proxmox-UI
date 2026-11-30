"""The light theme of Cloud reaches the pages and windows that came from the other layouts.

Those pages write their text white or in the light greys and their states in the -400 shades, made
for a dark ground. Under the light palette of Cloud the text takes the colours of the palette, the
states the darker -700 shades, and white stays white on the coloured buttons and badges. The RGB
channels of the surfaces follow the palette too, so bg-proxmox-dark/40 and the like are light.

Drives the built bundle in headless Chromium with the fake server of tests/test_ha_ui.py; skips
where Playwright is not installed.
"""
import pytest

from cloud_nav import cloud_nav
from test_ha_ui import CLUSTER, NODE_METRICS, VM, _read, browser, open_app  # noqa: F401

PROBE = """(classes) => {
    const host = document.querySelector('.cloud-mounted') || document.body;
    return classes.map((cls) => {
        const outer = document.createElement('div'); outer.className = cls[0];
        const inner = document.createElement('span'); inner.className = cls[1] || ''; inner.textContent = 'x';
        outer.appendChild(inner); host.appendChild(outer);
        const out = [getComputedStyle(outer).color, getComputedStyle(outer).backgroundColor, getComputedStyle(inner).color];
        outer.remove();
        return out;
    });
}"""

# white text whose nearest painted ground is nearly white too
WHITE_ON_WHITE = """() => {
    const rgb = (s) => (s.match(/[\\d.]+/g) || []).map(Number);
    const light = (c) => c.length >= 3 && (c.length < 4 || c[3] > 0.5) && c[0] > 225 && c[1] > 225 && c[2] > 225;
    const ground = (el) => {
        for (let e = el; e; e = e.parentElement) {
            const c = rgb(getComputedStyle(e).backgroundColor);
            if (c.length >= 3 && (c.length < 4 || c[3] > 0.5)) return c;
        }
        return [255, 255, 255];
    };
    const bad = [];
    for (const el of document.querySelectorAll('.cloud-content *')) {
        if (!el.offsetParent || ![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
        if (light(rgb(getComputedStyle(el).color)) && light(ground(el))) bad.push(el.textContent.trim().slice(0, 40));
    }
    return bad;
}"""


def _light(open_app):
    app = open_app(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM], metrics=NODE_METRICS)
    app.page.evaluate("() => { document.body.dataset.cloudTheme = 'light'; }")
    return app, app.page


def test_the_light_palette_remaps_the_colours_of_the_dark_one():
    html = _read('web', 'index.html.original')
    light = html[html.index('body[data-layout="cloud"][data-cloud-theme="light"] {'):]
    light = light[:light.index('}')]
    assert '--color-dark-rgb: 255, 255, 255;' in light and '--color-border:#dde3ea;' in light
    dark = html[html.index('body[data-layout="cloud"] {'):]
    assert '--color-dark-rgb: 15, 19, 24;' in dark[:dark.index('}')]
    assert 'body[data-layout="cloud"][data-cloud-theme="light"] .text-white,' in html
    # the light rules stay under the light theme of Cloud
    for line in html[html.index('/* redesign (stage 6): the light theme'):html.index('.toggle-switch.active {')].splitlines():
        if '{' in line and not line.strip().startswith(('/*', '*')):
            assert 'data-cloud-theme="light"]' in line, line


def test_runtime_the_text_of_the_other_layouts_reads_on_the_light_ground(open_app):
    app, page = _light(open_app)
    got = page.evaluate(PROBE, [['text-white'], ['bg-proxmox-orange text-white'], ['bg-blue-600', 'text-white'],
                                ['text-red-400'], ['text-green-400'], ['text-gray-400'], ['toggle-switch'],
                                ['bg-proxmox-dark/40'], ['bg-gray-800']])
    assert got[0][0] == 'rgb(22, 34, 46)', got[0]
    assert got[1][0] == 'rgb(255, 255, 255)' and got[1][1] == 'rgb(0, 152, 195)', got[1]
    assert got[2][2] == 'rgb(255, 255, 255)', got[2]
    assert got[3][0] == 'rgb(185, 28, 28)' and got[4][0] == 'rgb(21, 128, 61)', got[3:5]
    assert got[5][0] == 'rgb(106, 122, 137)', got[5]
    assert got[6][1] == 'rgb(205, 213, 222)', got[6]
    assert got[7][1] == 'rgba(255, 255, 255, 0.4)', got[7]
    assert got[8][1] == 'rgb(243, 246, 250)', got[8]
    assert not app.errors, app.errors


def test_runtime_the_dark_theme_keeps_its_white(open_app):
    app = open_app(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM], metrics=NODE_METRICS)
    got = app.page.evaluate(PROBE, [['text-white'], ['text-red-400']])
    assert got[0][0] == 'rgb(255, 255, 255)', got
    assert got[1][0] != 'rgb(185, 28, 28)', got


@pytest.mark.parametrize('label', ['Overview', 'Cluster Settings', 'Datacenter', 'All clusters', 'Tasks'])
def test_runtime_no_white_text_on_a_white_ground(open_app, label):
    app, page = _light(open_app)
    cloud_nav(page, label)
    page.wait_for_timeout(800)
    bad = page.evaluate(WHITE_ON_WHITE)
    assert not bad, bad
    assert not app.errors, app.errors
