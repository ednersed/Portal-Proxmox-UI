"""Portal Proxmox UI has no federation of instances. A database an upstream PegaProx
federation left behind may still hold its rows: accounts mirrored from another member
(users.fed_home) and clusters a member owns (clusters.fed_owner). Nothing syncs them
here, so a mirror is a disabled account and an owned cluster is neither read nor saved
over.
"""
import pytest

from pegaprox.utils.auth import is_federation_mirror


CLUSTER = {'name': 'a', 'host': 'h', 'user': 'root@pam', 'pass': 'secret'}


def test_a_mirror_is_a_disabled_account():
    assert is_federation_mirror({'fed_home': 'b' * 32, 'enabled': True})
    assert not is_federation_mirror({'fed_home': '', 'enabled': True})
    assert not is_federation_mirror({})
    assert not is_federation_mirror(None)


def test_a_mirror_read_from_the_database_counts_as_one(db):
    db.save_user('local', {'password_salt': 's', 'password_hash': 'h', 'role': 'admin'})
    db.save_user('mirror', {'password_salt': 's', 'password_hash': 'h', 'role': 'admin'})
    db.conn.execute("UPDATE users SET fed_home = ? WHERE username = 'mirror'", ('b' * 32,))
    db.conn.commit()
    users = db.get_all_users()
    assert is_federation_mirror(users['mirror']) and not is_federation_mirror(users['local'])
    # a save of the whole row keeps its home: the account stays a mirror
    db.save_user('mirror', dict(users['mirror'], role='viewer'))
    assert is_federation_mirror(db.get_all_users()['mirror'])


def test_a_cluster_a_federation_owns_is_not_read(db):
    db.save_cluster('own', CLUSTER)
    db.save_cluster('owned', CLUSTER)
    db.conn.execute("UPDATE clusters SET fed_owner = ? WHERE id = 'owned'", ('b' * 32,))
    db.conn.commit()
    assert set(db.get_all_clusters()) == {'own'}
    assert db.get_cluster('owned') is None and db.get_cluster('own') is not None


def test_a_cluster_a_federation_owns_is_not_saved_over(db):
    db.save_cluster('owned', CLUSTER)
    db.conn.execute("UPDATE clusters SET fed_owner = ? WHERE id = 'owned'", ('b' * 32,))
    db.conn.commit()
    with pytest.raises(ValueError):
        db.save_cluster('owned', dict(CLUSTER, host='other'))
    row = db.conn.execute("SELECT host, fed_owner FROM clusters WHERE id = 'owned'").fetchone()
    assert row['host'] == 'h' and row['fed_owner'] == 'b' * 32
