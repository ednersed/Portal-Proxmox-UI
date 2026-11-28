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

        const CR_AL = {
            stale: 75000,           // a datacenter status older than two polls of 30 s (and some) is not current
            unreadAfter: 45000,     // a cluster without any status this long after the strip came up says so
            incidentsEvery: 60000,  // the selected cluster's active alerts, read again at most this often
            names: 3,               // names spelled out in a line before "and n more"
            detailNames: 50,        // ... and in the list below it
            keep: 600000,           // a dismissal is forgotten once its condition was gone this long
            liveAfter: 4000,        // the stream is called down after this long, as the classic banner did
        };


        // LW Nov 2026 - the strip, the Datacenter page and Automation > Alerts read the active alerts of a
        // cluster through this store: an answer younger than CR_AL.incidentsEvery is handed out again, a
        // read on its way is shared, and after an ack or a mute the next read goes out at once (force).
        // The store keeps the whole answer ({state, code, body, msg} as crDcGet tells it); each view reads
        // it the way it read its own request before. Per account: alerts.py scopes the rows, so a logout
        // empties it and an answer for the account before is dropped
        const crAlStore = { by: {}, wait: {}, subs: new Set(), seq: 0, gen: 0 };
        crSessionStore(() => { crAlStore.by = {}; crAlStore.wait = {}; crAlStore.gen++; });


        // what the store holds for cid, as a view may take it: an answer that was already older than
        // CR_AL.incidentsEvery when the view came to this cluster is not taken (the view reads instead,
        // as it did on its own); anything read later is. Draws again when the store gets a new one for cid
        function crUseAlertsStore(cid) {
            const { user } = useAuth();
            crSessionFor(user);
            const pick = useRef({ cid: null, since: 0 });
            if (pick.current.cid !== cid) pick.current = { cid, since: Date.now() };
            const [, bump] = useState(0);
            const drawn = useRef(null);
            const held = cid ? crAlStore.by[cid] || null : null;
            const e = held && held.at >= pick.current.since - CR_AL.incidentsEvery ? held : null;
            drawn.current = held;
            useEffect(() => {
                if (!cid) return undefined;
                const fn = (id) => { if (id === cid) bump(n => n + 1); };
                crAlStore.subs.add(fn);
                // an answer that came between the draw and this subscription
                if ((crAlStore.by[cid] || null) !== drawn.current) bump(n => n + 1);
                return () => { crAlStore.subs.delete(fn); };
            }, [cid]);
            return e;
        }


        // ... as Automation > Alerts reads it: the leader away, else the rows of an answer with the list.
        // LW Nov 2026 - a failed or refused read (a 200 with an error included) is unread, with its
        // code, as the strip reads it: never "none firing"
        function crAlAutomationView(e) {
            const r = e.res;
            const ok = r.state === 'ok' && r.body && Array.isArray(r.body.active_alerts);
            return { away: r.state === 'away', rows: ok ? r.body.active_alerts : [],
                     unread: ok || r.state === 'away' ? null : { code: r.code || 0, state: r.state,
                         // the route's own failure is a 200 with error, say that text rather than the status
                         error: (r.body && typeof r.body.error === 'string' && r.body.error) || '' } };
        }
