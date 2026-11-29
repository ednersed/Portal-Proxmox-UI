        // ═══════════════════════════════════════════════════════════
        // Small building blocks (cr-*) from the former Corporate redesign that
        // the Cloud views still use: focus return, badges, buttons.
        // ═══════════════════════════════════════════════════════════

        // focus back where a dialog was opened; when that control got disabled meanwhile (a check
        // that runs now) its nearest [data-cr-focus-home] takes it, not the page
        function crFocusBack(el) {
            if (!el || !el.isConnected || !el.focus) return;
            if (!el.disabled) {
                el.focus({ preventScroll: true });
                if (document.activeElement === el) return;
            }
            const home = el.closest && el.closest('[data-cr-focus-home]');
            if (home) home.focus({ preventScroll: true });
        }


        // --- small building blocks ----------------------------------------------

        function CrBadge({ tone = 'neutral', dot = true, title, children }) {
            return (
                <span className={`cr-badge cr-badge-${tone}${dot ? '' : ' cr-badge-plain'}`} title={title}>{children}</span>
            );
        }

        function CrButton({ variant = 'default', icon, children, className = '', ...rest }) {
            return (
                <button type="button" className={`cr-btn cr-btn-${variant}${children ? '' : ' cr-btn-icon'} ${className}`} {...rest}>
                    {icon && <span className="cr-ico" aria-hidden="true">{icon}</span>}
                    {children}
                </button>
            );
        }


        function crCompare(a, b) {
            if (typeof a === 'number' && typeof b === 'number') return a - b;
            return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: 'base' });
        }

