"""The history reports read guests from columns and have to say exactly what the dicts said.

Costs, right-sizing and power walk guests x snapshots. Where every snapshot of a window has its
guests in columns (pegaprox/background/metrics_store.py), _cost_stats, _sizing_stats and
_compute_power hand the window to a twin (_cost_stats_cols, _sizing_stats_cols,
_compute_power_cols) that reads one guest's samples as a slice of a column instead of a dict
per guest and sample. The twins replay the originals' arithmetic in the same order on the same
numbers, so the answer must be the same to the bit: the same dicts, the same key order, the
same floats, the same row order and host order.

Every test here writes a generated history through the real writer, reads it back as the
routes do (a ClusterWindow), and holds the twin against the original engine run on the JSON
of the very same snapshots, which is what an older PegaProx read. The histories have what
real ones have: guests created and deleted (a vmid coming back), migrations, a host that went
offline with its guests still listed as running, one that joined, the list in another order
now and then, stopped and toggling guests, resized ones, the int 0 an idle guest's cpu reads
as, memory without a figure, and rows from before #965 without a host.
MK Oct 2026
"""
import json
import random
from datetime import datetime, timedelta

import pytest

from pegaprox import constants
from pegaprox.background import metrics_store as ms
from pegaprox.core import dbcrypto

import metrics_history_fixture as mhf

GIB = 1024 ** 3
CID = 'c1'
RATES = {'node_idle_w': 80.0, 'node_max_w': 300.0, 'mem_w_per_gb': 0.3, 'pue': 1.5,
         'kwh_price': 0.3, 'kg_co2_per_kwh': 0.4, 'currency': 'EUR'}
PROFILES = {'pve2': {'idle_w': 95.0, 'max_w': 260.0, 'notes': '', 'updated_at': None, 'updated_by': ''}}


class _Guest:
    def __init__(self, rng, vid, host):
        self.vid = vid
        self.t = 'lxc' if rng.random() < 0.2 else 'qemu'
        self.maxcpu = rng.choice((0, 1, 2, 4, 8, 32))
        self.maxmem = rng.choice((0, GIB, 2 * GIB, 3 * GIB, 6 * GIB, 1 << 40))
        self.host = host
        self.on = rng.random() < 0.8
        self.idle = rng.random() < 0.15        # reads cpu 0: the int the collector writes


def _history(rng, guests, snaps, pre965=0, running_hosts_only=True):
    """[(timestamp, snapshot)] of cluster c1, about 5 minutes apart and ending now, with
    the churn described above. pre965: that many oldest rows without a host per guest.
    running_hosts_only: no running guest without a host after those (else the power model
    has to guess the host for that row, and the host sums are not written)."""
    hosts = ['pve1', 'pve2', 'pve3', 'Rechenzentrum-Süd']
    alive = {}
    next_vid = [100]

    def create():
        vid = next_vid[0]
        next_vid[0] += rng.choice((1, 1, 1, 7))
        alive[vid] = _Guest(rng, vid, rng.choice(hosts[:3]))

    for _ in range(guests):
        create()
    dead = []
    # a stopped guest whose resource row had no node
    if guests > 3:
        orphan = _Guest(rng, 99, '')
        orphan.on = False
        alive[99] = orphan
    offline = (snaps // 3, snaps // 3 + max(2, snaps // 10))      # pve3 away for a while
    joins = snaps // 2                                            # the 4th host joins
    start = datetime.now() - timedelta(minutes=5 * snaps + 2)
    out = []
    for s in range(snaps):
        if s in (snaps // 4, snaps // 4 + 1) and snaps > 20:
            continue                                              # the collector was not running
        # what changed since the last cycle
        for g in list(alive.values()):
            if getattr(g, 'until', None):
                continue
            x = rng.random()
            if x < 0.004 and len(alive) > 1 and g.vid != 99:
                dead.append(alive.pop(g.vid))
            elif x < 0.010:
                g.host = rng.choice(hosts if s >= joins else hosts[:3])
            elif x < 0.014:
                g.maxcpu = rng.choice((1, 2, 4, 16))
            elif x < 0.018:
                g.maxmem = rng.choice((GIB, 4 * GIB, 12 * GIB))
            elif x < 0.030 and g.vid != 99:
                g.on = not g.on
        if rng.random() < 0.02:
            create()
        if dead and rng.random() < 0.02:
            back = dead.pop(0)                                    # PVE hands the vmid out again
            alive[back.vid] = _Guest(rng, back.vid, rng.choice(hosts[:3]))
        if s == offline[0] and guests > 3:
            # guests that only ever ran on pve3 while it was away, and went with it
            for _ in range(3):
                create()
                g = alive[max(alive)]
                g.host, g.on, g.until = 'pve3', True, offline[1]
        for g in [g for g in alive.values() if getattr(g, 'until', None) == s]:
            dead.append(alive.pop(g.vid))
        nodes = {}
        for h in hosts:
            if h == 'pve3' and offline[0] <= s < offline[1]:
                continue
            if h == hosts[3] and s < joins:
                continue
            nodes[h] = {'status': 'online', 'cpu': round(rng.random() * 90, 1),
                        'mem_percent': round(rng.random() * 95, 1), 'maxcpu': 64, 'maxmem': 256 * GIB}
        # PVE lists the guests host by host, and now and then in another order still
        order = sorted(alive, key=lambda vid: (alive[vid].host, vid))
        if rng.random() < 0.1:
            rng.shuffle(order)
        vms = {}
        for vid in order:
            g = alive[vid]
            run = g.on
            if run:
                cpu = 0 if g.idle else rng.choice((round(rng.random() * 100, 1), 0.0, 105.3, 3.1))
                if rng.random() < 0.01:
                    cpu = None
                mem = round(rng.random() * 99, 1) if g.maxmem else None
            else:
                cpu = mem = None
            v = {'t': g.t, 'r': run, 'cpu': cpu, 'mem': mem, 'maxmem': g.maxmem, 'maxcpu': g.maxcpu}
            if s >= pre965:
                v['n'] = g.host if (g.host or not run or not running_hosts_only) else 'pve1'
            vms[str(vid)] = v
        ts = (start + timedelta(minutes=5 * s, seconds=rng.randrange(-40, 40))).isoformat()
        cd = {'name': 'Testi', 'nodes': nodes,
              'totals': {'vms_running': sum(1 for v in vms.values() if v['r'])},
              'vms': vms, 'storage': {'local': {'used': 1, 'total': 2, 'pct': 50.0}}}
        out.append((ts, {'clusters': {CID: cd}}))
    return out


def _write(rows, legacy=()):
    """Through the real writer; the rows whose index is in `legacy` as an older PegaProx
    wrote them (one JSON blob)."""
    h, run = mhf.History(), []
    for i, row in enumerate(rows):
        if i in legacy:
            if run:
                h.write(run)
                run = []
            h.write([row], legacy=True)
        else:
            run.append(row)
    if run:
        h.write(run)


def _window():
    return ms.cluster_window(CID, 'WHERE timestamp >= ?', ('2000-01-01',))


def _as_json(rows):
    """What the old reader handed the engines: (ts_unix, cluster dict parsed from JSON)."""
    return [(int(datetime.fromisoformat(ts).timestamp()), json.loads(json.dumps(snap['clusters'][CID])))
            for ts, snap in sorted(rows, key=lambda r: r[0])]


def _live(rows):
    """The live guest list: today's guests, a few without a name, the deleted ones gone."""
    last = rows[-1][1]['clusters'][CID]['vms']
    return [{'vmid': int(v), 'name': f'vm-{v}' if int(v) % 5 else '', 'node': e.get('n', '')}
            for v, e in last.items()]


def _equal(got, want):
    assert got == want
    # == leaves out key order, the type of a number and the sign of a zero
    assert ms._same(got, want), 'equal, but not the same to the bit or not in the same order'


def _no_guest_dicts(monkeypatch):
    def made(*a, **k):
        raise AssertionError('a guest dict was built on the column path')
    monkeypatch.setattr(ms, '_entry', made)


SIZES = [(1, 3, 1), (6, 40, 2), (40, 290, 3), (250, 620, 4)]


# --- the twins against the originals -----------------------------------------------------------

# --- which way a window goes ------------------------------------------------------------------

def _spy(monkeypatch, module, name):
    calls = []
    real = getattr(module, name)
    monkeypatch.setattr(module, name, lambda *a, **k: calls.append(1) or real(*a, **k))
    return calls


def _db(sql, args=()):
    conn = dbcrypto.connect(constants.DATABASE_FILE)
    try:
        out = [tuple(r) for r in conn.execute(sql, args).fetchall()]
        conn.commit()
        return out
    finally:
        conn.close()


