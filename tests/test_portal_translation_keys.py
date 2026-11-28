"""Every string in web/src/translations.js is one something can ask for.

Portal Proxmox UI dropped more than four thousand keys that only the removed layouts and
features read (about half of the file, and of web/i18n/ru.json that every Russian page
loads). This keeps new ones from piling up again.

A key counts as read when its name occurs anywhere else in the front end (the sources, the
page shell, the service worker) or in the Python package, as a string or as a name: t() is
also called with a variable, a map entry or a property holding the key. Keys made up at run
time from a prefix or a suffix are listed below.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# t('wiv_level_' + level), t(`taskType_${type}`), `${key}_one` for a count of one, ...
BUILT_PREFIXES = ('chgBlocked', 'hardening', 'rasrGap', 'taskType_', 'wiv_level_',
                  'pegaprox_support_', 'virtiofs', 'snapshots', 'groups', 'console', 'btn', 'run')
BUILT_SUFFIXES = ('_one',)


def _read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def _words():
    text = [_read(f) for f in glob.glob(os.path.join(ROOT, 'web', 'src', '*.js'))
            if not f.endswith('translations.js')]
    text.append(_read(os.path.join(ROOT, 'web', 'index.html.original')))
    text.append(_read(os.path.join(ROOT, 'web', 'sw.js')))
    for dirpath, _dirs, files in os.walk(os.path.join(ROOT, 'pegaprox')):
        text += [_read(os.path.join(dirpath, f)) for f in files if f.endswith('.py')]
    joined = '\n'.join(text)
    # dotted keys (cloud.actions) whole, and every name in them
    return set(re.findall(r'[A-Za-z_][\w.]*[\w]', joined)) | set(re.findall(r'[A-Za-z_]\w*', joined))


def test_no_string_is_left_that_nothing_asks_for():
    src = _read(os.path.join(ROOT, 'web', 'src', 'translations.js'))
    keys = {m.strip("'") for m in re.findall(r"^                ([A-Za-z_][\w.]*|'[^']+'): ", src, re.M)}
    assert len(keys) > 3000
    words = _words()
    unread = sorted(k for k in keys if k not in words and not k.startswith(BUILT_PREFIXES)
                    and not k.endswith(BUILT_SUFFIXES))
    assert unread == [], f'{len(unread)} strings nothing reads: {unread[:20]}'
