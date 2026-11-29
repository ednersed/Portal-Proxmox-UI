"""A second click on Create before the answer makes nothing twice.

The routes insert under a fresh id and check for no duplicate, so a double click on a slow request
made two of a kind. The replication dialogs guard their Create; read from the source. (The site
recovery plans this was found on went with their backend.)
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_the_replication_dialog_has_the_same_guard():
    """Its dialog takes a cluster with live storage data to open, so this one is read from the source."""
    src = (ROOT / 'web' / 'src' / 'vm_config.js').read_text(encoding='utf-8')
    body = src[src.index('const handleCreateXRepl = async'):src.index('const handleDeleteXRepl = async')]
    assert re.search(r'if \(creatingXRepl\.current\) return;\s+creatingXRepl\.current = true;', body)
    assert re.search(r'finally \{\s+creatingXRepl\.current = false;', body)


def test_the_group_settings_replication_dialog_has_the_same_guard():
    """The group settings modal posts to the same route from its own handler."""
    src = (ROOT / 'web' / 'src' / 'vm_modals.js').read_text(encoding='utf-8')
    start = src.index('function GroupSettingsModal(')
    body = src[src.index('const handleCreateXRepl = async', start):src.index('const handleDeleteXRepl = async', start)]
    assert re.search(r'if \(creatingXRepl\.current\) return;\s+creatingXRepl\.current = true;', body)
    assert re.search(r'finally \{\s+creatingXRepl\.current = false;', body)
    assert 'const creatingXRepl = useRef(false);' in src[start:src.index('const handleCreateXRepl = async', start)]
