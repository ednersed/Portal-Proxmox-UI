"""The fake PVE cluster of upstream's tests/test_lxc_features_passthrough.py, kept for
tests/test_root_changes_confined.py. Portal Proxmox UI has no containers, so the tests of
container feature flags went with them; the fake and its root@pam rules stay.

Container feature flags after creation, and PCI/USB passthrough through cluster resource
mappings.

Proxmox keeps two kinds of change for root@pam and compares the signed-in user with that
name as text, so an API token never passes, not even one of root's:

  * LXC feature flags: every flag of a privileged container, every flag but nesting of an
    unprivileged one (pve-container check_ct_modify_config_perm); nesting alone wants
    VM.Allocate. The running value is compared with the one sent, value by value.
  * a raw host device in hostpciN / usbN, added or removed (qemu-server check_hostpci_perm,
    check_usb_perm). A mapping=<id> needs Mapping.Use and VM.Config.HWType, which a token
    can hold.

The fake cluster below enforces both rules the way PVE does and refuses with 403
otherwise, so a test that passes has sent the change on a session PVE would take. The
three ways a cluster is connected: an API token and nothing else, root@pam with a
password that talks through the token minted at the first login (#110), and root@pam's
own password session.

MK Oct 2026
"""
import json
import types

import pytest

from pegaprox.core.manager import PegaProxManager

from test_ha_api import ha_env, _standby_of_active, _audit  # noqa: F401  (ha_env is a fixture)

CID = 'cluster_1'
CT = f'/api/clusters/{CID}/vms/pve1/lxc/101/features'
VM = f'/api/clusters/{CID}/vms/pve1/qemu/100'
ROOT_SESSIONS = ('session-root', 'ticket')


def _parse(text):
    out = {}
    for part in (text or '').split(','):
        k, sep, v = part.strip().partition('=')
        if k:
            out[k] = v if sep else ''
    return out


def _raw(value):
    """A host device: neither a mapping nor USB's host=spice"""
    return 'mapping=' not in value and value.split(',')[0].lower() != 'host=spice'


class _Resp:
    def __init__(self, status, data=None, message=None):
        self.status_code = status
        self._data = data
        self.text = json.dumps({'data': data, 'message': message} if message else {'data': data})

    def json(self):
        return {'data': self._data}


class FakePVE:
    """The few PVE endpoints these routes use, with PVE's root@pam rules."""

    def __init__(self, features='', unprivileged=True, running=True, mappings=None, vm_config=None):
        self.features, self.pending, self.pending_delete = features, None, False
        self.unprivileged, self.running = unprivileged, running
        self.digest = 'd1'
        self.mappings = mappings or {'pci': [], 'usb': []}
        self.vm_config = dict(vm_config or {})
        self.puts, self.gets, self.sessions = [], [], []
        self.check_node_fails = False
        self.put_fails = None

    def session(self, who):
        pve = self

        class _S:
            closed = False

            def get(s, url, params=None, timeout=None):
                pve.gets.append((who, url, dict(params or {})))
                return pve._get(url, params or {})

            def put(s, url, data=None, timeout=None):
                pve.puts.append((who, url, dict(data or {})))
                return pve._put(who, url, dict(data or {}))

            def close(s):
                s.closed = True
        s = _S()
        self.sessions.append((who, s))
        return s

    # --- reads
    def _get(self, url, params):
        if url.endswith('/lxc/101/pending'):
            rows = [{'key': 'unprivileged', 'value': 1 if self.unprivileged else 0},
                    {'key': 'digest', 'value': self.digest}, {'key': 'hostname', 'value': 'ct101'}]
            item = {'key': 'features'}
            if self.features:
                item['value'] = self.features
            if self.pending is not None:
                item['pending'] = self.pending
            if self.pending_delete:
                item['delete'] = 1
            if len(item) > 1:
                rows.append(item)
            return _Resp(200, rows)
        for kind in ('pci', 'usb'):
            if url.endswith(f'/cluster/mapping/{kind}'):
                if params.get('check-node') and self.check_node_fails:
                    return _Resp(500, None, 'no such node')
                rows = []
                for m in self.mappings[kind]:
                    row = dict(m)
                    if params.get('check-node'):
                        row['checks'] = list(m.get('_checks', []))
                    row.pop('_checks', None)
                    rows.append(row)
                return _Resp(200, rows)
        if url.endswith('/qemu/100/config'):
            return _Resp(200, dict(self.vm_config))
        return _Resp(404, None, 'not mocked')

    # --- writes, with PVE's permission rules
    def _features_allowed(self, who, new):
        if who in ROOT_SESSIONS:
            return True
        if not self.unprivileged:
            return False
        old = _parse(self.features)
        if new is None:
            return set(old) <= {'nesting'}
        new = _parse(new)
        return all(k == 'nesting' for k in set(old) | set(new) if old.get(k, '') != new.get(k, ''))

    def _put(self, who, url, body):
        if self.put_fails:
            return _Resp(self.put_fails[0], None, self.put_fails[1])
        if url.endswith('/lxc/101/config'):
            if body.get('digest') and body['digest'] != self.digest:
                return _Resp(500, None, 'detected modified configuration - file changed by other user?')
            new = None if body.get('delete') == 'features' else body.get('features')
            if not self._features_allowed(who, new):
                return _Resp(403, None, 'changing feature flags (except nesting) is only allowed for root@pam')
            if self.running:
                self.pending, self.pending_delete = (new, False) if new is not None else (None, True)
                if new == self.features:
                    self.pending = None
            else:
                self.features = new or ''
            self.digest = 'd2'
            return _Resp(200, None)
        if url.endswith('/qemu/100/config'):
            for key, value in body.items():
                if key == 'delete':
                    old = self.vm_config.get(value, '')
                    if _raw(old) and who not in ROOT_SESSIONS:
                        return _Resp(403, None, f"only root can set '{value}' config for real devices")
                    self.vm_config.pop(value, None)
                elif key.startswith(('hostpci', 'usb')):
                    if _raw(value) and who not in ROOT_SESSIONS:
                        return _Resp(403, None, f"only root can set '{key}' config for non-mapped devices")
                    self.vm_config[key] = value
            return _Resp(200, None)
        return _Resp(404, None, 'not mocked')


def _manager(api, pve, user='root@pam', has_pw=True, minted=True):
    """minted: the cluster talks to the API with a token (one we minted, or the one it was
    added with when user carries a '!')."""
    m = api.make_fake_manager(CID)
    cfg = types.SimpleNamespace(name=CID, user=user)
    cfg.pass_ = ('p' * 12) if has_pw else ''
    m.config = cfg
    m.host, m.api_port, m.is_connected = '192.0.2.10', 8006, True
    m._api_token = 'root@pam!pp=fake' if minted or '!' in user else None
    m.pve_root_access = lambda: PegaProxManager.pve_root_access(m)
    direct = 'session-root' if (user == 'root@pam' and not m._api_token) else 'session-token'
    m._create_session = lambda: pve.session(direct)

    def _priv(what='OSD create/destroy'):
        return pve.session('ticket'), None
    m.create_privileged_session = _priv
    api.set_manager(CID, m)
    return m


TOKEN_ONLY = dict(user='root@pam!pegaprox', has_pw=True, minted=True)   # pass_ is the token secret here
MINTED = dict(user='root@pam', has_pw=True, minted=True)
ROOT_PW = dict(user='root@pam', has_pw=True, minted=False)


@pytest.fixture
def admin(api, seed):
    return api.as_user(seed.user('root', role='admin'))


# --- what the connection may do -----------------------------------------------------------

# --- container features ---------------------------------------------------------------------

# --- who reaches the feature routes ---------------------------------------------------------

def _identities(api, seed):
    # every tenant before the first request: rbac loads the tenant table once
    seed.tenant('globex', ['cluster_globex'])
    seed.tenant('acme', ['cluster_2'])
    seed.tenant('ops', [CID])
    return {
        'admin': api.as_user(seed.user('root', role='admin')),
        'viewer': api.as_user(seed.user('watcher', role='viewer')),
        'confined_admin': api.as_user(seed.user('gx', role='admin', tenant_id='globex',
                                                tenant_permissions={'globex': {'role': 'user'}})),
        'other_tenant': api.as_user(seed.user('ac', role='user', tenant_id='acme',
                                              permissions=['vm.config', 'vm.view'])),
        # an operator whose tenant owns the cluster is no confined caller
        'owning_tenant': api.as_user(seed.user('op', role='user', tenant_id='ops')),
    }


# --- passthrough through mappings -----------------------------------------------------------

MAPPINGS = {
    'pci': [
        {'id': 'gpu0', 'description': 'RTX 4000', 'live-migration-capable': 0,
         'map': ['node=pve1,path=0000:01:00.0,id=10de:1b80,iommugroup=12',
                 'node=pve2,path=0000:41:00.0,id=10de:1b80,description="slot 2, lower"'],
         '_checks': [{'severity': 'warning', 'message': 'IOMMU group changed'}]},
        {'id': 'nic-only-pve3', 'description': '', 'map': ['node=pve3,path=0000:05:00.0,id=8086:1572']},
    ],
    'usb': [{'id': 'dongle', 'description': 'License key', 'map': ['node=pve1,id=096e:0006', 'node=pve2,path=1-2.3,id=096e:0006']}],
}


