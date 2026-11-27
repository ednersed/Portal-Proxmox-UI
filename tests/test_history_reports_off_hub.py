# The history reports (power, costs, right-sizing) work through guests x snapshots in plain
# Python: about 11 s at 10k guests over a month. Run on the gevent hub, that held every
# other request, event stream and console of the process for as long. The arithmetic runs
# in gevent's thread pool now, one report at a time, and a result is kept: the same history
# within a minute is served as is, a newer history within 15 minutes gets the kept figures
# at once while new ones are worked out in the background, and only a report nobody has
# asked for (or an older one) is waited for. Every answer says when its figures were
# worked out (computed_at) and whether newer ones are on the way (refreshing).
import os
import sys
import time
from datetime import datetime

import gevent
import pytest
import pegaprox.api.costs as costs
import pegaprox.api.helpers as helpers
import pegaprox.api.insights as insights
import pegaprox.api.power as power
import pegaprox.utils.rbac as rbac

from test_power_host_profiles_965 import _admin, _cluster, _snap, _vm

SUMMARY = '/api/clusters/cluster_1/power/summary?days=1'
PER_VM = '/api/clusters/cluster_1/power/per-vm?days=1'


def _settle():
    """Let the background run of a kept report finish."""
    for done in list(helpers._report_running.values()):
        done.get(timeout=30)
    gevent.sleep(0)


def _count(monkeypatch, module, name, slow=0.0):
    runs = []
    real = getattr(module, name)

    def counted(*a, **k):
        runs.append(1)
        end = time.perf_counter() + slow
        while time.perf_counter() < end:   # busy: holds the GIL as the real arithmetic does
            pass
        return real(*a, **k)
    monkeypatch.setattr(module, name, counted)
    return runs


def _history(n, cpu=50.0):
    return [_snap(i * 300, {'100': _vm('n1', cpu), '101': _vm('n1', 0.0)}, n1_cpu=cpu) for i in range(n)]


# -- the hub ------------------------------------------------------------------------------------

# -- kept, and served while a newer one is worked out ---------------------------------------------

def _settle_quiet():
    for done in list(helpers._report_running.values()):
        try:
            done.get(timeout=30)
        except Exception:
            pass
    gevent.sleep(0)


def test_the_kept_reports_are_capped_in_number(monkeypatch):
    monkeypatch.setattr(helpers, '_REPORT_MAX', 3)
    for i in range(5):
        helpers.history_report(('t', i), 1, lambda: i)
    assert sorted(k[1] for k in helpers._reports) == [2, 3, 4]


def test_the_kept_reports_are_capped_in_guest_rows(monkeypatch):
    # a row per guest is what makes a report big: 10k guests are about 1.5 MB pickled
    monkeypatch.setattr(helpers, '_REPORT_ROWS', 250)
    for i in range(4):
        helpers.history_report(('t', i), 1, lambda: list(range(100)), rows=len)
    assert sorted(k[1] for k in helpers._reports) == [2, 3]
    # the newest stays even when it alone is over the cap
    helpers.history_report(('big', 0), 1, lambda: list(range(1000)), rows=len)
    assert list(helpers._reports) == [('big', 0)]


def test_an_expired_report_goes_on_the_next_request_not_only_on_the_next_store(api, seed, monkeypatch):
    helpers.history_report(('t', 'old'), 1, lambda: 'x')
    value, version, mono, wall, rows = helpers._reports[('t', 'old')]
    helpers._reports[('t', 'old')] = (value, version, mono - helpers._REPORT_KEEP - 1, wall, rows)
    _cluster(api, monkeypatch)
    api.as_user(_admin(seed)).get('/api/clusters/cluster_1/power/hosts')   # no report involved
    helpers.history_report(('t', 'other'), 1, lambda: 'y')
    assert ('t', 'old') not in helpers._reports


def test_a_new_manager_never_takes_over_the_key_of_a_collected_one():
    class Manager:
        pass
    first = Manager()
    key, gone = helpers.report_owner(first), id(first)
    del first
    for _ in range(100000):
        again = Manager()
        if id(again) == gone:
            break
    else:
        pytest.skip('the allocator did not hand the same address out again')
    # same address, still another key: the old token lives on in the old key
    assert helpers.report_owner(again) is not key


def test_a_cut_off_waiter_keeps_the_next_report_waiting_until_its_thread_is_done():
    import threading
    running, peak, lock = [0], [0], threading.Lock()

    def work():
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        end = time.perf_counter() + 0.6
        while time.perf_counter() < end:
            pass
        with lock:
            running[0] -= 1
        return 1
    first = gevent.spawn(helpers.run_off_hub, work)
    gevent.sleep(0.1)
    first.kill()                       # the request waiting for it went away
    second = gevent.spawn(helpers.run_off_hub, work)
    assert second.get(timeout=10) == 1
    assert peak[0] == 1


# -- shared, and still per caller --------------------------------------------------------------

def _pool_user(seed):
    seed.tenant('tenant_x', clusters=['cluster_1'])
    u = seed.user('mallory', role='viewer', tenant_id='tenant_x')
    seed.pool('cluster_1', 'pool_1', 'mallory', ['pool.view', 'vm.view'])
    with rbac._pool_cache_lock:
        rbac._pool_membership_cache['cluster_1'] = {'data': {'100:qemu': 'pool_1'}, 'timestamp': time.time(),
                                                    'refreshing': False}
    return u


def _sizing_history():
    # 30 samples: enough for a recommendation; 100 idle (oversized), 101 busy (undersized)
    return [_snap(i * 300, {'100': _vm('n1', 1.0, vcpus=4, mem=10.0, mem_gib=8),
                            '101': _vm('n1', 95.0, vcpus=2, mem=95.0, mem_gib=2)}) for i in range(30)]


# -- the parts run off the hub only read what they are handed ---------------------------------

def test_run_off_hub_runs_in_another_thread():
    import threading
    here = threading.get_ident()
    assert helpers.run_off_hub(threading.get_ident) != here


# -- what the attack round found ----------------------------------------------------------------

def _rss_mb():
    with open('/proc/self/statm') as fh:
        return int(fh.read().split()[1]) * os.sysconf('SC_PAGE_SIZE') / 2 ** 20


def _fragments():
    """What a report does to the heap: a lot made and dropped, the result kept, and the
    kept bits lie all over what was freed (2 KB blocks go to malloc, not to Python's own)."""
    end = time.perf_counter() + 0.3          # as long as a report takes at the least
    blocks = [bytearray(2048) for _ in range(60000)]
    kept = blocks[::16]
    del blocks
    while time.perf_counter() < end:
        pass
    return kept


@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='glibc heap')
@pytest.mark.parametrize('job', ['report', 'heavy read'])
def test_a_long_job_off_the_hub_hands_back_the_memory_it_freed(db, job):
    """MK Oct 2026 - glibc keeps memory freed in the middle of its heaps: after a few
    history pages the process stayed some hundred MB larger at 3000 guests, more than half a
    GB at 10k, with nothing live in it. A long job off the hub (a history report, a heavy
    read and what it makes of its rows) hands it back when it is done."""
    import ctypes
    from pegaprox.core import dbcrypto
    from gevent import get_hub
    try:
        libc_trim = ctypes.CDLL(None).malloc_trim
    except (OSError, AttributeError):
        pytest.skip('no glibc')
    libc_trim(0)
    base = _rss_mb()
    kept = get_hub().threadpool.apply(_fragments)       # the same work, nothing handed back
    held = _rss_mb() - base
    del kept
    libc_trim(0)
    if held < 80:
        pytest.skip(f'this allocator gives memory back on its own ({held:.0f} MB held)')
    base = _rss_mb()
    if job == 'report':
        kept = helpers.run_off_hub(_fragments)
    else:
        kept = dbcrypto.run_heavy_read('SELECT 1', transform=lambda rows: _fragments())
    after = _rss_mb() - base
    del kept
    assert after < held / 2, f'{after:.0f} MB still held after the job, {held:.0f} MB without handing back'
