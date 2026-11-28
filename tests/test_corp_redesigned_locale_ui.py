"""Numbers and dates by the UI language in the cr files (round 8, stage B3).

One helper (crLocale in cr.js) turns the language shown into its BCP 47 tag, and every
toLocaleString / toLocaleDateString / toLocaleTimeString / Intl.NumberFormat / Intl.DateTimeFormat
call of the cr files gets it. The views of Corporate Redesigned are gone from Portal Proxmox UI with
their runtime tests; the cr files that Modern and Cloud still draw with keep the rule.
PEGAPROX_CR_SRC=<dir> reads other sources. LW Nov 2026
"""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), '..')
SRC = os.environ.get('PEGAPROX_CR_SRC') or os.path.join(ROOT, 'web', 'src')
LOCALE_CALL = re.compile(r'\.toLocale(?:Date|Time)?String\(([^)]*)\)|new Intl\.(?:NumberFormat|DateTimeFormat)\(([^,)]*)')


def _src(name):
    with open(os.path.join(SRC, name), encoding='utf-8') as f:
        return f.read()


def _cr_files():
    return sorted(f for f in os.listdir(SRC) if re.match(r'^cr(_\w+)?\.js$', f))


LOCALE_CALL = re.compile(r'\.toLocale(?:Date|Time)?String\(([^)]*)\)|new Intl\.(?:NumberFormat|DateTimeFormat)\(([^,)]*)')


def test_source_every_locale_call_of_the_cr_files_gets_the_ui_language():
    bad = []
    for name in _cr_files():
        s = _src(name)
        for m in LOCALE_CALL.finditer(s):
            arg = (m.group(1) if m.group(1) is not None else m.group(2)).strip()
            line = s.count('\n', 0, m.start()) + 1
            # crDtf in cr.js hands the tag it took from crLocale() on as loc
            if not (arg.startswith('crLocale(') or (name == 'cr.js' and arg == 'loc')):
                bad.append(f'{name}:{line}: {m.group(0)}')
        # the classic fmtDate / fmtTime / fmtClock format in the browser's locale
        for m in re.finditer(r'(?<![\w.])fmt(?:Date|Time|Clock)\(', s):
            bad.append(f'{name}:{s.count(chr(10), 0, m.start()) + 1}: {m.group(0)} (classic, browser locale)')
    assert bad == [], bad
