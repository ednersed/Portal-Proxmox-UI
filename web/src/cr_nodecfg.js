        // ═══════════════════════════════════════════════════════════
        // Corporate Redesigned: the configuration of a node - LW Nov 2026
        // The parts every section of the node pages is built from: the section card (title,
        // description, actions), the key value grid, the form field, the edit bar with what a Save
        // changes, the danger zone, the states of a read and the short confirmation. Then the system
        // information of the summary and the sub tabs DNS, Hosts File, Time, Certificates and Syslog
        // of a Proxmox VE node. CorporateNodeDetailView (node_modals.js) keeps the reads and the
        // saves: every write here calls its handler with the classic arguments.
        // ═══════════════════════════════════════════════════════════

        const crNcEmpty = (v) => v === undefined || v === null || v === '' || (typeof v === 'number' && !Number.isFinite(v));

        // a value nobody reported, in a neutral style (never a dash that reads like a value)
        function CrNcMissing({ text }) {
            const { t } = useTranslation();
            return <span className="cr-nc-missing" data-cr-nc-missing="">{text || t('crNsNotReported')}</span>;
        }


        // rows: { k, label, value, mono, wide, note, missing } - an empty value is said as missing
        function CrNcKv({ id, rows, label }) {
            return (
                <dl className="cr-nc-kv" data-cr-nc-kv={id || ''} aria-label={label}>
                    {rows.filter(Boolean).map(r => (
                        <div key={r.k} className={`cr-nc-kv-row${r.wide ? ' cr-nc-kv-wide' : ''}`} data-cr-nc-k={r.k}>
                            <dt>{r.label}</dt>
                            <dd className={r.mono && !crNcEmpty(r.value) ? 'cr-mono' : undefined}>
                                {crNcEmpty(r.value) ? <CrNcMissing text={r.missing} /> : r.value}
                                {r.note && <span className="cr-nc-kv-note">{r.note}</span>}
                            </dd>
                        </div>
                    ))}
                </dl>
            );
        }


        // While a card holds unsaved edits, a click that can take the user out of the node view is held
        // and asked about first: one outside the view on the tree, a tab, a link, a button or a menu
        // entry. Not held: a click in a dialog, on a toggle that only opens something (aria-haspopup,
        // aria-expanded off the tree, a tree row's chevron), with a modifier key or another button. ask(go): go() sends the same click
        // again once the user chose to discard. Inside the view the node tabs, the configure sub nav
        // and Back ask through the view itself
        const CR_NC_LEAVE_SEL = 'a[href], button, [role="button"], [role="tab"], [role="treeitem"], [role="menuitem"], [role="option"], '
                              + '[role="link"], .corp-tree-item, .corp-tree-child, .cursor-pointer';
