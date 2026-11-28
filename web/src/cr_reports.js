        // ═══════════════════════════════════════════════════════════
        // Corporate Redesigned: Reports - the summary and Infrastructure Insights - LW Oct 2026
        // Mounted instead of the classic summary body and InsightsTab, in the redesign only. The
        // summary reads through the dashboard's loadReportSummary (period, or from/to for the two
        // presets the endpoint cannot name and for the zoom); the rankings, guest counts, top
        // talkers and rollups come from the guest lists the dashboard already holds, the node disks
        // from its /metrics poll. Insights reads the forecast and the right-sizing apart, each
        // with its own state. A figure no read carried stays a dash, and a forecast is never
        // shown as a measurement.
        // ═══════════════════════════════════════════════════════════


        // jsPDF's Helvetica is WinAnsi only: arrows and the like as ASCII, nothing it cannot draw
        const CR_RP_MIN_FS = 1024 * 1024;
