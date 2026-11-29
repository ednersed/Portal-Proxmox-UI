"""SECURITY.md sends reports and checks to this project, not to PegaProx.

The policy came from upstream unchanged: vulnerabilities in Portal Proxmox UI were to be
reported to the PegaProx team (their advisories and mail address), and the provenance check
named upstream's image and repository. A report about this fork went to people who do not
ship it, and the check could only ever verify upstream's image.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


def test_reports_go_to_the_advisories_of_this_repository():
    doc = _read('SECURITY.md')
    assert 'https://github.com/ednersed/Portal-Proxmox-UI/security/advisories/new' in doc
    assert 'support@pegaprox.com' not in doc
    assert 'project-pegaprox/security' not in doc


def test_the_provenance_check_names_our_image_and_the_workflow_attests_it():
    doc = _read('SECURITY.md')
    cmds = re.findall(r'^gh attestation verify .*$', doc, flags=re.M)
    assert cmds == ['gh attestation verify oci://ghcr.io/ednersed/portal-proxmox-ui:<version> '
                    '-R ednersed/Portal-Proxmox-UI']
    wf = _read('.github', 'workflows', 'docker.yml')
    assert 'actions/attest-build-provenance@' in wf
    assert 'id-token: write' in wf and 'attestations: write' in wf
    step = wf[wf.index('- name: Attest provenance'):wf.index('- name: Digest')]
    assert "if: github.event_name != 'pull_request'" in step
    assert 'subject-digest: ${{ steps.build.outputs.digest }}' in step
    assert 'push-to-registry: true' in step
