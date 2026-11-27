"""An admin can pin Corporate Redesigned for everyone.

Classic Corporate is frozen and gets bug fixes only, and a corporate lock pins its users to
it. Without a lock value for the redesign an admin could give nobody the redesign: the
only way was each user picking it, and a corporate lock took that away again.

  a) POST /api/settings/server takes ui_layout_lock = corporate-redesigned, from the JSON
     body and from the form the UI sends, and GET /api/settings/server and the public
     GET /api/interface/lock hand it back as it was stored (a value outside the list reads
     as no lock, so a dropped value would lift the lock without anyone seeing it).
  b) a held user may send corporate-redesigned and nothing else for ui_layout, the plain
     corporate included; an admin is exempt unless the lock says so.
  c) a corporate lock still means the classic one: corporate-redesigned is refused there.

MK Nov 2026
"""
import pytest

from tests.conftest import _seed_user

REDESIGN = 'corporate-redesigned'


@pytest.fixture
def admin(api, db):
    return api.as_user(_seed_user(db, 'root', role='admin'))


def _person(db, name, role='user', layout='modern'):
    _seed_user(db, name, role=role)
    row = db.get_user(name)
    row.update({'ui_layout': layout, 'language': 'en', 'theme': 'proxmoxDark', 'layout_chosen': True})
    db.save_user(name, row)
    out = db.get_user(name)
    out['username'] = name
    return out


def _pin(db, layout, admins=False):
    db.save_server_setting('ui_layout_lock', layout)
    db.save_server_setting('ui_language_lock', '')
    db.save_server_setting('ui_lock_admins', admins)


def _stored():
    from pegaprox.api.helpers import load_server_settings
    return load_server_settings().get('ui_layout_lock')


# --- a) saving and reading it ------------------------------------------------------------------

@pytest.mark.parametrize('value', ['Corporate-Redesigned', 'corporate-redesigned2', 'redesigned'])
def test_anything_near_it_is_still_refused(admin, db, value):
    _pin(db, 'modern')
    r = admin.post('/api/settings/server', json={'ui_layout_lock': value})
    assert r.status_code == 400
    assert _stored() == 'modern'


# --- b) who it holds ---------------------------------------------------------------------------

# --- c) a corporate lock is the classic one ----------------------------------------------------

