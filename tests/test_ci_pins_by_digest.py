"""What the workflows run is fixed by commit and digest, not by a tag that can move.

apt-repo.yml was the one workflow still on version tags (checkout@v4,
upload-pages-artifact@v3, deploy-pages@v4), in the job that imports the APT signing key
(#978). The Docker workflows pinned their actions, but setup-qemu-action and
setup-buildx-action each pull an image of their own (tonistiigi/binfmt, moby/buildkit) by a
moving tag, in jobs that may push to GHCR (#982). Both are pinned now: every action to a
commit with the tag it was resolved from as a comment, every image those two pull to a digest.
NS Oct 2026
"""
import glob
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = sorted(glob.glob(os.path.join(ROOT, '.github', 'workflows', '*.yml')))
USES = re.compile(r'^\s*(?:-\s+)?uses:\s*(\S+)(.*)$', re.M)
DIGEST = r'@sha256:[0-9a-f]{64}'


def _read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def _steps(text, action):
    """The text of every step that uses `action`, up to the next step."""
    out = []
    for m in re.finditer(rf'uses:\s*{re.escape(action)}@', text):
        rest = text[m.end():]
        nxt = re.search(r'\n {4,8}- ', rest)
        out.append(rest[:nxt.start()] if nxt else rest)
    return out


@pytest.mark.parametrize('path', WORKFLOWS, ids=os.path.basename)
def test_every_action_is_pinned_to_a_commit_with_its_tag(path):
    text = _read(path)
    for ref, rest in USES.findall(text):
        if ref.startswith('./'):
            continue
        action, _, pin = ref.partition('@')
        assert re.fullmatch(r'[0-9a-f]{40}', pin), f'{os.path.basename(path)}: {ref} is not pinned to a commit'
        assert re.match(r'\s+#\s*v\d+\.\d+\.\d+\s*$', rest), \
            f'{os.path.basename(path)}: {action} has no "# vX.Y.Z" comment'


# A composite action runs the actions it names itself, and a commit pin on the outer one does
# not pin those. Every composite we use is listed with the commits whose action.yml was read
# and found to pin its inner actions by commit too. upload-pages-artifact v3.0.1 (56afc609)
# called actions/upload-artifact@v4 by tag in the job with pages and id-token write; v4.0.0
# pins it to ea165f8d (v4.6.2). A bump has to be read again and added here.
CHECKED_COMPOSITES = {
    'actions/upload-pages-artifact': {'7b1f4a764d45c48632c6b24a0339c27f5614fb0b'},
}


@pytest.mark.parametrize('path', WORKFLOWS, ids=os.path.basename)
def test_composite_actions_are_on_a_commit_whose_inner_pins_were_checked(path):
    for ref, _ in USES.findall(_read(path)):
        action, _, pin = ref.partition('@')
        if action in CHECKED_COMPOSITES:
            assert pin in CHECKED_COMPOSITES[action], \
                f'{os.path.basename(path)}: {ref} - read its action.yml for unpinned uses: first'


def test_no_long_dash_in_the_workflow_lines_of_this_change():
    for path in WORKFLOWS:
        for line in _read(path).splitlines():
            if '(#978)' in line or '(#982)' in line or '@sha256:' in line:
                assert '\N{EM DASH}' not in line, line
