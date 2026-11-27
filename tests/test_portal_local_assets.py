"""Portal Proxmox UI: the page loads nothing from another origin.

Libraries and fonts ship in /static, the CSP names no other origin, and the page has
no CDN or Google Fonts fallback left to try.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


def test_csp_names_no_other_origin(api):
    page = api.anon().get('/')
    csp = page.headers['Content-Security-Policy']
    assert 'https://' not in csp, csp
    assert "frame-ancestors 'none'" in csp
    assert "object-src 'none'" in csp
    assert page.headers['X-Frame-Options'] == 'DENY'


def test_page_has_no_external_assets():
    for name in ('index.html', 'index.html.original'):
        html = _read('web', name)
        assert 'fonts.googleapis.com' not in html, name
        assert 'fonts.gstatic.com' not in html, name
        assert '/static/css/fonts.css' in html, name
    # the boot loader has no CDN branch (the SRI comment may still name one)
    tpl = _read('web', 'index.html.original')
    code = [l for l in tpl.splitlines() if not l.strip().startswith('//')]
    assert not any("'https://cdn.jsdelivr.net" in l for l in code)
    # and it sets the flag that turns off the CDN fallback of the lazy loaders in web/src
    assert "localStorage.setItem('pegaprox-air-gap', '1')" in tpl
    assert 'var _isAirGapped = function() { return true; };' in tpl


def test_bundled_fonts_cover_cyrillic():
    css = _read('static', 'css', 'fonts.css')
    files = re.findall(r"url\('/static/fonts/([^']+)'\)", css)
    assert files
    for f in files:
        assert os.path.isfile(os.path.join(ROOT, 'static', 'fonts', f)), f
    assert any('manrope-cyrillic-' in f for f in files)
    assert any('jetbrains-mono-cyrillic-' in f for f in files)


def test_fonts_are_served(api):
    r = api.anon().get('/static/css/fonts.css')
    assert r.status_code == 200
    r = api.anon().get('/static/fonts/manrope-cyrillic-400-normal.woff2')
    assert r.status_code == 200
