"""SSH to the nodes offers only what paramiko and OpenSSH offer by default.

The node command path (_ssh_exec) added the SHA-1 key exchanges
diffie-hellman-group1-sha1 and diffie-hellman-group14-sha1 and the ssh-rsa (SHA-1)
signature to every paramiko transport, and the system-ssh fallback turned them on with
`+ssh-rsa` and `KexAlgorithms=+diffie-hellman-group14-sha1`. They were there for ESXi 6/7,
which Portal Proxmox UI no longer talks to. A downgrade to them is now not on offer: every
supported Proxmox VE node speaks the defaults.
"""
import socket
import types

import paramiko
import pytest

import pegaprox.utils.ssh as ssh
from pegaprox.core import ha_transport

SHA1_KEX = {'diffie-hellman-group1-sha1', 'diffie-hellman-group14-sha1',
            'diffie-hellman-group-exchange-sha1'}


@pytest.fixture
def seen(monkeypatch):
    out = {'kex': [], 'keys': [], 'argv': None}

    class _Transport(paramiko.Transport):
        def connect(self, *a, **kw):
            sec = self.get_security_options()
            out['kex'].append(tuple(sec.kex))
            out['keys'].append(tuple(sec.key_types))
            raise paramiko.SSHException('no server in this test')

    def _connect(host, timeout=None):
        a, b = socket.socketpair()
        out.setdefault('socks', []).extend((a, b))
        return a

    def _client_connect(self, *a, **kw):
        raise paramiko.SSHException('no server in this test')

    def _node_cmd(argv, **kw):
        out['argv'] = list(argv)
        return types.SimpleNamespace(returncode=255, stdout='', stderr='refused')

    monkeypatch.setattr(paramiko, 'Transport', _Transport)
    monkeypatch.setattr(paramiko.SSHClient, 'connect', _client_connect)
    monkeypatch.setattr(socket, 'create_connection', _connect)
    monkeypatch.setattr(ha_transport, 'guard_ssh', lambda *a, **kw: None)
    monkeypatch.setattr(ha_transport, 'node_cmd', _node_cmd)
    yield out
    for s in out.get('socks', []):
        s.close()


def test_paramiko_offers_no_sha1_key_exchange_and_no_ssh_rsa_signature(seen):
    rc, _, _ = ssh._ssh_exec('10.20.0.5', 'root', 'pw', 'true', connect_timeout=1)
    assert rc != 0
    assert seen['kex'], 'no paramiko transport was set up'
    for kex in seen['kex']:
        assert not SHA1_KEX & set(kex), kex
        assert set(kex) <= set(paramiko.Transport._preferred_kex)
    for keys in seen['keys']:
        assert 'ssh-rsa' not in keys, keys
        assert 'ssh-dss' not in keys, keys


def test_system_ssh_fallback_turns_on_no_legacy_algorithm(seen):
    ssh._ssh_exec('10.20.0.5', 'root', 'pw', 'true', connect_timeout=1)
    argv = seen['argv']
    assert argv and 'ssh' in argv
    joined = ' '.join(argv)
    for name in ('HostKeyAlgorithms', 'PubkeyAcceptedAlgorithms', 'KexAlgorithms', 'ssh-rsa',
                 'sha1'):
        assert name not in joined, joined
