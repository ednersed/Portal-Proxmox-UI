"""The VM appliance's setup puts the search domain where systemd-resolved reads it.

The appliance resolves through systemd-resolved, and resolved hands a short host name
(an ESXi host added as esx01) to the DNS servers only with a search domain on the link.
The wizard never asked for one, and wrote its nameservers into /etc/resolv.conf, which is
resolved's stub and was rewritten within seconds. Both wizards now take an optional search
domain into 10-pegaprox.network and leave resolv.conf alone. The image cleanup also drops
the netplan file cloud-init wrote for the smoke boot's NIC.

The scripts run here as the workflow ships them, with /etc moved into a temp dir and the
system tools stubbed.
MK Nov 2026

Further down: each image gets the python3-sqlcipher3 of its own architecture, and its smoke
test fails unless PegaProx reports SQLCipher (#1226). NS Nov 2026
"""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, '.github', 'workflows', 'release-images.yml')
NET = 'etc/systemd/network/10-pegaprox.network'

STUBS = {
    'ip': """#!/bin/sh
case "$*" in
  "-o link show") printf '1: lo: <LOOPBACK,UP>\\n2: ens18: <BROADCAST,MULTICAST,UP>\\n';;
  *) printf '    inet 10.99.99.10/24 brd 10.99.99.255 scope global ens18\\n';;
esac
""",
    'systemctl': '#!/bin/sh\nexit 0\n',
    'sleep': '#!/bin/sh\nexit 0\n',
    'clear': '#!/bin/sh\nexit 0\n',
    'passwd': '#!/bin/sh\nexit 0\n',
    'sqlite3': '#!/bin/sh\nexit 0\n',
    'sudo': '#!/bin/sh\nexec "$@"\n',
}


def _read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def _dedent(block, indent):
    return ''.join(line[len(indent):] if line.startswith(indent) else line.lstrip(' ')
                   for line in block.splitlines(True))


def _heredoc(name):
    """The script the workflow writes with `cat > name <<'TAG'`, as it lands in the image."""
    m = re.search(rf"^( *)cat > {re.escape(name)} <<'(\w+)'\n(.*?)^\1\2$", _read(WF), re.M | re.S)
    assert m, f'{name} is not written by release-images.yml'
    return _dedent(m.group(3), m.group(1))


def _cleanup_scrub():
    """The part of the cleanup step that works on the mounted image, from R= to the sync."""
    text = _read(WF)
    step = text[text.index('- name: Zustand des Testboots aus dem Image entfernen'):]
    m = re.search(r'^( *)R=/mnt/img\n(.*?)^\1sudo sync$', step, re.M | re.S)
    assert m, 'the cleanup step lost its R=/mnt/img ... sudo sync part'
    return _dedent(m.group(2), m.group(1))


@pytest.fixture
def sandbox(tmp_path):
    bindir = tmp_path / 'bin'
    bindir.mkdir()
    for name, body in STUBS.items():
        p = bindir / name
        p.write_text(body)
        p.chmod(0o755)
    (tmp_path / 'root').mkdir()
    return tmp_path


def _run(sandbox, script, args=(), stdin='', env=None, move_etc=True):
    root = sandbox / 'root'
    src = script.replace('/etc/', f'{root}/etc/') if move_etc else script
    src = src.replace('[ "$EUID" -ne 0 ]', 'false')
    path = sandbox / 'script.sh'
    path.write_text(src)
    e = {'PATH': f"{sandbox / 'bin'}:/usr/bin:/bin", 'HOME': str(sandbox), 'TERM': 'dumb'}
    e.update(env or {})
    return subprocess.run(['bash', str(path), *args], input=stdin, capture_output=True,
                          text=True, env=e, timeout=30)


def _network(sandbox):
    return (sandbox / 'root' / NET).read_text()


def _domains_ok(value):
    fn = re.search(r'^valid_domains\(\) \{\n.*?^\}\n', _heredoc('pegaprox-setup'), re.M | re.S)
    assert fn, 'pegaprox-setup has no valid_domains'
    r = subprocess.run(['bash', '-c', fn.group(0) + 'valid_domains "$1"', '_', value], timeout=10)
    return r.returncode == 0


def _smoke_boot_root(root):
    for d in ('etc/ssh', 'etc/netplan', 'etc/systemd/system/multi-user.target.wants', 'var/lib/pegaprox/config',
              'var/lib/cloud/instance', 'var/lib/dbus', 'var/log/journal/abc'):
        (root / d).mkdir(parents=True)
    (root / 'etc/passwd').write_text('root:x:0:0::/root:/bin/bash\n')
    (root / 'etc/machine-id').write_text('0123456789abcdef0123456789abcdef\n')
    (root / 'etc/ssh/ssh_host_ed25519_key').write_text('key')
    (root / 'var/lib/pegaprox/config/pegaprox.db').write_text('db')
    (root / 'etc/netplan/50-cloud-init.yaml').write_text(
        'network:\n  version: 2\n  ethernets:\n    ens3:\n      match:\n'
        '        macaddress: "52:54:00:12:34:56"\n      dhcp4: true\n')


# --- NS Nov 2026: the port, and the master key of the smoke boot (#1226) ------------------------

def _port_stubs(sandbox, answer=0):
    log = sandbox / 'calls.log'
    for cmd, code in (('runuser', answer), ('sqlite3', 0)):
        p = sandbox / 'bin' / cmd
        p.write_text(f'#!/bin/sh\necho "$PWD {cmd} $*" >> "{log}"\nexit {code}\n')
        p.chmod(0o755)
    (sandbox / 'root' / 'var' / 'lib' / 'pegaprox').mkdir(parents=True)
    return log


def _with_state_dir(sandbox, script):
    return script.replace('/var/lib/pegaprox', f"{sandbox / 'root'}/var/lib/pegaprox")


# --- NS Nov 2026: python3-sqlcipher3 of the image's own architecture (#1226) --------------------
# The images took python3-sqlcipher3_0.6.4_all.deb from gyptazy's CDN. It holds the x86_64 module
# only: on arm64 it installed, the import failed and PegaProx ran on plain SQLite, and the smoke
# tests only waited for port 5000. Each leg now builds the package of its own arch from the pins
# of apt.pegaprox.com (packaging/apt/build-sqlcipher3-deb.sh), and every smoke test has PegaProx
# say which database backend it runs on (packaging/apt/smoke_backend.py).

HELPER = os.path.join(ROOT, 'packaging', 'apt', 'build-sqlcipher3-deb.sh')
REQS = os.path.join(ROOT, 'packaging', 'apt', 'python-debs', 'requirements.txt')
SMOKE_BACKEND = os.path.join(ROOT, 'packaging', 'apt', 'smoke_backend.py')
IMAGE_DEB = '/var/cache/pegaprox-image/python3-sqlcipher3.deb'
BUILD = 'bash packaging/apt/build-sqlcipher3-deb.sh "${{ matrix.arch }}" "$RUNNER_TEMP/sqlcipher3-deb"'
CHECK = 'python3 -I packaging/apt/smoke_backend.py "$RUNNER_TEMP/keystore-status.json"'


def _flat(text):
    return ' '.join(text.replace('\\\n', ' ').split())


def _job(name):
    m = re.search(rf'^  {re.escape(name)}:\n(.*?)(?=^  [a-z][\w-]*:$|\Z)', _read(WF), re.M | re.S)
    assert m, f'release-images.yml has no job {name}'
    return m.group(1)


def _step(job, name):
    text = _job(job)
    start = text.index(f'      - name: {name}\n')
    nxt = re.search(r'^      - (name|uses):', text[start + 1:], re.M)
    return text[start:start + 1 + nxt.start()] if nxt else text[start:]


def _from_line(step, first):
    """The run block of a step from the line holding `first` on, as the runner sees it."""
    at = step.rindex('\n', 0, step.index(first)) + 1
    return _dedent(step[at:], ' ' * 10)


def _definition():
    """The distrobuilder definition of build-lxc (an unquoted heredoc, the runner expands it)."""
    m = re.search(r'^( *)cat > packaging/lxc/pegaprox-lxc\.yaml <<YAML\n(.*?)^\1YAML$', _read(WF), re.M | re.S)
    assert m, 'build-lxc no longer writes its distrobuilder definition'
    return _dedent(m.group(2), m.group(1))


def _installer_stubs(sandbox):
    log = sandbox / 'calls.log'
    for cmd in ('apt-get', 'wget', 'dpkg', 'sha256sum', 'useradd', 'usermod', 'chpasswd', 'systemctl'):
        p = sandbox / 'bin' / cmd
        p.write_text(f'#!/bin/sh\necho "{cmd} $*" >> "{log}"\nexit 0\n')
        p.chmod(0o755)
    (sandbox / 'bin' / 'id').write_text('#!/bin/sh\nexit 1\n')
    (sandbox / 'bin' / 'id').chmod(0o755)
    (sandbox / 'bin' / 'runuser').write_text(
        f'#!/bin/sh\necho "$PWD runuser $*" >> "{log}"\nprintf \'{{\\n  "db": {{"backend": "sqlcipher"}}\\n}}\\n\'\n')
    (sandbox / 'bin' / 'runuser').chmod(0o755)
    return log


def _amd64_tail(sandbox, leader):
    """The amd64 end of the LXC smoke step from the port wait on, with the host tools stubbed:
    machinectl knows the container with `leader` as its Leader PID (none for ''), nsenter
    answers as PegaProx in there would."""
    log = sandbox / 'calls.log'
    stubs = {
        'curl': '#!/bin/sh\nexit 0\n',
        'ss': '#!/bin/sh\nexit 0\n',
        'tail': '#!/bin/sh\nexit 0\n',
        'timeout': '#!/bin/sh\nshift\nexec "$@"\n',
        'machinectl': f'#!/bin/sh\necho "machinectl $*" >> "{log}"\n'
                      f'[ "$1" = show ] && [ -n "{leader}" ] && echo "{leader}"\nexit 0\n',
        'nsenter': f'#!/bin/sh\necho "nsenter $*" >> "{log}"\n'
                   'printf \'{\\n  "db": {"backend": "sqlcipher", "files": {"/var/lib/pegaprox/config/pegaprox.db": '
                   '"encrypted"}}\\n}\\n\'\n',
    }
    for name, body in stubs.items():
        (sandbox / 'bin' / name).write_text(body)
        (sandbox / 'bin' / name).chmod(0o755)
    (sandbox / 'bin' / 'python3').write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    (sandbox / 'bin' / 'python3').chmod(0o755)
    step = _step('build-lxc', 'Smoke-Test (Container starten + HTTP-Check)')
    script = _from_line(step, 'echo "Warte auf PegaProx auf Port ${PVE_PORT}..."').replace(
        '${{ matrix.arch }}', 'amd64')
    out = sandbox / 'out'
    out.mkdir()
    r = subprocess.run(['bash', '-c', 'set -e\n' + script], cwd=ROOT, capture_output=True, text=True, timeout=60,
                       env={'PATH': f"{sandbox / 'bin'}:/usr/bin:/bin", 'RUNNER_TEMP': str(out), 'PVE_PORT': '5000'})
    return r, (log.read_text().splitlines() if log.exists() else [])


def _status_file(tmp_path, monkeypatch, backend, files=None):
    """--keystore-status as PegaProx prints it, with `backend` as the driver it found and a
    config directory of its own: no database in it, or `files`, name to 'plain', 'encrypted'
    or 'empty'."""
    import pegaprox.constants
    from pegaprox.core import dbcrypto
    cfg = tmp_path / 'config'
    cfg.mkdir()
    heads = {'plain': b'SQLite format 3\x00' + bytes(84), 'encrypted': os.urandom(100), 'empty': b''}
    for name, state in (files or {}).items():
        (cfg / name).write_bytes(heads[state])
    monkeypatch.setattr(pegaprox.constants, 'CONFIG_DIR', str(cfg))
    monkeypatch.setattr(dbcrypto, 'BACKEND', backend)
    out = ('Gevent monkey-patching applied\n'
           + json.dumps({'keystore': {'ok': False, 'source': 'none'}, 'db': dbcrypto.backend_status()}, indent=2)
           + '\n')
    path = tmp_path / 'keystore-status.json'
    path.write_text(out)
    return path


def _tail_env(sandbox, tmp_path):
    for cmd in ('umount', 'qemu-nbd', 'sync'):
        p = sandbox / 'bin' / cmd
        p.write_text('#!/bin/sh\nexit 0\n')
        p.chmod(0o755)
    (sandbox / 'bin' / 'python3').write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    (sandbox / 'bin' / 'python3').chmod(0o755)
    return {'PATH': f"{sandbox / 'bin'}:/usr/bin:/bin", 'RUNNER_TEMP': str(tmp_path)}


def _smoke_backend(path):
    return subprocess.run([sys.executable, '-I', SMOKE_BACKEND, str(path)], capture_output=True, text=True,
                          timeout=30)


def test_the_backend_check_passes_sqlcipher(tmp_path, monkeypatch):
    r = _smoke_backend(_status_file(tmp_path, monkeypatch, 'sqlcipher'))
    assert r.returncode == 0, r.stdout
    assert r.stdout == 'smoke: PegaProx in the image runs its database on SQLCipher\n'


def test_the_backend_check_fails_plain_sqlite(tmp_path, monkeypatch):
    """What PegaProx on an arm64 image with the CDN package said: the module did not import."""
    r = _smoke_backend(_status_file(tmp_path, monkeypatch, 'sqlite-plain'))
    assert r.returncode == 1
    assert r.stdout == ('::error::PegaProx in the image runs its database on sqlite-plain: '
                        'python3-sqlcipher3 does not import there\n')


@pytest.mark.parametrize('text', [
    '',                                                                   # docker exec or nsenter failed
    'Gevent monkey-patching applied\nTraceback (most recent call last):\n  ...\n',
    '{\n  "db": {"backend": "sqlcipher"\n',                               # cut off
    '{\n  "keystore": {"ok": true}\n}\n',
])
def test_no_answer_is_no_pass(tmp_path, text):
    path = tmp_path / 'keystore-status.json'
    path.write_text(text)
    r = _smoke_backend(path)
    assert r.returncode == 1
    assert r.stdout.startswith('::error::no --keystore-status JSON from PegaProx in the image')


def test_a_missing_status_file_is_no_pass(tmp_path):
    r = _smoke_backend(tmp_path / 'nothing.json')
    assert r.returncode == 1 and r.stdout.startswith('::error::no --keystore-status of PegaProx in the image')


def test_a_brace_in_a_log_line_ahead_of_the_status_is_not_taken_for_it(tmp_path, monkeypatch):
    path = _status_file(tmp_path, monkeypatch, 'sqlite-plain')
    path.write_text('[KEYSTORE] {"backend": "sqlcipher"} said someone\n' + path.read_text())
    r = _smoke_backend(path)
    assert r.returncode == 1 and 'runs its database on sqlite-plain' in r.stdout


@pytest.mark.parametrize('files', [{}, {'pegaprox.db': 'encrypted'}, {'pegaprox.db': 'encrypted', 'syslog.db': 'empty'}])
def test_the_backend_check_passes_a_database_that_is_encrypted_or_not_there_yet(tmp_path, monkeypatch, files):
    r = _smoke_backend(_status_file(tmp_path, monkeypatch, 'sqlcipher', files))
    assert r.returncode == 0, r.stdout
    assert r.stdout == 'smoke: PegaProx in the image runs its database on SQLCipher\n'


def test_the_backend_check_fails_a_plain_database_next_to_sqlcipher(tmp_path, monkeypatch):
    """The driver loads, the database stayed plain (PEGAPROX_DISABLE_AUTO_ENCRYPT in the image,
    an auto-encrypt that did not run): the driver alone passed that."""
    path = _status_file(tmp_path, monkeypatch, 'sqlcipher', {'pegaprox.db': 'plain', 'syslog.db': 'encrypted'})
    r = _smoke_backend(path)
    assert r.returncode == 1
    db = tmp_path / 'config' / 'pegaprox.db'
    assert r.stdout == f'::error::PegaProx in the image runs SQLCipher, but its database {db} is plain\n'


def test_a_database_it_cannot_read_is_no_pass(tmp_path):
    path = tmp_path / 'keystore-status.json'
    path.write_text(json.dumps({'db': {'backend': 'sqlcipher', 'files': {
        '/var/lib/pegaprox/config/pegaprox.db': 'unreadable (PermissionError)',
        '/var/lib/pegaprox/config/syslog.db': 'missing'}}}, indent=2) + '\n')
    r = _smoke_backend(path)
    assert r.returncode == 1
    assert r.stdout == ('::error::PegaProx in the image runs SQLCipher, but its database '
                        '/var/lib/pegaprox/config/pegaprox.db is unreadable (PermissionError)\n')


def test_a_release_without_the_file_list_is_checked_by_its_driver(tmp_path):
    """--keystore-status of 1.4.1 and before, which a dispatch build without a tag installs."""
    path = tmp_path / 'keystore-status.json'
    path.write_text(json.dumps({'keystore': {}, 'db': {'backend': 'sqlcipher', 'encrypted_at_rest': True}},
                               indent=2) + '\n')
    assert _smoke_backend(path).returncode == 0


# --- the third-party python3-sqlcipher3 stays out of the images ------------------------------------
# Both images keep that repo for pegaprox. Its python3-sqlcipher3 is 0.6.4, Architecture all with
# the x86_64 module, and sorts under ours (0.6.4-0pegaprox1); a later upload there would not, and an
# apt upgrade on arm64 would swap the module that does not load back in. Each image pins it away.

PIN = '/etc/apt/preferences.d/pegaprox-sqlcipher3'
OURS = '0.6.4-0pegaprox1'
LATER = ('Package: python3-sqlcipher3\nVersion: 0.6.5\nArchitecture: all\nMaintainer: upstream\n'
         'Filename: pool/trixie/main/python3-sqlcipher3_0.6.5_all.deb\nSize: 1\n'
         'Description: Sqlite with encryption\n\n')


def _candidate(tmp_path, source, pref):
    """apt's candidate for python3-sqlcipher3 on arm64 with ours installed, the deb line `source`
    offering 0.6.5 as Architecture all, and `pref` in preferences.d (None: none). Offline: the
    index of that source is written in by hand, apt-cache reads it as if fetched."""
    if not shutil.which('apt-cache'):
        pytest.skip('needs apt-cache')
    m = re.fullmatch(r'deb (?:\[[^\]]*\] )?https?://(\S+?)/? (\S+) (\S+)', source.strip())
    assert m, source
    site, suite, comp = m.groups()
    root = tmp_path / 'apt'
    for d in ('etc/apt/preferences.d', 'etc/apt/apt.conf.d', 'lists/partial', 'cache/archives/partial', 'dpkg'):
        (root / d).mkdir(parents=True)
    (root / 'etc/apt/sources.list').write_text(source.strip() + '\n')
    if pref is not None:
        (root / 'etc/apt/preferences.d/pegaprox-sqlcipher3').write_text(pref)
    lists = str(root / 'lists' / site.replace('/', '_')) + f'_dists_{suite}'
    with open(f'{lists}_Release', 'w') as fh:
        fh.write(f'Origin: upstream\nSuite: {suite}\nCodename: {suite}\nComponents: {comp}\n'
                 'Architectures: all amd64\n')
    with open(f'{lists}_{comp}_binary-all_Packages', 'w') as fh:
        fh.write(LATER)
    (root / 'dpkg/status').write_text(f'Package: python3-sqlcipher3\nStatus: install ok installed\n'
                                      f'Maintainer: PegaProx\nArchitecture: arm64\nVersion: {OURS}\n'
                                      'Description: sqlcipher3\n\n')
    conf = root / 'apt.conf'
    conf.write_text(f'Dir::Etc "{root}/etc/apt/";\nDir::State::lists "{root}/lists/";\n'
                    f'Dir::State::status "{root}/dpkg/status";\nDir::Cache "{root}/cache/";\n'
                    'Dir::Cache::pkgcache "";\nDir::Cache::srcpkgcache "";\n'
                    'APT::Architecture "arm64";\nAPT::Architectures { "arm64"; };\n')
    r = subprocess.run(['apt-cache', 'policy', 'python3-sqlcipher3'], capture_output=True, text=True,
                       timeout=60, env={'APT_CONFIG': str(conf), 'LC_ALL': 'C', 'PATH': '/usr/bin:/bin'})
    assert r.returncode == 0, r.stderr
    m = re.search(r'^\s*Candidate: (\S+)$', r.stdout, re.M)
    assert m, r.stdout
    return m.group(1)


def _lxc_action():
    """The post-files action as distrobuilder gets it: the definition heredoc expanded by bash,
    as on the runner, then the action's YAML block."""
    m = re.search(r'^( *)cat > packaging/lxc/pegaprox-lxc\.yaml <<YAML\n.*?^\1YAML$', _read(WF), re.M | re.S)
    assert m, 'build-lxc no longer writes its distrobuilder definition'
    heredoc = re.sub(r'\$\{\{.*?\}\}', 'arm64', _dedent(m.group(0), m.group(1)))
    r = subprocess.run(['bash', '-c', heredoc.replace('cat > packaging/lxc/pegaprox-lxc.yaml', 'cat', 1)],
                       capture_output=True, text=True, timeout=10,
                       env={'PATH': '/usr/bin:/bin', 'DEBIAN_RELEASE': 'trixie', 'RUNNER_TEMP': '/runner-temp'})
    assert r.returncode == 0, r.stderr
    a = re.search(r'^  - trigger: post-files\n    action: \|-\n(.*?)^\S', r.stdout, re.M | re.S)
    assert a, r.stdout
    return _dedent(a.group(1), ' ' * 6)


# --- publish names the images that did not come ----------------------------------------------------
# A failed arm64 leg reads as success for publish (continue-on-error) and the upload takes what its
# globs find, so an arm64 image could go missing from a release without a word.

VERSION = 'v1.4.2'


def _images(arch):
    return [f'pegaprox-{VERSION}-lxc-{arch}.tar.xz', f'pegaprox-latest-lxc-{arch}.tar.xz',
            f'pegaprox-{VERSION}-vm-{arch}.qcow2', f'pegaprox-vm-{arch}.qcow2',
            f'pegaprox-{VERSION}-vm-{arch}.ova', f'pegaprox-latest-vm-{arch}.ova']


def _publish_check(tmp_path, present):
    """The check step on a dist/ as download-artifact lays it out, with `present` in it."""
    for name in present:
        arch = 'arm64' if '-arm64.' in name else 'amd64'
        d = tmp_path / 'dist' / (('lxc-template-' if '-lxc-' in name else 'vm-image-') + arch)
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(b'image')
    summary = tmp_path / 'summary.md'
    script = _from_line(_step('publish', 'Images vollständig?'), 'FAIL=0')
    r = subprocess.run(['bash', '--noprofile', '--norc', '-eo', 'pipefail', '-c', script], cwd=tmp_path,
                       capture_output=True, text=True, timeout=30,
                       env={'PATH': '/usr/bin:/bin', 'VERSION': VERSION, 'GITHUB_STEP_SUMMARY': str(summary)})
    return r, (summary.read_text() if summary.exists() else '')


