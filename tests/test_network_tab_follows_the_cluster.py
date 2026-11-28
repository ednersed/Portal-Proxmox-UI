"""The Networks tab shows the networks of the cluster it is on.

An answer that came in late filled the tab whatever it was for: the answer of the cluster
before a switch, arriving after the new one, put that cluster's networks under the new one.
(The picked network and its detail pane were the Corporate tab's, removed with it, and the
tests of the pick with them.)

networking.js is compiled with the Babel the repo ships (static/js/babel.min.js) and
NetworkTab is drawn through a small hook runtime in node, with a /networks that answers
when the test says so.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BABEL = os.path.join(ROOT, 'static', 'js', 'babel.min.js')
NETWORKING = os.path.join(ROOT, 'web', 'src', 'networking.js')

HARNESS = r"""
const fs = require('fs');
const Babel = require(process.argv[2]);
const code = Babel.transform(fs.readFileSync(process.argv[3], 'utf-8'), { presets: ['react'], sourceType: 'script' }).code;

function miniReact() {
    const st = { hooks: [], i: 0, effects: [], cleanups: {} };
    const changed = (prev, deps) => !prev || !deps || deps.length !== prev.deps.length || deps.some((d, j) => !Object.is(d, prev.deps[j]));
    const R = {
        Fragment: 'Fragment',
        createElement(type, props, ...children) { return { type, props: Object.assign({}, props, { children: children.flat(Infinity) }) }; },
        useState(init) { const k = st.i++; if (!(k in st.hooks)) st.hooks[k] = { v: typeof init === 'function' ? init() : init };
            const h = st.hooks[k]; return [h.v, nv => { h.v = typeof nv === 'function' ? nv(h.v) : nv; }]; },
        useRef(init) { const k = st.i++; if (!(k in st.hooks)) st.hooks[k] = { current: init }; return st.hooks[k]; },
        useEffect(fn, deps) { const k = st.i++; if (changed(st.hooks[k], deps)) { st.hooks[k] = { deps }; st.effects.push([k, fn]); } },
        useMemo(fn, deps) { const k = st.i++; if (changed(st.hooks[k], deps)) st.hooks[k] = { deps, v: fn() }; return st.hooks[k].v; },
    };
    R.render = (Comp, props) => {
        st.i = 0; st.effects = [];
        const out = Comp(props);
        for (const [k, fn] of st.effects) { const c = st.cleanups[k]; if (typeof c === 'function') c(); st.cleanups[k] = fn(); }
        return out;
    };
    return R;
}
const stub = new Proxy(function Stub() {}, {
    get: (t, p) => (p === Symbol.toPrimitive ? () => '' : p === 'then' ? undefined : stub),
    apply: () => stub,
});
function texts(node, out = []) {
    if (Array.isArray(node)) { node.forEach(n => texts(n, out)); return out; }
    if (!node || typeof node !== 'object') return out;
    (node.props.children || []).forEach(c => { if (typeof c === 'string') out.push(c); else texts(c, out); });
    return out;
}
function find(node, pred) {
    if (Array.isArray(node)) { for (const n of node) { const hit = find(n, pred); if (hit) return hit; } return null; }
    if (!node || typeof node !== 'object') return null;
    if (pred(node)) return node;
    return find(node.props.children || [], pred);
}
const tick = () => new Promise(r => setTimeout(r, 0));
const net = name => ({ name, type: 'bridge', active: 1, vms: [], nodes: ['pve1'] });

function tab() {
    const R = miniReact();
    const pending = [];
    const provided = { React: R, useState: R.useState, useRef: R.useRef, useEffect: R.useEffect, useMemo: R.useMemo,
        API_URL: '/api', useTranslation: () => ({ t: k => k }),
        useAuth: () => ({ getAuthHeaders: () => ({}) }),
        fetch: url => new Promise(res => pending.push({ url, res })) };
    const scope = new Proxy({}, {
        has: (t, k) => typeof k === 'string' && (k in provided || !(k in globalThis)),
        get: (t, k) => (k === Symbol.unscopables ? undefined : (k in provided ? provided[k] : stub)),
    });
    const NetworkTab = new Function('__scope', 'with (__scope) {\n' + code + '\n;return NetworkTab;\n}')(scope);
    let tree, cluster;
    const me = {
        show(clusterId) { cluster = clusterId; tree = R.render(NetworkTab, { clusterId }); return me; },
        // the oldest open /networks call of that cluster answers
        async answer(clusterId, names) {
            const i = pending.findIndex(p => p.url === `/api/clusters/${clusterId}/networks`);
            if (i < 0) throw new Error('no open call for ' + clusterId);
            pending.splice(i, 1)[0].res({ ok: true, json: async () => ({ networks: names.map(net), storage_assignments: [] }) });
            await tick();
            return me.show(cluster);
        },
        // the networks listed
        state() {
            const listed = [];
            const rows = n => { if (Array.isArray(n)) return n.forEach(rows); if (!n || typeof n !== 'object') return;
                if (n.props.className === 'flex-1 truncate' || n.props.className === 'font-medium text-white') listed.push(texts(n).join(''));
                rows(n.props.children || []); };
            rows(tree);
            return { listed: [...new Set(listed)] };
        },
    };
    return me;
}

(async () => {
    const out = {};

    // the answer of the cluster before the switch comes in after the new one
    const t = tab().show('c1');
    t.show('c2');
    await t.answer('c2', ['vmbr20', 'vmbr21']);
    out.lateAnswer = t.state();
    await t.answer('c1', ['vmbr10', 'vmbr11']);
    out.lateAnswerAfter = t.state();
    console.log(JSON.stringify(out));
})().catch(e => { console.error(e && e.stack || e); process.exit(3); });
"""


@pytest.fixture(scope='module')
def tabs(tmp_path_factory):
    if not shutil.which('node'):
        pytest.skip('needs node')
    js = tmp_path_factory.mktemp('networktabswitch') / 'networktabswitch.js'
    js.write_text(HARNESS, encoding='utf-8')
    out = subprocess.run(['node', str(js), BABEL, NETWORKING], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_a_late_answer_of_the_cluster_before_is_dropped(tabs):
    before = tabs['lateAnswer']
    after = tabs['lateAnswerAfter']
    assert 'vmbr20' in before['listed'], before
    assert after['listed'] == before['listed'], (before, after)
    assert not any(n.startswith('vmbr1') for n in after['listed']), after
