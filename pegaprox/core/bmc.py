# -*- coding: utf-8 -*-
"""In-band BMC / hardware health via local `ipmitool` (#609).

CREDENTIAL-FREE by design: instead of storing BMC network credentials and
reaching the BMC over its management network (the "crown-jewels" path — see the
Redfish opt-in phase), we SSH to the PVE node — access Portal Proxmox UI already has for
lm-sensors / fencing — and run `ipmitool` LOCALLY there. The host talks to its
own BMC over the internal KCS interface (`/dev/ipmi0`) with no username/password
and without bridging the data network to the out-of-band management plane.

Read-only: only `sdr` / `sel` / `fru` / `dcmi` / `chassis status` are issued —
no power / virtual-media / firmware commands. Availability is opportunistic:
if `ipmitool` or `/dev/ipmi0` is absent we return `available=False` and change
nothing on the host (Portal Proxmox UI never auto-enables the IPMI channel — the optional
install + the compliance acknowledgement are gated at the API layer).

Parsers are pure (text -> dict) so they can be fixture-tested without hardware.
"""

import re

# Markers so the whole read is ONE SSH round-trip; the orchestrator splits on them.
_M_SENS, _M_CHAS, _M_POWER, _M_FRU, _M_SEL = (
    '__PP_SENSORS__', '__PP_CHASSIS__', '__PP_POWER__', '__PP_FRU__', '__PP_SEL__')

# Single shell script run on the node. Bails early (no host mutation) when the
# in-band interface is missing, so we never touch a hardened box that removed it.
INBAND_PROBE_CMD = (
    "if ! command -v ipmitool >/dev/null 2>&1; then echo __PP_NO_IPMITOOL__; exit 0; fi; "
    "if ! ipmitool mc info >/dev/null 2>&1; then echo __PP_NO_BMC__; exit 0; fi; "
    "echo " + _M_SENS + "; ipmitool sdr elist 2>/dev/null; "
    "echo " + _M_CHAS + "; ipmitool chassis status 2>/dev/null; "
    "echo " + _M_POWER + "; ipmitool dcmi power reading 2>/dev/null; "
    "echo " + _M_FRU + "; ipmitool fru print 0 2>/dev/null; "
    "echo " + _M_SEL + "; ipmitool sel elist last 25 2>/dev/null"
)

# ipmitool sdr status tokens -> normalized health
_SDR_STATUS = {'ok': 'ok', 'ns': 'na', 'nc': 'warning', 'cr': 'critical', 'nr': 'critical'}

# --- In-band hardware-monitoring consent (#609) --------------------------------
# The feature must be explicitly enabled with a mandatory compliance acknowledgement
# before any read/install runs. The warning text lives HERE (single source) so the
# audit record can reference an exact version — bump the version when the wording
# materially changes and a stored ack below it re-prompts. (The network-Redfish
# opt-in is a separate, sharper warning with an enforced delay — a later phase.)
#
# The VERSION spans ALL languages: every _HW_CONSENT_TEXT entry is the SAME warning,
# v1, in a different language — they must stay semantically equivalent and be bumped
# together. version + require_delay_seconds are injected by hw_consent_warning() so
# they can never drift per-language. The acknowledged language is recorded alongside
# the version at ack time (which exact text the user actually saw).
HW_CONSENT_VERSION = 1
HW_CONSENT_DELAY_SECONDS = 0   # in-band: mandatory confirm, no forced wait (Redfish will use >0)

_HW_CONSENT_TEXT = {
    'en': {
        'title': 'Enable in-band hardware monitoring (IPMI)',
        'summary': 'Portal Proxmox UI will read hardware health directly on each node through its local IPMI interface.',
        'points': [
            'Reads happen on the node over its local IPMI channel (/dev/ipmi0) — no BMC network credentials are stored, and the out-of-band management network is not accessed.',
            'Only read-only IPMI commands are issued (sensors, event log, FRU inventory, power). No power, virtual-media or firmware operations.',
            'If you enable installation, Portal Proxmox UI will install the "ipmitool" package and may load the IPMI kernel modules on the node.',
            'On strictly hardened systems the local IPMI interface may be intentionally disabled under a least-functionality baseline. Enabling this here does not override that — where the interface is absent, Portal Proxmox UI reports no data rather than re-enabling it.',
        ],
        'compliance_note': 'Enabling this may be relevant to your least-functionality and BMC-hardening controls (e.g. CMMC / NIST 800-171 3.4.6 and 3.1.5, DISA STIG BMC/OOB guidance). Confirm with your compliance owner. This is not legal advice.',
        'confirm_label': 'I understand, and I accept responsibility for enabling this',
    },
    'ru': {
        'title': 'Включить мониторинг оборудования внутри узла (IPMI)',
        'summary': 'Portal Proxmox UI будет читать состояние оборудования прямо на каждом узле через его локальный интерфейс IPMI.',
        'points': [
            'Чтение идёт на самом узле по локальному каналу IPMI (/dev/ipmi0): сетевые учётные данные BMC не хранятся, сеть внешнего управления (out-of-band) не используется.',
            'Выполняются только команды IPMI на чтение (датчики, журнал событий, инвентарь FRU, питание). Никаких операций с питанием, виртуальными носителями или прошивкой.',
            'Если разрешить установку, Portal Proxmox UI установит пакет «ipmitool» и может загрузить модули ядра IPMI на узле.',
            'На жёстко защищённых системах локальный интерфейс IPMI может быть намеренно отключён по принципу минимальной функциональности. Эта настройка его не включает: если интерфейса нет, Portal Proxmox UI просто не показывает данные.',
        ],
        'compliance_note': 'Включение может затрагивать ваши требования к минимальной функциональности и защите BMC. Согласуйте с ответственным за соответствие требованиям. Это не юридическая консультация.',
        'confirm_label': 'Я понимаю и беру на себя ответственность за включение',
    },
}


def hw_consent_warning(lang=None):
    """The consent warning for `lang` (falls back to English), with the shared
    version + delay injected so they can never drift per-language."""
    base = (lang or 'en').split('-')[0].lower()
    text = _HW_CONSENT_TEXT.get(base) or _HW_CONSENT_TEXT['en']
    return {'version': HW_CONSENT_VERSION, 'require_delay_seconds': HW_CONSENT_DELAY_SECONDS, **text}


# Backward-compat English alias for callers/tests that referenced the old constant.
HW_CONSENT_WARNING = hw_consent_warning('en')


# --- Out-of-band Redfish consent (#609 phase 3) --------------------------------
# A SEPARATE, sharper opt-in from the in-band one: Redfish crosses onto the
# management network and uses STORED CREDENTIALS, so it carries an enforced
# 5-second delay before the confirm button can be pressed (require_delay_seconds).
# Same versioning contract: one v1 warning in 7 languages, bumped together.
REDFISH_CONSENT_VERSION = 1
REDFISH_CONSENT_DELAY_SECONDS = 5   # out-of-band: sharper warning, enforced wait

_REDFISH_CONSENT_TEXT = {
    'en': {
        'title': "Enable out-of-band hardware monitoring (Redfish)",
        'summary': "Portal Proxmox UI will read hardware health over the management network using the BMC Redfish API, with credentials you store per node.",
        'points': [
            "This is out-of-band and CREDENTIALED: Portal Proxmox UI stores a BMC username and password per node and connects to the BMC over its management network — unlike in-band IPMI, which uses no credentials.",
            "Only read-only Redfish requests are made (system status, thermal, power, event log). No power, virtual-media, BIOS or firmware operations.",
            "Connecting the data plane to the out-of-band management network widens your attack surface. Ensure this crossing is acceptable under your network-segmentation and boundary-protection controls.",
            "BMC credentials are stored encrypted, but a compromise of Portal Proxmox UI would expose management-plane access. Use a dedicated read-only BMC account where your BMC supports it.",
        ],
        'compliance_note': "Out-of-band monitoring may be relevant to your boundary-protection and least-privilege controls (e.g. CMMC / NIST 800-171 3.13.1, 3.13.2 and 3.1.5, DISA STIG BMC/OOB guidance). Confirm with your compliance owner. This is not legal advice.",
        'confirm_label': "I understand the out-of-band and credential risk, and I accept responsibility for enabling this",
    },
    'ru': {
        'title': "Включить внешний мониторинг оборудования (Redfish)",
        'summary': "Portal Proxmox UI будет читать состояние оборудования по сети управления через Redfish API контроллера BMC, с учётными данными, которые вы сохраните для каждого узла.",
        'points': [
            "Это внешний доступ С УЧЁТНЫМИ ДАННЫМИ: Portal Proxmox UI хранит логин и пароль BMC для каждого узла и подключается к BMC по сети управления. Внутренний IPMI учётных данных не использует.",
            "Выполняются только запросы Redfish на чтение (состояние системы, температура, питание, журнал событий). Никаких операций с питанием, виртуальными носителями, BIOS или прошивкой.",
            "Подключение к сети внешнего управления расширяет поверхность атаки. Убедитесь, что это допустимо по вашим правилам сегментации сети и защиты периметра.",
            "Учётные данные BMC хранятся в зашифрованном виде, но компрометация Portal Proxmox UI откроет доступ к сети управления. Используйте отдельную учётную запись BMC только на чтение, если BMC это поддерживает.",
        ],
        'compliance_note': "Внешний мониторинг может затрагивать ваши требования к защите периметра и минимальным привилегиям. Согласуйте с ответственным за соответствие требованиям. Это не юридическая консультация.",
        'confirm_label': "Я понимаю риски внешнего доступа и хранения учётных данных и беру на себя ответственность за включение",
    },
}


def redfish_consent_warning(lang=None):
    """The out-of-band Redfish consent warning for `lang` (falls back to English),
    with the shared version + the enforced 5s delay injected."""
    base = (lang or 'en').split('-')[0].lower()
    text = _REDFISH_CONSENT_TEXT.get(base) or _REDFISH_CONSENT_TEXT['en']
    return {'version': REDFISH_CONSENT_VERSION, 'require_delay_seconds': REDFISH_CONSENT_DELAY_SECONDS, **text}


def _num(s):
    """First numeric token in a string as float, or None."""
    m = re.search(r'-?\d+(?:\.\d+)?', s or '')
    return float(m.group(0)) if m else None


def parse_sensors(text):
    """`ipmitool sdr elist` -> [{name, kind, value, unit, reading, status}].

    Line shape: ``Name | 01h | ok | 3.1 | 45 degrees C`` (pipe-separated, 5 cols).
    kind is derived from the reading unit (temp / fan / volt / power / other).
    """
    out = []
    for line in (text or '').splitlines():
        if '|' not in line:
            continue
        cols = [c.strip() for c in line.split('|')]
        if len(cols) < 5:
            continue
        name, status_tok, reading = cols[0], cols[2].lower(), cols[4]
        if not name:
            continue
        rl = reading.lower()
        if 'degrees c' in rl or rl.endswith(' c') or 'degree' in rl:
            kind, unit = 'temp', '°C'
        elif 'rpm' in rl:
            kind, unit = 'fan', 'RPM'
        elif 'volt' in rl:
            kind, unit = 'volt', 'V'
        elif 'watt' in rl:
            kind, unit = 'power', 'W'
        elif 'amp' in rl:
            kind, unit = 'current', 'A'
        else:
            kind, unit = 'discrete', ''
        out.append({
            'name': name,
            'kind': kind,
            'value': _num(reading) if kind not in ('discrete',) else None,
            'unit': unit,
            'reading': reading,
            'status': _SDR_STATUS.get(status_tok, status_tok or 'na'),
        })
    return out


def parse_chassis(text):
    """`ipmitool chassis status` -> {power, intrusion, fault, ...}."""
    d = {}
    for line in (text or '').splitlines():
        if ':' not in line:
            continue
        k, v = line.split(':', 1)
        k, v = k.strip().lower(), v.strip()
        if k == 'system power':
            d['power'] = v
        elif 'intrusion' in k:
            d['intrusion'] = v
        elif 'fault' in k and v:
            d.setdefault('faults', []).append(f"{k}: {v}")
    return d


def parse_power(text):
    """`ipmitool dcmi power reading` -> instantaneous watts (float) or None."""
    for line in (text or '').splitlines():
        if 'instantaneous power reading' in line.lower():
            return _num(line)
    return None


def parse_fru(text):
    """`ipmitool fru print 0` -> {manufacturer, product, serial, part, board_*}."""
    kv = {}
    for line in (text or '').splitlines():
        if ':' not in line:
            continue
        k, v = line.split(':', 1)
        kv[k.strip().lower()] = v.strip()
    g = lambda *keys: next((kv[k] for k in keys if kv.get(k)), '')
    return {
        'manufacturer': g('product manufacturer', 'board mfg', 'chassis manufacturer'),
        'product': g('product name', 'board product'),
        'serial': g('product serial', 'board serial', 'chassis serial'),
        'part': g('product part number', 'board part number'),
    }


# IPMI levels run non-critical < critical < non-recoverable. The threshold and severity
# descriptions as ipmitool prints them (include/ipmitool/ipmi_sel.h): "Upper Non-critical
# going high", "Transition to Critical from less severe", "Transition to OK", ...
_SEL_LEVEL = re.compile(r'\b(?:lower|upper) (non-critical|critical|non-recoverable) going\b'
                        r'|\btransition to (ok|non-critical|critical|non-recoverable)\b')
_SEL_LEVEL_SEVERITY = {'ok': 'info', 'non-critical': 'warning', 'critical': 'critical',
                       'non-recoverable': 'critical'}


def parse_sel(text, limit=25):
    """`ipmitool sel elist` -> recent hardware events (newest first).

    Line shape: ``12 | 07/14/2026 | 21:30:05 | Power Supply PSU2 | Failure detected | Asserted``
    """
    events = []
    for line in (text or '').splitlines():
        if '|' not in line:
            continue
        cols = [c.strip() for c in line.split('|')]
        if len(cols) < 4:
            continue
        # cols: id, date, time, sensor, [description], [state]
        ts = (cols[1] + ' ' + cols[2]).strip() if len(cols) >= 3 else ''
        sensor = cols[3] if len(cols) > 3 else ''
        desc = cols[4] if len(cols) > 4 else ''
        state = cols[5] if len(cols) > 5 else ''
        low = (desc + ' ' + state + ' ' + sensor).lower()
        level = _SEL_LEVEL.search(desc.lower())
        if level:
            # a threshold or severity event names its own level; a sensor name with
            # 'lost' in it does not make "Transition to Non-critical from OK" critical
            sev = _SEL_LEVEL_SEVERITY[level.group(1) or level.group(2)]
        else:
            # 'non-critical' holds 'critical', so it comes out before the critical test
            hard = low.replace('non-critical', '')
            sev = 'critical' if any(w in hard for w in ('fail', 'critical', 'non-recoverable',
                                                        'fault', 'error', 'lost')) \
                else 'warning' if any(w in low for w in ('warn', 'non-critical', 'degrad', 'intrusion')) \
                else 'info'
        # MK Aug 2026 (#686) — track assert vs deassert so the health rollup can tell a
        # currently-active fault from a months-old event that has since cleared.
        _st = state.lower()
        assertion = 'deasserted' if 'deassert' in _st else 'asserted' if 'assert' in _st else ''
        events.append({'id': cols[0], 'time': ts, 'sensor': sensor,
                       'description': (desc + (' — ' + state if state else '')).strip(' —'),
                       'severity': sev, 'assertion': assertion})
    events.reverse()  # newest first
    return events[:limit]


def _active_sel_events(sel):
    """SEL events that represent a *currently-active* condition. `sel` is newest-first (see
    parse_sel). A 'Deasserted' entry clears its sensor, so an older 'Asserted' for the same
    sensor no longer counts — this is what stops a months-old 'AC lost' / 'PSU fail' log line
    from pinning the whole node to Critical after the fault cleared. Events with no
    assert/deassert marker are treated as history, not current state.

    Truncation-safe: parse_sel keeps the NEWEST events, and a deassert is always newer than the
    assert it clears — so if an assert survives the cut, its deassert did too. The 25-event cap
    can never strand a resolved assert as permanently active."""
    cleared, active = set(), []
    for e in sel:  # newest -> oldest
        key = (e.get('sensor') or '').lower()
        a = e.get('assertion', '')
        if a == 'deasserted':
            cleared.add(key)
        elif a == 'asserted' and key not in cleared:
            active.append(e)
    return active


def _health_rollup(sensors, sel, chassis):
    """Overall node hardware health + the specific items that drive it.

    MK Aug 2026 (#686) — was `any(e['severity']=='critical' for e in sel)`, which latched the
    whole node Critical on ANY historical SEL entry (incl. months-old, already-deasserted power
    events) even while every live sensor read green. First pass kept *currently-active* SEL
    assertions as a driver via _active_sel_events().

    NS Aug 2026 (#714) — that still wasn't enough on HP iLO 4 / ProLiant Gen9: the recovery is
    logged as one 'Redundancy Lost — Deasserted' on the Power-Unit sensor, but the per-PSU
    'Power Supply failure — Asserted' carries a DIFFERENT sensor name and never gets its own
    deassert, so the assert-vs-deassert pairing can't clear it and the node stayed Critical while
    iLO's own live status read OK on every component. The SEL is history, not current state — so it
    no longer drives the badge here either (it stays in the separately-returned `events` list).
    Status is now the worst of live `ipmitool sensor` status + chassis intrusion — the live
    reading of a recovered PSU/fan/temp is authoritative. This matches the Redfish rollup, which
    already leans on the BMC's own live Health and treats LogEntry history as informational.

    Returns {'status': 'ok'|'warning'|'critical', 'reasons': [{source, label, severity}]}.
    """
    reasons = []
    for s in sensors:
        if s.get('status') in ('critical', 'warning'):
            reasons.append({'source': 'sensor', 'label': s.get('name') or 'sensor',
                            'severity': s['status']})
    if (chassis.get('intrusion', '') or '').lower() not in ('', 'inactive', 'not present', 'disabled'):
        reasons.append({'source': 'chassis', 'label': f"chassis intrusion: {chassis.get('intrusion')}",
                        'severity': 'critical'})
    if any(r['severity'] == 'critical' for r in reasons):
        status = 'critical'
    elif any(r['severity'] == 'warning' for r in reasons):
        status = 'warning'
    else:
        status = 'ok'
    return {'status': status, 'reasons': reasons}


def parse_inband(raw):
    """Split the marker-delimited SSH output and parse every section.

    Returns {'available': bool, 'reason'?: str, 'health', 'sensors', 'chassis',
    'power_w', 'fru', 'events'}.
    """
    raw = raw or ''
    if '__PP_NO_IPMITOOL__' in raw:
        return {'available': False, 'reason': 'ipmitool is not installed on this node'}
    if '__PP_NO_BMC__' in raw:
        return {'available': False, 'reason': 'no in-band BMC / IPMI interface (/dev/ipmi0) on this node'}

    def section(marker, nxt):
        try:
            body = raw.split(marker, 1)[1]
        except IndexError:
            return ''
        for m in nxt:
            if m in body:
                body = body.split(m, 1)[0]
        return body

    sensors = parse_sensors(section(_M_SENS, [_M_CHAS, _M_POWER, _M_FRU, _M_SEL]))
    chassis = parse_chassis(section(_M_CHAS, [_M_POWER, _M_FRU, _M_SEL]))
    power_w = parse_power(section(_M_POWER, [_M_FRU, _M_SEL]))
    fru = parse_fru(section(_M_FRU, [_M_SEL]))
    events = parse_sel(section(_M_SEL, []))
    # NS Aug 2026 (#714) — tag which SEL entries are still an active assertion (not yet paired by
    # a newer deassert) so the event-log UI can separate a live fault from resolved history. This
    # is context only; the health badge is driven by live sensors + chassis, not the SEL.
    _active_ids = {id(e) for e in _active_sel_events(events)}
    for e in events:
        e['active'] = id(e) in _active_ids
    if not (sensors or chassis or events or power_w is not None or any(fru.values())):
        return {'available': False, 'reason': 'in-band BMC returned no data'}
    hr = _health_rollup(sensors, sel=events, chassis=chassis)
    return {
        'available': True,
        'health': hr['status'],
        'health_reasons': hr['reasons'],
        'sensors': sensors,
        'chassis': chassis,
        'power_w': power_w,
        'fru': fru,
        'events': events,
    }


def read_node_bmc_inband(mgr, node, timeout=15):
    """Orchestrator: SSH to `node`, run the read-only ipmitool probe, parse it.

    Credential-free (in-band). Returns the parse_inband() dict, or an
    {'available': False, 'reason': ...} on any SSH/resolution failure. Never
    mutates the node. The compliance acknowledgement + optional install are
    enforced by the caller (API layer), not here.
    """
    try:
        ip = mgr._get_node_ip(node)
        if not ip:
            return {'available': False, 'reason': f'no SSH-reachable IP for node {node}'}
        from pegaprox.utils.ssh import node_login
        user = node_login(mgr.config)

        # NS Aug 2026 (#609) — "credential-free" here means no BMC creds, but it still needs a
        # node shell. The read originally tried ONLY _ssh_run_command_output (agent/known-key
        # auth), so a node reachable purely by password (root@pam, no key deployed) got nothing
        # back -> "SSH unavailable", even though the stored cluster password would have worked.
        # Mirror the key -> agent -> password fallback the HA/maintenance node-SSH paths already
        # use (manager.py). INBAND_PROBE_CMD always echoes a marker on a live shell, so an
        # empty/None result reliably means "this auth didn't connect" -> safe to fall through.
        def _has_output(x):
            return x is not None and str(x).strip() != ''

        raw = None
        ssh_key = getattr(mgr.config, 'ssh_key', '') or ''
        # the probe only reads, so the transport guard of an automatic leader lets it
        # through without a confirmed step (#625)
        from pegaprox.core import ha
        from pegaprox.utils.ssh import ssh_password_to
        with ha.reading():
            if ssh_key:
                raw = mgr._ssh_run_command_with_key_output(ip, user, INBAND_PROBE_CMD, ssh_key, timeout=timeout)
            if not _has_output(raw):
                raw = mgr._ssh_run_command_output(ip, user, INBAND_PROBE_CMD, timeout=timeout)
            if not _has_output(raw):
                # not config.pass_ - on a token cluster that is the token secret. The
                # node's own password where it has one (#1136)
                ssh_pass = ssh_password_to(mgr, ip)
                if ssh_pass:
                    raw = mgr._ssh_run_command_with_password_output(ip, user, INBAND_PROBE_CMD, ssh_pass, timeout=timeout)
        if not _has_output(raw):
            return {'available': False, 'reason': 'no response from node (SSH unavailable or auth failed?)'}
        return parse_inband(raw)
    except Exception as e:  # noqa: BLE001 — surface as unavailable, never raise into the route
        return {'available': False, 'reason': f'in-band BMC read failed: {e}'}
