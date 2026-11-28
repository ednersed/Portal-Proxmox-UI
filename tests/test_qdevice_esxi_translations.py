"""The QDevice / QNetd strings exist in every language.

Every key added for the QDevice setup, the QNetd hosts, the ESXi review step and the ESXi
bulk migration had to occur exactly once per language block, and no value may carry an
em-dash. The setup, the hosts and both ESXi parts went with their routes and with Modern,
which drew their entry points, and their strings with them, and the QNetd alert rule went
with the QNetd hosts it watched: what is left is the alert rule of the QDevice.
LW Oct 2026
"""
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EM_DASH = '\u2014'
LANGS = 2

with open(os.path.join(ROOT, 'web', 'src', 'translations.js'), encoding='utf-8') as fh:
    SRC = fh.read()

_en_start = SRC.index('            en: {')
_en_end = SRC.index('            ru: {')
EN = SRC[_en_start:_en_end]


def _new_keys():
    keys = []
    for pat in (r'^\s+(qdev[A-Z]\w*|qdevice[A-Z]\w*|qnetd[A-Z]\w*|v2p(?:Network|Job|Skip|Storage|Boot|Verify|Review|NoNics)\w*|esxiBulk\w*): ',):
        keys += re.findall(pat, EN, re.M)
    return sorted(set(keys))


KEYS = _new_keys()


def test_key_set_is_complete():
    # the QDevice alert rule stays; the setup, the QNetd hosts and their alert rule and the
    # ESXi migration are gone with their strings
    assert {'qdeviceAlertTitle', 'qdeviceAlertSummary', 'qdeviceAlertHelp'} <= set(KEYS)
    assert not [k for k in KEYS if k.startswith(('qdevSetup', 'qnetd', 'esxiBulk', 'v2p'))]


@pytest.mark.parametrize('key', KEYS)
def test_key_in_every_language(key):
    n = len(re.findall(r'^\s+%s: ' % re.escape(key), SRC, re.M))
    assert n == LANGS, '%s occurs %d times, expected %d' % (key, n, LANGS)


def test_no_em_dash_in_the_new_values():
    bad = []
    for m in re.finditer(r'^\s+((?:qdevice|qdev|qnetd|esxiBulk|v2p(?:Network|Job|Skip|Storage|Boot|Verify|Review|NoNics))\w*): (.*)$', SRC, re.M):
        if EM_DASH in m.group(2):
            bad.append(m.group(1))
    assert not bad, bad


def test_placeholders_match_english():
    def table(block):
        return dict(re.findall(r"^\s+(\w+): '(.*)',$", block, re.M))
    en = table(EN)
    others = ('ru',)
    pos = [SRC.index('            %s: {' % lg) for lg in others]
    pos.append(len(SRC))
    for i in range(len(others)):
        tr = table(SRC[pos[i]:pos[i + 1]])
        for k in KEYS:
            if k in tr and k in en:
                assert sorted(re.findall(r'\{\w+\}', tr[k])) == sorted(re.findall(r'\{\w+\}', en[k])), k


def test_no_language_keeps_a_key_english_dropped():
    """A key the UI no longer uses goes from every block, not from two: the key set of
    a language is that of EN."""
    family = r'^\s+((?:qdev|qnetd)[A-Z]\w*): '
    en = set(re.findall(family, EN, re.M))
    dead = sorted({k for k in re.findall(family, SRC, re.M) if k not in en})
    assert dead == []
