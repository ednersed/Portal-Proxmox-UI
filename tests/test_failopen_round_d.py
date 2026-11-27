"""From the fail-open tier, each checked at the code rather than by sweep.

The shape is the same every time and it is the one this codebase keeps producing: an
operation that FAILS answers with the same value as an operation that found nothing, and
the caller reads that value as an answer.

  exclusions   an unreachable cluster enumerates zero VMs, and "zero VMs" was read as
               "they all went away" - deleting the operator's do-not-balance list.

MK
"""
import logging
import types

import pytest


# --- balancing exclusions ------------------------------------------------------------

def test_a_cluster_that_enumerates_nothing_keeps_its_exclusions(monkeypatch):
    """XcpngManager.get_vms returns [] when _api() is unavailable - no exception. Read
    literally that is 'every VM is gone', and the next line deletes their exclusions."""
    import pegaprox.api.nodes as N

    deleted = []

    class _Cur:
        def execute(self, sql, params=None):
            if sql.strip().upper().startswith('DELETE'):
                deleted.append(params)
            self._rows = [{'cluster_id': 'c1', 'vmid': 100},
                          {'cluster_id': 'c1', 'vmid': 101}]
        def fetchall(self):
            return getattr(self, '_rows', [])

    class _Conn:
        def cursor(self): return _Cur()
        def commit(self): pass

    monkeypatch.setattr(N, 'get_db', lambda: types.SimpleNamespace(conn=_Conn()))
    mgr = types.SimpleNamespace(is_connected=True, get_vm_resources=lambda: [])
    monkeypatch.setattr(N, 'cluster_managers', {'c1': mgr})

    N.cleanup_orphaned_excluded_vms()

    assert not deleted, \
        f"an empty enumeration wiped {len(deleted)} exclusion(s) - a connection blip " \
        "undoes the operator's do-not-balance list"


def test_a_real_enumeration_still_removes_a_gone_vm(monkeypatch):
    """The mirror. Skipping on empty must not turn into never cleaning up."""
    import pegaprox.api.nodes as N

    deleted = []

    class _Cur:
        def execute(self, sql, params=None):
            if sql.strip().upper().startswith('DELETE'):
                deleted.append(params)
            self._rows = [{'cluster_id': 'c1', 'vmid': 999}]
        def fetchall(self): return getattr(self, '_rows', [])

    class _Conn:
        def cursor(self): return _Cur()
        def commit(self): pass

    monkeypatch.setattr(N, 'get_db', lambda: types.SimpleNamespace(conn=_Conn()))
    mgr = types.SimpleNamespace(is_connected=True,
                                get_vm_resources=lambda: [{'vmid': 100}, {'vmid': 101}])
    monkeypatch.setattr(N, 'cluster_managers', {'c1': mgr})

    N.cleanup_orphaned_excluded_vms()

    assert deleted, 'a genuinely orphaned exclusion was left behind'


# --- HA disable: the bookkeeping must not contradict the audit line -------------------

def test_a_node_whose_teardown_failed_stays_marked_as_having_the_agent():
    """`_ha_uninstall_self_fence_on_all_nodes` returns {node: ok}. The handler already
    writes "manual cleanup required" into the audit entry for the failures - and then
    cleared the whole node_agent_installed map anyway, so our own state said the opposite.
    The next enable reads the state, not the audit log. A self-fence agent we believe is
    gone, still running, fences on heartbeat state nobody maintains any more."""
    import inspect
    import pegaprox.api.clusters as C

    body = inspect.getsource(C.disable_ha) if hasattr(C, 'disable_ha') else inspect.getsource(C)
    stripped = '\n'.join(l for l in body.split('\n') if not l.strip().startswith('#'))

    assert "node_agent_installed'] = {}" not in stripped, \
        'the whole map is still cleared, failures included'
    assert '_still_there' in stripped
