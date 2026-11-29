"""Corporate Redesigned (Preview): the layout id and where it is wired in.

corporate-redesigned is Corporate with a scoped skin on top. The server stores it like any
other layout, a lock may name it (MK Nov 2026), and a lock to corporate pins its users to the
classic one. In the browser useLayout() reports it as Corporate (isCorporate) plus isCorpRedesigned,
the body keeps data-layout="corporate" and carries data-corp-variant="redesigned"; every
other layout ends without that attribute. LW Oct 2026

Portal Proxmox UI draws Cloud only: the runtime tests of the layouts went with Corporate and Modern,
the server and source checks stay.
"""
import json
import os
import re

import pytest

from tests.conftest import _seed_user

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'web', 'src')
# the files of the preview, in build order
# (Portal Proxmox UI: the views of the Corporate layouts are gone; what Modern and Cloud
# still draw with stays here)
CR_FILES = ('cr.js', 'cr_views.js', 'cr_tasks.js', 'cr_drift.js', 'cr_vmcfg.js', 'cr_nodecfg.js',
            'cr_blueprints.js')


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


# --- server ------------------------------------------------------------------------------------

def _person(db, name, layout='modern'):
    _seed_user(db, name, role='user')
    row = db.get_user(name)
    row.update({'ui_layout': layout, 'language': 'en', 'theme': 'proxmoxDark', 'layout_chosen': True})
    db.save_user(name, row)
    out = db.get_user(name)
    out['username'] = name
    return out


@pytest.mark.parametrize('value', ['corporate-redesigned2', 'Corporate-Redesigned', 'redesigned', 'corporate '])
def test_anything_near_it_is_still_refused(api, db, value):
    alice = api.as_user(_person(db, 'alice', layout='corporate'))
    r = alice.put('/api/user/preferences', json={'ui_layout': value})
    assert r.status_code == 400
    assert db.get_user('alice')['ui_layout'] == 'corporate'


# MK Nov 2026 - these two said a lock can never name the redesign. That was reversed:
# classic Corporate is frozen, so an admin has to be able to pin the redesign.
# tests/test_ui_lock_corp_redesigned.py covers the lock itself
# --- source ------------------------------------------------------------------------------------

def _function(src, name):
    start = src.index(f'        function {name}(')
    end = src.find('\n        function ', start + 10)
    return src[start:end]


def test_the_new_file_is_built_and_shipped():
    build = _read('web', 'Dev', 'build.sh')
    # every variant file once, between cloud.js and dashboard.js, its primitives first (round 11
    # checks the property instead of the list, which grows with each module). The blueprints of Modern
    # and Cloud follow them: they draw the rules of cr_blueprints.js (#1220)
    block = re.search(r'\n    cloud\.js\n((?:    cr[a-z_]*\.js\n)+)(?:    blueprints\.js\n)?    dashboard\.js\n', build)
    assert block, 'the variant files are built between cloud.js and dashboard.js'
    built = re.findall(r'cr[a-z_]*\.js', block.group(1))
    assert built[:2] == ['cr.js', 'cr_views.js'] and sorted(built) == sorted(CR_FILES), built
    files = json.loads(_read('version.json'))['update_files']
    assert all(f'web/src/{n}' in files for n in CR_FILES)


def _selectors(css):
    """Every rule selector of a stylesheet, @media bodies included, keyframe steps left out."""
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    stack, buf, found = [], '', []
    for ch in css:
        if ch == '{':
            head, buf = buf.strip(), ''
            if head.startswith('@keyframes'):
                stack.append('kf')
            elif head.startswith('@'):
                stack.append('at')
            else:
                if 'kf' not in stack:
                    found.append(head)
                stack.append('rule')
        elif ch == '}':
            buf = ''
            if stack:
                stack.pop()
        elif ch == ';' and stack and stack[-1] == 'rule':
            buf = ''
        else:
            buf += ch
    return found


def test_no_rule_of_the_stylesheet_waits_for_a_layout_that_never_comes():
    """The body only ever carries data-layout="cloud", and nothing sets data-corp-variant,
    data-corp-theme or data-cr-tasks. The rules of Corporate and its redesign that needed them
    (about 2,400, three quarters of the page template) are gone and stay gone."""
    html = _read('web', 'index.html.original')
    css = ''.join(re.findall(r'<style[^>]*>(.*?)</style>', html, re.S))
    sels = _selectors(css)
    assert len(sels) > 300
    for sel in sels:
        for attr in ('data-corp-variant', 'data-corp-theme', 'data-cr-tasks', 'data-layout="corporate"',
                     'data-layout="modern"'):
            assert attr not in sel, sel
    assert 'Corporate Layout - Redesigned' not in html


def test_no_em_dash_in_the_new_files():
    for name in CR_FILES:
        assert '\u2014' not in _read('web', 'src', name), name
