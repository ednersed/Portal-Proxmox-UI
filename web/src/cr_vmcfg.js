        // ═══════════════════════════════════════════════════════════
        // The restart badge next to a guest configuration field that only takes effect after the
        // next start of the VM (vm_config.js, vm_modals.js). LW Nov 2026
        // ═══════════════════════════════════════════════════════════
        function CrVcRestartBadge({ className, children }) {
            return <span className={className}>{children}</span>;
        }
