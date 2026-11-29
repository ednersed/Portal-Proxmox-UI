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
# sayReason(t, 'pf_', r) and sayReason(t, 'wiv_', r) say a reason code of the migration preflight
# and of the what-if verdict in the reader's language; without the key the server's English shows
BUILT_PREFIXES = ('chgBlocked', 'hardening', 'rasrGap', 'taskType_', 'wiv_level_', 'wiv_', 'pf_',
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


def _block(src, lang):
    start = src.index('\n            %s: {' % lang)
    return src[start:src.index('\n            }', start)]


def test_a_prefix_a_reason_is_said_with_is_one_whose_keys_stay():
    text = '\n'.join(_read(f) for f in glob.glob(os.path.join(ROOT, 'web', 'src', '*.js')))
    prefixes = set(re.findall(r"sayReason\(t, '(\w+)'", text))
    assert prefixes == {'pf_', 'wiv_'}
    assert prefixes <= set(BUILT_PREFIXES)


def _codes(path, pattern):
    return set(re.findall(pattern, _read(os.path.join(ROOT, 'pegaprox', 'core', path))))


def test_every_reason_code_has_its_words_in_english_and_russian():
    """A preflight reason or a what-if verdict without its key shows the server's English to a
    Russian reader (the strings went with a cleanup that did not see the built keys)."""
    src = _read(os.path.join(ROOT, 'web', 'src', 'translations.js'))
    pf = _codes('preflight.py', r"\.(?:block|warn|info)\(\s*'(\w+)'")
    # a code whose one argument is the server's own sentence (args={'detail': ...}) has nothing to word
    pf -= _codes('preflight.py', r"\.(?:block|warn|info)\(\s*'(\w+)', \w+, args=\{'detail': ")
    wiv = _codes('whatif.py', r"_vreason\('\w+', '(\w+)'")
    assert len(pf) > 40 and len(wiv) >= 10
    for lang in ('en', 'ru'):
        keys = set(re.findall(r"^                (\w+): ", _block(src, lang), re.M))
        missing = sorted(f'pf_{c}' for c in pf if not any(k == f'pf_{c}' or k.startswith(f'pf_{c}_') for k in keys))
        missing += sorted(f'wiv_{c}' for c in wiv if not any(k == f'wiv_{c}' or k.startswith(f'wiv_{c}_') for k in keys))
        assert missing == [], (lang, missing)
