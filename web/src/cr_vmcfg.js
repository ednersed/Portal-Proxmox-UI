        // ═══════════════════════════════════════════════════════════
        // Corporate Redesigned: the configuration dialog of a QEMU VM - LW Nov 2026
        // ConfigModal (vm_config.js) keeps its state, its fetches and its save; for a QEMU VM in the
        // redesign it hands its changes here. What lives in this file: which change applies to the
        // running VM and which waits for the next start (the rules of qemu-server, below), the
        // pending changes panel in place of the footer, what Proxmox VE itself keeps pending after
        // a save, the General tab in sections and the settings without a field. A container keeps
        // the classic dialog, and the classic layouts never reach any of it.
        // ═══════════════════════════════════════════════════════════

        // true inside the dialog of a QEMU VM in the redesign: the red restart tags stay out, the
        // panel says it once per change instead
        const CrVcBadgeOff = createContext(false);

        // the classic restart tag of the shared form fields, unchanged where the context is off
        function CrVcRestartBadge({ className, children }) {
            const off = useContext(CrVcBadgeOff);
            if (off) return null;
            return <span className={className}>{children}</span>;
        }

        // --- the restart rules ----------------------------------------------------------------
        // Taken from qemu-server (QemuServer.pm, $fast_plug_option and vmconfig_hotplug_pending):
        // for a running VM PVE writes every change to [PENDING] first, applies what it can live and
        // leaves the rest there until the next start. Line numbers are those of the extracted
        // hotplug_logic.pm (HL) and of QemuServer.pm (QS) at qemu-server HEAD. Older PVE versions
        // can differ; the read of the pending list after a save has the last word.


        // Checks against real constraints only, each with the source it rests on. A check returns
        // null or {key, msg, args}
        const CR_VC_DNS_LABEL = '[a-zA-Z0-9](?:[a-zA-Z0-9\\-]{0,61}[a-zA-Z0-9])?';
        const CR_VC_DNS = new RegExp(`^${CR_VC_DNS_LABEL}(?:\\.${CR_VC_DNS_LABEL})*$`);


        // ═══════════════════════════════════════════════════════════
        // The Disks, Network and Options tabs of a QEMU VM in the redesign - LW Nov 2026
        // The same sections, folds and help marks as the Hardware tab. Disks: every device with its
        // storage and size, and the options of an existing volume (cache, discard, SSD emulation, IO
        // thread, backup, AIO, replication, read only) changed in the drive's own string through the
        // review; adding, importing, removing, detaching, resizing, moving, the bus and the ISO keep
        // their classic dialogs and requests. Network: every interface edited in place and saved from
        // the review with the request of the classic edit dialog (PUT .../networks/<id>, one per
        // interface). Options: start and shutdown, boot order, guest agent, hotplug, KVM and ACPI, and
        // the classic SMBIOS card. Sources at qemu-server / pve-common HEAD in cr33/qemu_src:
        // DRIVE = Drive.pm, NET = QemuServer/Network.pm, AGENT = QemuServer/Agent.pm,
        // JS = JSONSchema.pm, QS = QemuServer.pm.
        // ═══════════════════════════════════════════════════════════
