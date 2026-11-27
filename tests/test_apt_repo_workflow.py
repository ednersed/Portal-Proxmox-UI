"""apt-repo.yml keeps each privilege in its own job.

The signing key signs whatever is in the publish job's checkout and pool, so that job
builds nothing (no dpkg-buildpackage, no pip, no container) and runs only for a published
release or a manual run from main. The build job, which does run pip and a whole Debian
build, never sees a secret; its smoke test signs with a key it makes up on the spot.
Writing to the release, minting an OIDC token and deploying Pages are separate jobs again.
Read as text, CI has no PyYAML.

NS Oct 2026
"""
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, '.github', 'workflows', 'apt-repo.yml')


def _text():
    with open(WORKFLOW, encoding='utf-8') as fh:
        return fh.read()


def _jobs():
    body = _text().split('\njobs:\n', 1)[1]
    heads = list(re.finditer(r'^  ([a-z][a-z0-9_-]*):\n', body, re.M))
    return {m.group(1): body[m.start():heads[i + 1].start() if i + 1 < len(heads) else len(body)]
            for i, m in enumerate(heads)}


def _code(job):
    """A job without its comment lines."""
    return '\n'.join(line for line in job.splitlines() if not line.lstrip().startswith('#'))


def _permissions(job):
    m = re.search(r'^    permissions:\n((?:      .*\n)+)', job, re.M)
    if not m:
        return {}
    return dict(re.findall(r'^      ([a-z-]+):\s*([a-z]+)', m.group(1), re.M))


def _bytecode_check():
    """The __pycache__ check of smoke-install.sh, as it runs there (set -euo pipefail)."""
    with open(os.path.join(ROOT, 'packaging', 'apt', 'smoke-install.sh'), encoding='utf-8') as fh:
        smoke = fh.read()
    m = re.search(r'^if [^\n]*__pycache__.*?^fi$', smoke, re.M | re.S)
    assert m, 'the __pycache__ check is gone from smoke-install.sh'
    return smoke.split('\n', 1)[0] + '\nset -euo pipefail\n' + m.group(0) + '\necho clean\n'


@pytest.mark.skipif(not shutil.which('bash') or not shutil.which('find'), reason='needs bash and find')
@pytest.mark.parametrize('dirs', [0, 3, 2000])
def test_the_bytecode_check_finds_any_number_of_pycache_dirs(tmp_path, dirs):
    tree = tmp_path / 'usr' / 'lib' / 'pegaprox'
    tree.mkdir(parents=True)
    for i in range(dirs):
        (tree / f'module_with_a_rather_long_directory_name_{i}' / '__pycache__').mkdir(parents=True)
    script = _bytecode_check().replace('/usr/lib/pegaprox', str(tree))
    p = subprocess.run(['bash', '-c', script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    if dirs:
        assert p.returncode == 1 and b'__pycache__ under' in p.stderr, (p.returncode, p.stdout, p.stderr)
    else:
        assert p.returncode == 0 and p.stdout.strip() == b'clean', (p.returncode, p.stdout, p.stderr)
