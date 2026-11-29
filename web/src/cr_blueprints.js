        // ═══════════════════════════════════════════════════════════
        // Corporate Redesigned: blueprints of the template library - LW Nov 2026 (#1220)
        // A blueprint is the hardware and Cloud-Init settings of a guest, kept on the server for every
        // account and every cluster. Its source is an image of the library (the server reuses a
        // template it built from that image on the target cluster, or builds one first) or an existing
        // PVE template, picked per cluster in the deploy dialog and remembered there (Windows goes this
        // way, with cloudbase-init in the template). The page reads the blueprints once; the library
        // images, nodes, storages, bridges, templates and the next VMID only when a dialog asks for
        // them, and the progress of a deploy only while its dialog is open. The recent deploys are
        // listed by the page around it.
        // ═══════════════════════════════════════════════════════════

        const CR_BP_MODELS = ['virtio', 'e1000', 'vmxnet3', 'rtl8139'];
        const CR_BP_IP_MODES = ['dhcp', 'static', 'none'];
        const CR_BP_IP_WORD = { dhcp: 'crBpIpDhcp', static: 'crBpIpStatic', none: 'crBpIpNone' };
        const CR_BP_SOURCES = ['library', 'template'];
        const CR_BP_SOURCE_WORD = { library: 'crBpSrcLibrary', template: 'crBpSrcTemplate' };
        const CR_BP_OS = ['linux', 'windows'];
        const CR_BP_OS_WORD = { linux: 'crBpOsLinux', windows: 'crBpOsWindows' };
        const CR_BP_MAX_NICS = 4;
        // Windows makes its computer name of the first 15 characters of the VM name (NetBIOS)
        const CR_BP_WIN_NAME = 15;
        // the ranges the server takes (memory in MB, disk in GB; disk 0 keeps the image size)
        const CR_BP_LIMITS = { cores: [1, 512], memory: [64, 4194304], disk_gb: [0, 65536], vlan: [1, 4094], vmid: [100, 999999999] };
        const CR_BP_POLL = 2500;
        const CR_BP_STEPS = ['template', 'clone', 'configure', 'resize', 'start', 'done'];
        const CR_BP_STEP_WORD = { template: 'crBpStepTemplate', clone: 'crBpStepClone', configure: 'crBpStepConfigure',
                                  resize: 'crBpStepResize', start: 'crBpStepStart', done: 'crBpStepDone' };
        const CR_BP_STATE_WORD = { queued: 'crBpStQueued', running: 'crBpStRunning', completed: 'crBpStCompleted', failed: 'crBpStFailed' };
        // a bridge, node or storage name as the server checks it; a VM name as PVE takes it
        const CR_BP_NAME_RE = /^[A-Za-z0-9._-]+$/;
        const CR_BP_VMNAME_RE = /^[A-Za-z0-9][A-Za-z0-9.-]*$/;
        // a group after each dash: the arbitrary-class scan of the Tailwind check reads a dash and a bracket as a class
        const CR_BP_KEY_RE = /^(ssh-(?:[a-z0-9-]+)|ecdsa-sha2-(?:[a-z0-9-]+)|sk-(?:[a-z0-9@.-]+))\s+\S+/;
        // the fields of the deploy dialog a refusal of the server can name, by the name the server gives them
        const CR_BP_DEP_FIELDS = { cluster_id: 'cluster_id', node: 'node', storage: 'storage', name: 'name', vmid: 'vmid',
                                   ipconfig0: 'ip', cipassword: 'password', template_vmid: 'template_vmid' };
        const crBpLive = (s) => s === 'queued' || s === 'running';
        const crBpIsTpl = (bp) => !!bp && bp.source_kind === 'template';
        const crBpIsWin = (bp) => crBpIsTpl(bp) && bp.os === 'windows';

        // a whole number typed into a field, NaN for anything else
        const crBpInt = (v) => (/^\s*\d+\s*$/.test(String(v == null ? '' : v)) ? parseInt(v, 10) : NaN);
        const crBpIn = (n, [lo, hi]) => Number.isInteger(n) && n >= lo && n <= hi;
        const crBpBlank = (v) => String(v == null ? '' : v).trim() === '';

        function crBpIsIp4(v) {
            const m = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(String(v || '').trim());
            return !!m && m.slice(1).every(p => Number(p) <= 255 && String(Number(p)) === p);
        }
        function crBpIsIp6(v) {
            const s = String(v || '').trim();
            if (!/^[0-9a-fA-F:]+$/.test(s) || !s.includes(':') || (s.match(/::/g) || []).length > 1) return false;
            const parts = s.split(':');
            return parts.length <= 8 && parts.every(p => p.length <= 4);
        }
        const crBpIsIp = (v) => crBpIsIp4(v) || crBpIsIp6(v);
        // an address with its prefix: 10.0.0.5/24 or 2001:db8::5/64
        function crBpIsCidr(v) {
            const [addr, len, more] = String(v || '').trim().split('/');
            if (more !== undefined || len === undefined || !/^\d{1,3}$/.test(len)) return false;
            if (crBpIsIp4(addr)) return Number(len) <= 32;
            return crBpIsIp6(addr) && Number(len) <= 128;
        }
        // the ipconfig0 of a static address, as PVE takes it (ip6/gw6 for an IPv6 address)
        function crBpIpconfig(ip, gw) {
            const a = String(ip || '').trim();
            const g = String(gw || '').trim();
            const six = a.includes(':');
            return `${six ? 'ip6' : 'ip'}=${a}${g ? `,${six ? 'gw6' : 'gw'}=${g}` : ''}`;
        }

        const crBpNic = () => ({ bridge: 'vmbr0', vlan: '', model: 'virtio', firewall: false });

        // the editor's form of a blueprint (or of a new one, with the library image it starts from):
        // strings as typed, memory in GB when whole, an empty disk for the size of the image
        function crBpForm(bp, templateId) {
            if (!bp) {
                return { name: '', description: '', source_kind: 'library', os: 'linux', template_id: templateId || '', cores: '2', memory: '2',
                         memUnit: 'GB', disk_gb: '', cpu: '', nics: [crBpNic()], keepNet: false, ciuser: '', sshkeys: '', ip_mode: 'dhcp',
                         nameserver: '', searchdomain: '', ciupgrade: true, tags: '', start: true };
            }
            const mem = Number(bp.memory) || 0;
            const gb = mem > 0 && mem % 1024 === 0;
            const tpl = crBpIsTpl(bp);
            const nics = Array.isArray(bp.nics) && bp.nics.length ? bp.nics : [crBpNic()];
            return {
                name: bp.name || '', description: bp.description || '', source_kind: tpl ? 'template' : 'library',
                os: crBpIsWin(bp) ? 'windows' : 'linux', template_id: tpl ? '' : bp.template_id || '',
                cores: String(bp.cores ?? ''), memory: String(gb ? mem / 1024 : mem), memUnit: gb ? 'GB' : 'MB',
                disk_gb: Number(bp.disk_gb) > 0 ? String(bp.disk_gb) : '', cpu: bp.cpu || '',
                nics: nics.map(n => ({ bridge: (n && n.bridge) || '', vlan: n && n.vlan != null ? String(n.vlan) : '',
                                       model: CR_BP_MODELS.includes(n && n.model) ? n.model : 'virtio', firewall: !!(n && n.firewall) })),
                keepNet: tpl && Array.isArray(bp.nics) && !bp.nics.length,
                ciuser: bp.ciuser || '', sshkeys: bp.sshkeys || '', ip_mode: CR_BP_IP_MODES.includes(bp.ip_mode) ? bp.ip_mode : 'dhcp',
                nameserver: bp.nameserver || '', searchdomain: bp.searchdomain || '', ciupgrade: bp.ciupgrade !== false,
                tags: Array.isArray(bp.tags) ? bp.tags.join(', ') : '', start: bp.start !== false,
            };
        }

        // the memory of the form in MB, NaN when it is no number
        function crBpMemMb(f) {
            const s = String(f.memory || '').trim().replace(',', '.');
            if (f.memUnit === 'GB') return /^\d+(\.\d+)?$/.test(s) ? Math.round(parseFloat(s) * 1024) : NaN;
            return crBpInt(s);
        }

        // the body POST and PUT /api/blueprints take: the editable fields of a blueprint. A template
        // source has no library image; Windows has no user, keys, search domain or upgrade choice
        // (the server stores them empty and never sends them to PVE)
        function crBpBody(f) {
            const tpl = f.source_kind === 'template';
            const win = tpl && f.os === 'windows';
            return {
                name: f.name.trim(), description: f.description.trim(), source_kind: tpl ? 'template' : 'library', os: win ? 'windows' : 'linux',
                template_id: tpl ? '' : f.template_id,
                cores: crBpInt(f.cores), memory: crBpMemMb(f), disk_gb: crBpBlank(f.disk_gb) ? 0 : crBpInt(f.disk_gb), cpu: f.cpu.trim(),
                nics: tpl && f.keepNet ? [] : f.nics.map(n => ({ bridge: n.bridge.trim(), vlan: crBpBlank(n.vlan) ? null : crBpInt(n.vlan),
                                                               model: n.model, firewall: !!n.firewall })),
                ciuser: win ? '' : f.ciuser.trim(), sshkeys: win ? '' : f.sshkeys.split('\n').map(l => l.trim()).filter(Boolean).join('\n'),
                ip_mode: f.ip_mode, nameserver: f.nameserver.trim(), searchdomain: win ? '' : f.searchdomain.trim(),
                ciupgrade: win ? true : !!f.ciupgrade, tags: f.tags.split(',').map(s => s.trim()).filter(Boolean), start: !!f.start,
            };
        }

        // what keeps the form from being saved: field -> text
        function crBpCheck(f, t) {
            const e = {};
            const range = ([lo, hi]) => crFill(t('crBpErrRange'), { min: lo, max: hi });
            const tpl = f.source_kind === 'template';
            if (!f.name.trim()) e.name = t('crBpErrName');
            if (!tpl && !f.template_id) e.template_id = t('crBpErrImage');
            if (!crBpIn(crBpInt(f.cores), CR_BP_LIMITS.cores)) e.cores = range(CR_BP_LIMITS.cores);
            if (!crBpIn(crBpMemMb(f), CR_BP_LIMITS.memory)) {
                e.memory = f.memUnit === 'GB' ? range(CR_BP_LIMITS.memory.map(v => Math.round(v / 1024 * 100) / 100)) : range(CR_BP_LIMITS.memory);
            }
            if (!crBpBlank(f.disk_gb) && !crBpIn(crBpInt(f.disk_gb), CR_BP_LIMITS.disk_gb)) e.disk_gb = range(CR_BP_LIMITS.disk_gb);
            if (tpl && f.keepNet) return e;
            if (!f.nics.length || f.nics.length > CR_BP_MAX_NICS) e.nics = t('crBpErrNics');
            f.nics.forEach((n, i) => {
                if (!CR_BP_NAME_RE.test(n.bridge.trim())) e[`nic${i}-bridge`] = t('crBpErrBridge');
                if (!crBpBlank(n.vlan) && !crBpIn(crBpInt(n.vlan), CR_BP_LIMITS.vlan)) e[`nic${i}-vlan`] = t('crBpErrVlan');
            });
            return e;
        }

        // the lines of the key field that do not look like an SSH public key (1-based)
        function crBpOddKeys(text) {
            return String(text || '').split('\n').map((l, i) => [l.trim(), i + 1])
                .filter(([l]) => l && !l.startsWith('#') && !CR_BP_KEY_RE.test(l)).map(([, n]) => n);
        }

        // one short name per SSH key: its comment, else its type and the end of the key
        function crBpKeyNames(text) {
            return String(text || '').split('\n').map(l => l.trim()).filter(l => l && !l.startsWith('#')).map(l => {
                const [type, body, ...rest] = l.split(/\s+/);
                const note = rest.join(' ');
                if (note) return note.length > 40 ? `${note.slice(0, 39)}…` : note;
                return `${type} …${String(body || '').slice(-8)}`;
            });
        }

        // a VM name proposed from the blueprint name
        function crBpVmName(name) {
            const s = String(name || '').toLowerCase().replace(/[^a-z0-9.-]+/g, '-').replace(/^[-.]+|[-.]+$/g, '').slice(0, 50);
            return s || 'vm';
        }

        function crBpHw(bp, t) {
            const mem = Number(bp.memory) || 0;
            const ram = mem >= 1024 && mem % 1024 === 0 ? `${mem / 1024} GB` : `${mem} MB`;
            const disk = Number(bp.disk_gb) > 0 ? `${bp.disk_gb} GB` : t(crBpIsTpl(bp) ? 'crBpDiskKeepTpl' : 'crBpDiskKeep');
            return `${bp.cores} vCPU · ${ram} · ${disk}`;
        }

        // net0 vmbr0 VLAN 20, net1 vmbr1 - or the NICs the template has
        function crBpNet(bp, t) {
            const nics = Array.isArray(bp.nics) ? bp.nics.filter(Boolean) : [];
            if (!nics.length) return t('crBpNetKeep');
            return nics.map((n, i) => `net${i} ${n.bridge || ''}${n.vlan ? ` VLAN ${n.vlan}` : ''}`).join(', ');
        }

        // where the guests of a blueprint come from: the library image, or the kind of template
        const crBpSourceText = (bp, t) => (crBpIsTpl(bp) ? t(crBpIsWin(bp) ? 'crBpSrcTplWin' : 'crBpSrcTplLinux') : (bp.template_name || bp.template_id || ''));

        // the remembered template of a blueprint on one cluster, null when there is none
        function crBpMapped(bp, cid) {
            const m = bp && bp.templates && typeof bp.templates === 'object' ? bp.templates[cid] : null;
            const v = Number(m);
            return m != null && Number.isInteger(v) && v > 0 ? v : null;
        }

        async function crBpSend(authFetch, url, method, body) {
            const r = await authFetch(url, { method, headers: { 'Content-Type': 'application/json' },
                                             body: body === undefined ? undefined : JSON.stringify(body) });
            if (!r) return { ok: false, code: 0, body: null };
            if (await haLeaderAway(r)) return { ok: false, code: 503, away: true, body: null };
            const data = await r.json().catch(() => null);
            return { ok: r.ok && !(data && data.error), code: r.status, body: data };
        }
        // the row of a deployment: its own `error` says why the deploy failed, not that the read did
        // (crDriftRead takes any body with an error as a failed read)
        async function crBpReadRow(authFetch, url) {
            const r = await authFetch(url);
            if (!r) return { state: 'offline' };
            if (await haLeaderAway(r)) return { state: 'away' };
            const body = await r.json().catch(() => null);
            if (r.ok && body && typeof body === 'object' && typeof body.status === 'string') return { state: 'ok', body };
            return { state: r.status === 429 ? 'limited' : 'error', code: r.status, msg: body && typeof body.error === 'string' ? body.error : '' };
        }
        const crBpSendText = (res, t) => (res.away ? t('crDriftOffline')
            : [res.body && typeof res.body.error === 'string' ? res.body.error : '', res.code ? `HTTP ${res.code}` : ''].filter(Boolean).join(' - ')
              || t('crLoadFailed'));
        const crBpList = (body) => (Array.isArray(body) ? body : body && Array.isArray(body.data) ? body.data : []);
        // the bridges of a node's network list (Linux and OVS bridges)
        const crBpBridges = (body) => [...new Set(crBpList(body).filter(r => r && /bridge/i.test(String(r.type || ''))).map(r => r.iface).filter(Boolean))].sort(crCompare);

        // a template of the probe route a deploy onto the picked node can clone, or why not
        function crBpTplWhy(x, t) {
            if (x.cloudinit === false) return t('crBpTplNoCi');
            if (x.usable_on_node === false) return crFill(t('crBpTplOtherNode'), { node: x.node || '' });
            return '';
        }


        // What an editor holds (this one and the one of blueprints.js): the form, the library images,
        // the checks and the save. bp: the blueprint to edit, null for a new one (templateId: the
        // library image a new one starts from)
        function crBpUseEditor({ bp, templateId, authFetch, t, onSaved }) {
            const [form, setForm] = useState(() => crBpForm(bp, templateId));
            const [cat, setCat] = useState({ state: 'idle', rows: [], why: '' });
            const [tried, setTried] = useState(false);
            const [busy, setBusy] = useState(false);
            const [server, setServer] = useState(null);
            const [failed, setFailed] = useState(0);
            const tplSrc = form.source_kind === 'template';
            const win = tplSrc && form.os === 'windows';
            // the library images, once and only when the source is the library
            useEffect(() => {
                if (tplSrc || cat.state !== 'idle') return;
                setCat({ state: 'loading', rows: [], why: '' });
                crDriftRead(authFetch, `${API_URL}/templates/catalog`).then(read => {
                    if (read.state === 'ok') setCat({ state: 'ok', rows: Array.isArray(read.body.templates) ? read.body.templates : [], why: '' });
                    else setCat({ state: 'error', rows: [], why: crDriftReadText(read, t) });
                });
            }, [tplSrc]);
            const set = (k, v) => { setForm(f => ({ ...f, [k]: v })); if (server && server.field === k) setServer(null); };
            const setNic = (i, k, v) => setForm(f => ({ ...f, nics: f.nics.map((n, j) => (j === i ? { ...n, [k]: v } : n)) }));
            const errs = crBpCheck(form, t);
            const shown = tried ? errs : {};
            const err = (k) => shown[k] || (server && server.field === k ? server.msg : '');
            const odd = crBpOddKeys(form.sshkeys);
            const picked = tplSrc ? null : cat.rows.find(r => r.id === form.template_id);
            const save = async () => {
                setTried(true);
                setServer(null);
                if (Object.keys(errs).length) { setFailed(n => n + 1); return; }
                setBusy(true);
                const res = await crBpSend(authFetch, bp ? `${API_URL}/blueprints/${encodeURIComponent(bp.id)}` : `${API_URL}/blueprints`,
                                           bp ? 'PUT' : 'POST', crBpBody(form));
                setBusy(false);
                if (res.ok && res.body && res.body.blueprint) { onSaved(res.body.blueprint, !bp); return; }
                const field = res.body && typeof res.body.field === 'string' ? res.body.field : '';
                setServer({ field, msg: crBpSendText(res, t) });
                setFailed(n => n + 1);
            };
            // a refusal of the server stands at its field while the form shows that field, else on top
            const fields = ['name', 'description', 'tags', 'cores', 'memory', 'disk_gb', 'cpu', 'nics', 'ip_mode', 'nameserver',
                            tplSrc ? 'os' : 'template_id', ...(win ? [] : ['ciuser', 'sshkeys', 'searchdomain'])];
            const general = server && (!server.field || !fields.includes(server.field));
            const diskHolder = tplSrc ? t('crBpDiskKeepTpl')
                : picked && Number(picked.disk_gb) > 0 ? crFill(t('crBpDiskPhImage'), { gb: picked.disk_gb }) : t('crBpDiskKeep');
            return { form, setForm, set, setNic, cat, busy, server, failed, tplSrc, win, err, odd, picked, save, general, diskHolder };
        }


        // A deploy that runs, for the progress views (this one and the one of blueprints.js): its row
        // read every CR_BP_POLL while it is queued or running and the view is open; the server goes
        // on with it when the dialog is closed
        function crBpUseProgress(dep, onRow, t) {
            const [row, setRow] = useState(null);
            const [fail, setFail] = useState('');
            const onRowRef = useRef(onRow);
            onRowRef.current = onRow;
            useEffect(() => {
                let gone = false;
                let timer = null;
                const tick = async () => {
                    const read = await crBpReadRow(dep.authFetch, `${API_URL}/blueprints/deployments/${encodeURIComponent(dep.id)}`);
                    if (gone) return;
                    if (read.state === 'ok') {
                        setRow(read.body);
                        setFail('');
                        onRowRef.current(read.body);
                        if (!crBpLive(read.body.status)) return;
                    } else {
                        setFail(crDriftReadText(read, t));
                    }
                    timer = setTimeout(tick, CR_BP_POLL);
                };
                tick();
                return () => { gone = true; if (timer) clearTimeout(timer); };
            }, [dep.id]);
            const status = row ? row.status : 'queued';
            // before the first read (or a row without a step) a deploy stands at its first step: the
            // template build only when one is needed, else the clone, so a deploy from a template
            // never shows the template step, not even until the first answer comes
            const first = dep.build_needed ? 'template' : 'clone';
            const step = row && CR_BP_STEPS.includes(row.step) ? row.step : (row && row.status === 'completed' ? 'done' : first);
            const at = CR_BP_STEPS.indexOf(step);
            const steps = CR_BP_STEPS.filter(s => s !== 'template' || dep.build_needed || step === 'template');
            const pct = row && Number.isFinite(Number(row.progress)) ? Math.max(0, Math.min(100, Number(row.progress))) : 0;
            const log = row && typeof row.log === 'string' ? row.log.split('\n').filter(Boolean).slice(-30) : [];
            return { row, fail, status, step, at, steps, pct, log };
        }

        // What a deploy dialog holds (this one and the one of blueprints.js): where to, the reads a
        // picked cluster and node want, the checks, the deploy and then the deploy it started
        function crBpUseDeploy({ bp, clusters, clusterId, authFetch, t, onStarted }) {
            const tplSrc = crBpIsTpl(bp);
            const win = crBpIsWin(bp);
            const nics = Array.isArray(bp.nics) ? bp.nics.filter(Boolean) : [];
            const targets = (clusters || []).filter(c => c && (c.cluster_type ? c.cluster_type === 'proxmox' : true));
            const first = targets.find(c => c.id === clusterId) || targets[0] || null;
            const [form, setForm] = useState({ cluster_id: first ? first.id : '', node: '', storage: '', name: crBpVmName(bp.name), vmid: '',
                                               ip: '', gw: '', password: '', start: bp.start !== false, template_vmid: '' });
            const [vmidTyped, setVmidTyped] = useState(false);
            const [nodes, setNodes] = useState({ state: 'idle', rows: [], why: '' });
            const [stores, setStores] = useState({ state: 'idle', rows: [], why: '' });
            const [tpl, setTpl] = useState({ state: 'idle' });
            // the bridges of the picked node and the SDN VNets of the cluster, for the bridge check
            const [net, setNet] = useState({ state: 'idle', bridges: [] });
            const [vnets, setVnets] = useState({ state: 'idle', rows: [] });
            const [tried, setTried] = useState(false);
            const [busy, setBusy] = useState(false);
            const [server, setServer] = useState(null);
            const [dep, setDep] = useState(null);
            const [row, setRow] = useState(null);
            const seq = useRef({ c: 0, n: 0 });
            const set = (k, v) => { setForm(f => ({ ...f, [k]: v })); setServer(s => (s && s.field === k ? null : s)); };

            // a cluster picked: its online nodes, its SDN VNets and the next free VMID (the tenant's
            // range, the create dialog's read)
            useEffect(() => {
                const cid = form.cluster_id;
                setNodes({ state: cid ? 'loading' : 'idle', rows: [], why: '' });
                setStores({ state: 'idle', rows: [], why: '' });
                setTpl({ state: 'idle' });
                setNet({ state: 'idle', bridges: [] });
                setVnets({ state: cid && nics.length ? 'loading' : 'idle', rows: [] });
                setForm(f => ({ ...f, node: '', storage: '', template_vmid: '' }));
                if (!cid) return;
                const my = ++seq.current.c;
                const base = `${API_URL}/clusters/${encodeURIComponent(cid)}`;
                crDriftRead(authFetch, `${base}/nodes`).then(read => {
                    if (my !== seq.current.c) return;
                    if (read.state !== 'ok') { setNodes({ state: 'error', rows: [], why: crDriftReadText(read, t) }); return; }
                    const rows = crBpList(read.body).filter(n => n && (n.node || n.name) && (!n.status || n.status === 'online')).map(n => n.node || n.name).sort(crCompare);
                    setNodes({ state: 'ok', rows, why: '' });
                    if (rows.length) setForm(f => ({ ...f, node: rows[0] }));
                });
                if (!vmidTyped) {
                    crDriftRead(authFetch, `${base}/nextid`).then(read => {
                        if (my !== seq.current.c || read.state !== 'ok') return;
                        const v = Number(read.body.vmid);
                        if (Number.isInteger(v)) setForm(f => ({ ...f, vmid: String(v) }));
                    });
                }
                if (nics.length) {
                    crDriftRead(authFetch, `${base}/datacenter/sdn/vnets`).then(read => {
                        if (my !== seq.current.c) return;
                        setVnets(read.state === 'ok' ? { state: 'ok', rows: crBpList(read.body).map(v => v && v.vnet).filter(Boolean) } : { state: 'error', rows: [] });
                    });
                }
            }, [form.cluster_id]);

            // a node picked: its storages for disk images, its bridges, and the template a deploy
            // there would clone (or, for a template source, the templates it can clone)
            useEffect(() => {
                const { cluster_id: cid, node } = form;
                setStores({ state: node ? 'loading' : 'idle', rows: [], why: '' });
                setTpl({ state: node ? 'loading' : 'idle' });
                setNet({ state: node && nics.length ? 'loading' : 'idle', bridges: [] });
                if (!cid || !node) return;
                const my = ++seq.current.n;
                const base = `${API_URL}/clusters/${encodeURIComponent(cid)}`;
                const at = `${base}/nodes/${encodeURIComponent(node)}`;
                crDriftRead(authFetch, `${at}/storage`).then(read => {
                    if (my !== seq.current.n) return;
                    if (read.state !== 'ok') { setStores({ state: 'error', rows: [], why: crDriftReadText(read, t) }); return; }
                    const usable = crBpList(read.body).filter(s => s && s.enabled !== 0 && s.active !== 0
                        && String(s.content || '').split(',').includes('images'));
                    const names = (list) => [...new Set(list.map(s => s.storage || s.name).filter(Boolean))];
                    const rows = names(usable);
                    setStores({ state: 'ok', rows, shared: names(usable.filter(s => Number(s.shared) === 1 || s.shared === true)), why: '' });
                    setForm(f => ({ ...f, storage: rows.includes(f.storage) ? f.storage : (rows[0] || '') }));
                });
                crDriftRead(authFetch, `${base}/blueprints/${encodeURIComponent(bp.id)}/template?node=${encodeURIComponent(node)}`).then(read => {
                    if (my !== seq.current.n) return;
                    if (read.state !== 'ok') { setTpl({ state: 'error', why: crDriftReadText(read, t) }); return; }
                    setTpl({ state: 'ok', body: read.body });
                    if (!tplSrc) return;
                    // the picked template while a deploy here can clone it, else the one this cluster remembers
                    const list = Array.isArray(read.body.templates) ? read.body.templates : [];
                    const can = (v) => v != null && list.some(x => x && String(x.vmid) === String(v) && !crBpTplWhy(x, t));
                    setForm(f => ({ ...f, template_vmid: f.template_vmid !== '' && can(f.template_vmid) ? f.template_vmid
                        : can(read.body.mapped) ? String(read.body.mapped) : '' }));
                });
                if (nics.length) {
                    crDriftRead(authFetch, `${at}/network`).then(read => {
                        if (my !== seq.current.n) return;
                        setNet(read.state === 'ok' ? { state: 'ok', bridges: crBpBridges(read.body) } : { state: 'error', bridges: [] });
                    });
                }
            }, [form.cluster_id, form.node]);

            const tplRows = tplSrc && tpl.state === 'ok' && Array.isArray(tpl.body.templates) ? tpl.body.templates.filter(x => x && x.vmid != null) : [];
            const mapped = tplSrc && tpl.state === 'ok' && tpl.body.mapped != null ? String(tpl.body.mapped) : '';
            // PVE clones a template of another node into shared storage only
            const picked = tplSrc ? tplRows.find(x => String(x.vmid) === String(form.template_vmid)) : null;
            const away = picked && picked.node && picked.node !== form.node ? picked.node : '';
            const storeRows = away ? stores.rows.filter(s => (stores.shared || []).includes(s)) : stores.rows;
            useEffect(() => {
                if (stores.state !== 'ok' || storeRows.includes(form.storage)) return;
                setForm(f => ({ ...f, storage: storeRows[0] || '' }));
            }, [away, stores]);
            // the bridges of the blueprint the node does not have and the cluster has no VNet of
            const missing = net.state === 'ok' && vnets.state !== 'loading'
                ? [...new Set(nics.map(n => n.bridge).filter(b => b && !net.bridges.includes(b) && !vnets.rows.includes(b)))] : [];

            const errs = {};
            if (!form.cluster_id) errs.cluster_id = t('crBpErrPick');
            if (!form.node) errs.node = t('crBpErrPick');
            if (!form.storage) errs.storage = t('crBpErrPick');
            if (tplSrc && !form.template_vmid) errs.template_vmid = t('crBpErrTemplate');
            if (!CR_BP_VMNAME_RE.test(form.name.trim())) errs.name = t('crBpErrVmName');
            if (!crBpBlank(form.vmid) && !crBpIn(crBpInt(form.vmid), CR_BP_LIMITS.vmid)) errs.vmid = t('crBpErrVmid');
            if (bp.ip_mode === 'static') {
                if (!crBpIsCidr(form.ip)) errs.ip = t('crBpErrIp');
                if (!crBpBlank(form.gw) && !crBpIsIp(form.gw)) errs.gw = t('crBpErrGw');
            }
            if (win && !form.password) errs.password = t('crBpErrPassword');
            const err = (k) => (tried && errs[k]) || (server && server.field === k ? server.msg : '');
            const longName = win && !errs.name && form.name.trim().length > CR_BP_WIN_NAME;

            const go = async () => {
                setTried(true);
                setServer(null);
                if (Object.keys(errs).length) return;
                const body = { cluster_id: form.cluster_id, node: form.node, storage: form.storage, name: form.name.trim(), start: !!form.start };
                if (!crBpBlank(form.vmid)) body.vmid = crBpInt(form.vmid);
                if (tplSrc) body.template_vmid = crBpInt(form.template_vmid);
                if (bp.ip_mode === 'static') body.ipconfig0 = crBpIpconfig(form.ip, form.gw);
                if (form.password) body.cipassword = form.password;
                setBusy(true);
                const res = await crBpSend(authFetch, `${API_URL}/blueprints/${encodeURIComponent(bp.id)}/deploy`, 'POST', body);
                setBusy(false);
                if (res.ok && res.body && res.body.deployment_id) {
                    const warnings = Array.isArray(res.body.warnings) ? res.body.warnings.filter(w => typeof w === 'string' && w) : [];
                    const started = { id: res.body.deployment_id, vmid: res.body.vmid, name: res.body.name || body.name, cid: form.cluster_id,
                                      node: form.node, build_needed: !!res.body.build_needed, quota_warning: res.body.quota_warning || '', warnings, authFetch };
                    setDep(started);
                    setForm(f => ({ ...f, password: '' }));
                    onStarted(started);
                    return;
                }
                const field = res.body && typeof res.body.field === 'string' ? CR_BP_DEP_FIELDS[res.body.field] || '' : '';
                setServer({ field, msg: crBpSendText(res, t) });
            };

            const cl = targets.find(c => c.id === form.cluster_id);
            const done = row && row.status === 'completed';
            // the guest a finished deploy made, as the guest views of the task center take it
            const guest = () => (dep ? { vmid: Number(dep.vmid), node: (row && row.node) || dep.node, type: 'qemu', name: dep.name,
                                         status: form.start ? 'running' : 'stopped' } : null);
            const tplHint = () => {
                if (tpl.state === 'loading') return t('crNcReading');
                if (tpl.state === 'error') return crFill(t('crBpTplListFailed'), { reason: tpl.why });
                if (tpl.state !== 'ok') return '';
                if (!tplRows.length) return crFill(t('crBpTplNone'), { os: t(CR_BP_OS_WORD[win ? 'windows' : 'linux']) });
                if (form.template_vmid && form.template_vmid === mapped) return t('crBpTplMapped');
                return bp.can_edit ? t('crBpTplRemember') : '';
            };
            // the keys go into the VM as the one who saved the blueprint left them, whoever deploys it
            const keyNames = win ? [] : crBpKeyNames(bp.sshkeys);
            const access = keyNames.length ? crFill(t(bp.ciuser ? 'crBpAccess' : 'crBpAccessNoUser'),
                { keys: keyNames.join(', '), user: bp.ciuser || '', by: bp.created_by || '-' }) : '';
            const general = server && !server.field;
            return { tplSrc, win, nics, targets, form, set, setVmidTyped, nodes, stores, tpl, net, vnets, tried, busy, server, dep, row, setRow,
                     tplRows, mapped, away, storeRows, missing, errs, err, longName, go, tplHint, access, cl, done, guest, general };
        }
