        // ═══════════════════════════════════════════════════════════
        // Corporate Redesigned: the ISO Sync of a cluster - LW Nov 2026
        // Which ISO images and container templates lie on which node, and copying them to the nodes
        // that lack them. The writes are the classic ones of DatastoreTab, passed in: triggerSync for
        // one file and triggerSyncAll for every missing copy, the same routes and bodies. The page
        // reads the sync status once per content type and the last result the server keeps; the
        // nodes and their storages come from the datastores read the tab already holds. Nothing is
        // read per file or per node.
        // ═══════════════════════════════════════════════════════════

        const CR_ISO_WAIT = 2 * 3600 * 1000;
