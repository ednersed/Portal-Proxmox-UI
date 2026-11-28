        // ═══════════════════════════════════════════════════════════
        // Corporate Layout - Redesigned: the views - LW Oct 2026
        // The dashboard, the object header and tabs of cluster, node, VM and
        // container, and the performance charts. Only mounted from branches that
        // check useLayout().isCorpRedesigned. Every figure comes from what the
        // dashboard already holds or fetches; a value nothing reported is left
        // out instead of being drawn as a 0.
        // ═══════════════════════════════════════════════════════════

        const crFill = (s, vars) => Object.keys(vars).reduce((out, k) => out.split(`{${k}}`).join(vars[k]), s || '');
