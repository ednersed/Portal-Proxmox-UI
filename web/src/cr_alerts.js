        // ═══════════════════════════════════════════════════════════
        // Corporate Redesigned - the alert strip under the header. LW Nov 2026
        // One strip in the page flow, in place of the red node banner, the yellow Corporate banner
        // and the "live updates disconnected" overlay of the variant. It reads nothing new: the
        // cluster list and the datacenter status the dashboard polls, the node list of the selected
        // cluster (and of a cluster the sidebar keeps open), the offline nodes of the PegaProx HA
        // monitor, and the active alerts of the selected cluster on the beat of the cluster list.
        // The severity is the one PegaProx gives already: a cluster that is not connected, a lost
        // quorum and an offline node are critical, an offline node in maintenance is information,
        // hardware is what the server's rollup says, an active alert keeps its own. Dismiss hides a
        // line in this browser and for this user only; it never acknowledges anything.
        // Mounted only by the Dashboard in the variant.
        // ═══════════════════════════════════════════════════════════



        // LW Nov 2026 - the strip, the Datacenter page and Automation > Alerts read the active alerts of a
        // cluster through this store: an answer younger than CR_AL.incidentsEvery is handed out again, a
        // read on its way is shared, and after an ack or a mute the next read goes out at once (force).
        // The store keeps the whole answer ({state, code, body, msg} as crDcGet tells it); each view reads
        // it the way it read its own request before. Per account: alerts.py scopes the rows, so a logout
        // empties it and an answer for the account before is dropped
        const crAlStore = { by: {}, wait: {}, subs: new Set(), seq: 0, gen: 0 };
        crSessionStore(() => { crAlStore.by = {}; crAlStore.wait = {}; crAlStore.gen++; });




