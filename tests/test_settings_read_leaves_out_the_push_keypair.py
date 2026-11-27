"""The settings read leaves out the push keypair.

GET /api/settings/server masks every sealed secret of the server settings, and handed out
the push keypair as it is stored, its private key sealed with the field key. Push is not
in Portal Proxmox UI, but an install upgraded from PegaProx still holds the pair: the read
leaves it out. MK
"""
import pytest

VAPID = 'webpush_vapid_keypair'



def _store_legacy_vapid():
    """The push keypair a PegaProx install left in its settings (push is not in this fork):
    the private half sealed with the field key, as upstream stored it."""
    import json
    from pegaprox.core.db import get_db
    db = get_db()
    db.conn.execute('INSERT OR REPLACE INTO server_settings (key, value) VALUES (?, ?)',
                    ('webpush_vapid_keypair', json.dumps({
                        'private_pem': db._encrypt('-----BEGIN PRIVATE KEY-----\nlegacy\n-----END PRIVATE KEY-----\n'),
                        'public_b64': 'BLegacyPublicKeyOfAnUpgradedInstall'})))
    db.conn.commit()

@pytest.fixture
def admin(api, seed):
    _store_legacy_vapid()
    return api.as_user(seed.user('root', role='admin'))


def _stored_pair():
    from pegaprox.core.db import get_db
    return get_db().get_server_settings()[VAPID]


def test_the_read_holds_no_part_of_the_keypair(admin):
    stored = _stored_pair()
    assert stored['private_pem'].startswith(('aes256:', 'enc:'))

    r = admin.get('/api/settings/server')

    assert r.status_code == 200, r.get_data(as_text=True)[:300]
    assert VAPID not in r.get_json()
    text = r.get_data(as_text=True)
    assert stored['private_pem'] not in text and 'private_pem' not in text


