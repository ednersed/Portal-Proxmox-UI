
        function crDriftTime(s) {
            return s && typeof s === 'string' ? s.replace('T', ' ').slice(0, 16) : '';
        }

        // one GET with what came of it: ok, away (#625), forbidden, notfound, limited, error, offline
        async function crDriftRead(authFetch, url) {
            const r = await authFetch(url);
            if (!r) return { state: 'offline' };
            if (await haLeaderAway(r)) return { state: 'away' };
            const body = await r.json().catch(() => null);
            if (r.ok && body && typeof body === 'object' && !body.error) return { state: 'ok', body };
            const msg = body && typeof body.error === 'string' ? body.error : '';
            const state = r.status === 403 ? 'forbidden' : r.status === 404 ? 'notfound' : r.status === 429 ? 'limited' : 'error';
            return { state, code: r.status, msg };
        }

        function crDriftReadText(read, t) {
            if (!read) return '';
            if (read.state === 'offline') return t('crDriftOffline');
            if (read.state === 'limited') return t('crDriftLimited');
            const code = read.code ? `HTTP ${read.code}` : '';
            return [read.msg, code].filter(Boolean).join(' - ') || t('crLoadFailed');
        }
