        // ═══════════════════════════════════════════════
        // PegaProx — Cloud console skin (Preview)
        // Modern resource-first console: collapsible grouped nav, KPI dashboard,
        // data tables w/ bulk + per-row actions, full detail views with tabs.
        // self-contained: only React + global Icons + props passed from dashboard. -- LW
        // ═══════════════════════════════════════════════

        const CLOUD_PAGE_SIZE = 25;

        // small local formatters so we don't drag in anything global -- LW
        function cloudFmtBytes(b) {
            const n = Number(b);
            if (!n || n < 0 || !isFinite(n)) return '0 B';
            const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB', 'PiB'];
            let i = 0, v = n;
            while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
            return `${v.toFixed(v >= 100 || i === 0 ? 0 : 1)} ${units[i]}`;
        }

        function cloudBytesToGiB(b) {
            const n = Number(b);
            if (!n || n < 0 || !isFinite(n)) return 0;
            return n / (1024 * 1024 * 1024);
        }

        function cloudFmtUptime(sec) {
            const s = Number(sec);
            if (!s || s <= 0 || !isFinite(s)) return '—';
            const d = Math.floor(s / 86400);
            const h = Math.floor((s % 86400) / 3600);
            const m = Math.floor((s % 3600) / 60);
            const parts = [];
            if (d) parts.push(d + 'd');
            if (h) parts.push(h + 'h');
            if (m || (!d && !h)) parts.push(m + 'm');
            return parts.join(' ');
        }

        // clamp a 0..1 fraction to a 0..100 percent int
        function cloudPct(frac) {
            const f = Number(frac);
            if (!f || f < 0 || !isFinite(f)) return 0;
            return Math.min(100, Math.round(f * 100));
        }

        // a VM/CT row exposes either a server-computed *_percent (preferred) or raw values
        function cloudCpuPct(r) {
            if (r && r.cpu_percent != null && isFinite(r.cpu_percent)) return Math.min(100, Math.round(r.cpu_percent));
            return cloudPct(r && r.cpu);  // cpu is a 0..1 fraction
        }
        function cloudMemPct(r) {
            if (r && r.mem_percent != null && isFinite(r.mem_percent)) return Math.min(100, Math.round(r.mem_percent));
            const mx = Number(r && r.maxmem) || 0;
            return mx > 0 ? Math.round((Number(r.mem) || 0) / mx * 100) : 0;
        }

        function cloudRelTime(epoch) {
            const t = Number(epoch);
            if (!t || !isFinite(t)) return '—';
            const now = Date.now() / 1000;
            const d = Math.max(0, now - t);
            if (d < 60) return Math.floor(d) + 's ago';
            if (d < 3600) return Math.floor(d / 60) + 'm ago';
            if (d < 86400) return Math.floor(d / 3600) + 'h ago';
            return Math.floor(d / 86400) + 'd ago';
        }

        function cloudTagList(tags) {
            if (Array.isArray(tags)) return tags.filter(Boolean);
            if (typeof tags === 'string' && tags) return tags.split(/[;,\s]+/).filter(Boolean);
            return [];
        }


        // status -> filled-chip palette (text + tinted bg + border). rgba literals so the
        // tint reads right on both the dark and light cloud themes. -- MK
        // LW Nov 2026 - "Open in Proxmox" of Modern: the object in the PVE web UI of a node of its
        // cluster, by <node>.<suffix> when the cluster has a node FQDN suffix (#689)
        function cloudProxmoxHost(target) {
            const candidates = [target.node_ip, target.host, target.current_host, target.management_ip,
                target.ip_address, target.ip, target.hostname, target.node || target.name];
            const match = candidates.find(v => typeof v === 'string' && v.trim());
            return match ? match.trim() : null;
        }
        function cloudProxmoxUrl(target) {
            const t = target || {};
            const nodeName = t.kind === 'node' ? t.name : t.node;
            const suffix = (t.node_ui_suffix || '').trim().replace(/^\.+/, '');
            let host = suffix && nodeName ? `${nodeName}.${suffix}` : cloudProxmoxHost(t);
            if (!host) return null;
            // IPv6 needs brackets in a URL
            if (host.includes(':') && !host.startsWith('[')) host = `[${host}]`;
            if (t.kind === 'node') {
                if (!nodeName) return null;
                return `https://${host}:8006/#v1:0:=${encodeURIComponent(`node/${nodeName}`)}:4:::::::`;
            }
            if (t.vmid == null || t.vmid === '') return null;
            return `https://${host}:8006/#v1:0:=${encodeURIComponent(`${t.type === 'lxc' ? 'lxc' : 'qemu'}/${t.vmid}`)}:4:::::::`;
        }

        function cloudStatusMeta(status) {
            switch (status) {
                case 'running':   return { label: 'Running',   color: '#1bbf8a', bg: 'rgba(45,212,167,0.16)',  border: 'rgba(45,212,167,0.42)' };
                case 'stopped':   return { label: 'Stopped',   color: '#8aa4b8', bg: 'rgba(138,164,184,0.14)', border: 'rgba(138,164,184,0.30)' };
                case 'paused':    return { label: 'Paused',    color: '#e0a82e', bg: 'rgba(245,185,69,0.16)',  border: 'rgba(245,185,69,0.42)' };
                case 'suspended': return { label: 'Suspended', color: '#e0a82e', bg: 'rgba(245,185,69,0.16)',  border: 'rgba(245,185,69,0.42)' };
                default: {
                    const s = (status || 'unknown');
                    return { label: s.charAt(0).toUpperCase() + s.slice(1), color: '#2f9fe0', bg: 'rgba(56,189,248,0.14)', border: 'rgba(56,189,248,0.36)' };
                }
            }
        }

        // ── primitives ─────────────────────────────────────────────
        function CloudPill({ color, bg, border, dot, children }) {
            return (
                <span className="cloud-chip cloud-chip-status" style={{ color, background: bg, borderColor: border }}>
                    {dot && <span className="cloud-status-dot" style={{ background: color }} />}
                    {children}
                </span>
            );
        }

        function CloudStatusChip({ status }) {
            const m = cloudStatusMeta(status);
            return <CloudPill color={m.color} bg={m.bg} border={m.border} dot>{m.label}</CloudPill>;
        }

        function CloudConnChip({ connected, t }) {
            return connected
                ? <CloudPill color="#1bbf8a" bg="rgba(45,212,167,0.16)" border="rgba(45,212,167,0.42)" dot>{(t && t('cloud.online')) || 'Online'}</CloudPill>
                : <CloudPill color="#e0686c" bg="rgba(248,113,113,0.14)" border="rgba(248,113,113,0.36)" dot>{(t && t('cloud.offline')) || 'Offline'}</CloudPill>;
        }

        // inline meter used in table cells
        function CloudMiniMeter({ pct, color }) {
            const p = Math.min(100, Math.max(0, Number(pct) || 0));
            return (
                <div className="cloud-cell-meter">
                    <div className="cloud-meter"><div style={{ width: p + '%', background: color || 'var(--cloud-accent)' }} /></div>
                    <span className="cloud-cell-meter-num">{Math.round(p)}%</span>
                </div>
            );
        }

        // labelled horizontal usage bar (storage / node capacity)
        function CloudUsageBar({ pct, color, leftLabel, rightLabel }) {
            const p = Math.min(100, Math.max(0, Number(pct) || 0));
            const c = color || (p >= 90 ? 'var(--cloud-error)' : p >= 75 ? 'var(--cloud-warning)' : 'var(--cloud-accent)');
            return (
                <div className="cloud-usage">
                    <div className="cloud-usage-head">
                        <span>{leftLabel}</span>
                        <span className="cloud-usage-right">{rightLabel}</span>
                    </div>
                    <div className="cloud-meter cloud-meter-lg"><div style={{ width: p + '%', background: c }} /></div>
                </div>
            );
        }

        // colourful KPI tile for the dashboard
        function CloudKpiCard({ icon, value, label, accent, sub, onClick }) {
            const Ico = Icons[icon] || Icons.Box;
            return (
                <div
                    className={'cloud-kpi' + (onClick ? ' cloud-kpi-click' : '')}
                    style={{ '--kpi-accent': accent || 'var(--cloud-accent)' }}
                    onClick={onClick || undefined}
                    role={onClick ? 'button' : undefined}
                >
                    <div className="cloud-kpi-icon"><Ico /></div>
                    <div className="cloud-kpi-body">
                        <div className="cloud-kpi-value">{value}</div>
                        <div className="cloud-kpi-label">{label}</div>
                        {sub != null && <div className="cloud-kpi-sub">{sub}</div>}
                    </div>
                </div>
            );
        }

        // small icon button
        function CloudIconBtn({ icon, title, onClick, danger }) {
            const Ico = Icons[icon] || Icons.Box;
            return (
                <button type="button" className={'cloud-icon-btn' + (danger ? ' cloud-icon-btn-danger' : '')} title={title} onClick={onClick}>
                    <Ico />
                </button>
            );
        }

        // kebab dropdown — fixed-position so it never gets clipped by the table scroll. -- NS
        function CloudActionMenu({ items, label, triggerLabel, triggerNode }) {
            const [open, setOpen] = React.useState(false);
            const [pos, setPos] = React.useState({ top: 0, left: 0 });
            const btnRef = React.useRef(null);
            const menuRef = React.useRef(null);
            React.useEffect(() => {
                if (!open) return;
                const onDoc = (e) => {
                    if (menuRef.current && !menuRef.current.contains(e.target) &&
                        btnRef.current && !btnRef.current.contains(e.target)) setOpen(false);
                };
                // a short window scrolls the menu itself, which must not close it
                const onScroll = (e) => {
                    if (menuRef.current && e.target instanceof Node && menuRef.current.contains(e.target)) return;
                    setOpen(false);
                };
                document.addEventListener('mousedown', onDoc);
                window.addEventListener('scroll', onScroll, true);
                window.addEventListener('resize', onScroll);
                return () => {
                    document.removeEventListener('mousedown', onDoc);
                    window.removeEventListener('scroll', onScroll, true);
                    window.removeEventListener('resize', onScroll);
                };
            }, [open]);
            // the items are as tall as half a screen: the lower rows of a list open it upwards as far as needed
            React.useLayoutEffect(() => {
                if (!open || !menuRef.current) return;
                const room = window.innerHeight - menuRef.current.offsetHeight - 8;
                setPos(p => (p.top > room ? { ...p, top: Math.max(8, room) } : p));
            }, [open]);
            const toggle = (e) => {
                e.stopPropagation();
                if (!open && btnRef.current) {
                    const r = btnRef.current.getBoundingClientRect();
                    setPos({ top: r.bottom + 4, left: Math.max(8, r.right - 210) });
                }
                setOpen(o => !o);
            };
            // the menu is the last thing on the page now, Tab would jump past it from the button
            const onTriggerKey = (e) => {
                if (!open || e.key !== 'Tab' || e.shiftKey || !menuRef.current) return;
                const first = menuRef.current.querySelector('button:not(:disabled)');
                if (first) { e.preventDefault(); first.focus(); }
            };
            const onMenuKey = (e) => {
                if (e.key !== 'Tab') return;
                const btns = menuRef.current.querySelectorAll('button:not(:disabled)');
                if (e.target !== (e.shiftKey ? btns[0] : btns[btns.length - 1])) return;
                e.preventDefault();
                if (btnRef.current) btnRef.current.focus();
                if (!e.shiftKey) setOpen(false);
            };
            const visible = (items || []).filter(Boolean);
            return (
                <>
                    {triggerNode ? (
                        <button type="button" ref={btnRef} className="cloud-menu-trigger-plain" onClick={toggle} onKeyDown={onTriggerKey} title={label || 'Actions'}>
                            {triggerNode}
                        </button>
                    ) : triggerLabel ? (
                        <button type="button" ref={btnRef} className="cloud-btn" onClick={toggle} onKeyDown={onTriggerKey} title={label || 'Actions'}>
                            {triggerLabel} <Icons.ChevronDown />
                        </button>
                    ) : (
                        <button type="button" ref={btnRef} className="cloud-icon-btn" onClick={toggle} onKeyDown={onTriggerKey} title={label || 'Actions'}>
                            <Icons.MoreVertical />
                        </button>
                    )}
                    {/* JB Nov 2026 - on the body: a hovered .cloud-card has a transform, which turns the card into
                        what fixed means, and the overflow of the table card then cut this menu off */}
                    {open && ReactDOM.createPortal(
                        <div ref={menuRef} className="cloud-menu cloud-menu-fixed" style={{ top: pos.top, left: pos.left, maxHeight: 'calc(100vh - 16px)', overflowY: 'auto' }} onClick={(e) => e.stopPropagation()} onKeyDown={onMenuKey}>
                            {visible.map((it, i) => it.divider ? <div className="cloud-menu-sep" key={'s' + i} /> : (
                                <button
                                    type="button"
                                    key={i}
                                    className={'cloud-menu-item' + (it.danger ? ' cloud-menu-item-danger' : '')}
                                    disabled={it.disabled}
                                    title={it.title}
                                    onClick={() => { setOpen(false); it.onClick && it.onClick(); }}
                                >
                                    {it.icon && <span className="cloud-menu-icon">{React.createElement(Icons[it.icon] || Icons.Box)}</span>}
                                    <span>{it.label}</span>
                                </button>
                            ))}
                        </div>,
                        document.body
                    )}
                </>
            );
        }

        // search input used in list toolbars
        function CloudSearch({ value, onChange, placeholder }) {
            return (
                <div className="cloud-search">
                    <span className="cloud-search-icon"><Icons.Search /></span>
                    <input type="text" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder || 'Search…'} />
                    {value && <button type="button" className="cloud-search-clear" onClick={() => onChange('')} aria-label="Clear"><Icons.X /></button>}
                </div>
            );
        }

        // compact pager
        function CloudPager({ page, pageSize, total, onPage }) {
            const pages = Math.max(1, Math.ceil(total / pageSize));
            if (total <= pageSize) return null;
            const from = total === 0 ? 0 : page * pageSize + 1;
            const to = Math.min(total, (page + 1) * pageSize);
            return (
                <div className="cloud-pager">
                    <span className="cloud-pager-text">{from}–{to} of {total}</span>
                    <button type="button" className="cloud-icon-btn" disabled={page <= 0} onClick={() => onPage(page - 1)} title="Previous"><Icons.ChevronLeft /></button>
                    <button type="button" className="cloud-icon-btn" disabled={page >= pages - 1} onClick={() => onPage(page + 1)} title="Next"><Icons.ChevronRight /></button>
                </div>
            );
        }

        function CloudEmpty({ icon, title, text, action }) {
            const Ico = Icons[icon] || Icons.Box;
            return (
                <div className="cloud-empty-state">
                    <div className="cloud-empty-icon"><Ico /></div>
                    <div className="cloud-empty-title">{title}</div>
                    {text && <div className="cloud-empty-text">{text}</div>}
                    {action && <div className="cloud-empty-action">{action}</div>}
                </div>
            );
        }

        // redesign: the pages of the other layouts that bring no title of their own get the page header
        // of Cloud from the shell, as the pages of Cloud have it
        const CLOUD_SHELL_TITLED = new Set(['networks', 'storage', 'clustersettings', 'datacenter', 'ha', 'mappings',
            'alertrules', 'tags', 'affinity', 'hardening', 'clusterreport', 'apihealth']);

        function CloudPageHeader({ title, sub, children }) {
            return (
                <div className="cloud-page-header">
                    <div>
                        <h1 className="cloud-page-title">{title}</h1>
                        {sub != null && <div className="cloud-page-sub">{sub}</div>}
                    </div>
                    {children && <div className="cloud-page-header-actions">{children}</div>}
                </div>
            );
        }

        function CloudSectionTitle({ children, right }) {
            return (
                <div className="cloud-section-row">
                    <div className="cloud-section-title">{children}</div>
                    {right}
                </div>
            );
        }

        // simple horizontal bar chart (top consumers)
        function CloudBarChart({ rows, color, t }) {
            const max = Math.max(1, ...rows.map(r => Number(r.value) || 0));
            return (
                <div className="cloud-barchart">
                    {rows.length === 0 && <div className="cloud-empty">{t('cloud.noData') || 'No data.'}</div>}
                    {rows.map((r, i) => (
                        <div className="cloud-bar-row" key={i}>
                            <span className="cloud-bar-label" title={r.label}>{r.label}</span>
                            <div className="cloud-bar-track"><div className="cloud-bar-fill" style={{ width: ((Number(r.value) || 0) / max * 100) + '%', background: color || 'var(--cloud-accent)' }} /></div>
                            <span className="cloud-bar-val">{r.display != null ? r.display : r.value}</span>
                        </div>
                    ))}
                </div>
            );
        }

        // ── build VM/CT action menu items (shared by list kebab + detail bar) ──
        function cloudVmActionItems(r, act, t) {
            const running = r.status === 'running';
            const paused = r.status === 'paused' || r.status === 'suspended';
            const isCt = r.type === 'lxc';
            // a standby hands over metrics and config only (#625), the rest is not offered
            const has = (k) => !act.has || act.has(k);
            const power = has('vmAction');
            const items = [
                power && (!running && !paused) && { label: t('start') || 'Start', icon: 'Play', onClick: () => act.vmAction(r, 'start') },
                power && paused && { label: t('resume') || 'Resume', icon: 'PlayCircle', onClick: () => act.vmAction(r, 'resume') },
                power && running && { label: t('shutdown') || 'Shutdown', icon: 'Power', onClick: () => act.vmAction(r, 'shutdown') },
                power && running && { label: t('reboot') || 'Reboot', icon: 'RotateCw', onClick: () => act.vmAction(r, 'reboot') },
                power && (running && !isCt) && { label: t('suspend') || 'Suspend', icon: 'Pause', onClick: () => act.vmAction(r, 'suspend') },
                power && running && { label: t('stop') || 'Stop', icon: 'Square', onClick: () => act.vmAction(r, 'stop') },
                has('forceStop') && running && { label: t('forceStop') || 'Force stop', icon: 'StopCircle', danger: true, onClick: () => act.forceStop(r) },
                { divider: true },
                has('openConsole') && { label: t('console') || 'Console', icon: 'Monitor', onClick: () => act.openConsole(r) },
                // a standby never runs a console; this opens the guest's console on the active (#625)
                act.consoleOnActive && { label: t('pgHaOpenOnActive'), icon: 'ExternalLink', onClick: () => act.consoleOnActive(r) },
                has('openSpice') && (running && !isCt) && { label: t('spiceConsole') || 'SPICE', icon: 'ExternalLink', onClick: () => act.openSpice(r) },
                has('openLxcShell') && isCt && { label: t('shell') || 'Shell', icon: 'Terminal', onClick: () => act.openLxcShell(r) },
                has('snapshot') && { label: t('snapshots') || 'Snapshot', icon: 'Camera', onClick: () => act.snapshot(r) },
                { label: t('metrics') || 'Metrics', icon: 'BarChart', onClick: () => act.openMetrics(r) },
                act.proxmoxUrl && act.proxmoxUrl(r) && { label: t('openInProxmox'), icon: 'ExternalLink', onClick: () => window.open(act.proxmoxUrl(r), '_blank', 'noopener,noreferrer') },
                act.fav && act.fav.can && { label: act.fav.isVm(r) ? t('favRemove') : t('favAdd'), icon: 'Star', onClick: () => act.fav.vm(r) },
                { divider: true },
                { label: t('edit') || 'Edit / Hardware', icon: 'Cog', onClick: () => act.openConfig(r) },
                has('migrate') && { label: t('migrate') || 'Migrate', icon: 'Send', onClick: () => act.migrate(r) },
                has('crossMigrate') && act.multiCluster && { label: t('cloud.crossMigrate') || 'Migrate to cluster…', icon: 'Send', onClick: () => act.crossMigrate(r) },
                has('clone') && { label: t('clone') || 'Clone', icon: 'Copy', onClick: () => act.clone(r) },
                { divider: true },
                has('del') && { label: t('delete') || 'Delete', icon: 'Trash2', danger: true, onClick: () => act.del(r) },
            ].filter(Boolean);
            // no divider at either end, or two in a row, once entries are gone
            const out = [];
            for (const it of items) {
                if (it.divider && (!out.length || out[out.length - 1].divider)) continue;
                out.push(it);
            }
            while (out.length && out[out.length - 1].divider) out.pop();
            return out;
        }

        // ── side nav (collapsible, grouped) ────────────────────────
        // LW Nov 2026 (redesign) - nine sections instead of a flat list of every page: pages that
        // belong together (all guests and this cluster's, a store and its configuration, backups and
        // their servers, ...) are tabs of one entry, a section folds and stays folded, and any entry
        // can be pinned to the favorites at the top. Each tab keeps the id it had as an entry, so the
        // palette, the keys and old links still open it
        function CloudSideNav({ active, onSelect, isAdmin, canChanges, collapsed, onToggle, clusterCount = 0 }) {
            const { t } = useTranslation();
            const groups = cloudNavGroups(t, { isAdmin, canChanges, clusterCount });
            const prefs = useCloudNavPrefs();
            const here = cloudNavEntry(groups, active);
            const all = groups.flatMap(g => g.items);
            const pinned = prefs.pins.map(id => all.find(it => it.id === id)).filter(Boolean);
            const entry = (it, where) => {
                const Ico = Icons[it.icon] || Icons.Box;
                const isActive = !!here && here.id === it.id;
                const isPinned = prefs.pins.includes(it.id);
                return (
                    <div className="cloud-nav-row" key={where + ':' + it.id}>
                        <button
                            type="button"
                            className={'cloud-nav-item' + (isActive ? ' cloud-nav-item-active' : '')}
                            data-nav-entry={it.id}
                            onClick={() => onSelect(it.id)}
                            title={collapsed ? it.label : undefined}
                        >
                            <span className="cloud-nav-item-icon"><Ico /></span>
                            {!collapsed && <span className="cloud-nav-item-label">{it.label}</span>}
                        </button>
                        {!collapsed && (
                            <button type="button" className={'cloud-nav-pin' + (isPinned ? ' is-on' : '')} data-nav-pin={it.id}
                                title={isPinned ? t('favRemove') : t('favAdd')} aria-label={isPinned ? t('favRemove') : t('favAdd')}
                                aria-pressed={isPinned} onClick={() => prefs.togglePin(it.id)}>
                                <Icons.Star />
                            </button>
                        )}
                    </div>
                );
            };
            return (
                <nav className={'cloud-nav' + (collapsed ? ' cloud-nav-collapsed' : '')}>
                    <div className="cloud-nav-brand">
                        {/* Portal Proxmox UI app icon; falls back to the Cloud icon if the asset 404s. */}
                        <span className="cloud-nav-brand-mark">
                            <img
                                src={'/images/portal-logo.png'}
                                alt={PRODUCT_NAME}
                                onError={(e) => { e.target.style.display = 'none'; const s = e.target.nextSibling; if (s) s.style.display = 'inline-flex'; }}
                            />
                            <span className="cloud-nav-brand-fallback" style={{ display: 'none' }}><Icons.Cloud /></span>
                        </span>
                        {!collapsed && <span className="cloud-nav-brand-text" title={PRODUCT_NAME}>{PRODUCT_NAME}</span>}
                    </div>
                    <div className="cloud-nav-scroll">
                        {pinned.length > 0 && (
                            <div className="cloud-nav-group cloud-nav-pinned" data-nav-group="pinned">
                                {!collapsed && <div className="cloud-nav-group-label">{t('favoritesGroup')}</div>}
                                {pinned.map(it => entry(it, 'pin'))}
                            </div>
                        )}
                        {groups.map(group => {
                            // the section of the page on screen never folds away
                            const open = collapsed || !prefs.folded.includes(group.id) || group.items.some(it => here && it.id === here.id);
                            return (
                                <div className="cloud-nav-group" key={group.id} data-nav-group={group.id}>
                                    {!collapsed && (
                                        <button type="button" className="cloud-nav-group-label cloud-nav-group-toggle" aria-expanded={open}
                                            onClick={() => prefs.toggleGroup(group.id)}>
                                            <span>{group.label}</span>
                                            <span className={'cloud-nav-group-caret' + (open ? ' is-open' : '')}><Icons.ChevronRight /></span>
                                        </button>
                                    )}
                                    {open && group.items.map(it => entry(it, group.id))}
                                </div>
                            );
                        })}
                    </div>
                    <button type="button" className="cloud-nav-collapse" onClick={onToggle} title={collapsed ? 'Expand' : 'Collapse'}>
                        {collapsed ? <Icons.ChevronRight /> : <Icons.ChevronLeft />}
                    </button>
                    {/* the nav is the one piece of chrome on screen in every cloud view */}
                    {!collapsed && <LegalNotice style={{padding: '8px 6px'}} />}
                </nav>
            );
        }

        function cloudNavGroups(t, { isAdmin, canChanges, clusterCount = 0 }) {
            // `tabs`: the other pages of an entry; the entry itself is the first tab
            const groups = [
                { id: 'dashboard', label: t('cloudNavDashboard'), items: [
                    { id: 'overview', label: t('overview'), icon: 'Grid', tabs: [
                        // LW Nov 2026 - every cluster at once, or one group of them (Modern without a selected cluster)
                        { id: 'allclusters', label: t('cloudNavAllClusters'), icon: 'Layers' },
                    ] },
                ] },
                { id: 'compute', label: t('cloudNavCompute'), items: [
                    { id: 'vms', label: t('virtualMachines'), icon: 'Server', tabs: [
                        // LW Nov 2026 - every guest of every cluster in one table, as in Modern
                        { id: 'allguests', label: t('allGuestsTitle'), icon: 'List' },
                    ] },
                    { id: 'nodes', label: t('hosts'), icon: 'Cpu' },
                    // LW Nov 2026 (#1220) - the blueprints sit above the library there
                    { id: 'templates', label: t('bpNavTab'), icon: 'Copy' },
                    { id: 'pools', label: t('cloudNavResourcePools'), icon: 'Layers' },
                ] },
                { id: 'storage', label: t('storage'), items: [
                    { id: 'datastores', label: t('datastores'), icon: 'Database', tabs: [
                        { id: 'storage', label: t('cloudNavStorageConfig'), icon: 'HardDrive' },
                    ] },
                    { id: 'ceph', label: t('ceph'), icon: 'Database' },
                ] },
                { id: 'protection', label: t('cloudNavDataProtection'), items: [
                    { id: 'backups', label: t('backups'), icon: 'Archive', tabs: [
                        { id: 'pbs', label: t('backupServers'), icon: 'Server' },
                    ] },
                    { id: 'snapshots', label: t('cloudNavSnapshots'), icon: 'Camera', tabs: [
                        { id: 'snapshotpolicies', label: t('cloudNavSnapshotPolicies'), icon: 'Camera' },
                    ] },
                    { id: 'replication', label: t('replication'), icon: 'Copy', tabs: [
                        // LW #430 - every replication job of every cluster, with CSV and PDF export
                        { id: 'replicationoverview', label: t('cloudNavReplOverview'), icon: 'Activity' },
                    ] },
                ] },
                { id: 'network', label: t('network'), items: [
                    { id: 'networks', label: t('cloudNavNetworks'), icon: 'Network' },
                    { id: 'sdn', label: t('sdn'), icon: 'Globe', tabs: [
                        // #612 - the EVPN vNets that span clusters, once there are two
                        ...(clusterCount >= 2 ? [{ id: 'evpn', label: t('mcevpnTitle'), icon: 'Globe' }] : []),
                    ] },
                    { id: 'firewall', label: t('firewall'), icon: 'Lock' },
                    { id: 'topology', label: t('topologyView'), icon: 'Share2', tabs: [
                        // LW Nov 2026 - the hosts and guests of the cluster as a diagram (#142), as in Modern
                        { id: 'resourcemap', label: t('cloudNavResourceMap'), icon: 'Layers' },
                    ] },
                ] },
                { id: 'monitoring', label: t('cloudNavMonitoring'), items: [
                    { id: 'monitoring', label: t('cloudNavMonitoring'), icon: 'Activity' },
                    { id: 'alerts', label: t('alertChannels'), icon: 'Bell', tabs: [
                        // LW Nov 2026 - the rest of the automation tab of Modern
                        { id: 'alertrules', label: t('cloudNavAlertRules'), icon: 'AlertTriangle' },
                    ] },
                    // LW Nov 2026 - the cluster report of Modern: gauges, history, top guests, export
                    { id: 'clusterreport', label: t('reportSummary'), icon: 'BarChart', tabs: [
                        { id: 'apihealth', label: t('apiHealth'), icon: 'Activity' },
                    ] },
                    { id: 'cve', label: t('cveScanner'), icon: 'Shield' },
                ] },
                { id: 'activity', label: t('cloudNavActivity'), items: [
                    { id: 'tasks', label: t('tasks'), icon: 'ClipboardList' },
                    // LW Oct 2026 - the flight recorder of the selected cluster
                    { id: 'timeline', label: t('tlTab'), icon: 'Clock' },
                    // NS Oct 2026 - change plans of the selected cluster, for whoever may see them
                    ...(canChanges ? [{ id: 'changes', label: t('chgTab'), icon: 'ClipboardList' }] : []),
                ] },
                { id: 'automation', label: t('automation'), items: [
                    { id: 'schedules', label: t('schedules'), icon: 'Clock' },
                    { id: 'scripts', label: t('cloudNavScripts'), icon: 'Terminal' },
                    { id: 'tags', label: t('tagsLabels'), icon: 'Tag' },
                    { id: 'affinity', label: t('affinityRules'), icon: 'Link' },
                    { id: 'hardening', label: t('hardenNode'), icon: 'Shield' },
                ] },
                { id: 'infrastructure', label: t('cloudNavInfrastructure'), items: [
                    { id: 'clusters', label: t('cloudNavClusters'), icon: 'Cloud', tabs: [
                        { id: 'clustersettings', label: t('clusterSettings'), icon: 'Scale' },
                        // LW Nov 2026 - the datacenter of Modern, whole: options, storage, SDN, backup jobs,
                        // replication, HA, CPU compatibility, firewall, subscriptions, Ceph, metric servers
                        { id: 'datacenter', label: t('datacenter'), icon: 'Building' },
                    ] },
                    { id: 'ha', label: t('cloudNavHa'), icon: 'Shield' },
                    { id: 'updates', label: t('updateManager'), icon: 'Download' },
                    // LW Oct 2026 - directory, PCI and USB mappings of the selected cluster
                    { id: 'mappings', label: t('rmTitle'), icon: 'Link' },
                    // LW Nov 2026 - where the clusters are, as the world map of Modern
                    { id: 'worldmap', label: t('worldMap'), icon: 'Globe' },
                ] },
            ];
            if (isAdmin) {
                groups.push({ id: 'system', label: t('cloudNavSystem'), items: [
                    { id: 'users', label: t('users'), icon: 'Users' },
                    { id: 'compliance', label: t('compliance'), icon: 'Shield' },
                    { id: 'siem', label: 'SIEM', icon: 'AlertTriangle' },
                    { id: 'settings', label: t('settings'), icon: 'Settings' },
                ] });
            }
            return groups;
        }

        // the entry of the menu a page belongs to: itself, or the entry it is a tab of
        // every page of the menu, a tab too, with the group it is under: [id, label, icon, group] for the palette.
        // Settings is an action of the palette already.
        function cloudNavPages(groups) {
            const out = [];
            groups.forEach(g => g.items.forEach(e => [e, ...(e.tabs || [])].forEach(p => {
                if (p.id !== 'settings') out.push([p.id, p.label, p.icon, g.label]);
            })));
            return out;
        }

        function cloudNavEntry(groups, section) {
            for (const g of groups) {
                for (const it of g.items) {
                    if (it.id === section || (it.tabs || []).some(x => x.id === section)) return it;
                }
            }
            return null;
        }

        // what a viewer folded and pinned, kept in this browser only
        function useCloudNavPrefs() {
            const read = (key) => { try { const v = JSON.parse(localStorage.getItem(key) || '[]'); return Array.isArray(v) ? v.filter(x => typeof x === 'string') : []; } catch (_) { return []; } };
            const [folded, setFolded] = React.useState(() => read('pegaprox-cloud-nav-folded'));
            const [pins, setPins] = React.useState(() => read('pegaprox-cloud-nav-pins'));
            const keep = (key, set) => (next) => { set(next); try { localStorage.setItem(key, JSON.stringify(next)); } catch (_) {} };
            const saveFolded = keep('pegaprox-cloud-nav-folded', setFolded);
            const savePins = keep('pegaprox-cloud-nav-pins', setPins);
            return {
                folded, pins,
                toggleGroup: (id) => saveFolded(folded.includes(id) ? folded.filter(x => x !== id) : [...folded, id]),
                togglePin: (id) => savePins(pins.includes(id) ? pins.filter(x => x !== id) : [...pins, id]),
            };
        }

        // the tabs of an entry that holds more than one page, above the page
        function CloudSectionTabs({ entry, active, onSelect }) {
            if (!entry || !entry.tabs || !entry.tabs.length) return null;
            const tabs = [{ id: entry.id, label: entry.label }, ...entry.tabs];
            return (
                <div className="cloud-subtabs" role="tablist" data-nav-tabs={entry.id}>
                    {tabs.map(x => (
                        <button type="button" role="tab" key={x.id} aria-selected={x.id === active}
                            className={'cloud-subtab' + (x.id === active ? ' cloud-subtab-active' : '')}
                            data-nav-tab={x.id} onClick={() => onSelect(x.id)}>{x.label}</button>
                    ))}
                </div>
            );
        }

        // ── top bar (masthead) ─────────────────────────────────────
        function CloudTopbar({ crumbs, clusters, selectedCluster, setSelectedCluster, theme, onToggleTheme, onRefresh, onOpenSettings, onOpenProfile, onOpenApiReference, onLogout, isAdmin, currentUser, taskBar, onOpenSearch, t }) {
            const safe = Array.isArray(clusters) ? clusters : [];
            const selId = selectedCluster && (selectedCluster.id != null ? selectedCluster.id : selectedCluster.name);
            const onChange = (e) => {
                const val = e.target.value;
                const match = safe.find(c => String(c && (c.id != null ? c.id : c.name)) === String(val));
                if (match && typeof setSelectedCluster === 'function') setSelectedCluster(match);
            };
            const uname = (currentUser && (currentUser.username || currentUser.name)) || 'User';
            const initial = (uname[0] || 'U').toUpperCase();
            // redesign: what is set once in a while (language, theme, settings, a forced reload) sits in the
            // profile menu; the bar keeps search, the cluster and the task bar. A pinned language offers no pick.
            const { language, changeLanguage, languageLocked } = useTranslation();
            const langItems = languageLocked ? [] : languageChoices(t).map(l => ({
                label: l.title, title: l.title, icon: l.code === language ? 'Check' : 'Globe',
                onClick: () => { if (l.code !== language) changeLanguage(l.code); },
            }));
            const themeLabel = theme === 'light' ? t('cloudThemeDark') : t('cloudThemeLight');
            const userMenu = [
                { label: t('cloud.profile') || 'Profile & preferences', icon: 'User', onClick: () => onOpenProfile && onOpenProfile() },
                isAdmin && { label: t('cloud.settings'), title: t('cloud.settings'), icon: 'Settings', onClick: () => onOpenSettings && onOpenSettings() },
                (typeof onOpenApiReference === 'function') && { label: t('apiRefTitle'), icon: 'Book', onClick: onOpenApiReference },
                { divider: true },
                ...langItems,
                { label: themeLabel, title: themeLabel, icon: theme === 'light' ? 'Moon' : 'Sun', onClick: onToggleTheme },
                { label: t('cloud.refresh'), title: t('cloud.refresh'), icon: 'RefreshCw', onClick: onRefresh },
                { divider: true },
                (typeof onLogout === 'function') && { label: t('logout') || 'Sign out', icon: 'LogOut', danger: true, onClick: onLogout },
            ].filter(Boolean);

            return (
                <div className="cloud-topbar">
                    <div className="cloud-breadcrumb">
                        {(crumbs || []).map((c, i) => (
                            <React.Fragment key={i}>
                                {i > 0 && <span className="cloud-breadcrumb-sep"><Icons.ChevronRight /></span>}
                                <span className={i === crumbs.length - 1 ? 'cloud-breadcrumb-leaf' : 'cloud-breadcrumb-root'}>{c}</span>
                            </React.Fragment>
                        ))}
                    </div>
                    <div className="cloud-topbar-actions">
                        {/* LW Nov 2026 - the search field of Modern's header: it opens the command palette */}
                        {onOpenSearch && (
                            <button type="button" className="cloud-search-btn" onClick={onOpenSearch} data-cloud-open-search title={t('searchAllClusters')}>
                                <Icons.Search />
                                <span className="cloud-search-btn-text">{t('search')}</span>
                                <kbd className="cloud-search-btn-kbd">Ctrl K</kbd>
                            </button>
                        )}
                        {safe.length > 0 && (
                            <div className="cloud-cluster-pick">
                                <Icons.Cloud />
                                <select className="cloud-cluster-select" value={selId != null ? String(selId) : ''} onChange={onChange}>
                                    {safe.map(c => {
                                        const cid = c && (c.id != null ? c.id : c.name);
                                        // LW Nov 2026 - another site's cluster (linked mode) says where it is led
                                        return <option key={String(cid)} value={String(cid)}>{(c && (c.display_name || c.name)) || 'cluster'}</option>;
                                    })}
                                </select>
                            </div>
                        )}
                        {/* a closed task bar comes back from here, with what is running */}
                        {taskBar && !taskBar.shown && (
                            <button type="button" className="cloud-icon-btn cloud-taskbar-btn" title={t('cloudShowTaskBar')} onClick={taskBar.show} data-cloud-show-taskbar>
                                <Icons.Layers />
                                {taskBar.running > 0 && <span className="cloud-taskbar-count">{taskBar.running}</span>}
                            </button>
                        )}
                        <CloudActionMenu
                            items={userMenu}
                            label={uname}
                            triggerNode={
                                <span className="cloud-user-btn">
                                    <span className="cloud-user-avatar">{initial}</span>
                                    <span className="cloud-user-name">{uname}</span>
                                    <Icons.ChevronDown />
                                </span>
                            }
                        />
                    </div>
                </div>
            );
        }

        // ── overview / dashboard ───────────────────────────────────
        // the outcome of a task: /cluster/tasks puts 'running', 'OK', 'WARNINGS: n' or the error in status;
        // the task list of a node has status 'stopped' and the outcome in exitstatus
        function cloudTaskOutcome(tk) {
            if (!tk) return 'error';
            if (tk.status === 'running') return 'running';
            const s = String(tk.exitstatus || tk.status || '');
            if (s === 'OK') return 'ok';
            return /^WARNINGS/.test(s) ? 'warn' : 'error';
        }

        // redesign: what needs a look first, from what the page has already: hosts offline, in
        // maintenance or full, failed tasks of the last day, clusters not connected, no quorum,
        // degraded hardware. Each item goes to the page that shows it. Errors come first.
        function cloudAttention({ clusters, metrics, dcStatus, tasks, now, t }) {
            const say = (key, n) => String(t(key)).replace('{count}', n);
            const map = (metrics && typeof metrics === 'object') ? metrics : {};
            const nodes = Object.keys(map).filter(k => map[k] && typeof map[k] === 'object' && k !== 'error' && k !== 'offline').map(k => map[k]);
            const offline = nodes.filter(m => m.status === 'offline' || m.offline === true).length;
            const maint = nodes.filter(m => m.maintenance_mode).length;
            const full = nodes.filter(m => m.status !== 'offline' && (Number(m.cpu_percent) >= 90 || Number(m.mem_percent) >= 90)).length;
            const away = (Array.isArray(clusters) ? clusters : []).filter(c => c && c.enabled !== false && !c.connected).length;
            const cl = dcStatus && dcStatus.cluster;
            const noQuorum = !!(cl && cl.standalone === false && cl.quorate === false);
            const hw = Number(dcStatus && dcStatus.hardware && dcStatus.hardware.degraded) || 0;
            const since = (now || Date.now() / 1000) - 86400;
            // a task that ended with an error message; OK, running and WARNINGS are no failure
            const failed = (Array.isArray(tasks) ? tasks : []).filter(tk => tk && (tk.status || tk.exitstatus)
                && cloudTaskOutcome(tk) === 'error' && (Number(tk.starttime) || 0) >= since).length;
            return [
                noQuorum && { id: 'quorum', level: 'error', icon: 'AlertTriangle', text: t('cloudAttnNoQuorum'), nav: 'ha' },
                away > 0 && { id: 'clusters', level: 'error', icon: 'Cloud', text: say('cloudAttnClustersAway', away), nav: 'clusters' },
                offline > 0 && { id: 'offline', level: 'error', icon: 'Server', text: say('cloudAttnHostsOffline', offline), nav: 'nodes' },
                failed > 0 && { id: 'tasks', level: 'warn', icon: 'XCircle', text: say('cloudAttnTasksFailed', failed), nav: 'tasks' },
                full > 0 && { id: 'full', level: 'warn', icon: 'Activity', text: say('cloudAttnHostsFull', full), nav: 'nodes' },
                hw > 0 && { id: 'hardware', level: 'warn', icon: 'Cpu', text: say('cloudAttnHardware', hw), nav: 'nodes' },
                maint > 0 && { id: 'maintenance', level: 'info', icon: 'Wrench', text: say('cloudAttnMaintenance', maint), nav: 'nodes' },
            ].filter(Boolean);
        }

        // redesign: CPU and memory of the cluster over the last day, two lines on one chart, from the
        // samples PegaProx stores every 5 minutes (reports/summary?period=day). A pointer shows the values.
        function CloudCapacityChart({ data, t }) {
            const [hover, setHover] = React.useState(null);
            const stamps = Array.isArray(data && data.timestamps) ? data.timestamps : [];
            const pick = (k) => (data && data[k] && Array.isArray(data[k].samples) ? data[k].samples : []);
            const series = [
                { key: 'cpu', label: t('cloud.colCpu') || 'CPU', color: 'var(--cloud-accent)', values: pick('cpu') },
                { key: 'memory', label: t('cloud.ram') || 'Memory', color: '#a855f7', values: pick('memory') },
            ];
            const n = Math.max(0, ...series.map(s => s.values.length));
            if (n < 2) return <div className="cloud-capacity-empty" data-overview-chart-empty>{t('cloudCapacityNoHistory')}</div>;
            const W = 600, H = 120;
            // a series with fewer samples lines up with the newest end
            const xAt = (i, len) => (i + (n - len)) / (n - 1) * W;
            const yAt = (v) => H - Math.min(100, Math.max(0, Number(v) || 0)) / 100 * H;
            const line = (vals) => vals.map((v, i) => `${i ? 'L' : 'M'}${xAt(i, vals.length).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ');
            const stampAt = (i) => stamps.length ? stamps[Math.min(stamps.length - 1, Math.max(0, i - (n - stamps.length)))] : null;
            const hhmm = (s) => { const d = s ? new Date(s) : null; return d && !isNaN(d) ? d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false }) : ''; };
            const valueAt = (s, i) => { const k = i - (n - s.values.length); return k >= 0 && k < s.values.length ? s.values[k] : null; };
            const onMove = (e) => {
                const box = e.currentTarget.getBoundingClientRect();
                if (!box.width) return;
                setHover(Math.round(Math.min(1, Math.max(0, (e.clientX - box.left) / box.width)) * (n - 1)));
            };
            return (
                <div className="cloud-capacity-chart" data-overview-chart>
                    <div className="cloud-capacity-legend">
                        {series.map(s => (
                            <span key={s.key}><i style={{ background: s.color }} />{s.label}
                                <b>{(hover != null ? valueAt(s, hover) : s.values[s.values.length - 1]) != null ? Math.round(hover != null ? valueAt(s, hover) : s.values[s.values.length - 1]) + '%' : '—'}</b></span>
                        ))}
                        <span className="cloud-capacity-when">{hover != null ? hhmm(stampAt(hover)) : t('cloudCapacityLastDay')}</span>
                    </div>
                    <div className="cloud-capacity-plot">
                        <div className="cloud-capacity-axis"><span>100%</span><span>50%</span><span>0%</span></div>
                        <div className="cloud-capacity-svgwrap" onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
                            <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={t('cloudCapacityLastDay')}>
                                {[0, 0.5, 1].map(f => <line key={f} x1="0" x2={W} y1={H * f} y2={H * f} className="cloud-capacity-grid" vectorEffect="non-scaling-stroke" />)}
                                {series.map(s => s.values.length > 1 && <path key={s.key} d={line(s.values)} fill="none" stroke={s.color} strokeWidth="1.6" vectorEffect="non-scaling-stroke" />)}
                                {hover != null && <line x1={xAt(hover, n)} x2={xAt(hover, n)} y1="0" y2={H} className="cloud-capacity-cursor" vectorEffect="non-scaling-stroke" />}
                            </svg>
                            <div className="cloud-capacity-times"><span>{hhmm(stampAt(0))}</span><span>{hhmm(stampAt(Math.floor((n - 1) / 2)))}</span><span>{hhmm(stampAt(n - 1))}</span></div>
                        </div>
                    </div>
                </div>
            );
        }

        // redesign: the overview reads top down: what needs a look, the totals, the capacity of the
        // cluster with its last day, then the top consumers and what happened. One accent, no gradients.
        function CloudDashboard({ clusters, resources, metrics, dcStatus, tasks, onNav, extras, favorites, loadCapacity, t }) {
            const safeClusters = Array.isArray(clusters) ? clusters : [];
            const safeRes = Array.isArray(resources) ? resources : [];
            const vms = safeRes.filter(r => r && r.type === 'qemu');
            const running = safeRes.filter(r => r && r.status === 'running');
            const connected = safeClusters.filter(c => c && c.connected).length;
            const nodeMap = (metrics && typeof metrics === 'object') ? metrics : {};
            const nodeNames = Object.keys(nodeMap);

            // the stored last day of the cluster, read again every 5 minutes as it is written
            const [history, setHistory] = React.useState(null);
            React.useEffect(() => {
                let gone = false;
                setHistory(null);
                if (!loadCapacity) return undefined;
                // a read that fails (no permission, the cluster away) leaves the chart out; the last good one stays
                const read = () => Promise.resolve(loadCapacity()).then(d => { if (!gone) setHistory(h => d || (h && !h.failed ? h : { failed: true })); })
                    .catch(() => { if (!gone) setHistory(h => (h && !h.failed ? h : { failed: true })); });
                read();
                const timer = setInterval(read, 300000);
                return () => { gone = true; clearInterval(timer); };
            }, [loadCapacity]);

            // aggregates
            const vcpu = safeRes.reduce((a, r) => a + (Number(r && r.maxcpu) || 0), 0);
            const ramAllocB = safeRes.reduce((a, r) => a + (Number(r && r.maxmem) || 0), 0);

            // node-level utilisation (avg across nodes), where the datacenter status has none
            let cpuAvg = 0, memAvg = 0, n = 0;
            nodeNames.forEach(k => {
                const m = nodeMap[k]; if (!m || typeof m !== 'object') return;
                cpuAvg += Number(m.cpu_percent) || 0;
                memAvg += Number(m.mem_percent) || 0;
                n++;
            });
            if (n) { cpuAvg /= n; memAvg /= n; }
            const res = (dcStatus && dcStatus.resources) || {};
            const capacity = [
                { key: 'cpu', label: t('cloud.colCpu') || 'CPU', pct: res.cpu ? res.cpu.percent : cpuAvg,
                  right: res.cpu && res.cpu.total ? `${Math.round(res.cpu.percent || 0)}% · ${res.cpu.total} ${t('cloudCapacityCores')}` : `${Math.round(cpuAvg)}%` },
                { key: 'memory', label: t('cloud.ram') || 'Memory', pct: res.memory ? res.memory.percent : memAvg,
                  right: res.memory && res.memory.total ? `${cloudFmtBytes(res.memory.used)} / ${cloudFmtBytes(res.memory.total)}` : `${Math.round(memAvg)}%` },
                res.storage && res.storage.total ? { key: 'storage', label: t('cloud.storage') || 'Storage', pct: res.storage.percent,
                  right: `${cloudFmtBytes(res.storage.used)} / ${cloudFmtBytes(res.storage.total)}` } : null,
            ].filter(Boolean);

            // top RAM consumers among running guests
            const topMem = running
                .map(r => ({ label: r.name || ('guest-' + r.vmid), value: Number(r.mem) || 0 }))
                .sort((a, b) => b.value - a.value).slice(0, 6)
                .map(r => ({ ...r, display: cloudFmtBytes(r.value) }));

            const recentTasks = (Array.isArray(tasks) ? tasks : []).slice(0, 6);
            const attention = cloudAttention({ clusters: safeClusters, metrics: nodeMap, dcStatus, tasks, t });

            const kpis = [
                { icon: 'Server', value: vms.length, label: t('cloud.vms') || 'Virtual Machines', sub: `${vms.filter(v => v.status === 'running').length} ${t('cloud.runningUnit') || 'running'}`, nav: 'vms' },
                { icon: 'Cpu', value: nodeNames.length, label: t('cloud.hosts') || 'Hosts', sub: `${connected}/${safeClusters.length} ${t('cloud.clustersUnit') || 'clusters'}`, nav: 'nodes' },
                { icon: 'Cpu', value: vcpu, label: t('cloud.vcpuAllocated') || 'vCPU allocated', sub: `${t('cloud.avgCpu') || 'Avg CPU'} ${Math.round(cpuAvg)}%`, nav: null },
                { icon: 'MemoryStick', value: cloudBytesToGiB(ramAllocB).toFixed(1) + ' GiB', label: t('cloud.ramAllocated') || 'RAM allocated', sub: `${t('cloud.avgRam') || 'Avg RAM'} ${Math.round(memAvg)}%`, nav: null },
            ];

            return (
                <div className="cloud-body">
                    <CloudPageHeader
                        title={t('cloud.overview') || 'Overview'}
                        sub={`${connected} / ${safeClusters.length} ${t('cloud.clustersConnected') || 'clusters connected'} · ${safeRes.length} ${t('cloud.guestsUnit') || 'guests'}`}
                    />
                    <div className={'cloud-attention' + (attention.length ? '' : ' is-calm')} data-overview-attention={attention.length}>
                        {attention.length === 0 ? (
                            <span className="cloud-attention-calm"><Icons.CheckCircle /> {t('cloudAttnNone')}</span>
                        ) : (
                            <>
                                <span className="cloud-attention-title">{t('cloudAttnTitle')}</span>
                                {attention.map(a => {
                                    const Ico = Icons[a.icon] || Icons.AlertTriangle;
                                    return (
                                        <button type="button" key={a.id} className={'cloud-attention-item is-' + a.level} data-attention={a.id} onClick={() => onNav(a.nav)}>
                                            <Ico /> <span>{a.text}</span> <Icons.ChevronRight />
                                        </button>
                                    );
                                })}
                            </>
                        )}
                    </div>

                    <div className="cloud-kpi-grid">
                        {kpis.map((k, i) => (
                            <CloudKpiCard key={i} icon={k.icon} value={k.value} label={k.label} sub={k.sub}
                                onClick={k.nav ? () => onNav(k.nav) : undefined} />
                        ))}
                    </div>

                    {favorites && favorites.rows.length > 0 && <CloudFavorites {...favorites} t={t} />}

                    <div className="cloud-dash-grid">
                        <div className="cloud-card cloud-util-card" data-overview-capacity>
                            <CloudSectionTitle>{t('cloudCapacity')}</CloudSectionTitle>
                            <div className="cloud-capacity-bars">
                                {capacity.map(c => <CloudUsageBar key={c.key} pct={c.pct} leftLabel={c.label} rightLabel={c.right} />)}
                            </div>
                            {loadCapacity && (!history ? <div className="cloud-capacity-empty">{t('loading')}</div> : history.failed ? null : <CloudCapacityChart data={history} t={t} />)}
                        </div>

                        <div className="cloud-dash-col">
                            <div className="cloud-card">
                                <CloudSectionTitle>{t('cloud.topMem') || 'Top memory consumers'}</CloudSectionTitle>
                                <CloudBarChart rows={topMem} t={t} />
                            </div>

                            <div className="cloud-card">
                                <CloudSectionTitle right={<button type="button" className="cloud-link-btn" onClick={() => onNav('tasks')}>{t('cloud.viewAll') || 'View all'}</button>}>
                                    {t('cloud.recentTasks') || 'Recent activity'}
                                </CloudSectionTitle>
                                {recentTasks.length === 0 ? (
                                    <div className="cloud-empty">{t('cloud.noRecentTasks') || 'No recent tasks.'}</div>
                                ) : (
                                    <div className="cloud-tasklist">
                                        {recentTasks.map((tk, i) => (
                                            <div className="cloud-task-row" key={tk.upid || i}>
                                                <span className={'cloud-task-dot is-' + ({ running: 'run', ok: 'ok', warn: 'warn', error: 'err' })[cloudTaskOutcome(tk)]} />
                                                <span className="cloud-task-type" title={tk.type || undefined}>{taskTypeLabel(tk.type, t)}</span>
                                                <span className="cloud-task-target">{tk.id || ''}</span>
                                                <span className="cloud-task-node">{tk.node || ''}</span>
                                                <span className="cloud-task-time">{cloudRelTime(tk.starttime)}</span>
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>
                        </div>
                    </div>
                    {extras && <div className="cloud-mounted" data-cloud-overview-extras>{extras}</div>}
                </div>
            );
        }

        // LW Nov 2026 - the favorites group of Modern's sidebar as a card of the overview: the
        // starred clusters, hosts and guests open where the palette leads, the star unstars
        function CloudFavorites({ rows, open, unstar, can, t }) {
            const kindIcon = (row) => row.kind === 'cluster' ? <Icons.Cloud /> : row.kind === 'node' ? <Icons.Cpu /> : <Icons.Server />;
            const onKey = (row) => (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(row); } };
            return (
                <div className="cloud-card" data-cloud-favorites>
                    <CloudSectionTitle right={<span className="cloud-count-chip">{rows.length}</span>}>
                        <span className="cloud-fav-title"><span className="cloud-fav-mark"><Icons.Star /></span>{t('favoritesGroup')}</span>
                    </CloudSectionTitle>
                    <div className="cloud-tasklist">
                        {rows.map(row => (
                            <div key={row.key} className="cloud-task-row cloud-fav-row" role="button" tabIndex={0} data-fav-row={row.key}
                                onClick={() => open(row)} onKeyDown={onKey(row)}>
                                <span className="cloud-fav-kind">{kindIcon(row)}</span>
                                <span className="cloud-fav-label">{row.label}</span>
                                {row.running != null && <span className={'cloud-task-dot ' + (row.running ? 'is-ok' : 'is-off')} />}
                                {row.sub && <span className="cloud-task-node">{row.sub}</span>}
                                {can && (
                                    <button type="button" className="cloud-icon-btn cloud-fav-btn is-on" title={t('favRemove')} data-unstar={row.key}
                                        onClick={(e) => { e.stopPropagation(); unstar(row); }}><Icons.Star /></button>
                                )}
                            </div>
                        ))}
                    </div>
                </div>
            );
        }

        // ── instances list (VMs / Containers) ──────────────────────
        // LW Nov 2026 - the optional columns of Modern's guest table, in this order. Both come from
        // what the list already carries, no call per guest: the agent from the server's agent
        // sweep, the throughput from PVE's read/write counters
        const CLOUD_LIST_EXTRA_COLS = ['agent', 'diskio'];

        // the counters are bytes since the guest started, and uptime comes from the same
        // pvestatd sample, so two samples give bytes per second whatever the refresh rhythm
        function cloudIoSample(prev, r) {
            const up = Number(r.uptime), rd = Number(r.diskread), wr = Number(r.diskwrite);
            if (!(up > 0) || !isFinite(rd) || !isFinite(wr)) return null;
            const fresh = { up, rd, wr, read: null, write: null };
            if (!prev) return fresh;
            if (up === prev.up) return prev;
            // a read that arrives late is a little older, a restart starts over
            if (up < prev.up) return prev.up - up <= 30 ? prev : fresh;
            if (rd < prev.rd || wr < prev.wr) return fresh;
            const dt = up - prev.up;
            return { up, rd, wr, read: (rd - prev.rd) / dt, write: (wr - prev.wr) / dt };
        }

        function cloudIoRate(bps) {
            if (bps < 1024) return `${Math.round(bps)} B/s`;
            const units = ['KB/s', 'MB/s', 'GB/s'];
            let v = bps, i = -1;
            do { v /= 1024; i++; } while (v >= 1024 && i < units.length - 1);
            return `${v.toFixed(v < 10 ? 1 : 0)} ${units[i]}`;
        }

        // the extra columns: picked per user in this browser, with the disk rates from two samples
        function useCloudListColumns(userName, clusterId, rows) {
            const key = `pegaprox-vmcols-${userName || '_'}`;
            const [cols, setCols] = React.useState(() => {
                try {
                    const v = JSON.parse(localStorage.getItem(key) || '[]');
                    return Array.isArray(v) ? CLOUD_LIST_EXTRA_COLS.filter(k => v.includes(k)) : [];
                } catch (e) { return []; }
            });
            const toggle = (k) => {
                const next = CLOUD_LIST_EXTRA_COLS.filter(c => (c === k) !== cols.includes(c));
                setCols(next);
                try { localStorage.setItem(key, JSON.stringify(next)); } catch (e) {}
            };
            const showIo = cols.includes('diskio');
            const ioRef = React.useRef(new Map());
            const fedRef = React.useRef(null);
            const [tick, setTick] = React.useState(0);
            // true when a rate moved; a frame with the same pvestatd sample changes nothing
            const feed = (list) => {
                const seen = ioRef.current, next = new Map();
                let moved = false;
                list.forEach(r => {
                    if (!r || r.status !== 'running') return;
                    const prev = seen.get(`${clusterId}:${r.vmid}`);
                    const smp = cloudIoSample(prev, r);
                    if (smp) next.set(`${clusterId}:${r.vmid}`, smp);
                    if (smp !== prev) moved = true;
                });
                ioRef.current = next;
                return moved || next.size !== seen.size;
            };
            // the list keeps its array while names, status and load stay put, so the rates
            // also take every frame the dashboard receives for this cluster
            React.useEffect(() => {
                if (!showIo) return undefined;
                const onFrame = (e) => {
                    const d = (e && e.detail) || {};
                    if (d.cluster_id !== clusterId || !Array.isArray(d.rows)) return;
                    if (feed(d.rows)) setTick(n => n + 1);
                };
                window.addEventListener('pegaprox-resources-frame', onFrame);
                return () => window.removeEventListener('pegaprox-resources-frame', onFrame);
            }, [showIo, clusterId]);
            const rates = React.useMemo(() => {
                if (!showIo) { ioRef.current = new Map(); fedRef.current = null; return null; }
                if (fedRef.current !== rows) { fedRef.current = rows; feed(rows); }
                return new Map(ioRef.current);
            }, [rows, showIo, tick]);
            const io = (r) => (rates && r && r.status === 'running' ? rates.get(`${clusterId}:${r.vmid}`) : null) || null;
            return { cols, toggle, showAgent: cols.includes('agent'), showIo, io };
        }

        function CloudColumnPicker({ cols, toggle, t }) {
            const [open, setOpen] = React.useState(false);
            const ref = React.useRef(null);
            // a click anywhere else or Escape closes it
            React.useEffect(() => {
                if (!open) return undefined;
                const away = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
                const esc = (e) => { if (e.key === 'Escape') setOpen(false); };
                document.addEventListener('mousedown', away);
                document.addEventListener('keydown', esc);
                return () => { document.removeEventListener('mousedown', away); document.removeEventListener('keydown', esc); };
            }, [open]);
            const text = { agent: [t('listColAgent'), t('listColAgentHint')], diskio: [t('listColDiskIo'), t('listColDiskIoHint')] };
            return (
                <div className="cloud-colpick" ref={ref}>
                    <button type="button" className={'cloud-btn cloud-btn-sm' + (cols.length ? ' is-active' : '')} onClick={() => setOpen(v => !v)} data-col-picker title={t('listColumns')}>
                        <Icons.Settings /> {t('listColumns')}
                    </button>
                    {open && (
                        <div className="cloud-menu cloud-colpick-menu" data-col-menu>
                            {CLOUD_LIST_EXTRA_COLS.map(k => (
                                <label key={k} className="cloud-colpick-item" data-col-toggle={k}>
                                    <input type="checkbox" checked={cols.includes(k)} onChange={() => toggle(k)} />
                                    <span><span className="cloud-colpick-name">{text[k][0]}</span><span className="cloud-colpick-hint">{text[k][1]}</span></span>
                                </label>
                            ))}
                        </div>
                    )}
                </div>
            );
        }

        function CloudInstanceList({ rows, kind, clusterId, act, onOpen, onCreate, onBlueprints, userName, exportCsv, backupStatus, t }) {
            const safe = Array.isArray(rows) ? rows : [];
            const [query, setQuery] = React.useState('');
            const [statusFilter, setStatusFilter] = React.useState('all');
            const [checked, setChecked] = React.useState({});
            const [page, setPage] = React.useState(0);
            const [sort, setSort] = React.useState({ key: 'vmid', dir: 'asc' });

            // reset transient state when the list identity changes — kind OR cluster.
            // (without clusterId here a same-VMID guest in another cluster would inherit the selection)
            React.useEffect(() => { setChecked({}); setPage(0); }, [kind, clusterId]);

            const title = kind === 'lxc' ? (t('cloud.containers') || 'Containers') : (t('cloud.vms') || 'Virtual Machines');
            const RowIcon = kind === 'lxc' ? (Icons.Box || Icons.Container) : Icons.Server;

            const extra = useCloudListColumns(userName, clusterId, safe);
            const agentRank = (r) => r.agent_running === true ? 2 : r.agent_running === false ? 1 : 0;
            const ioTotal = (r) => { const smp = extra.io(r); return smp && smp.read !== null ? smp.read + smp.write : -1; };
            const q = query.trim().toLowerCase();
            let view = safe.filter(r => r && (statusFilter === 'all' || (statusFilter === 'running' ? r.status === 'running' : r.status !== 'running')));
            if (q) view = view.filter(r => (r.name || '').toLowerCase().includes(q) || String(r.vmid != null ? r.vmid : '').includes(q) || (r.node || '').toLowerCase().includes(q));
            view = view.slice().sort((a, b) => {
                const k = sort.key; let av = a[k], bv = b[k];
                if (k === 'cpu') { av = cloudCpuPct(a); bv = cloudCpuPct(b); }
                if (k === 'mem') { av = cloudMemPct(a); bv = cloudMemPct(b); }
                if (k === 'agent') { av = agentRank(a); bv = agentRank(b); }
                if (k === 'diskio') { av = ioTotal(a); bv = ioTotal(b); }
                if (typeof av === 'string') { av = av.toLowerCase(); bv = (bv || '').toLowerCase(); }
                if (av == null) av = 0; if (bv == null) bv = 0;
                const r = av < bv ? -1 : av > bv ? 1 : 0;
                return sort.dir === 'asc' ? r : -r;
            });

            const total = view.length;
            // clamp the page so a shrinking list (poll/bulk/cluster switch) can't strand
            // the user on a blank page with no pager to climb back. -- NS
            const maxPage = Math.max(0, Math.ceil(total / CLOUD_PAGE_SIZE) - 1);
            const safePage = Math.min(page, maxPage);
            React.useEffect(() => { if (page > maxPage) setPage(maxPage); }, [maxPage, page]);
            const pageRows = view.slice(safePage * CLOUD_PAGE_SIZE, (safePage + 1) * CLOUD_PAGE_SIZE);
            // scope the key by cluster so a stale VMID can't pre-check a same-id guest elsewhere
            const rowKey = (r) => `${clusterId || r._clusterId || ''}-${r.vmid != null ? r.vmid : r.name}`;
            const selectedRows = view.filter(r => checked[rowKey(r)]);  // only act on what's visible
            const selCount = selectedRows.length;
            const pageAllOn = pageRows.length > 0 && pageRows.every(r => checked[rowKey(r)]);

            const toggleAllPage = () => {
                setChecked(prev => {
                    const n = Object.assign({}, prev);
                    if (pageAllOn) pageRows.forEach(r => { delete n[rowKey(r)]; });
                    else pageRows.forEach(r => { n[rowKey(r)] = true; });
                    return n;
                });
            };
            const toggleOne = (k) => setChecked(prev => { const n = Object.assign({}, prev); if (n[k]) delete n[k]; else n[k] = true; return n; });
            const setSortKey = (k) => setSort(s => s.key === k ? { key: k, dir: s.dir === 'asc' ? 'desc' : 'asc' } : { key: k, dir: 'asc' });
            const SortTh = ({ k, children, cls }) => (
                <th className={cls} onClick={() => setSortKey(k)} style={{ cursor: 'pointer' }}>
                    {children}{sort.key === k && <span className="cloud-sort-arrow">{sort.dir === 'asc' ? ' ▲' : ' ▼'}</span>}
                </th>
            );

            // LW Oct 2026 - one dialog for the selection: one confirmation, a few requests at a
            // time and a line per guest, instead of a prompt and a request per row at once
            const bulk = (action) => act.has('bulkGuests') ? act.bulkGuests(selectedRows, action)
                : selectedRows.forEach(r => act.vmAction(r, action));
            const canCreate = act.has('createVm');
            const canPower = act.has('vmAction');

            return (
                <div className="cloud-body">
                    <CloudPageHeader title={title} sub={`${safe.length} ${kind === 'lxc' ? (t('cloud.containersUnit') || 'containers') : (t('cloud.vmsUnit') || 'virtual machines')}`}>
                        {exportCsv}
                        {/* LW Nov 2026 (#1220) - to the blueprints of this cluster */}
                        {onBlueprints && kind !== 'lxc' && (
                            <button type="button" className="cloud-btn" onClick={onBlueprints} data-bp-nav="cloud-vms">
                                <Icons.Template /> {t('crBpNavDeploy')}
                            </button>
                        )}
                        {canCreate && (
                            <button type="button" className="cloud-btn cloud-btn-primary" onClick={() => onCreate(kind === 'lxc' ? 'lxc' : 'qemu')}>
                                <Icons.Plus /> {kind === 'lxc' ? (t('newContainer') || 'New Container') : (t('newVm') || 'New VM')}
                            </button>
                        )}
                    </CloudPageHeader>

                    <div className="cloud-card cloud-table-card">
                        <div className="cloud-toolbar">
                            <div className="cloud-toolbar-left">
                                {selCount > 0 && canPower ? (
                                    <div className="cloud-bulkbar">
                                        <span className="cloud-sel-note">{selCount} {t('cloud.selected') || 'selected'}</span>
                                        <button type="button" className="cloud-btn cloud-btn-sm" onClick={() => bulk('start')}><Icons.Play /> {t('start') || 'Start'}</button>
                                        <button type="button" className="cloud-btn cloud-btn-sm" onClick={() => bulk('shutdown')}><Icons.Power /> {t('shutdown') || 'Shutdown'}</button>
                                        <button type="button" className="cloud-btn cloud-btn-sm" onClick={() => bulk('reboot')}><Icons.RotateCw /> {t('reboot') || 'Reboot'}</button>
                                        <button type="button" className="cloud-btn cloud-btn-sm cloud-btn-danger" onClick={() => bulk('stop')}><Icons.Square /> {t('stop') || 'Stop'}</button>
                                        {act.has('bulkGuests') && (<>
                                            <button type="button" className="cloud-btn cloud-btn-sm" onClick={() => bulk('snapshot')}><Icons.Camera /> {t('snapshot')}</button>
                                            <button type="button" className="cloud-btn cloud-btn-sm" onClick={() => bulk('tags')}><Icons.Tag /> {t('tags')}</button>
                                        </>)}
                                        {/* LW Oct 2026 (#952) - one dialog, one at a time unless picked otherwise */}
                                        {act.has('bulkMigrate') && (
                                            <button type="button" className="cloud-btn cloud-btn-sm" data-bulk="migrate" onClick={() => act.bulkMigrate(selectedRows)}><Icons.ArrowRight /> {t('migrate')}</button>
                                        )}
                                        <button type="button" className="cloud-sel-clear" onClick={() => setChecked({})}>{t('cloud.clear') || 'Clear'}</button>
                                    </div>
                                ) : (
                                    <>
                                        <span className="cloud-count-chip">{total}</span>
                                        <div className="cloud-segment">
                                            {['all', 'running', 'stopped'].map(s => (
                                                <button type="button" key={s} className={'cloud-segment-btn' + (statusFilter === s ? ' is-active' : '')} onClick={() => { setStatusFilter(s); setPage(0); }}>
                                                    {s === 'all' ? (t('cloud.all') || 'All') : s === 'running' ? (t('cloud.running') || 'Running') : (t('cloud.stopped') || 'Stopped')}
                                                </button>
                                            ))}
                                        </div>
                                    </>
                                )}
                            </div>
                            <div className="cloud-toolbar-right">
                                <CloudColumnPicker cols={extra.cols} toggle={extra.toggle} t={t} />
                                <CloudSearch value={query} onChange={(v) => { setQuery(v); setPage(0); }} placeholder={t('cloud.searchGuests') || 'Search name, ID, host…'} />
                            </div>
                        </div>

                        {(q || statusFilter !== 'all') && (
                            <div className="cloud-filterchips">
                                {statusFilter !== 'all' && (
                                    <span className="cloud-filterchip">
                                        {(t('cloud.colStatus') || 'Status')}: {statusFilter === 'running' ? (t('cloud.running') || 'Running') : (t('cloud.stopped') || 'Stopped')}
                                        <button type="button" onClick={() => { setStatusFilter('all'); setPage(0); }} aria-label={t('cloud.removeFilter') || 'Remove filter'}><Icons.X /></button>
                                    </span>
                                )}
                                {q && (
                                    <span className="cloud-filterchip">
                                        {(t('cloud.search') || 'Search')}: “{query}”
                                        <button type="button" onClick={() => { setQuery(''); setPage(0); }} aria-label={t('cloud.removeFilter') || 'Remove filter'}><Icons.X /></button>
                                    </span>
                                )}
                                <button type="button" className="cloud-clearfilters" onClick={() => { setStatusFilter('all'); setQuery(''); setPage(0); }}>{t('cloud.clearFilters') || 'Clear all filters'}</button>
                            </div>
                        )}

                        {total === 0 ? (
                            <CloudEmpty
                                icon={kind === 'lxc' ? 'Box' : 'Server'}
                                title={(q || statusFilter !== 'all') ? (t('cloud.noMatch') || 'No matches') : (kind === 'lxc' ? (t('cloud.noContainers') || 'No containers yet') : (t('cloud.noVms') || 'No virtual machines yet'))}
                                text={(q || statusFilter !== 'all') ? (t('cloud.adjustFilters') || 'Try adjusting your search or filters.') : null}
                                action={!(q || statusFilter !== 'all') && canCreate ? (
                                    <button type="button" className="cloud-btn cloud-btn-primary" onClick={() => onCreate(kind === 'lxc' ? 'lxc' : 'qemu')}>
                                        <Icons.Plus /> {kind === 'lxc' ? (t('newContainer') || 'New Container') : (t('newVm') || 'New VM')}
                                    </button>
                                ) : null}
                            />
                        ) : (
                            <div className="cloud-table-scroll">
                                <table className="cloud-table cloud-table-selectable">
                                    <thead>
                                        <tr>
                                            <th className="cloud-th-check"><input type="checkbox" checked={pageAllOn} onChange={toggleAllPage} aria-label={t('cloud.selectPage') || 'Select page'} /></th>
                                            <SortTh k="name">{t('cloud.colName') || 'Name'}</SortTh>
                                            <SortTh k="vmid">{t('cloud.colId') || 'ID'}</SortTh>
                                            <SortTh k="status">{t('cloud.colStatus') || 'Status'}</SortTh>
                                            <SortTh k="node">{t('cloud.colNode') || 'Host'}</SortTh>
                                            <SortTh k="cpu">{t('cloud.colCpu') || 'CPU'}</SortTh>
                                            <SortTh k="mem">{t('cloud.colRam') || 'RAM'}</SortTh>
                                            {extra.showAgent && <SortTh k="agent">{t('listColAgent')}</SortTh>}
                                            {extra.showIo && <SortTh k="diskio">{t('listColDiskIo')}</SortTh>}
                                            <th className="cloud-th-actions"></th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {pageRows.map((r) => {
                                            if (!r) return null;
                                            const id = r.vmid != null ? r.vmid : r.name;
                                            const k = rowKey(r);
                                            const isChecked = !!checked[k];
                                            return (
                                                <tr key={k} className={'cloud-table-row' + (isChecked ? ' cloud-table-row-checked' : '')} onClick={() => onOpen(r)}>
                                                    <td className="cloud-td-check" onClick={(e) => { e.stopPropagation(); toggleOne(k); }}>
                                                        <input type="checkbox" checked={isChecked} onChange={() => {}} tabIndex={-1} aria-label={t('cloud.selectRow') || 'Select'} />
                                                    </td>
                                                    <td>
                                                        <span className="cloud-table-name">
                                                            <span className="cloud-table-name-icon"><RowIcon /></span>
                                                            <span className="cloud-table-name-text">{r.name || ('guest-' + id)}</span>
                                                            <CloudBackupPill status={backupStatus && backupStatus[r.vmid]} />
                                                        </span>
                                                    </td>
                                                    <td className="cloud-table-mono">{r.vmid != null ? r.vmid : '—'}</td>
                                                    <td><CloudStatusChip status={r.status} /></td>
                                                    <td>{r.node || '—'}</td>
                                                    <td><CloudMiniMeter pct={cloudCpuPct(r)} color="var(--cloud-accent)" /></td>
                                                    <td><CloudMiniMeter pct={cloudMemPct(r)} color="#a855f7" /></td>
                                                    {extra.showAgent && <td data-col="agent"><CloudAgentCell r={r} t={t} /></td>}
                                                    {extra.showIo && <td data-col="diskio"><CloudIoCell r={r} smp={extra.io(r)} t={t} /></td>}
                                                    <td className="cloud-td-actions" onClick={(e) => e.stopPropagation()}>
                                                        <CloudActionMenu items={cloudVmActionItems(r, act, t)} />
                                                    </td>
                                                </tr>
                                            );
                                        })}
                                    </tbody>
                                </table>
                            </div>
                        )}
                        <div className="cloud-table-foot">
                            <CloudPager page={safePage} pageSize={CLOUD_PAGE_SIZE} total={total} onPage={setPage} />
                        </div>
                    </div>
                </div>
            );
        }

        // NS May 2026 - the backup status pill of Modern's guest list (ui.js), from the backup
        // status the dashboard reads with every list of the cluster
        function CloudBackupPill({ status }) {
            if (!status || !window.PegaProxBackupStatusPill) return null;
            return (
                <span className="cloud-backup-pill" data-backup-status={status.status}>
                    {React.createElement(window.PegaProxBackupStatusPill, {
                        status: status.status,
                        lastAgeHours: status.last_backup_age_hours,
                        encrypted: status.encrypted,
                        verifyAgeHours: status.last_verify_age_hours,
                        count30d: status.count_30d,
                    })}
                </span>
            );
        }

        // the agent of a running VM as the server's sweep last saw it, a dash before that
        function CloudAgentCell({ r, t }) {
            if (r.type !== 'qemu' || r.status !== 'running' || typeof r.agent_running !== 'boolean') {
                return <span className="cloud-muted" data-agent="none" title={r.type === 'qemu' && r.status === 'running' ? t('listColAgentUnknown') : undefined}>-</span>;
            }
            return (
                <span className={'cloud-agent' + (r.agent_running ? ' is-up' : '')} data-agent={r.agent_running ? 'up' : 'down'}>
                    <span className={'cloud-task-dot ' + (r.agent_running ? 'is-ok' : 'is-off')} />{r.agent_running ? t('yes') : t('no')}
                </span>
            );
        }

        function CloudIoCell({ r, smp, t }) {
            if (!smp || smp.read === null) {
                return <span className="cloud-muted" data-io="none" title={r.status === 'running' ? t('listColDiskIoWait') : undefined}>-</span>;
            }
            return (
                <div className="cloud-io" data-io="rate" data-io-read={Math.round(smp.read)} data-io-write={Math.round(smp.write)}>
                    <div>{t('listColRead')} {cloudIoRate(smp.read)}</div>
                    <div>{t('listColWrite')} {cloudIoRate(smp.write)}</div>
                </div>
            );
        }

        // label/value row + titled panel — module-level so they don't remount each render
        function CloudKVRow({ label, value }) {
            return <div className="cloud-kv-row"><span className="cloud-kv-key">{label}</span><span className="cloud-kv-val">{(value === 0 || value) ? value : '—'}</span></div>;
        }
        function CloudKVPanel({ title, children }) {
            return <div className="cloud-kv-panel"><div className="cloud-kv-title">{title}</div>{children}</div>;
        }

        // ── instance detail (full view with tabs) ──────────────────
        // redesign: the page of a guest. Overview (what it is, what it uses, its charts), then the tabs of its
        // configuration on the page itself (the config window, embedded: one instance, so changes survive a
        // change of tab), then its timeline
        function CloudInstanceDetail({ resource, act, onBack, renderTimeline, renderConfig, renderMetrics, backup, t }) {
            const [tab, setTab] = React.useState('overview');
            // the configuration is loaded the first time one of its tabs opens, and stays while the guest does
            const [cfgTab, setCfgTab] = React.useState(null);
            React.useEffect(() => { setTab('overview'); setCfgTab(null); }, [resource && resource.vmid, resource && resource._clusterId]);
            if (!resource) return null;
            const r = resource;
            const isCt = r.type === 'lxc';
            const running = r.status === 'running';
            const cpuP = cloudCpuPct(r);
            const memP = cloudMemPct(r);
            const memMax = Number(r.maxmem) || 0, memUse = Number(r.mem) || 0;
            const diskMax = Number(r.maxdisk) || 0, diskUse = Number(r.disk) || 0;
            const diskP = diskMax > 0 ? Math.round(diskUse / diskMax * 100) : 0;
            const tags = cloudTagList(r.tags);
            const ip = r.ip || (Array.isArray(r.ip_addresses) ? r.ip_addresses[0] : null);

            // the tabs of the config window, in its order (ConfigModal in vm_config.js)
            const cfgTabs = !renderConfig || !act.has('openConfig') ? [] : [
                { id: 'general', label: t('generalTab') },
                { id: isCt ? 'resources' : 'hardware', label: isCt ? t('resourcesTab') : t('hardware') },
                { id: 'disks', label: isCt ? t('storageTab') : t('disks') },
                { id: 'network', label: t('networkTab') },
                { id: 'snapshots', label: t('snapshotsTab') },
                { id: 'backups', label: t('backupsTab') },
                { id: 'replication', label: t('replicationTab') },
                { id: 'history', label: t('historyTab') },
                { id: 'firewall', label: t('firewall') },
                { id: 'options', label: t('optionsTab') },
            ];
            const tabs = [
                { id: 'overview', label: t('overview') },
                ...cfgTabs.map(c => ({ ...c, cfg: true })),
                // LW Nov 2026 - the timeline of this guest and its host, as Modern's guest panel had it
                renderTimeline && { id: 'timeline', label: t('tlTab') },
            ].filter(Boolean);
            const pick = (tb) => { setTab(tb.id); if (tb.cfg) setCfgTab(tb.id); };
            const onCfg = cfgTabs.some(c => c.id === tab);

            // primary action buttons in the bar (contextual) + full kebab
            const primary = !act.has('vmAction') ? [] : running
                ? [
                    { label: t('shutdown') || 'Shutdown', icon: 'Power', onClick: () => act.vmAction(r, 'shutdown') },
                    { label: t('reboot') || 'Reboot', icon: 'RotateCw', onClick: () => act.vmAction(r, 'reboot') },
                ]
                : [{ label: t('start') || 'Start', icon: 'Play', primary: true, onClick: () => act.vmAction(r, 'start') }];

            return (
                <div className="cloud-body">
                    <div className="cloud-detail-head">
                        <button type="button" className="cloud-icon-btn cloud-back-btn" onClick={onBack} title={t('cloud.back') || 'Back'}><Icons.ArrowLeft /></button>
                        <span className="cloud-detail-icon">{isCt ? <Icons.Box /> : <Icons.Server />}</span>
                        <div className="cloud-detail-titlewrap">
                            <h1 className="cloud-detail-title">{r.name || ('guest-' + (r.vmid != null ? r.vmid : ''))}</h1>
                            <div className="cloud-detail-meta">
                                <CloudStatusChip status={r.status} />
                                <span className="cloud-detail-id">#{r.vmid} · {isCt ? 'Container' : 'VM'} · {r.node || '—'}{ip ? ' · ' + ip : ''}{running && r.uptime ? ' · ' + cloudFmtUptime(r.uptime) : ''}</span>
                            </div>
                        </div>
                        <div className="cloud-detail-actions">
                            {act.fav && (act.fav.can || act.fav.isVm(r)) && (
                                <button type="button" className={'cloud-icon-btn cloud-fav-btn' + (act.fav.isVm(r) ? ' is-on' : '')} data-cloud-fav-guest
                                    title={act.fav.isVm(r) ? t('favRemove') : t('favAdd')} disabled={!act.fav.can} onClick={() => act.fav.vm(r)}><Icons.Star /></button>
                            )}
                            {primary.map((b, i) => (
                                <button type="button" key={i} className={'cloud-btn' + (b.primary ? ' cloud-btn-primary' : '')} onClick={b.onClick}>
                                    {React.createElement(Icons[b.icon] || Icons.Box)} {b.label}
                                </button>
                            ))}
                            {act.has('openConsole') && (
                                <button type="button" className="cloud-btn" onClick={() => act.openConsole(r)}><Icons.Monitor /> {t('console') || 'Console'}</button>
                            )}
                            {act.has('openSpice') && r.status === 'running' && r.type === 'qemu' && (
                                <button type="button" className="cloud-btn" onClick={() => act.openSpice(r)} title={t('spiceConsoleHint') || 'Download a virt-viewer file (audio / USB / multi-monitor)'}><Icons.ExternalLink /> {t('spiceConsole') || 'SPICE'}</button>
                            )}
                            {act.consoleOnActive && <HaOnActiveLink vm={r} className="cloud-btn" />}
                            <CloudActionMenu items={cloudVmActionItems(r, act, t)} triggerLabel={t('cloud.actions') || 'Actions'} label="Actions" />
                        </div>
                    </div>

                    <div className="cloud-tabs" role="tablist" data-guest-tabs>
                        {tabs.map(tb => (
                            <button type="button" role="tab" key={tb.id} aria-selected={tab === tb.id} data-guest-tab={tb.id}
                                className={'cloud-tab' + (tab === tb.id ? ' cloud-tab-active' : '')} onClick={() => pick(tb)}>{tb.label}</button>
                        ))}
                    </div>

                    {tab === 'overview' && (
                        <>
                            <div className="cloud-guest-meters" data-guest-meters>
                                <CloudGuestMeter label={t('cloud.colCpu') || 'CPU'} pct={running ? cpuP : 0} sub={`${Number(r.maxcpu) || 0} ${t('cloud.cores') || 'vCPU'}`} color="var(--cloud-accent)" />
                                <CloudGuestMeter label={t('cloud.ram') || 'Memory'} pct={running ? memP : 0} sub={memMax ? `${cloudFmtBytes(memUse)} / ${cloudFmtBytes(memMax)}` : '—'} color="#a855f7" />
                                {diskMax > 0 && <CloudGuestMeter label={t('cloud.disk') || 'Disk'} pct={diskP} sub={`${cloudFmtBytes(diskUse)} / ${cloudFmtBytes(diskMax)}`} color="#0ea5e9" />}
                            </div>
                            <div className="cloud-guest-overview">
                                <div className="cloud-guest-charts">
                                    {renderMetrics ? renderMetrics(r) : (
                                        <button type="button" className="cloud-btn" onClick={() => act.openMetrics(r)}><Icons.BarChart /> {t('cloud.openMetrics') || 'Open detailed metrics'}</button>
                                    )}
                                </div>
                                <div className="cloud-guest-side">
                                    <CloudKVPanel title={t('cloud.information') || 'Information'}>
                                        <CloudKVRow label={t('cloud.colId') || 'ID'} value={r.vmid} />
                                        <CloudKVRow label={t('cloud.type') || 'Type'} value={isCt ? 'Container (LXC)' : 'Virtual Machine'} />
                                        <CloudKVRow label={t('cloud.colStatus') || 'Status'} value={<CloudStatusChip status={r.status} />} />
                                        <CloudKVRow label={t('cloud.colNode') || 'Host'} value={r.node} />
                                        <CloudKVRow label={t('cloud.uptime') || 'Uptime'} value={cloudFmtUptime(r.uptime)} />
                                        <CloudKVRow label={t('cloud.ip') || 'IP address'} value={ip || (t('cloud.noIp') || 'Not reported (guest agent required)')} />
                                        {Array.isArray(r.ip_addresses) && r.ip_addresses.length > 1 && (
                                            <CloudKVRow label={t('cloud.allIps') || 'All IPs'} value={r.ip_addresses.join(', ')} />
                                        )}
                                        {backup && <CloudKVRow label={t('backup') || 'Backup'} value={<CloudBackupPill status={backup} />} />}
                                        {r.pool && <CloudKVRow label={t('cloud.pool') || 'Pool'} value={r.pool} />}
                                        {r.template ? <CloudKVRow label={t('cloud.template') || 'Template'} value="Yes" /> : null}
                                    </CloudKVPanel>
                                    {tags.length > 0 && (
                                        <CloudKVPanel title={t('cloud.tags') || 'Tags'}>
                                            <div className="cloud-tag-wrap">
                                                {tags.map((tg, i) => <span className="cloud-chip cloud-chip-tag" key={i}><Icons.Tag /> {tg}</span>)}
                                            </div>
                                        </CloudKVPanel>
                                    )}
                                </div>
                            </div>
                        </>
                    )}

                    {cfgTab && (
                        <div style={onCfg ? undefined : { display: 'none' }} data-guest-config>{renderConfig(r, cfgTab)}</div>
                    )}

                    {tab === 'timeline' && renderTimeline && (
                        <div className="cloud-card cloud-mounted" data-vm-timeline>{renderTimeline(r)}</div>
                    )}
                </div>
            );
        }

        // a figure of the guest page: the share used, a bar and what it is of
        function CloudGuestMeter({ label, pct, sub, color }) {
            const p = Math.max(0, Math.min(100, Number(pct) || 0));
            return (
                <div className="cloud-guest-meter">
                    <div className="cloud-guest-meter-head"><span>{label}</span><span className="cloud-guest-meter-pct">{p}%</span></div>
                    <div className="cloud-meter"><div style={{ width: p + '%', background: color }} /></div>
                    <div className="cloud-guest-meter-sub">{sub}</div>
                </div>
            );
        }

        // ── datastores ─────────────────────────────────────────────
        function CloudDatastores({ datastores, t }) {
            const ds = datastores || { shared: [], local: {} };
            const list = [];
            (Array.isArray(ds.shared) ? ds.shared : []).forEach(d => list.push({ ...d, scope: 'shared' }));
            const local = ds.local && typeof ds.local === 'object' ? ds.local : {};
            Object.keys(local).forEach(node => (Array.isArray(local[node]) ? local[node] : []).forEach(d => list.push({ ...d, scope: 'local', _node: node })));

            const [query, setQuery] = React.useState('');
            const q = query.trim().toLowerCase();
            const view = q ? list.filter(d => (d.storage || '').toLowerCase().includes(q) || (d.type || '').toLowerCase().includes(q)) : list;

            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.datastores') || 'Datastores'} sub={`${t('total') || 'Total'}: ${list.length}`} />
                    <div className="cloud-card cloud-table-card">
                        <div className="cloud-toolbar">
                            <div className="cloud-toolbar-left"><span className="cloud-toolbar-icon"><Icons.Database /></span><span className="cloud-toolbar-title">{t('cloud.datastores') || 'Datastores'}</span><span className="cloud-count-chip">{view.length}</span></div>
                            <div className="cloud-toolbar-right"><CloudSearch value={query} onChange={setQuery} placeholder={t('cloud.searchStorage') || 'Search storage…'} /></div>
                        </div>
                        {view.length === 0 ? <CloudEmpty icon="Database" title={t('cloud.noDatastores') || 'No datastores'} /> : (
                            <div className="cloud-table-scroll">
                                <table className="cloud-table">
                                    <thead><tr>
                                        <th>{t('cloud.colName') || 'Name'}</th><th>{t('cloud.colType') || 'Type'}</th><th>{t('cloud.colScope') || 'Scope'}</th>
                                        <th>{t('cloud.colContent') || 'Content'}</th><th>{t('cloud.colUsage') || 'Usage'}</th><th>{t('cloud.colStatus') || 'Status'}</th>
                                    </tr></thead>
                                    <tbody>
                                        {view.map((d, i) => {
                                            const pct = d.used_fraction != null ? Math.round(d.used_fraction * 100) : (Number(d.total) ? Math.round(Number(d.used) / Number(d.total) * 100) : 0);
                                            return (
                                                <tr className="cloud-table-row cloud-table-row-static" key={(d.storage || 'ds') + '-' + i}>
                                                    <td><span className="cloud-table-name"><span className="cloud-table-name-icon"><Icons.HardDrive /></span>{d.storage || '—'}</span></td>
                                                    <td className="cloud-table-mono">{d.type || '—'}</td>
                                                    <td>{d.scope === 'shared' ? <span className="cloud-chip cloud-chip-soft">Shared</span> : <span className="cloud-chip cloud-chip-soft">{d._node || 'local'}</span>}</td>
                                                    <td className="cloud-cell-muted">{d.content || '—'}</td>
                                                    <td style={{ minWidth: 220 }}>
                                                        {Number(d.total) > 0 ? <CloudUsageBar pct={pct} leftLabel={cloudFmtBytes(d.used)} rightLabel={cloudFmtBytes(d.total)} /> : <span className="cloud-cell-muted">—</span>}
                                                    </td>
                                                    <td>{(d.active === 1 || d.active === true || d.enabled === 1) ? <CloudConnChip connected={true} t={t} /> : <CloudConnChip connected={false} t={t} />}</td>
                                                </tr>
                                            );
                                        })}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </div>
                </div>
            );
        }


        // ── clusters ───────────────────────────────────────────────
        // LW Nov 2026 - what the cluster list of Modern offered: add, rename, re-configure, check the
        // connection, group and delete. The dashboard hands over only what this user may do here, a
        // standby none of it (#625)
        function CloudClusters({ clusters, resources, allClusterMetrics, admin, onOpenSettings, fav, t }) {
            const safe = Array.isArray(clusters) ? clusters : [];
            // #625 - an empty list on a standby is empty until the next sync, or for good while its live view is off
            const { ha, haStandby, haServing } = useAuth();
            const emptyTitle = haStandby
                ? (ha && ha.live_view === false ? t('pgHaNoClustersLiveOff') : haServing ? t('pgHaNoClustersServing') : t('pgHaNoClustersHere'))
                : (t('cloud.noClusters') || 'No clusters configured');
            const a = admin || {};
            const addBtn = a.add && (
                <button type="button" className="cloud-btn cloud-btn-primary" onClick={a.add} data-cloud-add-cluster><Icons.Plus /> {t('addCluster')}</button>
            );
            const menuOf = (c) => [
                fav && fav.can && { label: fav.isCluster(c.id) ? t('favRemove') : t('favAdd'), icon: 'Star', onClick: () => fav.cluster(c.id) },
                fav && fav.can && { divider: true },
                onOpenSettings && { label: t('clusterSettings'), icon: 'Settings', onClick: () => onOpenSettings(c) },
                a.rename && { label: t('renameCluster'), icon: 'Edit', onClick: () => a.rename(c) },
                a.reconfigure && { label: t('reconfigureCluster'), icon: 'Wrench', onClick: () => a.reconfigure(c) },
                a.check && { label: t('connCheckTitle'), icon: 'Activity', onClick: () => a.check(c) },
                a.assignGroup && { label: t('assignToGroup'), icon: 'FolderInput', onClick: () => a.assignGroup(c) },
                a.del && { divider: true },
                a.del && { label: t('delete'), icon: 'Trash', danger: true, onClick: () => a.del(c) },
            ].filter(Boolean).filter((it, i, arr) => !it.divider || (i > 0 && i < arr.length - 1 && !arr[i - 1].divider));
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.clustersTitle') || 'Clusters'} sub={`${safe.filter(c => c.connected).length} / ${safe.length} ${t('cloud.online') || 'online'}`}>
                        {a.groups && <button type="button" className="cloud-btn" onClick={a.groups} data-cloud-cluster-groups><Icons.FolderPlus /> {t('manageGroups')}</button>}
                        {addBtn}
                    </CloudPageHeader>
                    {safe.length === 0 ? <div className="cloud-card"><CloudEmpty icon="Cloud" title={emptyTitle} action={addBtn} /></div> : (
                        <div className="cloud-card-grid">
                            {safe.map(c => {
                                const cid = c && (c.id != null ? c.id : c.name);
                                const dc = allClusterMetrics && allClusterMetrics[cid] && allClusterMetrics[cid].data;
                                // clusterResources only carries the SELECTED cluster's guests (and unstamped),
                                // so per-card counts come from the cluster's datacenter-status payload. -- NS
                                const dcGuests = (dc && dc.guests) ? (dc.guests.vms.running + dc.guests.vms.stopped + dc.guests.containers.running + dc.guests.containers.stopped) : null;
                                const nodes = dc?.nodes;
                                return (
                                    <div className="cloud-card cloud-cluster-card" key={String(cid)}>
                                        <div className="cloud-cluster-head">
                                            <span className="cloud-cluster-name"><Icons.Cloud /> {(c && (c.display_name || c.name)) || 'cluster'}{fav && fav.isCluster(cid) && <span className="cloud-fav-mark" title={t('favoritesGroup')}><Icons.Star /></span>}</span>
                                            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                                <CloudConnChip connected={!!(c && c.connected)} t={t} />
                                                {menuOf(c).length > 0 && <CloudActionMenu items={menuOf(c)} label={t('cloud.actions') || 'Actions'} />}
                                            </span>
                                        </div>
                                        <div className="cloud-cluster-host">{(c && c.host) || '—'}</div>
                                        <div className="cloud-cluster-badges">
                                            <span className="cloud-chip cloud-chip-soft">Proxmox</span>
                                            {dc?.cluster?.quorate === true && <span className="cloud-chip cloud-chip-soft">Quorate</span>}
                                            {dc?.cluster?.quorate === false && <span className="cloud-chip cloud-chip-warn">No quorum</span>}
                                            {dc?.cluster?.standalone && <span className="cloud-chip cloud-chip-soft">Standalone</span>}
                                            {dc?.hardware?.health === 'critical' && <span className="cloud-chip cloud-chip-err">{(t && t('degradedHardware')) || 'Degraded HW'}{dc.hardware.degraded ? ` (${dc.hardware.degraded})` : ''}</span>}
                                            {dc?.hardware?.health === 'warning' && <span className="cloud-chip cloud-chip-warn">{(t && t('degradedHardware')) || 'Degraded HW'}{dc.hardware.degraded ? ` (${dc.hardware.degraded})` : ''}</span>}
                                        </div>
                                        <div className="cloud-cluster-stats">
                                            <div><span className="cloud-cluster-stat-num">{nodes ? nodes.online : '—'}{nodes ? `/${nodes.total}` : ''}</span><span className="cloud-cluster-stat-lbl">{t('cloud.hosts') || 'Hosts'}</span></div>
                                            <div><span className="cloud-cluster-stat-num">{dcGuests != null ? dcGuests : '—'}</span><span className="cloud-cluster-stat-lbl">{t('cloud.guestsShort') || 'Guests'}</span></div>
                                            {dc?.resources?.memory && <div><span className="cloud-cluster-stat-num">{Math.round(dc.resources.memory.percent)}%</span><span className="cloud-cluster-stat-lbl">{t('cloud.ram') || 'Memory'}</span></div>}
                                        </div>
                                    </div>
                                );
                            })}
                        </div>
                    )}
                </div>
            );
        }

        // ── nodes / hosts ──────────────────────────────────────────
        // the menu of a host, its figures and its state: one place for the cards, the table and the host page
        function cloudHostInfo(name, m0, act, isAdmin, host, t) {
            const m = m0 || {};
            const online = m.status === 'online' || (!m.offline && m.status !== 'offline');
            const cpuP = Math.round(Number(m.cpu_percent) || 0);
            const memP = Math.round(Number(m.mem_percent) || 0);
            const diskP = Math.round(Number(m.disk_percent) || 0);
            const maint = m.maintenance_mode;
            // a standby keeps Manage host only (#625); so does an account that is no
            // admin: the host dialog shows what its permissions let it read, as in Modern
            const manage = { id: 'manage', label: t('cloud.manageHost') || 'Manage host', icon: 'Cog', onClick: () => act.configNode(name) };
            const nodeActions = !isAdmin || !act.has('nodeAction') ? [manage] : [
                manage,
                { divider: true },
                maint
                    ? { label: t('disableMaintenance') || 'Disable maintenance', icon: 'Wrench', onClick: () => act.maintenanceToggle(name, false) }
                    : { label: t('startingMaintenanceMode') || 'Maintenance mode', icon: 'Wrench', onClick: () => act.maintenanceToggle(name, true) },
                { label: t('cloud.update') || 'Update (apt)', icon: 'Download', onClick: () => act.startUpdate(name, false) },
                { divider: true },
                { label: t('rebootNode') || 'Reboot', icon: 'RotateCw', danger: true, onClick: () => act.nodeAction(name, 'reboot') },
                { label: t('shutdownNode') || 'Shutdown', icon: 'Power', danger: true, onClick: () => act.nodeAction(name, 'shutdown') },
                // LW Nov 2026 - as in Modern, a host in maintenance can be moved to another cluster or removed
                ...(maint && host && host.move ? [{ divider: true },
                    { label: t('moveNodeToCluster') || 'Move to cluster', icon: 'ArrowRight', onClick: () => host.move(name) },
                    { label: t('removeNodeFromCluster') || 'Remove from cluster', icon: 'Trash', danger: true, onClick: () => host.remove(name) }] : []),
            ];
            // the guests of the host, each action as the user may (gone on a standby with the bundle)
            const guestItems = host && host.guests ? (host.guestActions || []).map(a => ({
                label: t(a === 'startall' ? 'nodeGuestsStartAll' : a === 'stopall' ? 'nodeGuestsStopAll' : 'nodeGuestsMigrateAll'),
                icon: a === 'startall' ? 'PlayCircle' : a === 'stopall' ? 'Power' : 'ArrowRight',
                onClick: () => host.guests(name, a),
            })) : [];
            const menu0 = guestItems.length ? (nodeActions.length ? [...guestItems, { divider: true }, ...nodeActions] : guestItems) : nodeActions;
            // LW Nov 2026 - the star and the PVE link of Modern's host card
            const pveUrl = act.proxmoxNodeUrl && act.proxmoxNodeUrl(name, m);
            const starred = !!(act.fav && act.fav.isNode(name));
            const own = [
                pveUrl && { label: t('openInProxmox'), icon: 'ExternalLink', onClick: () => window.open(pveUrl, '_blank', 'noopener,noreferrer') },
                act.fav && act.fav.can && { label: starred ? t('favRemove') : t('favAdd'), icon: 'Star', onClick: () => act.fav.node(name) },
            ].filter(Boolean);
            const menu = own.length && menu0.length ? [...own, { divider: true }, ...menu0] : own.length ? own : menu0;
            return { m, online, cpuP, memP, diskP, maint, menu, starred };
        }

        // redesign: the hosts as a table you can sort by load (the default), or as the cards; the view is kept
        // per browser. A host opens its page.
        function CloudNodes({ metrics, act, isAdmin, host, onOpen, t }) {
            const map = (metrics && typeof metrics === 'object') ? metrics : {};
            const names = Object.keys(map).sort();
            const [view, setView] = React.useState(() => { try { return localStorage.getItem('pegaprox-cloud-hosts-view') === 'cards' ? 'cards' : 'table'; } catch (e) { return 'table'; } });
            const pickView = (v) => { setView(v); try { localStorage.setItem('pegaprox-cloud-hosts-view', v); } catch (e) { /* private window */ } };
            const [sort, setSort] = React.useState({ key: 'name', dir: 'asc' });
            const setSortKey = (k) => setSort(s => s.key === k ? { key: k, dir: s.dir === 'asc' ? 'desc' : 'asc' } : { key: k, dir: k === 'name' ? 'asc' : 'desc' });
            const rows = names.map(name => ({ name, ...cloudHostInfo(name, map[name], act, isAdmin, host, t) }));
            const load = (r) => Number(Array.isArray(r.m.loadavg) ? r.m.loadavg[0] : r.m.loadavg) || 0;
            const keyOf = { name: r => r.name, cpu: r => r.cpuP, mem: r => r.memP, disk: r => r.diskP, load, uptime: r => Number(r.m.uptime) || 0 };
            const sorted = rows.slice().sort((a, b) => {
                const va = keyOf[sort.key](a), vb = keyOf[sort.key](b);
                const c = typeof va === 'string' ? va.localeCompare(vb, undefined, { numeric: true }) : va - vb;
                return sort.dir === 'asc' ? c : -c;
            });
            const SortTh = ({ k, children, cls }) => (
                <th className={cls} onClick={() => setSortKey(k)} style={{ cursor: 'pointer' }} data-host-sort={k}>
                    {children}{sort.key === k && <span className="cloud-sort-arrow">{sort.dir === 'asc' ? ' ▲' : ' ▼'}</span>}
                </th>
            );
            // a full host shows in amber and red whatever it is
            const bar = (pct, color) => <CloudMiniMeter pct={pct} color={pct >= 90 ? 'var(--cloud-error)' : pct >= 75 ? 'var(--cloud-warning)' : color} />;
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.hosts') || 'Hosts'} sub={`${names.length} ${t('cloud.hostsUnit') || 'hosts'}`}>
                        {names.length > 0 && (
                            <div className="cloud-segment" data-host-view>
                                <button type="button" className={'cloud-segment-btn' + (view === 'table' ? ' is-active' : '')} onClick={() => pickView('table')} data-host-view-pick="table"><Icons.List /> {t('cloudHostsTable')}</button>
                                <button type="button" className={'cloud-segment-btn' + (view === 'cards' ? ' is-active' : '')} onClick={() => pickView('cards')} data-host-view-pick="cards"><Icons.Grid /> {t('cloudHostsCards')}</button>
                            </div>
                        )}
                    </CloudPageHeader>
                    {names.length === 0 ? <div className="cloud-card"><CloudEmpty icon="Cpu" title={t('cloud.noNodes') || 'No host data'} text={t('cloud.selectCluster') || 'Select a connected cluster.'} /></div> : view === 'table' ? (
                        <div className="cloud-card cloud-table-card" data-host-table>
                            <div className="cloud-table-scroll">
                                <table className="cloud-table">
                                    <thead>
                                        <tr>
                                            <SortTh k="name">{t('cloud.colName') || 'Name'}</SortTh>
                                            <th>{t('cloud.colStatus') || 'Status'}</th>
                                            <SortTh k="cpu">{t('cloud.colCpu') || 'CPU'}</SortTh>
                                            <SortTh k="mem">{t('cloud.ram') || 'Memory'}</SortTh>
                                            <SortTh k="disk">{t('cloud.disk') || 'Disk'}</SortTh>
                                            <SortTh k="load" cls="cloud-th-num">{t('cloudHostsLoad')}</SortTh>
                                            <SortTh k="uptime" cls="cloud-th-num">{t('cloud.uptime') || 'Uptime'}</SortTh>
                                            <th className="cloud-th-actions"></th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {sorted.map(r => (
                                            <tr key={r.name} className="cloud-table-row" data-host={r.name} onClick={() => onOpen && onOpen(r.name)}>
                                                <td>
                                                    <span className="cloud-table-name">
                                                        <span className="cloud-table-name-icon"><Icons.Cpu /></span>
                                                        <span className="cloud-table-name-text">{r.name}</span>
                                                        {r.starred && <span className="cloud-fav-mark" title={t('favoritesGroup')}><Icons.Star /></span>}
                                                    </span>
                                                </td>
                                                <td><span className="cloud-host-state">{r.maint ? <span className="cloud-chip cloud-chip-warn">Maintenance</span> : null}<CloudConnChip connected={r.online} t={t} /></span></td>
                                                <td>{bar(r.cpuP)}</td>
                                                <td title={r.m.mem_total ? `${cloudFmtBytes(r.m.mem_used)} / ${cloudFmtBytes(r.m.mem_total)}` : undefined}>{bar(r.memP, '#a855f7')}</td>
                                                <td title={r.m.disk_total ? `${cloudFmtBytes(r.m.disk_used)} / ${cloudFmtBytes(r.m.disk_total)}` : undefined}>{r.m.disk_total ? bar(r.diskP, '#0ea5e9') : '—'}</td>
                                                <td className="cloud-td-num">{r.m.loadavg ? (Array.isArray(r.m.loadavg) ? r.m.loadavg[0] : r.m.loadavg) : '—'}</td>
                                                <td className="cloud-td-num">{r.m.uptime ? cloudFmtUptime(r.m.uptime) : '—'}</td>
                                                <td className="cloud-td-actions" onClick={(e) => e.stopPropagation()}>{r.menu.length > 0 && <CloudActionMenu items={r.menu} />}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    ) : (
                        <div className="cloud-card-grid cloud-card-grid-wide">
                            {rows.map(({ name, m, online, cpuP, memP, diskP, maint, menu, starred }) => (
                    <div className="cloud-card cloud-node-card" key={name} data-host={name} onClick={() => onOpen && onOpen(name)} style={onOpen ? { cursor: 'pointer' } : undefined}>
                        <div className="cloud-node-head">
                            <span className="cloud-node-name"><Icons.Cpu /> {name}{starred && <span className="cloud-fav-mark" title={t('favoritesGroup')}><Icons.Star /></span>}</span>
                            <div className="cloud-node-head-right">
                                {maint ? <span className="cloud-chip cloud-chip-warn">Maintenance</span> : null}
                                <CloudConnChip connected={online} t={t} />
                                {menu.length > 0 && <span onClick={(e) => e.stopPropagation()}><CloudActionMenu items={menu} /></span>}
                            </div>
                        </div>
                        <div className="cloud-node-meters">
                            <CloudUsageBar pct={cpuP} leftLabel={`${t('cloud.colCpu') || 'CPU'}`} rightLabel={`${cpuP}%`} />
                            <CloudUsageBar pct={memP} color="#a855f7" leftLabel={`${t('cloud.ram') || 'Memory'}`} rightLabel={m.mem_total ? `${cloudFmtBytes(m.mem_used)} / ${cloudFmtBytes(m.mem_total)}` : `${memP}%`} />
                            {m.disk_total ? <CloudUsageBar pct={diskP} color="#0ea5e9" leftLabel={`${t('cloud.disk') || 'Disk'}`} rightLabel={`${cloudFmtBytes(m.disk_used)} / ${cloudFmtBytes(m.disk_total)}`} /> : null}
                        </div>
                        <div className="cloud-node-foot">
                            {m.uptime ? <span><Icons.Clock /> {cloudFmtUptime(m.uptime)}</span> : null}
                            {m.cpuinfo?.cpus ? <span><Icons.Cpu /> {m.cpuinfo.cpus} cores</span> : null}
                            {m.loadavg ? <span><Icons.Activity /> {Array.isArray(m.loadavg) ? m.loadavg[0] : m.loadavg}</span> : null}
                        </div>
                    </div>
                            ))}
                        </div>
                    )}
                </div>
            );
        }

        // redesign: the page of a host. Its name, state and menu, then the tabs of the host window on the page
        // (NodeModal with `embedded`): summary, performance, network, disks, shell, tasks and the rest
        function CloudHostDetail({ name, metrics, act, isAdmin, host, onBack, renderNode, t }) {
            const info = cloudHostInfo(name, (metrics || {})[name], act, isAdmin, host, t);
            // the tabs of the host window are on the page already: its menu has no Manage host, nor a divider left over
            const menu = info.menu.filter(i => !i || i.id !== 'manage')
                .filter((i, k, all) => !(i && i.divider) || (k > 0 && k < all.length - 1 && !(all[k - 1] && all[k - 1].divider)));
            return (
                <div className="cloud-body" data-host-page={name}>
                    <div className="cloud-detail-head">
                        <button type="button" className="cloud-icon-btn cloud-back-btn" onClick={onBack} title={t('cloud.back') || 'Back'}><Icons.ArrowLeft /></button>
                        <span className="cloud-detail-icon"><Icons.Cpu /></span>
                        <div className="cloud-detail-titlewrap">
                            <h1 className="cloud-detail-title">{name}</h1>
                            <div className="cloud-detail-meta">
                                <CloudConnChip connected={info.online} t={t} />
                                {info.maint ? <span className="cloud-chip cloud-chip-warn">Maintenance</span> : null}
                                <span className="cloud-detail-id">{t('cloud.colCpu') || 'CPU'} {info.cpuP}% · {t('cloud.ram') || 'Memory'} {info.memP}%{info.m.uptime ? ' · ' + cloudFmtUptime(info.m.uptime) : ''}</span>
                            </div>
                        </div>
                        <div className="cloud-detail-actions">
                            {menu.length > 0 && <CloudActionMenu items={menu} triggerLabel={t('cloud.actions') || 'Actions'} label="Actions" />}
                        </div>
                    </div>
                    {renderNode(name)}
                </div>
            );
        }

        // ── resource pools ─────────────────────────────────────────
        function CloudPools({ pools, t }) {
            const list = Array.isArray(pools) ? pools : [];
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.pools') || 'Resource Pools'} sub={`${t('total') || 'Total'}: ${list.length}`} />
                    {list.length === 0 ? <div className="cloud-card"><CloudEmpty icon="Layers" title={t('cloud.noPools') || 'No resource pools'} /></div> : (
                        <div className="cloud-card-grid">
                            {list.map((p, i) => (
                                <div className="cloud-card cloud-pool-card" key={(p.poolid || 'pool') + '-' + i}>
                                    <div className="cloud-cluster-head"><span className="cloud-cluster-name"><Icons.Layers /> {p.poolid || '—'}</span></div>
                                    {p.comment ? <div className="cloud-cluster-host" style={{ fontFamily: 'inherit' }}>{p.comment}</div> : null}
                                    <div className="cloud-cluster-stats">
                                        <div><span className="cloud-cluster-stat-num">{p.vms != null ? p.vms : 0}</span><span className="cloud-cluster-stat-lbl">{t('cloud.guestsShort') || 'Guests'}</span></div>
                                        <div><span className="cloud-cluster-stat-num">{p.storage != null ? p.storage : 0}</span><span className="cloud-cluster-stat-lbl">{t('cloud.storage') || 'Storage'}</span></div>
                                        <div><span className="cloud-cluster-stat-num">{p.member_count != null ? p.member_count : (Array.isArray(p.members) ? p.members.length : 0)}</span><span className="cloud-cluster-stat-lbl">{t('cloud.members') || 'Members'}</span></div>
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            );
        }

        // ── tasks ──────────────────────────────────────────────────
        function CloudTasks({ tasks, t }) {
            const list = Array.isArray(tasks) ? tasks : [];
            const [query, setQuery] = React.useState('');
            const q = query.trim().toLowerCase();
            const view = q ? list.filter(tk => (tk.type || '').toLowerCase().includes(q) || taskTypeLabel(tk.type, t).toLowerCase().includes(q) || (tk.id || '').toLowerCase().includes(q) || (tk.node || '').toLowerCase().includes(q)) : list;
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.tasks') || 'Tasks'} sub={`${list.length} ${t('cloud.recent') || 'recent'}`} />
                    <div className="cloud-card cloud-table-card">
                        <div className="cloud-toolbar">
                            <div className="cloud-toolbar-left"><span className="cloud-toolbar-icon"><Icons.ClipboardList /></span><span className="cloud-toolbar-title">{t('cloud.tasks') || 'Tasks'}</span><span className="cloud-count-chip">{view.length}</span></div>
                            <div className="cloud-toolbar-right"><CloudSearch value={query} onChange={setQuery} placeholder={t('cloud.searchTasks') || 'Search task…'} /></div>
                        </div>
                        {view.length === 0 ? <CloudEmpty icon="ClipboardList" title={t('cloud.noTasks') || 'No tasks'} /> : (
                            <div className="cloud-table-scroll">
                                <table className="cloud-table">
                                    <thead><tr>
                                        <th>{t('cloud.colStatus') || 'Status'}</th><th>{t('cloud.colType') || 'Type'}</th><th>{t('cloud.colTarget') || 'Target'}</th>
                                        <th>{t('cloud.colNode') || 'Host'}</th><th>{t('cloud.colUser') || 'User'}</th><th>{t('cloud.colTime') || 'Started'}</th>
                                    </tr></thead>
                                    <tbody>
                                        {view.map((tk, i) => {
                                            const outcome = cloudTaskOutcome(tk);
                                            const ok = outcome === 'ok';
                                            const run = outcome === 'running';
                                            return (
                                                <tr className="cloud-table-row cloud-table-row-static" key={tk.upid || i}>
                                                    <td>{run ? <CloudPill color="#2f9fe0" bg="rgba(56,189,248,0.14)" border="rgba(56,189,248,0.36)" dot>{t('cloud.taskRunning') || 'Running'}</CloudPill>
                                                        : ok ? <CloudPill color="#1bbf8a" bg="rgba(45,212,167,0.16)" border="rgba(45,212,167,0.42)" dot>OK</CloudPill>
                                                        : outcome === 'warn' ? <CloudPill color="#d99a1e" bg="rgba(245,185,69,0.14)" border="rgba(245,185,69,0.4)" dot>{tk.exitstatus || tk.status}</CloudPill>
                                                        : <CloudPill color="#e0686c" bg="rgba(248,113,113,0.14)" border="rgba(248,113,113,0.36)" dot>{tk.exitstatus || tk.status || t('cloud.taskError') || 'Error'}</CloudPill>}</td>
                                                    <td title={tk.type || undefined}>{tk.type ? taskTypeLabel(tk.type, t) : '-'}</td>
                                                    <td className="cloud-table-mono">{tk.id || '—'}</td>
                                                    <td>{tk.node || '—'}</td>
                                                    <td className="cloud-cell-muted">{tk.pegaprox_user || tk.user || '—'}</td>
                                                    <td className="cloud-cell-muted">{cloudRelTime(tk.starttime)}</td>
                                                </tr>
                                            );
                                        })}
                                    </tbody>
                                </table>
                            </div>
                        )}
                    </div>
                </div>
            );
        }

        // ── shell (top-level entry) ────────────────────────────────
        // ── cloud-native feature sections (phase 2) ────────────────
        // NS 2026-06-11 — per-cluster feature parity with the classic layout, in
        // cloud card-grid style. Each section self-fetches the same /api it always
        // used; read-first, management actions follow once the look is signed off.
        function useCloudData(path) {
            const { getAuthHeaders } = useAuth();
            const [data, setData] = React.useState(null);
            const [loading, setLoading] = React.useState(true);
            const [err, setErr] = React.useState(null);
            // LW Oct 2026 (#828) - only the newest request for the current path may answer: a
            // slow one for the cluster shown before must not replace the data, set an error
            // or end the load
            const seqRef = React.useRef(0);
            const pathRef = React.useRef(path);      // whose data is held
            const currentRef = React.useRef(path);
            currentRef.current = path;
            const reload = React.useCallback(() => {
                // the reload a mutation kept from before the switch
                if (currentRef.current !== path) return;
                const seq = ++seqRef.current;
                if (pathRef.current !== path) { pathRef.current = path; setData(null); }
                if (!path) { setLoading(false); setErr(null); return; }
                setLoading(true); setErr(null);
                fetch(path, { headers: getAuthHeaders() })
                    .then(r => r.ok ? r.json() : Promise.reject(new Error('HTTP ' + r.status)))
                    .then(d => { if (seq !== seqRef.current) return; setData(d); setLoading(false); })
                    .catch(e => { if (seq !== seqRef.current) return; setErr(String(e && e.message || e)); setLoading(false); });
            }, [path]);
            React.useEffect(() => { reload(); return () => { seqRef.current++; }; }, [reload]);
            return { data, loading, err, reload };
        }
        function CloudSectionState({ loading, err, empty, emptyIcon, emptyTitle, emptyText, t, children }) {
            if (loading) return <div className="cloud-card"><div className="cloud-empty">{t('loading') || 'Loading…'}</div></div>;
            if (err) return <div className="cloud-card"><CloudEmpty icon="AlertTriangle" title={t('cloud.loadFail') || 'Could not load'} text={err} /></div>;
            if (empty) return <div className="cloud-card"><CloudEmpty icon={emptyIcon || 'Box'} title={emptyTitle} text={emptyText} /></div>;
            return children;
        }
        function cloudHead(p) { return <div className="cloud-toolbar"><div className="cloud-toolbar-left"><span className="cloud-toolbar-icon">{p.icon}</span><span className="cloud-toolbar-title">{p.title}</span><span className="cloud-count-chip">{p.count}</span></div>{p.right ? <div className="cloud-toolbar-right">{p.right}</div> : null}</div>; }
        // NS 2026-06-11 — mutation helper for the cloud sections (phase 3). POST/PUT/
        // DELETE with auth, optional confirm() for destructive ops, reload on success.
        // #625: `acts` is false on a standby, and the pages show their changing buttons
        // only with it; a refusal that still comes back says why, in the user's language.
        // True again on a standby that forwards; the active out of reach says so too.
        // A member that serves users names the leader in both. onDone runs once the server took it.
        function useCloudMutate(reload) {
            const { getAuthHeaders, haReadOnly, haServing } = useAuth();
            const { t } = useTranslation();
            const [busy, setBusy] = React.useState('');
            const run = React.useCallback((key, method, path, body, confirmMsg, onDone) => {
                if (confirmMsg && !window.confirm(confirmMsg)) return;
                setBusy(key);
                const opts = { method, headers: Object.assign({}, getAuthHeaders(), { 'Content-Type': 'application/json' }) };
                if (body !== undefined) opts.body = JSON.stringify(body);
                fetch(path, opts)
                    .then(r => r.ok ? r.json().catch(() => ({})) : r.json().catch(() => ({})).then(b => Promise.reject(
                        new Error(b && b.code === 'HA_STANDBY' ? (haServing ? t('pgHaServingRefused') : t('pgHaStandbyRefused'))
                            : b && b.code === 'HA_ACTIVE_UNREACHABLE' ? (haServing ? t('pgHaLeaderUnreachable') : t('pgHaActiveUnreachable'))
                            : PegaProxApiErrors.said(b, 'HTTP ' + r.status)))))
                    .then(() => { setBusy(''); if (onDone) onDone(); if (reload) reload(); })
                    .catch(e => { setBusy(''); window.alert('Action failed: ' + (e && e.message || e)); });
            }, [reload, t, haServing]);
            return { busy, run, acts: !haReadOnly };
        }
        function CloudRowActions({ children }) { return <td><div style={{ display: 'flex', gap: 4, justifyContent: 'flex-end' }}>{children}</div></td>; }

        // ── Backups (vzdump jobs) ──────────────────────────────────
        // LW Oct 2026 - the restore tests of the cluster under its backup jobs: how many guests
        // passed one recently, and the ones that did not. Read only; the schedule and what the
        // tests check are set in the classic views.
        const CLOUD_RT_PAGE = 25;
        function CloudRestoreTests({ clusterId, t }) {
            const { data, loading, err, reload } = useCloudData(clusterId ? `/api/clusters/${clusterId}/recovery-report` : null);
            // LW Oct 2026 - the share of critical and of all guests proven recoverable, from the assurance read
            const asr = useCloudData(clusterId ? `/api/clusters/${clusterId}/recovery-assurance` : null);
            const cov = (asr.data && asr.data.coverage) || null;
            const gapTotal = asr.data ? Object.values(asr.data.gap_counts || {}).reduce((x, y) => x + y, 0) : 0;
            const [page, setPage] = React.useState(0);
            const rows = ((data && data.guests) || []).filter(g => g.state !== 'ok');
            const sum = (data && data.summary) || {};
            const stateText = (s) => ({ stale: t('rtestStateStale'), failing: t('rtestStateFailing'), never: t('rtestStateNever'),
                rto_missed: t('rtestStateRto') })[s] || s;
            const chip = (s) => (s === 'failing' ? 'cloud-chip-err' : s === 'never' || s === 'stale' ? 'cloud-chip-warn' : 'cloud-chip-soft');
            const safePage = Math.min(page, Math.max(0, Math.ceil(rows.length / CLOUD_RT_PAGE) - 1));
            const kpis = [
                { icon: 'LifeBuoy', value: sum.total ?? 0, label: t('rtestTileTotal'), accent: '#6366f1' },
                { icon: 'CheckCircle', value: sum.ok ?? 0, label: t('rtestStateOk'), accent: '#22c55e' },
                { icon: 'XCircle', value: sum.failing ?? 0, label: t('rtestStateFailing'), accent: sum.failing ? '#ef4444' : '#14b8a6' },
                { icon: 'AlertTriangle', value: (sum.never ?? 0) + (sum.stale ?? 0), label: t('rtestCloudNotRecent'), accent: '#f59e0b' },
                ...(cov ? [
                    { icon: 'Shield', value: cov.critical.percent == null ? '-' : `${cov.critical.percent}%`, label: t('rasrCloudCritical'), accent: cov.critical.percent == null ? '#6b7280' : cov.critical.percent >= 90 ? '#22c55e' : '#ef4444', attr: 'critical' },
                    { icon: 'AlertTriangle', value: gapTotal, label: t('rasrCloudGaps'), accent: gapTotal ? '#f59e0b' : '#14b8a6', attr: 'gaps' },
                ] : []),
            ];
            return (
                <div data-rtest-cloud={clusterId}>
                    <CloudSectionTitle right={<span style={{ display: 'flex', gap: 8 }}>
                        <a className="cloud-link-btn" href={`/api/clusters/${clusterId}/recovery-report?format=csv`} download data-rtest-csv><Icons.Download /> {t('rtestExportCsv')}</a>
                        <a className="cloud-link-btn" href={`/api/clusters/${clusterId}/recovery-evidence`} download data-rasr-export="json"><Icons.Download /> {t('rasrExportJson')}</a>
                        <button type="button" className="cloud-link-btn" onClick={reload}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>
                    </span>}>{t('rtestTitle')}</CloudSectionTitle>
                    <CloudSectionState loading={loading} err={err} empty={!!data && !(data.guests || []).length} emptyIcon="LifeBuoy" emptyTitle={t('rtestNoGuests')} t={t}>
                        <div className="cloud-kpi-grid">{kpis.map((k, i) => <div key={i} style={{ display: 'contents' }} data-rasr-cloud-kpi={k.attr || ''}><CloudKpiCard icon={k.icon} value={k.value} label={k.label} accent={k.accent} /></div>)}</div>
                        {rows.length > 0 && (
                            <div className="cloud-card cloud-table-card">
                                {cloudHead({ icon: <Icons.LifeBuoy />, title: t('rtestCloudAttention'), count: rows.length })}
                                <div className="cloud-table-scroll"><table className="cloud-table">
                                    <thead><tr><th>{t('rtestColGuest')}</th><th>{t('rtestColState')}</th><th>{t('rtestColPassed')}</th><th>{t('rtestColFailure')}</th></tr></thead>
                                    <tbody>{rows.slice(safePage * CLOUD_RT_PAGE, (safePage + 1) * CLOUD_RT_PAGE).map(g => (
                                        <tr className="cloud-table-row cloud-table-row-static" key={g.vmid} data-rtest-row={g.vmid} data-state={g.state}>
                                            <td><span className="cloud-table-mono">{g.vmid}</span> {g.name || ''}</td>
                                            <td><span className={`cloud-chip ${chip(g.state)}`}>{stateText(g.state)}</span></td>
                                            <td className="cloud-cell-muted">{g.last_success_at ? new Date(g.last_success_at).toLocaleString() : t('rtestNever')}</td>
                                            <td className="cloud-cell-muted">{g.last_failure_cause || ''}</td>
                                        </tr>
                                    ))}</tbody>
                                </table></div>
                                <CloudPager page={safePage} pageSize={CLOUD_RT_PAGE} total={rows.length} onPage={setPage} />
                            </div>
                        )}
                    </CloudSectionState>
                </div>
            );
        }

        function CloudBackups({ clusterId, t }) {
            const { data, loading, err, reload } = useCloudData(clusterId ? `/api/clusters/${clusterId}/datacenter/backup` : null);
            const mut = useCloudMutate(reload);
            const [runsOf, setRunsOf] = React.useState(null);
            // LW Oct 2026 - Proxmox hands no last-run status with a job; the newest run of each
            // comes from the job history (.../last-runs), after the list itself and again
            // after every reload of it (Refresh, Run now)
            const listedAt = React.useMemo(() => (Array.isArray(data) && data.length ? Date.now() : 0), [data]);
            const last = useCloudData(clusterId && listedAt ? `/api/clusters/${clusterId}/datacenter/backup/last-runs?at=${listedAt}` : null);
            const lastRuns = (last.data && last.data.jobs) || {};
            const jobs = Array.isArray(data) ? data : [];
            const active = jobs.filter(j => Number(j.enabled) === 1 || j.enabled === true).length;
            const failed = jobs.filter(j => (lastRuns[j.id] || {}).state === 'failed').length;
            const runChip = (run) => {
                if (!run) return <span className="cloud-cell-muted">{last.loading ? '…' : '-'}</span>;
                const label = { ok: t('bkpRunsStateOk'), warning: t('bkpRunsStateWarning'), failed: t('failed'), running: t('bkpRunsStateRunning') }[run.state] || run.state;
                const cls = run.state === 'ok' ? 'cloud-chip-ok' : run.state === 'failed' ? 'cloud-chip-err' : 'cloud-chip-soft';
                const when = run.start ? new Date(run.start * 1000).toLocaleString() : '';
                return <span className={`cloud-chip ${cls}`} title={when} data-last-run={run.state}>{label}</span>;
            };
            const kpis = [
                { icon: 'Archive', value: jobs.length, label: t('cloud.bkpJobs') || 'Backup jobs', accent: '#6366f1' },
                { icon: 'CheckCircle', value: active, label: t('cloud.bkpActive') || 'Enabled', accent: '#22c55e' },
                { icon: failed ? 'XCircle' : 'Shield', value: failed, label: t('cloud.bkpFailed') || 'Failed last run', accent: failed ? '#ef4444' : '#14b8a6' },
            ];
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.backups') || 'Backups'} sub={t('cloud.backupsSub') || 'Scheduled backup jobs'}>
                        <button type="button" className="cloud-link-btn" onClick={reload}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>
                    </CloudPageHeader>
                    <CloudSectionState loading={loading} err={err} empty={!jobs.length} emptyIcon="Archive" emptyTitle={t('cloud.noBackups') || 'No backup jobs configured'} t={t}>
                        <div className="cloud-kpi-grid">{kpis.map((k, i) => <CloudKpiCard key={i} icon={k.icon} value={k.value} label={k.label} accent={k.accent} />)}</div>
                        <div className="cloud-card cloud-table-card">
                            {cloudHead({ icon: <Icons.Archive />, title: t('cloud.backups') || 'Backups', count: jobs.length })}
                            <div className="cloud-table-scroll"><table className="cloud-table">
                                <thead><tr><th>{t('cloud.colSchedule') || 'Schedule'}</th><th>{t('cloud.colGuests') || 'Guests'}</th><th>{t('cloud.colStorage') || 'Storage'}</th><th>{t('cloud.colMode') || 'Mode'}</th><th>{t('cloud.colStatus') || 'Status'}</th><th>{t('cloud.colState') || 'State'}</th><th style={{ textAlign: 'right' }}>{t('cloud.colActions') || ''}</th></tr></thead>
                                <tbody>{jobs.map((j, i) => {
                                    return (<tr className="cloud-table-row cloud-table-row-static" key={j.id || i}>
                                        <td className="cloud-table-mono">{j.schedule || '—'}</td>
                                        <td>{(Number(j.all) === 1) ? <span className="cloud-chip cloud-chip-soft">{t('cloud.allGuests') || 'All guests'}</span> : <span className="cloud-table-mono">{j.vmid || '—'}</span>}</td>
                                        <td>{j.storage || '—'}</td>
                                        <td className="cloud-cell-muted">{j.mode || 'snapshot'}{j.compress && j.compress !== '0' ? ' · ' + j.compress : ''}</td>
                                        <td>{runChip(lastRuns[j.id])}</td>
                                        <td>{(Number(j.enabled) === 1 || j.enabled === true) ? <CloudConnChip connected={true} t={t} /> : <CloudConnChip connected={false} t={t} />}</td>
                                        <CloudRowActions>
                                            {mut.acts && (<>
                                            <CloudIconBtn icon="Play" title={t('cloud.runNow') || 'Run now'} onClick={() => mut.run('r' + j.id, 'POST', `/api/clusters/${clusterId}/datacenter/backup/${j.id}/run`)} />
                                            <CloudIconBtn icon="Power" title={(Number(j.enabled) === 1 || j.enabled === true) ? (t('disable') || 'Disable') : (t('enable') || 'Enable')} onClick={() => mut.run('t' + j.id, 'PUT', `/api/clusters/${clusterId}/datacenter/backup/${j.id}`, { enabled: (Number(j.enabled) === 1 || j.enabled === true) ? 0 : 1 })} />
                                            <CloudIconBtn icon="Trash2" danger title={t('delete') || 'Delete'} onClick={() => mut.run('d' + j.id, 'DELETE', `/api/clusters/${clusterId}/datacenter/backup/${j.id}`, undefined, (t('cloud.confirmDelBackup') || 'Delete this backup job?'))} />
                                            </>)}
                                            <CloudIconBtn icon="Clock" title={t('bkpRunsHistory') || 'Run history'} onClick={() => setRunsOf(j)} />
                                        </CloudRowActions>
                                    </tr>);
                                })}</tbody>
                            </table></div>
                        </div>
                    </CloudSectionState>
                    <CloudRestoreTests clusterId={clusterId} t={t} />
                    {runsOf && <BackupJobRunsModal clusterId={clusterId} job={runsOf} onClose={() => setRunsOf(null)} />}
                </div>
            );
        }

        // ── Firewall (datacenter rules) ────────────────────────────
        function CloudFirewall({ clusterId, t }) {
            const { data, loading, err, reload } = useCloudData(clusterId ? `/api/clusters/${clusterId}/datacenter/firewall/rules` : null);
            const mut = useCloudMutate(reload);
            const rules = Array.isArray(data) ? data : (data && Array.isArray(data.rules) ? data.rules : []);
            const inn = rules.filter(r => (r.type || '').toLowerCase() === 'in').length;
            const out = rules.filter(r => (r.type || '').toLowerCase() === 'out').length;
            const kpis = [
                { icon: 'Shield', value: rules.length, label: t('cloud.fwRules') || 'Rules', accent: '#6366f1' },
                { icon: 'Lock', value: inn, label: t('cloud.fwIn') || 'Inbound', accent: '#0ea5e9' },
                { icon: 'Globe', value: out, label: t('cloud.fwOut') || 'Outbound', accent: '#a855f7' },
            ];
            const actChip = a => { const u = (a || '').toUpperCase(); const cls = u === 'ACCEPT' ? 'cloud-chip-ok' : (u === 'DROP' || u === 'REJECT') ? 'cloud-chip-err' : 'cloud-chip-soft'; return <span className={'cloud-chip ' + cls}>{u || '—'}</span>; };
            const [showNew, setShowNew] = React.useState(false);
            const [form, setForm] = React.useState({ type: 'in', action: 'ACCEPT', proto: '', dport: '', source: '', dest: '', comment: '' });
            const submitNew = () => {
                if (!clusterId) { window.alert(t('cloud.noClusterSel') || 'No cluster selected.'); return; }
                const body = { type: form.type, action: form.action, enable: 1 };
                ['proto', 'dport', 'source', 'dest', 'comment'].forEach(k => { if (String(form[k]).trim()) body[k] = String(form[k]).trim(); });
                // the hint under the field says why
                if (fwIcmpTypeProblem(body.proto, body.dport)) return;
                // Guard against an unconstrained ACCEPT rule (no proto/port/source/dest = allow-all).
                const constrained = ['proto', 'dport', 'source', 'dest'].some(k => body[k]);
                if (form.action === 'ACCEPT' && !constrained) {
                    if (!window.confirm(t('cloud.fwAllowAllWarn') || 'This ACCEPT rule matches ALL traffic (no protocol, port, source or destination set). Create this allow-all rule anyway?')) return;
                }
                // LW Nov 2026 - the dialog and what was typed stay until Proxmox VE took the rule
                mut.run('newrule', 'POST', `/api/clusters/${clusterId}/datacenter/firewall/rules`, fwIcmpTypeInBody(body), undefined, () => {
                    setShowNew(false); setForm({ type: 'in', action: 'ACCEPT', proto: '', dport: '', source: '', dest: '', comment: '' });
                });
            };
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.firewall') || 'Firewall'} sub={t('cloud.firewallSub') || 'Datacenter firewall rules'}>
                        {mut.acts && <button type="button" className="cloud-link-btn" onClick={() => setShowNew(true)}><Icons.Plus /> {t('cloud.newRule') || 'New rule'}</button>}
                        <button type="button" className="cloud-link-btn" onClick={reload}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>
                    </CloudPageHeader>
                    <CloudSectionState loading={loading} err={err} empty={!rules.length} emptyIcon="Shield" emptyTitle={t('cloud.noFwRules') || 'No datacenter firewall rules'} t={t}>
                        <div className="cloud-kpi-grid">{kpis.map((k, i) => <CloudKpiCard key={i} icon={k.icon} value={k.value} label={k.label} accent={k.accent} />)}</div>
                        <div className="cloud-card cloud-table-card">
                            {cloudHead({ icon: <Icons.Shield />, title: t('cloud.firewall') || 'Firewall', count: rules.length })}
                            <div className="cloud-table-scroll"><table className="cloud-table">
                                <thead><tr><th>#</th><th>{t('cloud.colDir') || 'Direction'}</th><th>{t('cloud.colAction') || 'Action'}</th><th>{t('cloud.colProto') || 'Protocol'}</th><th>{t('cloud.colPort') || 'Port'}</th><th>{t('cloud.colSource') || 'Source'}</th><th>{t('cloud.colDest') || 'Dest'}</th><th>{t('cloud.colComment') || 'Comment'}</th><th>{t('cloud.colState') || 'State'}</th><th style={{ textAlign: 'right' }}>{t('cloud.colActions') || ''}</th></tr></thead>
                                <tbody>{rules.map((r, i) => { const problems = fwRuleProblems(r); return (<tr className="cloud-table-row cloud-table-row-static" key={r.pos != null ? r.pos : i} data-fw-rule={r.pos}>
                                    <td className="cloud-cell-muted">{r.pos != null ? r.pos : i}</td>
                                    <td><span className="cloud-chip cloud-chip-soft">{(r.type || '').toUpperCase() || '—'}</span></td>
                                    <td>{actChip(r.action)}</td>
                                    <td className="cloud-table-mono">{r.proto || '—'}</td>
                                    {r['icmp-type'] && !r.dport ? <td className="cloud-table-mono">{r['icmp-type']}</td> : (
                                    <td className="cloud-table-mono">{r.dport || '—'}</td>
                                    )}
                                    <td className="cloud-table-mono">{r.source || '—'}</td>
                                    <td className="cloud-table-mono">{r.dest || '—'}</td>
                                    <td className="cloud-cell-muted">{r.comment || ''}{problems.length > 0 && <div className="text-xs text-red-400" data-fw-invalid-why={r.pos}>{t('fwRuleSkipped')} {problems.join('; ')}
                                        <div className="cloud-cell-muted" data-fw-invalid-fix="">{t('fwRuleInvalidFix')}</div></div>}</td>
                                    <td>{problems.length > 0 ? <span className="cloud-chip cloud-chip-err" title={[...problems, t('fwRuleInvalidFix')].join('\n')} data-fw-invalid="">{t('fwRuleInvalid')}</span>
                                        : (Number(r.enable) === 1 || r.enable === true) ? <CloudConnChip connected={true} t={t} /> : <CloudConnChip connected={false} t={t} />}</td>
                                    <CloudRowActions>
                                        {mut.acts && (<>
                                        <CloudIconBtn icon="Power" title={(Number(r.enable) === 1 || r.enable === true) ? (t('disable') || 'Disable') : (t('enable') || 'Enable')} onClick={() => mut.run('t' + r.pos, 'PUT', `/api/clusters/${clusterId}/datacenter/firewall/rules/${r.pos}`, { enable: (Number(r.enable) === 1 || r.enable === true) ? 0 : 1 })} />
                                        <CloudIconBtn icon="Trash2" danger title={t('delete') || 'Delete'} onClick={() => mut.run('d' + r.pos, 'DELETE', `/api/clusters/${clusterId}/datacenter/firewall/rules/${r.pos}`, undefined, (t('cloud.confirmDelRule') || 'Delete this firewall rule?'))} />
                                        </>)}
                                    </CloudRowActions>
                                </tr>); })}</tbody>
                            </table></div>
                        </div>
                    </CloudSectionState>
                    {showNew && (
                        <CloudModal title={t('cloud.newRule') || 'New rule'} onClose={() => setShowNew(false)} onSubmit={submitNew} submitLabel={t('create') || 'Create'} t={t}>
                            <div style={{ display: 'flex', gap: 10 }}>
                                <CloudField label={t('cloud.colDir') || 'Direction'}><select className="cloud-input" value={form.type} onChange={e => setForm({ ...form, type: e.target.value })}><option value="in">in</option><option value="out">out</option></select></CloudField>
                                <CloudField label={t('cloud.colAction') || 'Action'}><select className="cloud-input" value={form.action} onChange={e => setForm({ ...form, action: e.target.value })}>{['ACCEPT', 'DROP', 'REJECT'].map(a => <option key={a} value={a}>{a}</option>)}</select></CloudField>
                            </div>
                            <div style={{ display: 'flex', gap: 10 }}>
                                <CloudField label={t('cloud.colProto') || 'Protocol'}><input className="cloud-input" value={form.proto} onChange={e => setForm({ ...form, proto: e.target.value })} placeholder="tcp" /></CloudField>
                                <CloudField label={fwIcmpTypes(form.proto) ? t('fwIcmpType') : (t('cloud.destPort') || 'Destination port')}>
                                    <input className="cloud-input" value={form.dport} onChange={e => setForm({ ...form, dport: e.target.value })}
                                        placeholder={fwIcmpTypes(form.proto) ? t('fwIcmpTypePlaceholder') : '22'} list={fwIcmpTypes(form.proto) ? 'cloud-fw-icmp-types' : undefined} />
                                    <FwIcmpTypeHint proto={form.proto} dport={form.dport.trim()} listId="cloud-fw-icmp-types" />
                                </CloudField>
                            </div>
                            <div style={{ display: 'flex', gap: 10 }}>
                                <CloudField label={t('cloud.colSource') || 'Source'}><input className="cloud-input" value={form.source} onChange={e => setForm({ ...form, source: e.target.value })} placeholder="0.0.0.0/0" /></CloudField>
                                <CloudField label={t('cloud.colDest') || 'Dest'}><input className="cloud-input" value={form.dest} onChange={e => setForm({ ...form, dest: e.target.value })} /></CloudField>
                            </div>
                            <CloudField label={t('cloud.colComment') || 'Comment'}><input className="cloud-input" value={form.comment} onChange={e => setForm({ ...form, comment: e.target.value })} /></CloudField>
                        </CloudModal>
                    )}
                </div>
            );
        }


        // ── PBS (backup servers) ───────────────────────────────────
        // LW Nov 2026 - the servers come from the dashboard, which polls them; a card opens the PBS
        // view of Modern (renderPbsView) with its datastores, tasks, jobs and reports
        function CloudPBS({ pbs, t }) {
            const p_ = pbs || {};
            const list = Array.isArray(p_.servers) ? p_.servers : [];
            if (p_.selected && p_.renderView) {
                return (
                    <div className="cloud-body" data-cloud-pbs-view>
                        <div style={{ marginBottom: 12 }}>
                            <button type="button" className="cloud-link-btn" onClick={p_.close}><Icons.ArrowLeft /> {t('backupServers') || 'Backup Servers'}</button>
                        </div>
                        <div className="cloud-mounted">{p_.renderView()}</div>
                    </div>
                );
            }
            const online = list.filter(p => p.connected).length;
            const kpis = [
                { icon: 'Server', value: list.length, label: t('cloud.pbsServers') || 'PBS servers', accent: '#6366f1' },
                { icon: online === list.length && list.length ? 'CheckCircle' : 'AlertTriangle', value: `${online}/${list.length}`, label: t('cloud.pbsOnline') || 'Online', accent: online === list.length ? '#22c55e' : '#f59e0b' },
            ];
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('backupServers') || 'Backup Servers'} sub={t('cloud.pbsSub') || 'Proxmox Backup Server targets'}>
                        {p_.refresh && <button type="button" className="cloud-link-btn" onClick={p_.refresh}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>}
                        {p_.add && <button type="button" className="cloud-btn cloud-btn-primary" onClick={p_.add} data-cloud-add-pbs><Icons.Plus /> {t('addPbsServer') || 'Add Backup Server'}</button>}
                    </CloudPageHeader>
                    <CloudSectionState loading={false} err={null} empty={!list.length} emptyIcon="Server" emptyTitle={t('cloud.noPbs') || 'No backup servers configured'} t={t}>
                        <div className="cloud-kpi-grid">{kpis.map((k, i) => <CloudKpiCard key={i} icon={k.icon} value={k.value} label={k.label} accent={k.accent} />)}</div>
                        <div className="cloud-card-grid">{list.map((p, i) => (
                            <div className="cloud-card" key={p.id || i} role="button" tabIndex={0} data-cloud-pbs-card={p.id}
                                style={{ cursor: p_.open ? 'pointer' : undefined }}
                                onClick={() => p_.open && p_.open(p)}
                                onKeyDown={(e) => { if (p_.open && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); p_.open(p); } }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                                    <span style={{ display: 'inline-flex' }}><Icons.Server /></span>
                                    <strong>{p.name || p.host || 'PBS'}</strong>
                                    <span style={{ marginLeft: 'auto' }}><CloudConnChip connected={!!p.connected} t={t} /></span>
                                </div>
                                <div className="cloud-util-breakdown">
                                    <div className="cloud-util-row"><span>{t('cloud.colHost') || 'Host'}</span><span className="cloud-table-mono">{p.host || '—'}:{p.port || 8007}</span></div>
                                    <div className="cloud-util-row"><span>{t('cloud.colClusters') || 'Linked clusters'}</span><span>{Array.isArray(p.linked_clusters) ? p.linked_clusters.length : (p.linked_clusters || 0)}</span></div>
                                    {p.last_error ? <div className="cloud-util-row"><span>{t('cloud.colError') || 'Last error'}</span><span className="cloud-cell-muted" style={{ color: '#ef4444' }}>{String(p.last_error).slice(0, 60)}</span></div> : null}
                                </div>
                            </div>
                        ))}</div>
                    </CloudSectionState>
                </div>
            );
        }


        // ── Ceph ───────────────────────────────────────────────────
        function CloudCeph({ clusterId, t }) {
            const { data, loading, err, reload } = useCloudData(clusterId ? `/api/clusters/${clusterId}/datacenter/ceph` : null);
            const c = data || {};
            const notAvail = !c.available;
            const mons = Array.isArray(c.mon) ? c.mon : [];
            const osds = Array.isArray(c.osd) ? c.osd : [];
            const pools = Array.isArray(c.pools) ? c.pools : [];
            // #735 (mdobprv-lab) — flattened CRUSH-tree OSD entries carry status:"up", not a boolean
            // up; the node/datacenter Ceph UIs already key on o.status. Count that, keep o.up fallback.
            const osdUp = osds.filter(o => String(o.status || '').toLowerCase() === 'up' || o.up === 1 || o.up === true).length;
            // #735 — Proxmox /ceph/status returns health as an OBJECT ({status:"HEALTH_OK",...}); pull the
            // scalar out first, or String(health) renders as "[object Object]".
            const _healthRaw = (c.status && (c.status.health || c.status.health_status)) || c.health || 'unknown';
            const health = (_healthRaw && typeof _healthRaw === 'object') ? (_healthRaw.status || _healthRaw.health_status || 'unknown') : _healthRaw;
            const kpis = [
                { icon: 'Heart', value: String(health).toUpperCase(), label: t('cloud.cephHealth') || 'Health', accent: /ok|healthy/i.test(String(health)) ? '#22c55e' : '#f59e0b' },
                { icon: 'Database', value: mons.length, label: t('cloud.cephMons') || 'Monitors', accent: '#6366f1' },
                { icon: 'HardDrive', value: `${osdUp}/${osds.length}`, label: t('cloud.cephOsds') || 'OSDs up', accent: '#0ea5e9' },
                { icon: 'Layers', value: pools.length, label: t('cloud.cephPools') || 'Pools', accent: '#a855f7' },
            ];
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.ceph') || 'Ceph'} sub={t('cloud.cephSub') || 'Distributed storage'}>
                        <button type="button" className="cloud-link-btn" onClick={reload}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>
                    </CloudPageHeader>
                    <CloudSectionState loading={loading} err={err || (c.read_failed ? t('cephReadFailedDesc') : null)} empty={notAvail} emptyIcon="Database" emptyTitle={t('cloud.cephNA') || 'Ceph is not configured on this cluster'} t={t}>
                        <div className="cloud-kpi-grid">{kpis.map((k, i) => <CloudKpiCard key={i} icon={k.icon} value={k.value} label={k.label} accent={k.accent} />)}</div>
                        {pools.length ? (
                            <div className="cloud-card cloud-table-card">
                                {cloudHead({ icon: <Icons.Layers />, title: t('cloud.cephPools') || 'Pools', count: pools.length })}
                                <div className="cloud-table-scroll"><table className="cloud-table">
                                    <thead><tr><th>{t('cloud.colName') || 'Name'}</th><th>{t('cloud.colSize') || 'Size'}</th><th>PG</th><th>{t('cloud.colUsage') || 'Usage'}</th></tr></thead>
                                    <tbody>{pools.map((p, i) => (<tr className="cloud-table-row cloud-table-row-static" key={p.pool_name || p.name || i}>
                                        <td>{p.pool_name || p.name || '—'}</td>
                                        <td className="cloud-table-mono">{p.size != null ? p.size : '—'}</td>
                                        <td className="cloud-table-mono">{p.pg_num != null ? p.pg_num : '—'}</td>
                                        <td>{Number(p.bytes_total) > 0 ? <CloudUsageBar pct={Math.round(Number(p.bytes_used) / Number(p.bytes_total) * 100)} leftLabel={cloudFmtBytes(p.bytes_used)} rightLabel={cloudFmtBytes(p.bytes_total)} /> : <span className="cloud-cell-muted">—</span>}</td>
                                    </tr>))}</tbody>
                                </table></div>
                            </div>
                        ) : null}
                    </CloudSectionState>
                </div>
            );
        }

        // ── SDN ────────────────────────────────────────────────────
        // simple centered modal used by the cloud-native CRUD views
        function CloudModal({ title, onClose, onSubmit, submitLabel, children, t }) {
            return (
                <div className="cloud-modal-overlay" style={{ position: 'fixed', inset: 0, zIndex: 70, display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'rgba(0,0,0,0.55)' }} onClick={onClose}>
                    <div className="cloud-card" style={{ width: 'min(460px,92vw)', padding: 0 }} onClick={e => e.stopPropagation()}>
                        {cloudHead({ icon: <Icons.Plus />, title, right: <CloudIconBtn icon="X" title={t('close') || 'Close'} onClick={onClose} /> })}
                        <form onSubmit={(e) => { e.preventDefault(); onSubmit(); }}>
                            <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>{children}</div>
                            <div className="cloud-modal-footer" style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, padding: '12px 16px', borderTop: '1px solid var(--cloud-divider)' }}>
                                <button type="button" className="cloud-link-btn" onClick={onClose}>{t('cancel') || 'Cancel'}</button>
                                <button type="submit" className="cloud-btn cloud-btn-primary">{submitLabel || (t('create') || 'Create')}</button>
                            </div>
                        </form>
                    </div>
                </div>
            );
        }
        function CloudField({ label, children }) {
            return <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '.8rem', color: 'var(--cloud-text-secondary)' }}>{label}{children}</label>;
        }

        function CloudSDN({ clusterId, t }) {
            const { data, loading, err, reload } = useCloudData(clusterId ? `/api/clusters/${clusterId}/datacenter/sdn` : null);
            const mut = useCloudMutate(reload);
            const s = data || {};
            const base = `/api/clusters/${clusterId}/datacenter/sdn`;
            const zones = Array.isArray(s.zones) ? s.zones : [];
            const vnets = Array.isArray(s.vnets) ? s.vnets : [];
            const subnets = Array.isArray(s.subnets) ? s.subnets : [];
            const controllers = Array.isArray(s.controllers) ? s.controllers : [];
            const notAvail = !s.available && !zones.length && !vnets.length;
            const [modal, setModal] = React.useState(null); // 'zone' | 'vnet'
            const [zForm, setZForm] = React.useState({ zone: '', type: 'vlan', bridge: '', peers: '', controller: '' });
            const [vForm, setVForm] = React.useState({ vnet: '', zone: '' });
            const submitZone = () => {
                if (!clusterId) { window.alert(t('cloud.noClusterSel') || 'No cluster selected.'); return; }
                const body = { zone: zForm.zone.trim(), type: zForm.type };
                if (zForm.type === 'vlan' || zForm.type === 'qinq') body.bridge = zForm.bridge.trim();
                if (zForm.type === 'vxlan') body.peers = zForm.peers.trim();
                if (zForm.type === 'evpn') body.controller = zForm.controller.trim();
                if (!body.zone) return;
                mut.run('addzone', 'POST', `${base}/zones`, body); setModal(null); setZForm({ zone: '', type: 'vlan', bridge: '', peers: '', controller: '' });
            };
            const submitVnet = () => {
                if (!clusterId) { window.alert(t('cloud.noClusterSel') || 'No cluster selected.'); return; }
                if (!vForm.vnet.trim() || !vForm.zone) return;
                mut.run('addvnet', 'POST', `${base}/vnets`, { vnet: vForm.vnet.trim(), zone: vForm.zone }); setModal(null); setVForm({ vnet: '', zone: '' });
            };
            const [sForm, setSForm] = React.useState({ vnet: '', subnet: '', gateway: '', snat: false });
            const submitSubnet = () => {
                if (!clusterId) { window.alert(t('cloud.noClusterSel') || 'No cluster selected.'); return; }
                if (!sForm.vnet || !sForm.subnet.trim()) return;
                const body = { subnet: sForm.subnet.trim(), snat: sForm.snat ? 1 : 0 };
                if (sForm.gateway.trim()) body.gateway = sForm.gateway.trim();
                mut.run('addsubnet', 'POST', `${base}/vnets/${sForm.vnet}/subnets`, body); setModal(null); setSForm({ vnet: '', subnet: '', gateway: '', snat: false });
            };
            const kpis = [
                { icon: 'Globe', value: zones.length, label: t('cloud.sdnZones') || 'Zones', accent: '#6366f1' },
                { icon: 'Network', value: vnets.length, label: t('cloud.sdnVnets') || 'VNets', accent: '#14b8a6' },
                { icon: 'Layers', value: subnets.length, label: t('cloud.sdnSubnets') || 'Subnets', accent: '#a855f7' },
                { icon: 'Settings', value: controllers.length, label: t('cloud.sdnControllers') || 'Controllers', accent: '#0ea5e9' },
            ];
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.sdn') || 'SDN'} sub={t('cloud.sdnSub') || 'Software-defined networking'}>
                        <button type="button" className="cloud-link-btn" onClick={reload}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>
                    </CloudPageHeader>
                    <CloudSectionState loading={loading} err={err} empty={notAvail} emptyIcon="Network" emptyTitle={t('cloud.sdnNA') || 'SDN is not configured on this cluster'} t={t}>
                        {s.pending && mut.acts ? (
                            <div className="cloud-card" style={{ padding: '10px 14px', display: 'flex', alignItems: 'center', gap: 10, borderLeft: '3px solid #eab308' }}>
                                <Icons.AlertTriangle />
                                <span style={{ flex: 1 }}>{t('cloud.sdnPending') || 'You have unapplied SDN changes.'}</span>
                                <button type="button" className="cloud-btn cloud-btn-primary" onClick={() => mut.run('apply', 'POST', `${base}/apply`)}>{t('cloud.applySDN') || 'Apply'}</button>
                            </div>
                        ) : null}
                        <div className="cloud-kpi-grid">{kpis.map((k, i) => <CloudKpiCard key={i} icon={k.icon} value={k.value} label={k.label} accent={k.accent} />)}</div>

                        <div className="cloud-card cloud-table-card">
                            {cloudHead({ icon: <Icons.Globe />, title: t('cloud.sdnZones') || 'Zones', count: zones.length, right: mut.acts ? <button type="button" className="cloud-link-btn" onClick={() => setModal('zone')}><Icons.Plus /> {t('cloud.addZone') || 'Add zone'}</button> : null })}
                            {zones.length ? <div className="cloud-table-scroll"><table className="cloud-table">
                                <thead><tr><th>{t('cloud.colName') || 'Name'}</th><th>{t('cloud.colType') || 'Type'}</th><th>MTU</th><th>{t('cloud.colNodes') || 'Nodes'}</th><th>{t('cloud.colState') || 'State'}</th><th style={{ textAlign: 'right' }}></th></tr></thead>
                                <tbody>{zones.map((z, i) => (<tr className="cloud-table-row cloud-table-row-static" key={z.zone || i}>
                                    <td>{z.zone || z.name || '—'}</td><td className="cloud-table-mono">{z.type || '—'}</td><td className="cloud-cell-muted">{z.mtu || '—'}</td><td className="cloud-cell-muted">{z.nodes || '—'}</td>
                                    <td><span className="cloud-chip cloud-chip-soft">{z.state || z.status || 'ok'}</span></td>
                                    <CloudRowActions>{mut.acts && (<><CloudIconBtn icon="Trash2" danger title={t('delete') || 'Delete'} onClick={() => mut.run('dz' + (z.zone), 'DELETE', `${base}/zones/${z.zone}`, undefined, (t('cloud.confirmDelZone') || 'Delete this zone?'))} /></>)}</CloudRowActions>
                                </tr>))}</tbody>
                            </table></div> : <div className="cloud-empty" style={{ padding: 14 }}>{t('cloud.noZones') || 'No zones.'}</div>}
                        </div>

                        <div className="cloud-card cloud-table-card">
                            {cloudHead({ icon: <Icons.Network />, title: t('cloud.sdnVnets') || 'VNets', count: vnets.length, right: mut.acts ? <button type="button" className="cloud-link-btn" onClick={() => setModal('vnet')}><Icons.Plus /> {t('cloud.addVnet') || 'Add VNet'}</button> : null })}
                            {vnets.length ? <div className="cloud-table-scroll"><table className="cloud-table">
                                <thead><tr><th>{t('cloud.colName') || 'Name'}</th><th>{t('cloud.sdnZone') || 'Zone'}</th><th>{t('cloud.colTag') || 'Tag'}</th><th>{t('cloud.colAlias') || 'Alias'}</th><th style={{ textAlign: 'right' }}></th></tr></thead>
                                <tbody>{vnets.map((v, i) => (<tr className="cloud-table-row cloud-table-row-static" key={v.vnet || i}>
                                    <td>{v.vnet || '—'}</td><td className="cloud-cell-muted">{v.zone || '—'}</td><td className="cloud-table-mono">{v.tag || '—'}</td><td className="cloud-cell-muted">{v.alias || '—'}</td>
                                    <CloudRowActions>{mut.acts && (<><CloudIconBtn icon="Trash2" danger title={t('delete') || 'Delete'} onClick={() => mut.run('dv' + v.vnet, 'DELETE', `${base}/vnets/${v.vnet}`, undefined, (t('cloud.confirmDelVnet') || 'Delete this VNet?'))} /></>)}</CloudRowActions>
                                </tr>))}</tbody>
                            </table></div> : <div className="cloud-empty" style={{ padding: 14 }}>{t('cloud.noVnets') || 'No VNets.'}</div>}
                        </div>

                        <div className="cloud-card cloud-table-card">
                            {cloudHead({ icon: <Icons.Layers />, title: t('cloud.sdnSubnets') || 'Subnets', count: subnets.length, right: vnets.length && mut.acts ? <button type="button" className="cloud-link-btn" onClick={() => setModal('subnet')}><Icons.Plus /> {t('cloud.addSubnet') || 'Add subnet'}</button> : null })}
                            {subnets.length ? <div className="cloud-table-scroll"><table className="cloud-table">
                                    <thead><tr><th>CIDR</th><th>{t('cloud.colGateway') || 'Gateway'}</th><th>DHCP</th><th>SNAT</th><th>{t('cloud.sdnVnet') || 'VNet'}</th><th style={{ textAlign: 'right' }}></th></tr></thead>
                                    <tbody>{subnets.map((sn, i) => (<tr className="cloud-table-row cloud-table-row-static" key={(sn.subnet || i)}>
                                        <td className="cloud-table-mono">{sn.subnet || sn.cidr || '—'}</td><td className="cloud-cell-muted">{sn.gateway || '—'}</td><td className="cloud-cell-muted">{sn.dhcp || 'none'}</td>
                                        <td>{(Number(sn.snat) === 1 || sn.snat === true) ? <span className="cloud-chip cloud-chip-ok">on</span> : <span className="cloud-cell-muted">off</span>}</td>
                                        <td className="cloud-cell-muted">{sn.vnet || '—'}</td>
                                        <CloudRowActions>{mut.acts && (<>{sn.vnet ? <CloudIconBtn icon="Trash2" danger title={t('delete') || 'Delete'} onClick={() => mut.run('ds' + (sn.subnet), 'DELETE', `${base}/vnets/${sn.vnet}/subnets/${encodeURIComponent(sn.subnet)}`, undefined, (t('cloud.confirmDelSubnet') || 'Delete this subnet?'))} /> : null}</>)}</CloudRowActions>
                                    </tr>))}</tbody>
                                </table></div> : <div className="cloud-empty" style={{ padding: 14 }}>{vnets.length ? (t('cloud.noSubnets') || 'No subnets.') : (t('cloud.subnetsNeedVnet') || 'Create a VNet first.')}</div>}
                        </div>
                    </CloudSectionState>

                    {modal === 'zone' && (
                        <CloudModal title={t('cloud.addZone') || 'Add zone'} onClose={() => setModal(null)} onSubmit={submitZone} submitLabel={t('create') || 'Create'} t={t}>
                            <CloudField label={t('cloud.zoneName') || 'Zone ID'}><input className="cloud-input" value={zForm.zone} onChange={e => setZForm({ ...zForm, zone: e.target.value })} placeholder="zone1" maxLength={8} /></CloudField>
                            <CloudField label={t('cloud.colType') || 'Type'}><select className="cloud-input" value={zForm.type} onChange={e => setZForm({ ...zForm, type: e.target.value })}>{['simple', 'vlan', 'qinq', 'vxlan', 'evpn'].map(x => <option key={x} value={x}>{x}</option>)}</select></CloudField>
                            {(zForm.type === 'vlan' || zForm.type === 'qinq') && <CloudField label={t('cloud.zoneBridge') || 'Bridge'}><input className="cloud-input" value={zForm.bridge} onChange={e => setZForm({ ...zForm, bridge: e.target.value })} placeholder="vmbr0" /></CloudField>}
                            {zForm.type === 'vxlan' && <CloudField label={t('cloud.zonePeers') || 'Peers (comma-sep IPs)'}><input className="cloud-input" value={zForm.peers} onChange={e => setZForm({ ...zForm, peers: e.target.value })} placeholder="10.0.0.1,10.0.0.2" /></CloudField>}
                            {zForm.type === 'evpn' && <CloudField label={t('cloud.zoneController') || 'Controller'}><input className="cloud-input" value={zForm.controller} onChange={e => setZForm({ ...zForm, controller: e.target.value })} /></CloudField>}
                        </CloudModal>
                    )}
                    {modal === 'vnet' && (
                        <CloudModal title={t('cloud.addVnet') || 'Add VNet'} onClose={() => setModal(null)} onSubmit={submitVnet} submitLabel={t('create') || 'Create'} t={t}>
                            <CloudField label={t('cloud.vnetName') || 'VNet ID'}><input className="cloud-input" value={vForm.vnet} onChange={e => setVForm({ ...vForm, vnet: e.target.value })} placeholder="vnet1" maxLength={8} /></CloudField>
                            <CloudField label={t('cloud.sdnZone') || 'Zone'}><select className="cloud-input" value={vForm.zone} onChange={e => setVForm({ ...vForm, zone: e.target.value })}><option value="">—</option>{zones.map(z => <option key={z.zone} value={z.zone}>{z.zone}</option>)}</select></CloudField>
                        </CloudModal>
                    )}
                    {modal === 'subnet' && (
                        <CloudModal title={t('cloud.addSubnet') || 'Add subnet'} onClose={() => setModal(null)} onSubmit={submitSubnet} submitLabel={t('create') || 'Create'} t={t}>
                            <CloudField label={t('cloud.sdnVnet') || 'VNet'}><select className="cloud-input" value={sForm.vnet} onChange={e => setSForm({ ...sForm, vnet: e.target.value })}><option value="">—</option>{vnets.map(v => <option key={v.vnet} value={v.vnet}>{v.vnet}</option>)}</select></CloudField>
                            <CloudField label={'CIDR'}><input className="cloud-input" value={sForm.subnet} onChange={e => setSForm({ ...sForm, subnet: e.target.value })} placeholder="10.0.10.0/24" /></CloudField>
                            {/* JB Nov 2026 - no DHCP pick here: a PVE subnet has no dhcp property (dhcp=dnsmasq is the
                                zone's) and refused the create with it; its range is dhcp-range */}
                            <CloudField label={t('cloud.colGateway') || 'Gateway'}><input className="cloud-input" value={sForm.gateway} onChange={e => setSForm({ ...sForm, gateway: e.target.value })} placeholder="10.0.10.1" /></CloudField>
                            <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '.85rem', color: 'var(--cloud-text-secondary)' }}><input type="checkbox" checked={sForm.snat} onChange={e => setSForm({ ...sForm, snat: e.target.checked })} /> SNAT</label>
                        </CloudModal>
                    )}
                </div>
            );
        }

        // ── Monitoring (health + metric servers) ───────────────────
        function CloudMonitoring({ clusterId, t }) {
            const health = useCloudData(clusterId ? `/api/clusters/${clusterId}/health` : null);
            const servers = useCloudData(clusterId ? `/api/clusters/${clusterId}/datacenter/metric-servers` : null);
            const h = health.data || {};
            const srv = Array.isArray(servers.data) ? servers.data : [];
            const score = h.score != null ? Math.round(h.score) : null;
            const band = h.band || '';
            const issues = Array.isArray(h.issues) ? h.issues : [];
            const kpis = [
                { icon: 'Heart', value: score != null ? score + '%' : '—', label: (t('cloud.healthScore') || 'Health score') + (band ? ' · ' + band : ''), accent: score == null ? '#64748b' : score >= 85 ? '#22c55e' : score >= 60 ? '#f59e0b' : '#ef4444' },
                { icon: 'AlertTriangle', value: issues.length, label: t('cloud.healthIssues') || 'Issues', accent: issues.length ? '#f59e0b' : '#14b8a6' },
                { icon: 'BarChart', value: srv.length, label: t('cloud.metricServers') || 'Metric servers', accent: '#6366f1' },
            ];
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.monitoring') || 'Monitoring'} sub={t('cloud.monitoringSub') || 'Cluster health & metric export'}>
                        <button type="button" className="cloud-link-btn" onClick={() => { health.reload(); servers.reload(); }}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>
                    </CloudPageHeader>
                    <CloudSectionState loading={health.loading} err={health.err} empty={false} t={t}>
                        <div className="cloud-kpi-grid">{kpis.map((k, i) => <CloudKpiCard key={i} icon={k.icon} value={k.value} label={k.label} accent={k.accent} />)}</div>
                        {issues.length ? (
                            <div className="cloud-card">
                                <CloudSectionTitle>{t('cloud.healthIssues') || 'Issues'}</CloudSectionTitle>
                                <div className="cloud-util-breakdown">{issues.slice(0, 12).map((iss, i) => (
                                    <div className="cloud-util-row" key={i}><span>{(iss && (iss.message || iss.title || iss.factor)) || String(iss)}</span><span className="cloud-cell-muted">{iss && (iss.severity || iss.impact) || ''}</span></div>
                                ))}</div>
                            </div>
                        ) : null}
                        <div className="cloud-card cloud-table-card">
                            {cloudHead({ icon: <Icons.BarChart />, title: t('cloud.metricServers') || 'Metric servers', count: srv.length })}
                            {srv.length === 0 ? <CloudEmpty icon="BarChart" title={t('cloud.noMetricServers') || 'No external metric servers configured'} /> : (
                                <div className="cloud-table-scroll"><table className="cloud-table">
                                    <thead><tr><th>{t('cloud.colName') || 'Name'}</th><th>{t('cloud.colType') || 'Type'}</th><th>{t('cloud.colTarget') || 'Target'}</th></tr></thead>
                                    <tbody>{srv.map((m, i) => (<tr className="cloud-table-row cloud-table-row-static" key={m.id || i}>
                                        <td>{m.id || m.name || '—'}</td>
                                        <td className="cloud-table-mono">{m.type || '—'}</td>
                                        <td className="cloud-table-mono">{(m.server || '') + (m.port ? ':' + m.port : '')}</td>
                                    </tr>))}</tbody>
                                </table></div>
                            )}
                        </div>
                    </CloudSectionState>
                </div>
            );
        }

        // ── Replication (native + cross-cluster) ───────────────────
        function CloudReplication({ clusterId, t }) {
            const native = useCloudData(clusterId ? `/api/clusters/${clusterId}/datacenter/replication` : null);
            const cross = useCloudData('/api/cross-cluster-replications');
            const mut = useCloudMutate(native.reload);
            const njobs = Array.isArray(native.data) ? native.data : [];
            const cjobs = Array.isArray(cross.data) ? cross.data : [];
            const failing = njobs.filter(j => Number(j.fail_count) > 0 || (j.error && String(j.error).trim())).length;
            const kpis = [
                { icon: 'Copy', value: njobs.length, label: t('cloud.replNative') || 'Native replication', accent: '#6366f1' },
                { icon: 'Cloud', value: cjobs.length, label: t('cloud.replCross') || 'Cross-cluster', accent: '#14b8a6' },
                { icon: failing ? 'XCircle' : 'CheckCircle', value: failing, label: t('cloud.replFailing') || 'Failing', accent: failing ? '#ef4444' : '#22c55e' },
            ];
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cloud.replication') || 'Replication'} sub={t('cloud.replicationSub') || 'Storage replication jobs'}>
                        <button type="button" className="cloud-link-btn" onClick={() => { native.reload(); cross.reload(); }}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>
                    </CloudPageHeader>
                    <CloudSectionState loading={native.loading} err={native.err} empty={!njobs.length && !cjobs.length} emptyIcon="Copy" emptyTitle={t('cloud.noRepl') || 'No replication jobs'} t={t}>
                        <div className="cloud-kpi-grid">{kpis.map((k, i) => <CloudKpiCard key={i} icon={k.icon} value={k.value} label={k.label} accent={k.accent} />)}</div>
                        {njobs.length ? (
                            <div className="cloud-card cloud-table-card">
                                {cloudHead({ icon: <Icons.Copy />, title: t('cloud.replNative') || 'Native replication', count: njobs.length })}
                                <div className="cloud-table-scroll"><table className="cloud-table">
                                    <thead><tr><th>{t('cloud.colJob') || 'Job'}</th><th>{t('cloud.colTarget') || 'Target'}</th><th>{t('cloud.colSchedule') || 'Schedule'}</th><th>{t('cloud.colLastSync') || 'Last sync'}</th><th>{t('cloud.colState') || 'State'}</th><th style={{ textAlign: 'right' }}>{t('cloud.colActions') || ''}</th></tr></thead>
                                    <tbody>{njobs.map((j, i) => (<tr className="cloud-table-row cloud-table-row-static" key={j.id || i}>
                                        <td className="cloud-table-mono">{j.id || '—'}</td>
                                        <td className="cloud-table-mono">{j.target || '—'}</td>
                                        <td className="cloud-table-mono">{j.schedule || '—'}</td>
                                        <td>{j.last_sync ? cloudRelTime(j.last_sync) : '—'}</td>
                                        <td>{(j.error && String(j.error).trim()) ? <span className="cloud-chip cloud-chip-err">error</span> : (Number(j.disable) === 1 ? <CloudConnChip connected={false} t={t} /> : <CloudConnChip connected={true} t={t} />)}</td>
                                        <CloudRowActions>
                                            {mut.acts && (<>
                                            <CloudIconBtn icon="Play" title={t('cloud.runNow') || 'Run now'} onClick={() => mut.run('r' + j.id, 'POST', `/api/clusters/${clusterId}/replication/${j.id}/run`)} />
                                            </>)}
                                        </CloudRowActions>
                                    </tr>))}</tbody>
                                </table></div>
                            </div>
                        ) : null}
                        {cjobs.length ? (
                            <div className="cloud-card cloud-table-card">
                                {cloudHead({ icon: <Icons.Cloud />, title: t('cloud.replCross') || 'Cross-cluster', count: cjobs.length })}
                                <div className="cloud-table-scroll"><table className="cloud-table">
                                    <thead><tr><th>{t('cloud.colName') || 'Name'}</th><th>{t('cloud.colSource') || 'Source'}</th><th>{t('cloud.colTarget') || 'Target'}</th><th>{t('cloud.colSchedule') || 'Schedule'}</th><th>{t('cloud.colStatus') || 'Status'}</th></tr></thead>
                                    <tbody>{cjobs.map((j, i) => (<tr className="cloud-table-row cloud-table-row-static" key={j.id || i}>
                                        <td>{j.name || j.id || '—'}</td>
                                        <td className="cloud-table-mono">{j.source_cluster || '—'}</td>
                                        <td className="cloud-table-mono">{j.target_cluster || '—'}</td>
                                        <td className="cloud-table-mono">{j.schedule || '—'}</td>
                                        <td><span className="cloud-chip cloud-chip-soft">{j.status || (j.enabled ? 'enabled' : 'disabled')}</span></td>
                                    </tr>))}</tbody>
                                </table></div>
                            </div>
                        ) : null}
                    </CloudSectionState>
                </div>
            );
        }


        // LW Oct 2026 (#625) - the HA page of this layout shows the Proxmox HA groups
        // (ProxmoxHaSection, since aed792d CloudHA above is no longer mounted). What the
        // node HA settings of the cluster warn about gets one line each on top of it: an
        // agent of an earlier PegaProx on a node, and unsafe two-node recovery. Nothing at
        // all when neither applies, or the server does not report them.
        function CloudHaNodeNotes({ clusterId, t, authFetch }) {
            const [ha, setHa] = React.useState(null);
            React.useEffect(() => {
                let gone = false;
                setHa(null);
                if (!clusterId || !authFetch) return undefined;
                authFetch(`${API_URL}/clusters/${clusterId}/ha/status`)
                    .then(r => (r && r.ok ? r.json() : null))
                    .then(d => { if (!gone) setHa(d); })
                    .catch(() => {});
                return () => { gone = true; };
            }, [clusterId]);
            if (!ha || !ha.enabled) return null;
            const sbp = ha.split_brain_prevention || {};
            const fa = ha.fence_agent || {};
            const outdated = Array.isArray(fa.outdated) ? fa.outdated : [];
            const unsafe = sbp.unsafe_two_node_recovery === true;
            // LW Oct 2026 (#625) - guests an interrupted recovery left moved or held: started or
            // dismissed in the HA settings of the other layouts, this one only says so
            const left = [...new Set((Array.isArray(ha.interrupted_recoveries) ? ha.interrupted_recoveries : [])
                .flatMap(r => [...(r.moved || []), ...(r.held || []), ...(r.guests_open || [])]))];
            if (!outdated.length && !unsafe && !left.length) return null;
            const line = { display: 'flex', alignItems: 'center', gap: 8, fontSize: 13 };
            return (
                <div className="cloud-card" data-ha-node-cloud
                    style={{ marginBottom: 16, borderLeft: `3px solid ${unsafe ? '#f87171' : '#f59e0b'}` }}>
                    {unsafe && (
                        <div data-ha-node-cloud-line="unsafe" title={sbp.unsafe_two_node_warning || undefined}
                            style={{ ...line, color: 'var(--cloud-error, #f87171)' }}>
                            <span style={{ display: 'inline-flex' }}><Icons.AlertTriangle /></span>
                            <span><strong>{t('haNodeUnsafeSwitch')}</strong>: {t('enabled')}</span>
                        </div>
                    )}
                    {outdated.length > 0 && (
                        <div data-ha-node-cloud-line="outdated" title={fa.outdated_warning || undefined}
                            style={{ ...line, color: 'var(--cloud-warning, #e0a82e)', marginTop: unsafe ? 6 : 0 }}>
                            <span style={{ display: 'inline-flex' }}><Icons.AlertTriangle /></span>
                            <span><strong>{t('haNodeCloudOutdated')}</strong>: {outdated.join(', ')}</span>
                        </div>
                    )}
                    {left.length > 0 && (
                        <div data-ha-node-cloud-line="interrupted" title={t('haNodeIrCloudHint')}
                            style={{ ...line, color: 'var(--cloud-warning, #e0a82e)', marginTop: unsafe || outdated.length ? 6 : 0 }}>
                            <span style={{ display: 'inline-flex' }}><Icons.AlertTriangle /></span>
                            <span><strong>{t('haNodeIrTitle')}</strong>: {left.join(', ')} - {t('haNodeIrCloudHint')}</span>
                        </div>
                    )}
                </div>
            );
        }

        // Portal Proxmox UI: page footer - product line + the required legal notice
        // (AGPL-3.0 §7(b), see NOTICE). No sponsor slots: they loaded images from upstream
        // servers on every page view.
        function CloudSponsorFooter({ t }) {
            return (
                <footer className="cloud-sponsors" style={{ marginTop: 28, paddingTop: 14, borderTop: '1px solid rgba(127,127,127,0.18)', textAlign: 'center' }}>
                    <div style={{ fontSize: 12, opacity: 0.6 }}>{PRODUCT_NAME} {PEGAPROX_VERSION}</div>
                    <LegalNotice style={{marginTop: 6}} />
                </footer>
            );
        }


        function CloudScripts({ clusterId, t }) {
            const { data, loading, err, reload } = useCloudData(clusterId ? `/api/clusters/${clusterId}/scripts` : null);
            const mut = useCloudMutate(reload);
            const rows = Array.isArray(data) ? data : (data && Array.isArray(data.scripts) ? data.scripts : []);
            const [out, setOut] = React.useState(null);
            const [showNew, setShowNew] = React.useState(false);
            const [form, setForm] = React.useState({ name: '', description: '', type: 'bash', target_nodes: 'all', content: '' });
            const [runFor, setRunFor] = React.useState(null);
            const [pw, setPw] = React.useState('');
            const viewOutput = (s) => {
                fetch(`/api/clusters/${clusterId}/scripts/${s.id}/output`).then(r => r.ok ? r.json() : null)
                    .then(d => setOut({ name: s.name, text: (d && (d.output || d.stdout || d.result)) || '(no output)' }))
                    .catch(() => setOut({ name: s.name, text: 'Failed to load output.' }));
            };
            const submitNew = () => {
                if (!form.name.trim() || !form.content.trim()) return;
                mut.run('newscript', 'POST', `/api/clusters/${clusterId}/scripts`, { name: form.name.trim(), description: form.description.trim(), type: form.type, target_nodes: form.target_nodes.trim() || 'all', content: form.content });
                setShowNew(false); setForm({ name: '', description: '', type: 'bash', target_nodes: 'all', content: '' });
            };
            const submitRun = () => { if (!pw) return; mut.run('run' + runFor.id, 'POST', `/api/clusters/${clusterId}/scripts/${runFor.id}/run`, { password: pw }); setRunFor(null); setPw(''); };
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('customScripts') || 'Scripts'} sub={t('cloud.scriptsSub') || 'Custom cluster scripts'}>
                        {mut.acts && <button type="button" className="cloud-link-btn" onClick={() => setShowNew(true)}><Icons.Plus /> {t('cloud.newScript') || 'New script'}</button>}
                        <button type="button" className="cloud-link-btn" onClick={reload}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>
                    </CloudPageHeader>
                    <CloudSectionState loading={loading} err={err} empty={!rows.length} emptyIcon="Terminal" emptyTitle={t('cloud.noScripts') || 'No scripts'} t={t}>
                        <div className="cloud-card cloud-table-card">
                            {cloudHead({ icon: <Icons.Terminal />, title: t('customScripts') || 'Scripts', count: rows.length })}
                            <div className="cloud-table-scroll"><table className="cloud-table">
                                <thead><tr><th>{t('name') || 'Name'}</th><th>{t('type') || 'Type'}</th><th>{t('cloud.colTarget') || 'Target'}</th><th>{t('cloud.colLastRun') || 'Last run'}</th><th>{t('cloud.colStatus') || 'Status'}</th><th style={{ textAlign: 'right' }}></th></tr></thead>
                                <tbody>{rows.map((s, i) => {
                                    const st = String(s.last_status || '').toLowerCase();
                                    const ok = st.indexOf('ok') >= 0 || st.indexOf('success') >= 0;
                                    return (<tr className="cloud-table-row cloud-table-row-static" key={s.id || i}>
                                        <td>{s.name}{s.description ? <div className="cloud-cell-muted" style={{ fontSize: '.75rem' }}>{s.description}</div> : null}</td>
                                        <td><span className="cloud-chip cloud-chip-soft">{s.type || 'bash'}</span></td>
                                        <td className="cloud-cell-muted">{s.target_nodes || 'all'}</td>
                                        <td className="cloud-cell-muted">{s.last_run || '—'}</td>
                                        <td>{s.last_status ? (ok ? <span className="cloud-chip cloud-chip-ok">{s.last_status}</span> : <span className="cloud-chip cloud-chip-err">{s.last_status}</span>) : <span className="cloud-cell-muted">—</span>}</td>
                                        <CloudRowActions>
                                            {mut.acts && <CloudIconBtn icon="Play" title={t('cloud.runNow') || 'Run now'} onClick={() => setRunFor(s)} />}
                                            <CloudIconBtn icon="FileText" title={t('cloud.viewOutput') || 'Output'} onClick={() => viewOutput(s)} />
                                            {mut.acts && <CloudIconBtn icon="Trash2" danger title={t('delete') || 'Delete'} onClick={() => mut.run('d' + s.id, 'DELETE', `/api/clusters/${clusterId}/scripts/${s.id}`, undefined, (t('cloud.confirmDelScript') || 'Delete this script?'))} />}
                                        </CloudRowActions>
                                    </tr>);
                                })}</tbody>
                            </table></div>
                        </div>
                        {out && (
                            <div className="cloud-card" style={{ padding: 12 }}>
                                <CloudSectionTitle right={<CloudIconBtn icon="X" title="Close" onClick={() => setOut(null)} />}>{out.name} — {t('cloud.output') || 'Output'}</CloudSectionTitle>
                                <pre style={{ whiteSpace: 'pre-wrap', fontSize: '.8rem', maxHeight: '40vh', overflow: 'auto', background: 'var(--cloud-surface-2)', padding: 10, borderRadius: 6, marginTop: 8 }}>{out.text}</pre>
                            </div>
                        )}
                    </CloudSectionState>
                    {showNew && (
                        <CloudModal title={t('cloud.newScript') || 'New script'} onClose={() => setShowNew(false)} onSubmit={submitNew} submitLabel={t('create') || 'Create'} t={t}>
                            <CloudField label={t('name') || 'Name'}><input className="cloud-input" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="cleanup-logs" /></CloudField>
                            <CloudField label={t('description') || 'Description'}><input className="cloud-input" value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} /></CloudField>
                            <div style={{ display: 'flex', gap: 10 }}>
                                <CloudField label={t('type') || 'Type'}><select className="cloud-input" value={form.type} onChange={e => setForm({ ...form, type: e.target.value })}><option value="bash">bash</option><option value="python">python</option></select></CloudField>
                                <CloudField label={t('cloud.colTarget') || 'Target nodes'}><input className="cloud-input" value={form.target_nodes} onChange={e => setForm({ ...form, target_nodes: e.target.value })} placeholder="all" /></CloudField>
                            </div>
                            <CloudField label={t('cloud.scriptContent') || 'Script'}><textarea className="cloud-input" style={{ minHeight: 140, fontFamily: 'monospace' }} value={form.content} onChange={e => setForm({ ...form, content: e.target.value })} placeholder={form.type === 'python' ? '#!/usr/bin/env python3' : '#!/bin/bash'} /></CloudField>
                        </CloudModal>
                    )}
                    {runFor && (
                        <CloudModal title={(t('cloud.runNow') || 'Run') + ' — ' + runFor.name} onClose={() => { setRunFor(null); setPw(''); }} onSubmit={submitRun} submitLabel={t('cloud.runNow') || 'Run now'} t={t}>
                            <div className="cloud-cell-muted" style={{ fontSize: '.8rem' }}>{t('cloud.runScriptHint') || 'Runs on the target nodes over SSH. Confirm with the node root password.'}</div>
                            <CloudField label={t('password') || 'Node password'}><input className="cloud-input" type="password" value={pw} onChange={e => setPw(e.target.value)} autoFocus /></CloudField>
                        </CloudModal>
                    )}
                </div>
            );
        }

        function CloudSchedules({ clusterId, t }) {
            const { data, loading, err, reload } = useCloudData('/api/schedules');
            const mut = useCloudMutate(reload);
            const all = Array.isArray(data) ? data : (data && Array.isArray(data.schedules) ? data.schedules : []);
            const rows = clusterId ? all.filter(s => !s.cluster_id || String(s.cluster_id) === String(clusterId)) : all;
            const isOn = (s) => Number(s.enabled) === 1 || s.enabled === true;
            const [showNew, setShowNew] = React.useState(false);
            const [form, setForm] = React.useState({ vmid: '', vm_type: 'qemu', action: 'start', schedule_type: 'daily', time: '03:00', date: '' });
            const submitNew = () => {
                if (!String(form.vmid).trim() || !form.time) return;
                const body = { cluster_id: clusterId, vmid: Number(form.vmid), vm_type: form.vm_type, action: form.action, schedule_type: form.schedule_type, time: form.time };
                if (form.schedule_type === 'once' && form.date) body.date = form.date;
                // JB Nov 2026 - weekly was on offer with nothing to pick the days with, and the route wants them
                if (form.schedule_type === 'weekly') {
                    if (!(form.days || []).length) return;
                    body.days = form.days;
                }
                mut.run('newsched', 'POST', '/api/schedules', body);
                setShowNew(false); setForm({ vmid: '', vm_type: 'qemu', action: 'start', schedule_type: 'daily', time: '03:00', date: '' });
            };
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('scheduledActions') || 'Schedules'} sub={t('cloud.schedulesSub') || 'Time-based VM actions'}>
                        {mut.acts && <button type="button" className="cloud-link-btn" onClick={() => setShowNew(true)}><Icons.Plus /> {t('cloud.newSchedule') || 'New schedule'}</button>}
                        <button type="button" className="cloud-link-btn" onClick={reload}><Icons.RefreshCw /> {t('refresh') || 'Refresh'}</button>
                    </CloudPageHeader>
                    <CloudSectionState loading={loading} err={err} empty={!rows.length} emptyIcon="Clock" emptyTitle={t('cloud.noSchedules') || 'No schedules'} t={t}>
                        <div className="cloud-card cloud-table-card">
                            {cloudHead({ icon: <Icons.Clock />, title: t('scheduledActions') || 'Schedules', count: rows.length })}
                            <div className="cloud-table-scroll"><table className="cloud-table">
                                <thead><tr><th>{t('cloud.colTarget') || 'Target'}</th><th>{t('cloud.colAction') || 'Action'}</th><th>{t('cloud.colWhen') || 'Schedule'}</th><th>{t('cloud.colLastRun') || 'Last run'}</th><th>{t('cloud.colState') || 'State'}</th><th style={{ textAlign: 'right' }}></th></tr></thead>
                                <tbody>{rows.map((s, i) => (
                                    <tr className="cloud-table-row cloud-table-row-static" key={s.id || i}>
                                        <td className="cloud-table-mono">{s.vmid ? '#' + s.vmid : (s.target || '—')}{s.vm_type ? ' · ' + s.vm_type : ''}</td>
                                        <td><span className="cloud-chip cloud-chip-soft">{s.action || '—'}</span></td>
                                        <td className="cloud-cell-muted">{[s.schedule_type, s.time, s.date, s.cron].filter(Boolean).join(' ') || '—'}</td>
                                        <td className="cloud-cell-muted">{s.last_run || s.last_run_at || '—'}</td>
                                        <td><CloudConnChip connected={isOn(s)} t={t} /></td>
                                        <CloudRowActions>
                                            {mut.acts && (<>
                                            <CloudIconBtn icon="Power" title={isOn(s) ? (t('disable') || 'Disable') : (t('enable') || 'Enable')} onClick={() => mut.run('t' + s.id, 'PUT', `/api/schedules/${s.id}`, { enabled: isOn(s) ? 0 : 1 })} />
                                            <CloudIconBtn icon="Trash2" danger title={t('delete') || 'Delete'} onClick={() => mut.run('d' + s.id, 'DELETE', `/api/schedules/${s.id}`, undefined, (t('cloud.confirmDelSchedule') || 'Delete this schedule?'))} />
                                            </>)}
                                        </CloudRowActions>
                                    </tr>
                                ))}</tbody>
                            </table></div>
                        </div>
                    </CloudSectionState>
                    {showNew && (
                        <CloudModal title={t('cloud.newSchedule') || 'New schedule'} onClose={() => setShowNew(false)} onSubmit={submitNew} submitLabel={t('create') || 'Create'} t={t}>
                            <div style={{ display: 'flex', gap: 10 }}>
                                <CloudField label={'VMID'}><input className="cloud-input" type="number" value={form.vmid} onChange={e => setForm({ ...form, vmid: e.target.value })} placeholder="100" /></CloudField>
                                <CloudField label={t('type') || 'Type'}><select className="cloud-input" value={form.vm_type} onChange={e => setForm({ ...form, vm_type: e.target.value })}><option value="qemu">qemu</option><option value="lxc">lxc</option></select></CloudField>
                            </div>
                            <CloudField label={t('cloud.colAction') || 'Action'}><select className="cloud-input" value={form.action} onChange={e => setForm({ ...form, action: e.target.value })}>{['start', 'stop', 'shutdown', 'reboot', 'snapshot'].map(a => <option key={a} value={a}>{a}</option>)}</select></CloudField>
                            <div style={{ display: 'flex', gap: 10 }}>
                                <CloudField label={t('cloud.colWhen') || 'Schedule'}><select className="cloud-input" value={form.schedule_type} onChange={e => setForm({ ...form, schedule_type: e.target.value })}>{['once', 'daily', 'weekly', 'weekdays', 'weekends'].map(x => <option key={x} value={x}>{x}</option>)}</select></CloudField>
                                <CloudField label={t('cloud.colTime') || 'Time'}><input className="cloud-input" type="time" value={form.time} onChange={e => setForm({ ...form, time: e.target.value })} /></CloudField>
                            </div>
                            {/* not a CloudField: a wrapping label would hand every click on the caption or gap to the first checkbox */}
                            {form.schedule_type === 'weekly' && <div style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '.8rem', color: 'var(--cloud-text-secondary)' }}>
                                <span>{t('days') || 'Days'}</span>
                                <div data-cloud-sched-days="" style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                                    {['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'].map(d => (
                                        <label key={d} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                                            <input type="checkbox" data-cloud-sched-day={d} checked={(form.days || []).includes(d)}
                                                onChange={e => setForm({ ...form, days: e.target.checked ? [...(form.days || []), d] : (form.days || []).filter(x => x !== d) })} />
                                            {t(d)}
                                        </label>
                                    ))}
                                </div>
                            </div>}
                            {form.schedule_type === 'once' && <CloudField label={t('cloud.colDate') || 'Date'}><input className="cloud-input" type="date" value={form.date} onChange={e => setForm({ ...form, date: e.target.value })} /></CloudField>}
                        </CloudModal>
                    )}
                </div>
            );
        }

        // the order of the CVE table and of its PDF: the worst first. A level the table does not
        // know ("not yet assigned") stays beside medium, as the scanner of the classic layouts kept it;
        // what Debian calls unimportant comes last
        const CLOUD_CVE_ORDER = { critical: 0, high: 1, medium: 2, low: 3, negligible: 4, unimportant: 4 };
        function cloudCveRank(p) {
            const level = String((p && (p.severity || p.urgency)) || '').toLowerCase();
            return level in CLOUD_CVE_ORDER ? CLOUD_CVE_ORDER[level] : CLOUD_CVE_ORDER.medium;
        }
        function cloudCveSorted(list) {
            // a stable sort over a copy: the scan's own order stays within a level
            return (Array.isArray(list) ? list : []).map((p, i) => [p, i])
                .sort((a, b) => (cloudCveRank(a[0]) - cloudCveRank(b[0])) || (a[1] - b[1])).map(x => x[0]);
        }

        function CloudCVE({ clusterId, clusterName, t }) {
            const { haReadOnly } = useAuth();
            const [res, setRes] = React.useState(null);
            const [busy, setBusy] = React.useState(false);
            const [err, setErr] = React.useState(null);
            const scan = () => {
                setBusy(true); setErr(null);
                fetch(`/api/clusters/${clusterId}/reports/cve-scan`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest' }, body: '{}' })
                    .then(r => r.ok ? r.json() : Promise.reject(new Error('HTTP ' + r.status)))
                    .then(d => { setRes(d); setBusy(false); })
                    .catch(e => { setErr(String(e && e.message || e)); setBusy(false); });
            };
            const nodes = React.useMemo(() => {
                if (!res) return [];
                if (Array.isArray(res.results)) return res.results;
                if (Array.isArray(res.nodes)) return res.nodes;
                if (res.nodes && typeof res.nodes === 'object') return Object.entries(res.nodes).map(([node, v]) => ({ node, ...(v || {}) }));
                return [];
            }, [res]);
            // JB Nov 2026 - packages is always there and holds pending updates, so an empty one hid the CVEs behind it and a
            // node with CVEs read as clean. Without debsecan the security updates are the closest there is
            const nodeVulns = (n) => cloudCveSorted(n.cves && n.cves.length ? n.cves
                : (n.vulnerabilities && n.vulnerabilities.length ? n.vulnerabilities
                : (n.debsecan_available ? [] : (n.packages || []).filter(p => p.security))));
            const totalVulns = nodes.reduce((a, n) => a + (nodeVulns(n).length || Number(n.count) || 0), 0);
            // the report as a PDF: a table per node that has findings, the worst first
            const exportPdf = () => {
                const blocks = [
                    { type: 'stats', data: [
                        { label: t('cloud.cveVulns') || 'Vulnerabilities', value: String(totalVulns), color: '#dc3232' },
                        { label: t('cloud.colNodes') || 'Nodes', value: String(nodes.length), color: '#3c82c8' },
                    ] },
                    { type: 'spacer', height: 4 },
                ];
                nodes.forEach(n => {
                    const pkgs = nodeVulns(n);
                    if (!pkgs.length) return;
                    blocks.push({
                        type: 'table',
                        title: `${n.node || ''}: ${pkgs.length}`,
                        columns: [t('cloud.colPackage') || 'Package', t('cloud.colInstalled') || 'Installed', 'CVE', t('cloud.colSeverity') || 'Severity'],
                        rows: pkgs.map(p => [p.package || p.pkg || p.name || '-', p.installed || p.version || p.current || '-',
                            p.cve || p.id || '-', p.severity || p.urgency || '-']),
                    });
                });
                generatePegaProxPDF({
                    title: t('cveScanner') || 'CVE Scanner',
                    subtitle: t('cloud.cveSub') || 'Package vulnerability scan (debsecan)',
                    clusterName,
                    filename: `portal-proxmox-cve-${clusterName || 'cluster'}-${new Date().toISOString().slice(0, 10)}.pdf`,
                    content: blocks,
                });
            };
            return (
                <div className="cloud-body">
                    <CloudPageHeader title={t('cveScanner') || 'CVE Scanner'} sub={t('cloud.cveSub') || 'Package vulnerability scan (debsecan)'}>
                        {res && !busy && <button type="button" className="cloud-btn" onClick={exportPdf} data-cve-pdf><Icons.Download /> PDF</button>}
                        {!haReadOnly && <button type="button" className="cloud-btn cloud-btn-primary" onClick={scan} disabled={busy}>{busy ? (t('cloud.scanning') || 'Scanning…') : (t('cloud.runScan') || 'Run scan')}</button>}
                    </CloudPageHeader>
                    {err && <div className="cloud-card"><CloudEmpty icon="AlertTriangle" title={t('cloud.scanFailed') || 'Scan failed'} text={err} /></div>}
                    {!res && !busy && !err && <div className="cloud-card"><CloudEmpty icon="Shield" title={t('cloud.cveIdle') || 'No scan yet'} text={t('cloud.cveHint') || 'Run a scan to check node packages for known CVEs (needs debsecan on the nodes).'} /></div>}
                    {busy && <div className="cloud-card"><div className="cloud-empty">{t('cloud.scanning') || 'Scanning…'}</div></div>}
                    {res && !busy && (
                        <React.Fragment>
                            <div className="cloud-kpi-grid">
                                <CloudKpiCard icon="Cpu" value={nodes.length} label={t('cloud.colNodes') || 'Nodes'} accent="#6366f1" />
                                <CloudKpiCard icon={totalVulns ? 'AlertTriangle' : 'Shield'} value={totalVulns} label={t('cloud.cveVulns') || 'Vulnerabilities'} accent={totalVulns ? '#ef4444' : '#22c55e'} />
                            </div>
                            {nodes.map((n, i) => {
                                const pkgs = nodeVulns(n);
                                return (
                                    <div className="cloud-card cloud-table-card" key={n.node || i}>
                                        {/* LW Oct 2026 - the scan time in browser time, on the user's 12h/24h setting, as Modern showed it */}
                                        {cloudHead({ icon: <Icons.Cpu />, title: n.node || ('node ' + i), count: pkgs.length,
                                            right: n.timestamp ? <span className="cloud-cell-muted" data-cve-scanned>{t('scannedAt') || 'Scanned at'}: {fmtTime(n.timestamp)}</span> : null })}
                                        {n.error ? <div className="cloud-empty" style={{ padding: 14 }}>{n.error}</div> : (pkgs.length ? <div className="cloud-table-scroll"><table className="cloud-table">
                                            <thead><tr><th>{t('cloud.colPackage') || 'Package'}</th><th>{t('cloud.colInstalled') || 'Installed'}</th><th>CVE</th><th>{t('cloud.colSeverity') || 'Severity'}</th></tr></thead>
                                            <tbody>{pkgs.slice(0, 200).map((p, j) => { const level = p.severity || p.urgency; const sev = String(level || '').toLowerCase(); return (<tr className="cloud-table-row cloud-table-row-static" key={j}>
                                                <td className="cloud-table-mono">{p.package || p.pkg || p.name || '—'}</td>
                                                <td className="cloud-cell-muted">{p.installed || p.version || p.current || '—'}</td>
                                                <td className="cloud-table-mono">{/^CVE-\d{4}-\d+$/.test(p.cve || p.id || '')
                                                    ? <a href={`https://nvd.nist.gov/vuln/detail/${p.cve || p.id}`} target="_blank" rel="noopener noreferrer" data-cve-link>{p.cve || p.id}</a>
                                                    : (p.cve || p.id || '—')}</td>
                                                <td>{level ? <span className={'cloud-chip ' + (sev.indexOf('high') >= 0 || sev.indexOf('crit') >= 0 ? 'cloud-chip-err' : 'cloud-chip-soft')}>{level}</span> : <span className="cloud-cell-muted">—</span>}</td>
                                            </tr>); })}</tbody>
                                        </table></div> : <div className="cloud-empty" style={{ padding: 14 }}>{t('cloud.cveClean') || 'No known vulnerabilities.'}</div>)}
                                    </div>
                                );
                            })}
                        </React.Fragment>
                    )}
                </div>
            );
        }

        function CloudShell({ clusters, selectedCluster, setSelectedCluster, clusterResources, clusterMetrics, allClusterMetrics, clusterDatastores, clusterNetworks, clusterPools, tasks, knownNodes, actions, isAdmin, currentUser, t, authFetch, addToast, renderClusterSettings, onOpenSettings, onOpenProfile, onOpenApiReference, onLogout, navRef, renderBanners, taskBar, onOpenSearch, backupStatus }) {
            const [section, setSection] = React.useState('overview');
            const [groupPick, setGroupPick] = React.useState(null);  // the group the all-clusters page shows, or every cluster
            // the PBS view polls its server every 30 s: leaving the page closes it
            const pbsOpen = !!(actions && actions.pbs && actions.pbs.selected);
            React.useEffect(() => { if (section !== 'pbs' && pbsOpen) actions.pbs.close(); }, [section, pbsOpen]);
            // the automation pages of Modern: the dashboard loads their data while one is shown
            const AUTOMATION = { alertrules: 'alerts', tags: 'tags', affinity: 'affinity', hardening: 'hardening' };
            React.useEffect(() => { actions?.automation?.show?.(AUTOMATION[section] || null); }, [section]);
            React.useEffect(() => { actions?.report?.show?.(section === 'clusterreport'); }, [section]);
            const [detailRes, setDetailRes] = React.useState(null);
            // the host whose page is open on the hosts page (the redesign's host page)
            const [detailNode, setDetailNode] = React.useState(null);
            const [collapsed, setCollapsed] = React.useState(false);
            const [theme, setTheme] = React.useState(() => {
                try { return localStorage.getItem('pegaprox-cloud-theme') === 'light' ? 'light' : 'dark'; } catch (_) { return 'dark'; }
            });

            // keep the cloud token scope active + the theme attribute while mounted
            React.useEffect(() => {
                const prevLayout = document.body.getAttribute('data-layout');
                document.body.setAttribute('data-layout', 'cloud');
                return () => { if (prevLayout != null) document.body.setAttribute('data-layout', prevLayout); else document.body.removeAttribute('data-layout'); };
            }, []);
            React.useEffect(() => {
                document.body.setAttribute('data-cloud-theme', theme);
                try { localStorage.setItem('pegaprox-cloud-theme', theme); } catch (_) {}
                return () => { document.body.removeAttribute('data-cloud-theme'); };
            }, [theme]);

            // cloud mode bypasses the tree sidebar's auto-select -> pick the first
            // connected cluster so data populates. -- NS
            React.useEffect(() => {
                if (!selectedCluster && typeof setSelectedCluster === 'function') {
                    const arr = Array.isArray(clusters) ? clusters : [];
                    const first = arr.find(c => c && c.connected) || arr[0];
                    if (first) setSelectedCluster(first);
                }
            }, [selectedCluster, clusters]);

            const safeClusters = Array.isArray(clusters) ? clusters : [];
            // Portal Proxmox UI manages virtual machines only: containers never reach the shell
            const safeResources = Array.isArray(clusterResources) ? clusterResources.filter(r => r && r.type !== 'lxc') : [];
            const { ha, haConsolesElsewhere, haReadOnly } = useAuth();
            const holdsPerm = (perm) => !!isAdmin || (Array.isArray(currentUser && currentUser.permissions) && currentUser.permissions.includes(perm));
            const canChanges = holdsPerm('changes.view');
            // LW Nov 2026 (#1220) - the blueprints (blueprints.js) read with vm.create, a standby lists them and changes nothing
            const canBp = holdsPerm('vm.create');

            // PegaProx t() ECHOES the key back on a miss, so `t('cloud.x') || 'Fallback'`
            // would render the raw key. treat key-echo as "no translation". -- NS
            const tx = React.useCallback((k) => {
                const v = (typeof t === 'function') ? t(k) : undefined;
                return (v && v !== k) ? v : undefined;
            }, [t]);
            // wrapper that yields the english fallback literal for the inline `|| '...'`
            const T = (k) => tx(k);

            // stamp _clusterId before any action so cross-cluster handlers resolve correctly
            const cid = selectedCluster && selectedCluster.id;
            // the snapshot overview reads the list of the cluster shown when it opens, and again on a switch
            const readSnapshots = actions?.pages?.readSnapshots;
            React.useEffect(() => { if (section === 'snapshots' && cid && readSnapshots) readSnapshots(cid); }, [section, cid]);
            const stamp = (r) => ({ ...r, _clusterId: (r && r._clusterId) || cid });
            // LW Nov 2026 - the favorites of Modern: starred clusters, hosts and guests of this user
            const favs = actions && actions.favorites;
            const favApi = React.useMemo(() => {
                const list = (favs && favs.list) || {};
                const toggle = favs && favs.toggle;
                return {
                    list,
                    can: typeof toggle === 'function',
                    isVm: (r) => (list.vms || []).some(f => f.cluster_id === ((r && r._clusterId) || cid) && String(f.vmid) === String(r && r.vmid)),
                    isNode: (n, c) => (list.nodes || []).some(f => f.cluster_id === (c || cid) && f.node === n),
                    isCluster: (c) => (list.clusters || []).includes(c),
                    vm: (r) => toggle && toggle('vm', (r && r._clusterId) || cid, r.vmid, r.type === 'lxc' ? 'lxc' : 'qemu'),
                    node: (n, c) => toggle && toggle('node', c || cid, null, null, n),
                    cluster: (c) => toggle && toggle('cluster', c),
                };
            }, [favs && favs.list, favs && favs.toggle, cid]);
            const act = React.useMemo(() => ({
                vmAction: (r, a) => actions?.vmAction?.(stamp(r), a),
                forceStop: (r) => actions?.forceStop?.(stamp(r)),
                openConsole: (r) => actions?.openConsole?.(stamp(r)),
                openSpice: (r) => actions?.openSpice?.(stamp(r)),
                openLxcShell: (r) => actions?.openLxcShell?.(stamp(r)),
                openConfig: (r) => actions?.openConfig?.(stamp(r)),
                openMetrics: (r) => actions?.openMetrics?.(stamp(r)),
                migrate: (r) => actions?.migrate?.(stamp(r)),
                clone: (r) => actions?.clone?.(stamp(r)),
                del: (r) => actions?.del?.(stamp(r)),
                crossMigrate: (r) => actions?.crossMigrate?.(stamp(r)),
                snapshot: (r) => actions?.snapshot?.(stamp(r)),
                bulkGuests: (rows, a) => actions?.bulkGuests?.(rows.map(stamp), a),
                bulkMigrate: (rows) => actions?.bulkMigrate?.(rows.map(stamp)),
                createVm: (type) => actions?.createVm?.(type),
                nodeAction: (n, a) => actions?.nodeAction?.(n, a),
                maintenanceToggle: (n, e) => actions?.maintenanceToggle?.(n, e),
                startUpdate: (n, r) => actions?.startUpdate?.(n, r),
                configNode: (n) => actions?.configNode?.(n),
                multiCluster: safeClusters.length > 1,   // gate the cross-cluster migrate item
                // what the dashboard handed over; a standby leaves out everything that acts (#625)
                has: (k) => typeof actions?.[k] === 'function',
                // the stars of the user: what is starred, and the toggle unless a standby
                fav: favApi,
                proxmoxNodeUrl: (name, m) => cloudProxmoxUrl({ ...(m || {}), kind: 'node', name, node_ui_suffix: selectedCluster && selectedCluster.node_ui_suffix }),
                proxmoxUrl: (r) => cloudProxmoxUrl({ ...r, node_ip: selectedCluster && (selectedCluster.current_host || selectedCluster.host), node_ui_suffix: selectedCluster && selectedCluster.node_ui_suffix }),
                // a standby leaves out the consoles too, forwarding or not, unless it serves
                // users; this opens the guest's console on the active in their place
                consoleOnActive: haConsolesElsewhere ? (r) => haOpenOnActive(ha && ha.peer_url, haConsoleSearch(stamp(r))) : null,
            }), [actions, cid, safeClusters.length, haConsolesElsewhere, ha && ha.peer_url, favApi, selectedCluster]);

            const vms = safeResources.filter(r => r && r.type === 'qemu');
            const dcStatus = (allClusterMetrics && cid != null && allClusterMetrics[cid]) ? allClusterMetrics[cid].data : null;
            // the last day of the cluster for the capacity chart of the overview, one function per cluster
            const loadCapacity = React.useCallback(() => (cid && authFetch
                ? authFetch(`${API_URL}/clusters/${cid}/reports/summary?period=day`).then(r => (r && r.ok ? r.json() : null))
                : Promise.resolve(null)), [cid]);

            // keep the open detail row fresh from live polling (status/cpu/mem/uptime/ip).
            // match by vmid+type; keep the last-known object if the guest vanishes. -- NS
            React.useEffect(() => {
                if (!detailRes) return;
                const arr = Array.isArray(clusterResources) ? clusterResources : [];
                const fresh = arr.find(r => r && r.vmid === detailRes.vmid && r.type === detailRes.type);
                if (fresh) setDetailRes(prev => ({ ...fresh, _clusterId: (prev && prev._clusterId) || cid }));
            }, [clusterResources]);

            const sectionLabels = {
                overview: T('cloud.overview') || 'Overview',
                vms: T('cloud.vms') || 'Virtual Machines',
                datastores: T('cloud.datastores') || 'Datastores',
                pools: T('cloud.pools') || 'Resource Pools',
                networks: T('cloud.networks') || 'Networks',
                clusters: T('cloud.clustersTitle') || 'Clusters',
                clustersettings: T('clusterSettings') || 'Cluster Settings',
                datacenter: T('datacenter') || 'Datacenter',
                alertrules: T('cloudNavAlertRules') || 'Alert rules',
                clusterreport: T('reportSummary') || 'Summary',
                allguests: T('allGuestsTitle') || 'All Guests',
                allclusters: T('cloudNavAllClusters') || 'All clusters',
                snapshots: T('cloudNavSnapshots') || 'Snapshot overview',
                replicationoverview: T('cloudNavReplOverview') || 'Replication overview',
                evpn: T('mcevpnTitle') || 'Multi-Cluster EVPN',
                worldmap: T('worldMap') || 'World Map',
                resourcemap: T('cloudNavResourceMap') || 'Resource map',
                tags: T('tagsLabels') || 'Tags',
                affinity: T('affinityRules') || 'Affinity Rules',
                hardening: T('hardenNode') || 'Harden PVE Node',
                nodes: T('cloud.hosts') || 'Hosts',
                mappings: T('rmTitle') || 'Resource Mappings',
                ha: T('cloud.ha') || 'High Availability',
                storage: T('cloud.storageConfig') || 'Storage',
                ceph: T('cloud.ceph') || 'Ceph',
                sdn: T('cloud.sdn') || 'SDN',
                firewall: T('cloud.firewall') || 'Firewall',
                backups: T('cloud.backups') || 'Backups',
                replication: T('cloud.replication') || 'Replication',
                pbs: T('cloud.pbs') || 'Backup Servers',
                monitoring: T('cloud.monitoring') || 'Monitoring',
                topology: T('topology') || 'Topology',
                compliance: T('compliance') || 'Compliance',
                snapshotpolicies: T('snapshotPolicies') || 'Snapshot Policies',
                templates: T('bpNavTab') || 'Blueprints & Templates',
                apihealth: T('apiHealth') || 'API Health',
                siem: T('siem') || 'SIEM',
                alerts: T('alertChannels') || 'Alert Channels',
                updates: T('updateManager') || 'Update Manager',
                scripts: T('customScripts') || 'Scripts',
                schedules: T('scheduledActions') || 'Schedules',
                cve: T('cveScanner') || 'CVE Scanner',
                tasks: T('cloud.tasks') || 'Tasks',
                timeline: T('tlTab') || 'Timeline',
                changes: T('chgTab') || 'Changes',
                users: T('cloud.users') || 'Users',
                settings: T('cloud.settings') || 'Settings',
            };

            // LW Nov 2026 (#1220) - a guest of a blueprint deploy on another cluster: it opens once the first
            // list of that cluster has it, else that list says it is gone. Leaving the page or the cluster drops it
            const [bpWant, setBpWant] = React.useState(null);
            const bpGone = (vmid) => addToast && addToast(String(T('guestNotInClusterList') || 'Guest {id} is not in the list of this cluster').replace('{id}', vmid), 'warning');
            React.useEffect(() => {
                if (!bpWant) return undefined;
                if (bpWant.cid !== cid) { setBpWant(null); return undefined; }
                const onFrame = (e) => {
                    const d = (e && e.detail) || {};
                    if (d.cluster_id !== bpWant.cid || !Array.isArray(d.rows)) return;
                    const hit = d.rows.find(r => r && r.vmid === bpWant.vmid && r.type === bpWant.type);
                    setBpWant(null);
                    if (hit) setDetailRes({ ...hit, _clusterId: bpWant.cid });
                    else bpGone(bpWant.vmid);
                };
                window.addEventListener('pegaprox-resources-frame', onFrame);
                return () => window.removeEventListener('pegaprox-resources-frame', onFrame);
            }, [bpWant, cid]);

            const selectSection = (id) => {
                // Settings + Users open the full admin modal (same one classic uses) rather
                // than a placeholder page — keep the current content underneath. -- NS
                if (id === 'settings' || id === 'users') { onOpenSettings && onOpenSettings(); return; }
                setSection(id);
                setDetailRes(null);
                setDetailNode(null);
                setBpWant(null);
            };
            const openDetail = (r) => setDetailRes(r);
            // where the blueprints lead: the guest a deploy made opens on the VMs page of its cluster,
            // and the editor suggests the bridges of a node of this one. A guest this cluster does not list
            // (deleted since) is said, not drawn as a guest of unknown state with a Start button
            const bpNav = {
                nodesOf: (id) => (id === cid ? clusterMetrics : null),
                openGuest: (id, guest) => {
                    const cl = safeClusters.find(c => c && c.id === id);
                    if (!cl || !guest) return;
                    if (id === cid) {
                        const known = safeResources.find(r => r && r.vmid === guest.vmid && r.type === guest.type);
                        if (!known) { bpGone(guest.vmid); return; }
                        setSection('vms');
                        setDetailRes({ ...known, _clusterId: id });
                        return;
                    }
                    setSelectedCluster(cl);
                    setSection('vms');
                    setDetailRes(null);
                    setBpWant({ cid: id, vmid: guest.vmid, type: guest.type });
                },
            };
            // the groups of the side menu: the tabs of this page and the pages the palette finds
            const navGroups = cloudNavGroups(T, { isAdmin: !!isAdmin, canChanges, clusterCount: safeClusters.length });
            // LW Nov 2026 - the command palette and the keys of the dashboard lead to the pages here
            React.useEffect(() => {
                if (!navRef) return;
                navRef.current = { go: selectSection, openGuest: bpNav.openGuest, toggleTheme: () => setTheme(th => th === 'light' ? 'dark' : 'light'), pages: cloudNavPages(navGroups) };
            });
            React.useEffect(() => () => { if (navRef) navRef.current = null; }, []);
            // the rows of the favorites card: what this user may still see, the live state where this cluster has it
            const favCard = (() => {
                const list = favApi.list;
                const byId = new Map(safeClusters.map(c => [c.id, c]));
                const label = (c) => c.display_name || c.name || c.id;
                const rows = [];
                (list.clusters || []).forEach(id => { const c = byId.get(id); if (c) rows.push({ key: `c:${id}`, kind: 'cluster', fav: id, label: label(c), sub: '' }); });
                (list.nodes || []).forEach(f => { const c = byId.get(f.cluster_id); if (c) rows.push({ key: `n:${f.cluster_id}:${f.node}`, kind: 'node', fav: f, label: f.node, sub: label(c) }); });
                // Portal Proxmox UI shows virtual machines only: a starred container is left out
                (list.vms || []).forEach(f => {
                    const c = byId.get(f.cluster_id);
                    if (!c || f.type === 'lxc') return;
                    const live = f.cluster_id === cid ? safeResources.find(r => r && String(r.vmid) === String(f.vmid)) : null;
                    rows.push({ key: `v:${f.cluster_id}:${f.vmid}`, kind: 'vm', fav: f, sub: label(c),
                        label: (live && live.name) || f.name || `VM ${f.vmid}`, running: live ? live.status === 'running' : null });
                });
                const toCluster = (id) => { const c = byId.get(id); if (c && c.id !== cid) setSelectedCluster(c); return c; };
                const open = (row) => {
                    if (row.kind === 'cluster') { if (toCluster(row.fav)) selectSection('overview'); return; }
                    if (row.kind === 'node') { if (toCluster(row.fav.cluster_id)) selectSection('nodes'); return; }
                    bpNav.openGuest(row.fav.cluster_id, { vmid: Number(row.fav.vmid), type: 'qemu' });
                };
                const unstar = (row) => row.kind === 'cluster' ? favApi.cluster(row.fav)
                    : row.kind === 'node' ? favApi.node(row.fav.node, row.fav.cluster_id)
                    : favApi.vm({ vmid: row.fav.vmid, type: 'qemu', _clusterId: row.fav.cluster_id });
                return { rows, open, unstar, can: favApi.can };
            })();
            const pveCluster = !!selectedCluster && (!selectedCluster.cluster_type || selectedCluster.cluster_type === 'proxmox');
            const toBlueprints = canBp && !haReadOnly && pveCluster ? () => selectSection('templates') : undefined;

            // detail crumb when open
            const crumbs = ['Portal Proxmox', sectionLabels[section] || 'Overview'];
            if (detailRes && section === 'vms') crumbs.push(detailRes.name || ('#' + detailRes.vmid));
            if (detailNode && section === 'nodes') crumbs.push(detailNode);

            // the menu entry of this page, for the tabs of an entry that holds several
            const navEntry = cloudNavEntry(navGroups, section);
            let body;
            if (detailRes && section === 'vms') {
                body = <CloudInstanceDetail resource={stamp(detailRes)} act={act} onBack={() => setDetailRes(null)} t={T}
                    backup={backupStatus && (!detailRes._clusterId || detailRes._clusterId === cid) ? backupStatus[detailRes.vmid] : null}
                    renderTimeline={(r) => <TimelineView key={`${r._clusterId}:${r.vmid}`} clusterId={r._clusterId} vmid={r.vmid} authFetch={authFetch} t={t} compact />}
                    renderMetrics={(r) => <VmMetricsModal key={`${r._clusterId}:${r.vmid}`} vm={r} clusterId={r._clusterId} embedded />}
                    renderConfig={(r, tab) => <ConfigModal key={`${r._clusterId}:${r.vmid}`} vm={r} clusterId={r._clusterId} allClusters={safeClusters}
                        dashboardAuthFetch={authFetch} addToast={addToast} onClose={() => {}} embedded tab={tab} />} />;
            } else {
                switch (section) {
                    case 'overview':
                        body = <CloudDashboard clusters={safeClusters} resources={safeResources} metrics={clusterMetrics} dcStatus={dcStatus} tasks={tasks} onNav={selectSection}
                            extras={actions?.pages?.overviewExtras ? actions.pages.overviewExtras() : null} favorites={favCard} loadCapacity={loadCapacity} t={T} />;
                        break;
                    case 'allclusters': {
                        const groups = (actions?.pages?.groups || []).filter(g => g && g.id);
                        const nav = { go: selectSection, openGuest: bpNav.openGuest };
                        body = actions?.pages?.allClusters ? (
                            <div className="cloud-body" data-cloud-page="allclusters">
                                {groups.length > 0 && (
                                    <div className="cloud-segment" role="tablist" data-cloud-group-pick style={{ marginBottom: 16, alignSelf: 'flex-start' }}>
                                        <button type="button" role="tab" aria-selected={!groupPick} className={'cloud-segment-btn' + (!groupPick ? ' is-active' : '')} onClick={() => setGroupPick(null)}>{T('cloudAllClustersEvery')}</button>
                                        {groups.map(g => (
                                            <button type="button" role="tab" key={g.id} aria-selected={groupPick === g.id} className={'cloud-segment-btn' + (groupPick === g.id ? ' is-active' : '')} onClick={() => setGroupPick(g.id)}>{g.name}</button>
                                        ))}
                                    </div>
                                )}
                                <div className="cloud-mounted">{actions.pages.allClusters(nav, groups.some(g => g.id === groupPick) ? groupPick : null)}</div>
                            </div>
                        ) : null;
                        break;
                    }
                    case 'vms':
                        body = <CloudInstanceList rows={vms} kind="qemu" clusterId={cid} act={act} onOpen={openDetail} onCreate={act.createVm} onBlueprints={toBlueprints}
                            userName={currentUser && currentUser.username} backupStatus={backupStatus} t={T}
                            // LW Nov 2026 - quick CSV export of the current VM list, with the inventory of each guest (ui.js), as Modern had it
                            exportCsv={cid ? <InventoryCsvButton clusterId={cid} clusters={safeClusters} addToast={addToast} className="cloud-btn"
                                fileName={`portal-proxmox-${(selectedCluster && selectedCluster.name) || 'cluster'}-vms-${new Date().toISOString().slice(0, 10)}.csv`}
                                label={T('exportCsv') || 'Export CSV'} /> : null} />;
                        break;
                    case 'datastores':
                        body = <CloudDatastores datastores={clusterDatastores} t={T} />;
                        break;
                    case 'pools':
                        body = <CloudPools pools={clusterPools} t={T} />;
                        break;
                    case 'networks':
                        body = <div className="cloud-mounted"><NetworkTab clusterId={cid} addToast={addToast} /></div>;
                        break;
                    case 'clusters':
                        body = <CloudClusters clusters={safeClusters} resources={safeResources} allClusterMetrics={allClusterMetrics} admin={actions?.clusterAdmin}
                            onOpenSettings={renderClusterSettings ? (c) => { setSelectedCluster(c); selectSection('clustersettings'); } : undefined} fav={favApi} t={T} />;
                        break;
                    case 'clustersettings':
                        // LW Nov 2026 - the settings tab of Modern: balancing, excluded guests, HA, token, SMBIOS
                        body = selectedCluster && renderClusterSettings ? (
                            <div className="cloud-mounted" data-cloud-cluster-settings>
                                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">{renderClusterSettings()}</div>
                            </div>
                        ) : <div className="cloud-body"><div className="cloud-card"><CloudEmpty icon="Cloud" title={T('cloud.noClusters') || 'No clusters configured'} /></div></div>;
                        break;
                    case 'alertrules':
                    case 'tags':
                    case 'affinity':
                    case 'hardening':
                        body = cid && actions?.automation
                            ? <div className="cloud-mounted cloud-body" data-cloud-automation={AUTOMATION[section]}>{actions.automation.render(AUTOMATION[section])}</div>
                            : <div className="cloud-body"><div className="cloud-card"><CloudEmpty icon="Cloud" title={T('cloud.noClusters') || 'No clusters configured'} /></div></div>;
                        break;
                    case 'clusterreport':
                        body = cid && actions?.report
                            ? <div className="cloud-mounted cloud-body" data-cloud-report>{actions.report.render()}</div>
                            : <div className="cloud-body"><div className="cloud-card"><CloudEmpty icon="Cloud" title={T('cloud.noClusters') || 'No clusters configured'} /></div></div>;
                        break;
                    case 'datacenter':
                        body = cid
                            ? <div className="cloud-mounted" data-cloud-datacenter><DatacenterTab key={cid} clusterId={cid} addToast={addToast} /></div>
                            : <div className="cloud-body"><div className="cloud-card"><CloudEmpty icon="Cloud" title={T('cloud.noClusters') || 'No clusters configured'} /></div></div>;
                        break;
                    case 'nodes':
                        // a host of another cluster (the picker changed) is no page of this one
                        body = detailNode && clusterMetrics && clusterMetrics[detailNode]
                            ? <CloudHostDetail name={detailNode} metrics={clusterMetrics} act={act} isAdmin={isAdmin} host={actions?.hostAdmin} t={T}
                                onBack={() => setDetailNode(null)}
                                renderNode={(n) => <NodeModal key={`${cid}:${n}`} node={n} clusterId={cid} addToast={addToast} onClose={() => {}} embedded />} />
                            : <CloudNodes metrics={clusterMetrics} act={act} isAdmin={isAdmin} host={actions?.hostAdmin} onOpen={setDetailNode} t={T} />;
                        break;
                    case 'ha':
                        body = <div className="cloud-mounted"><CloudHaNodeNotes clusterId={cid} t={t} authFetch={authFetch} /><ProxmoxHaSection clusterId={cid} /></div>;
                        break;
                    case 'storage':
                        body = <div className="cloud-mounted"><DatastoreTab clusterId={cid} addToast={addToast} sharedDatastoreData={clusterDatastores} /></div>;
                        break;
                    case 'mappings':
                        body = <div className="cloud-mounted">{cid && <ResourceMappingsSection clusterId={cid} addToast={addToast} />}</div>;
                        break;
                    case 'ceph':
                        body = <CloudCeph clusterId={cid} t={T} />;
                        break;
                    case 'sdn':
                        // zones and VNets; the whole SDN of the cluster (subnets, controllers, IPAM,
                        // DNS) is the SDN section of the Datacenter page
                        body = <CloudSDN clusterId={cid} t={T} />;
                        break;
                    case 'firewall':
                        body = <CloudFirewall clusterId={cid} t={T} />;
                        break;
                    case 'backups':
                        body = <CloudBackups clusterId={cid} t={T} />;
                        break;
                    case 'replication':
                        body = <CloudReplication clusterId={cid} t={T} />;
                        break;
                    case 'allguests':
                    case 'replicationoverview':
                    case 'evpn':
                    case 'worldmap':
                    case 'snapshots':
                    case 'resourcemap': {
                        const render = actions?.pages && { allguests: () => actions.pages.allGuests(bpNav.openGuest),
                            replicationoverview: actions.pages.replication, evpn: actions.pages.evpn, snapshots: actions.pages.snapshots,
                            worldmap: () => actions.pages.worldMap((c) => { setSelectedCluster(c); selectSection('overview'); }),
                            resourcemap: actions.pages.resourceMap }[section];
                        body = render ? <div className="cloud-mounted cloud-body" data-cloud-page={section}>{render()}</div> : null;
                        break;
                    }
                    case 'pbs':
                        body = <CloudPBS pbs={actions?.pbs} t={T} />;
                        break;
                    case 'monitoring':
                        body = <CloudMonitoring clusterId={cid} t={T} />;
                        break;
                    // NS 2026-07: parity with Corporate — mount the SAME real components
                    // (defined in dashboard.js, hoisted into the shared script scope) inside
                    // a cloud content frame so the functionality is identical, not a re-impl.
                    case 'topology':
                        body = (
                            <div className="cloud-mounted">
                                <TopologyTab clusterId={cid} authFetch={authFetch} addToast={addToast} t={T} />
                            </div>
                        );
                        break;
                    case 'compliance':
                        body = (
                            <div className="cloud-mounted">
                                <ComplianceDashboardTab clusters={safeClusters} selectedCluster={selectedCluster} authFetch={authFetch} addToast={addToast} t={T} user={currentUser} />
                            </div>
                        );
                        break;
                    case 'snapshotpolicies':
                        body = (
                            <div className="cloud-mounted">
                                <SnapshotPoliciesTab clusterId={cid} authFetch={authFetch} addToast={addToast} t={T} isAdmin={isAdmin} />
                            </div>
                        );
                        break;
                    case 'templates':
                        body = (
                            <div className="cloud-mounted cloud-body">
                                {/* the blueprints above the library, as in Modern */}
                                {cid && (
                                    <Blueprints key={cid} cluster={selectedCluster} clusters={safeClusters} authFetch={authFetch} addToast={addToast}
                                        canRead={canBp} canWrite={canBp && !haReadOnly} nav={bpNav} cloud />
                                )}
                                <TemplatesLibraryTab clusterId={cid} clusterName={selectedCluster && selectedCluster.name} authFetch={authFetch} addToast={addToast} t={T} isAdmin={isAdmin} />
                            </div>
                        );
                        break;
                    case 'apihealth':
                        body = <div className="cloud-mounted"><ApiLatencyDashboard clusterId={cid} authFetch={authFetch} apiUrl={API_URL} t={T} /></div>;
                        break;
                    case 'timeline':
                        // a row leads to its host (the host dialog) and its guest (the guest page), as the
                        // timeline of the classic layouts did
                        body = <div className="cloud-mounted"><TimelineView key={cid} clusterId={cid} authFetch={authFetch} t={t}
                            onOpenNode={actions?.configNode ? (n) => actions.configNode(n) : undefined}
                            onOpenGuest={(vmid) => {
                                const known = safeResources.find(r => r && r.vmid === vmid);
                                bpNav.openGuest(cid, { vmid, type: (known && known.type) || 'qemu' });
                            }} /></div>;
                        break;
                    case 'changes':
                        body = canChanges
                            ? <div className="cloud-mounted"><ChangesTab clusterId={cid} authFetch={authFetch} addToast={addToast} t={t} canRequest={holdsPerm('changes.request')} /></div>
                            : <CloudDashboard clusters={safeClusters} resources={safeResources} metrics={clusterMetrics} dcStatus={dcStatus} tasks={tasks} onNav={selectSection} t={T} />;
                        break;
                    case 'siem':
                        body = <div className="cloud-mounted"><SIEMTab addToast={addToast} t={T} getAuthHeaders={() => ({})} /></div>;
                        break;
                    case 'alerts':
                        body = <div className="cloud-mounted"><AlertChannelsPanel t={T} addToast={addToast} getAuthHeaders={() => ({})} /></div>;
                        break;
                    case 'updates':
                        body = <div className="cloud-mounted"><UpdateManagerSection clusterId={cid} clusterName={selectedCluster && (selectedCluster.display_name || selectedCluster.name)} addToast={addToast} /></div>;
                        break;
                    case 'scripts':
                        body = <CloudScripts clusterId={cid} t={T} />;
                        break;
                    case 'schedules':
                        body = <CloudSchedules clusterId={cid} t={T} />;
                        break;
                    case 'cve':
                        body = <CloudCVE clusterId={cid} clusterName={selectedCluster && (selectedCluster.display_name || selectedCluster.name)} t={T} />;
                        break;
                    case 'tasks':
                        body = <CloudTasks tasks={tasks} t={T} />;
                        break;
                    default:
                        body = <CloudDashboard clusters={safeClusters} resources={safeResources} metrics={clusterMetrics} dcStatus={dcStatus} tasks={tasks} onNav={selectSection} t={T} />;
                }
            }

            return (
                <div className="cloud-shell">
                    <CloudSideNav active={section} onSelect={selectSection} isAdmin={!!isAdmin} canChanges={canChanges} clusterCount={safeClusters.length} collapsed={collapsed} onToggle={() => setCollapsed(c => !c)} />
                    <div className="cloud-content">
                        <CloudTopbar
                            crumbs={crumbs}
                            clusters={safeClusters}
                            selectedCluster={selectedCluster}
                            setSelectedCluster={setSelectedCluster}
                            theme={theme}
                            onToggleTheme={() => setTheme(th => th === 'light' ? 'dark' : 'light')}
                            onRefresh={() => actions?.refresh?.()}
                            onOpenSettings={onOpenSettings}
                            onOpenProfile={onOpenProfile}
                            onOpenApiReference={onOpenApiReference}
                            onLogout={onLogout}
                            isAdmin={isAdmin}
                            currentUser={currentUser}
                            taskBar={taskBar}
                            onOpenSearch={onOpenSearch}
                            t={T}
                        />
                        <BroadcastBanners />
                        {/* #625 - same banner as the classic layouts, in the shell's colours */}
                        <HaStandbyBanner onOpenHa={() => {
                            onOpenSettings && onOpenSettings();
                            window.dispatchEvent(new CustomEvent('pegaprox-navigate-ha'));
                        }} />
                        <HaCopiesBanner onOpenHa={() => {
                            onOpenSettings && onOpenSettings();
                            window.dispatchEvent(new CustomEvent('pegaprox-navigate-ha'));
                        }} />
                        <HaLeaderBanner onOpenHa={() => {
                            onOpenSettings && onOpenSettings();
                            window.dispatchEvent(new CustomEvent('pegaprox-navigate-ha'));
                        }} />
                        {renderBanners && renderBanners()}
                        <div className="cloud-content-scroll">
                            {!(detailRes && section === 'vms') && <CloudSectionTabs entry={navEntry} active={section} onSelect={selectSection} />}
                            {!(detailRes && section === 'vms') && CLOUD_SHELL_TITLED.has(section) && (
                                <div className="cloud-shell-head" data-cloud-page-title={section}><CloudPageHeader title={sectionLabels[section]} /></div>
                            )}
                            {body}
                            <CloudSponsorFooter t={T} />
                        </div>
                        {/* LW Nov 2026 - the task bar of Modern, docked under the page as in Proxmox */}
                        {taskBar && taskBar.shown && <div className="cloud-mounted cloud-taskbar" data-cloud-taskbar>{taskBar.render()}</div>}
                    </div>
                </div>
            );
        }
