        // ═══════════════════════════════════════════════════════════
        // Corporate Redesigned - the task center. LW Oct 2026
        // It draws the task data the app already has and keeps no tracker of its own: the
        // TaskBar's list of the selected cluster, the SSE task frames of every cluster the
        // stream carries, one read per cluster without a fresh list when the list opens for
        // all clusters, and the two job registries that know what still waits to start.
        // Mounted only by TaskBar (dashboard.js) in the variant.
        // LW Nov 2026 - the bar is the header: collapsed it sits on the status bar, open it sits on
        // top of the drawer, and a click on it outside its own controls closes it again
        // ═══════════════════════════════════════════════════════════

        const CR_TC = {
            minH: 160,          // the drawer without the bar
            maxPart: 0.8,
            defPart: 0.45,
            fresh: 15000,       // a list younger than this is not read again when the drawer opens
            parallel: 4,        // reads in flight at most
            settle: 400,        // feed changes are drawn at most this often
            logEvery: 2000,     // the open task's log while it runs, the beat of the backup progress pane
            logLimit: 5000,
        };


        // --- the feed: what the stream and the reads brought, per cluster ------------

        const crTaskFeed = (() => {
            let users = 0;
            let version = 0;
            let seq = 0;
            let timer = null;
            let lists = {};     // cid -> { list, at, via: sse|read, state: ok|error|denied, code, pending, seq, asked }
            let jobs = {};      // bulk|restore -> { runs, at, state, code }
            let marks = {};     // cid|upid -> patch until the cluster reports the task finished
            const subs = new Set();
            const changed = () => {
                if (timer) return;
                timer = setTimeout(() => {
                    timer = null;
                    version++;
                    subs.forEach(fn => fn());
                }, CR_TC.settle);
            };
            // asked: the seq of the last answer to a read. An SSE frame is no answer: the stream sends []
            // for a cluster in cooldown or out of reach as well as for one without tasks
            const entry = (cid) => lists[cid] || (lists[cid] = { list: null, at: 0, via: '', state: '', code: 0, pending: false, seq: 0, asked: 0 });
            return {
                get active() { return users > 0; },
                get seq() { return seq; },
                // the dashboard holds one while the variant is on, so a hidden bar keeps what was read;
                // the task center holds its own
                attach() {
                    users++;
                    return () => {
                        users = Math.max(0, users - 1);
                        if (!users) { lists = {}; jobs = {}; marks = {}; }
                    };
                },
                // an SSE frame, kept by reference. An empty one (a disconnected cluster sends [] too)
                // never replaces a list that is there, nor the answer of a refused read
                push(cid, list) {
                    if (!users || !cid || !Array.isArray(list)) return;
                    const e = entry(cid);
                    if (!list.length && ((e.list && e.list.length) || e.state === 'error' || e.state === 'denied')) return;
                    Object.assign(e, { list, at: Date.now(), via: 'sse', state: 'ok', code: 0, seq: ++seq });
                    changed();
                },
                loaded(cid, list) {
                    if (!users || !cid || !Array.isArray(list)) return;
                    seq++;
                    Object.assign(entry(cid), { list, at: Date.now(), via: 'read', state: 'ok', code: 0, pending: false, seq, asked: seq });
                    changed();
                },
                failed(cid, code) {
                    if (!users || !cid) return;
                    seq++;
                    Object.assign(entry(cid), { state: code === 403 || code === 404 ? 'denied' : 'error', code: code || 0,
                                                pending: false, failedAt: Date.now(), seq, asked: seq });
                    changed();
                },
                pending(cid, on) {
                    if (!users || !cid) return;
                    const e = entry(cid);
                    if (e.pending === on) return;
                    e.pending = on;
                    changed();
                },
                mark(cid, upid, patch) {
                    if (!users || !cid || !upid) return;
                    marks = { ...marks, [`${cid}|${upid}`]: patch };
                    changed();
                },
                jobs(kind, runs, code) {
                    if (!users) return;
                    const was = jobs[kind];
                    jobs = { ...jobs, [kind]: Array.isArray(runs) ? { runs, at: Date.now(), state: 'ok' }
                        : { runs: was ? was.runs : null, at: was ? was.at : 0, state: code === 403 ? 'denied' : 'error', code: code || 0 } };
                    changed();
                },
                get: (cid) => lists[cid] || null,
                job: (kind) => jobs[kind] || null,
                marks: () => marks,
                version: () => version,
                subscribe: (fn) => { subs.add(fn); return () => subs.delete(fn); },
            };
        })();


        // Every read of the task center goes through here: at most CR_TC.parallel in flight, the
        // rest waits; a job whose signal ended before its turn is dropped
        const crTcQueue = (() => {
            let busy = 0;
            const waiting = [];
            const pump = () => {
                while (busy < CR_TC.parallel && waiting.length) {
                    const { job, signal, done } = waiting.shift();
                    if (signal.aborted) { done(); continue; }
                    busy++;
                    Promise.resolve().then(job).catch(() => {}).then(() => { busy--; done(); pump(); });
                }
            };
            return { run: (job, signal) => new Promise(done => { waiting.push({ job, signal, done }); pump(); }) };
        })();


        // Tab and Shift+Tab inside a modal box: the next or previous control in it, round at the ends
        function crKeepTab(e, box) {
            if (!box) return;
            const list = Array.from(box.querySelectorAll('button, [href], input, select, textarea, [tabindex]'))
                .filter(el => el.tabIndex >= 0 && !el.disabled && el.getClientRects().length);
            e.preventDefault();
            if (!list.length) return;
            const a = document.activeElement;
            const after = (el) => !!(a.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
            let next;
            if (!a || !box.contains(a)) next = e.shiftKey ? list[list.length - 1] : list[0];
            else if (e.shiftKey) next = list.filter(el => el !== a && !after(el)).pop() || list[list.length - 1];
            else next = list.find(el => el !== a && after(el)) || list[0];
            next.focus({ preventScroll: true });
        }
