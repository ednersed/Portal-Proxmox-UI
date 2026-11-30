"""The Datacenter page of the Cloud layout.

The datacenter of a cluster (options, storage, SDN with subnets, controllers and IPAM, backup
jobs, replication, Proxmox HA, CPU compatibility, firewall, subscriptions, Ceph, metric
servers) was reachable in Modern only. Cloud mounts the same DatacenterTab on a page of its
own under Infrastructure, keyed by the cluster so a switch starts it fresh. LW
"""
from test_ha_ui import _read


def test_the_page_mounts_the_datacenter_of_the_selected_cluster():
    cloud = _read('web', 'src', 'cloud.js')
    nav = cloud[cloud.index('function CloudSideNav('):cloud.index('function CloudTopbar(')]
    # a tab of the Clusters entry, after its settings
    assert nav.index("{ id: 'clustersettings',") < nav.index("{ id: 'datacenter', label: t('datacenter'), icon: 'Building' }")
    shell = cloud[cloud.index('function CloudShell('):]
    case = shell[shell.index("case 'datacenter':"):]
    case = case[:case.index('break;')]
    assert '<DatacenterTab key={cid} clusterId={cid} addToast={addToast} />' in case
    assert 'data-cloud-datacenter' in case and 'cid\n' in case
    assert "datacenter: T('datacenter') || 'Datacenter'," in shell


def test_the_section_buttons_keep_wrapped_labels_on_the_left():
    dc = _read('web', 'src', 'datacenter.js')
    assert 'className={`w-full flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-left transition-all ${' in dc
