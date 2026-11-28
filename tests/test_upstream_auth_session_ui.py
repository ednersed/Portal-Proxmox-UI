"""A 401 that is not PegaProx's own does not sign the user off (#1142).

authFetch showed the "session expired" overlay for every 401 outside /auth/ and /sse, and
the ESXi routes handed the server's own 401 on. So a server whose password had changed
threw the user out at each click on it, and its settings could not be reached to fix or
remove it.

The browser now acts only on PegaProx's own 401: one carrying a code of
PegaProxApiErrors.SESSION_LOST. Any other 401 goes to the caller as an error, and
/auth/check is asked once whether the session is really gone (#144 keeps working behind a
proxy that answers 401 on its own).

The ESXi server view, with its panel for the refused credentials (esxiCredentials*,
esxiEditServer, esxiRemoveServer), went with Modern and the ESXi support of the fork, and so
did the runtime tests that drove it. What is left are the source checks of the rule.
LW Oct 2026
"""
import os
import re

import pytest

from test_ha_ui import _classes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


def _between(src, start, end):
    s = src.index(start)
    return src[s:src.index(end, s)]


def _blocks():
    src = _read('web', 'src', 'translations.js')
    starts = [(m.start(), m.group(1)) for m in re.finditer(r'^ {12}([a-z]{2}): \{$', src, re.M)]
    return {lang: src[pos:(starts[i + 1][0] if i + 1 < len(starts) else len(src))]
            for i, (pos, lang) in enumerate(starts)}


def _added_blocks():
    dash = _read('web', 'src', 'dashboard.js')
    return [
        _between(_read('web', 'src', 'api_errors.js'), '// LW Oct 2026 (#1142)', '};'),
        _between(dash, '// when a 401 without one of our codes last made us ask', 'const authFetch = React'),
        _between(dash, '// LW Oct 2026 (#1142) - only a 401 with one', '// #625 v2 - a standby refuses what acts.'),
    ]


# --- source --------------------------------------------------------------------------------


def test_the_overlay_waits_for_our_own_code():
    dash = _read('web', 'src', 'dashboard.js')
    fetcher = _between(dash, 'const authFetch = React.useCallback(', '}, [getAuthHeaders]);')
    # setSessionExpired only under our code, or after /auth/check said the session is gone
    assert fetcher.count('setSessionExpired(true)') == 2
    assert 'if (PegaProxApiErrors.sessionLost(body)) {' in fetcher
    assert "d.authenticated === false) setSessionExpired(true)" in fetcher
    # the add-cluster form signs off only on our own 401 too, the last other place reading one
    add = _between(dash, 'const handleAddCluster = async', 'const handleDeleteCluster = async')
    assert "response?.status === 401 && PegaProxApiErrors.sessionLost(err)" in add
    assert not re.search(r'status\s*===?\s*401\)', dash.replace('response?.status === 401 && ', ''))
    codes = re.search(r'SESSION_LOST: \[(.*?)\]', _read('web', 'src', 'api_errors.js'), re.S).group(1)
    assert sorted(re.findall(r"'([A-Z_]+)'", codes)) == sorted([
        'AUTH_REQUIRED', 'ACCOUNT_DELETED', 'ACCOUNT_DISABLED', 'INVALID_SESSION', 'INVALID_TOKEN',
        'HA_FORWARD_STALE_SIGN_IN'])


def test_no_em_dash_in_what_this_change_added():
    for block in _added_blocks():
        assert '\u2014' not in block and '\u2013' not in block, block[:120]


def test_every_class_is_in_the_static_tailwind_build():
    css = _read('static', 'css', 'tailwind.min.css') + _read('web', 'index.html.original')
    have = {m.group(1).replace('\\', '') for m in re.finditer(r'\.((?:\\.|[A-Za-z0-9_-])+)', css)}
    names = set()
    for block in _added_blocks():
        names |= _classes(block)
    missing = sorted(n for n in names if n not in have)
    assert not missing, f'not in the static CSS: {missing}'


def test_the_bundle_was_rebuilt():
    built = _read('web', 'index.html')
    for needle in ('SESSION_LOST', 'sessionLost(body)', 'data-session-expired'):
        assert needle in built, needle
