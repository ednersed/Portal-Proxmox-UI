        // ═══════════════════════════════════════════════════════════
        // The key value grid of the node pages (node_modals.js) - LW Nov 2026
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
