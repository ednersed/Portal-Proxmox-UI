"""The other pages of Cloud in the frame of the redesign: a title, one accent, task outcomes read right.

- The pages that come from the other layouts without a title of their own (networks, storage config,
  cluster settings, datacenter, HA, mappings, alert rules, tags, affinity, hardening, summary, API
  health) get the page header of Cloud from the shell, as its own pages have it.
- The orange of Proxmox that was written into the template (slider thumbs, toggles, the timeline line)
  and the orange buttons of the change plans follow the accent of the palette; Cloud sets the RGB
  channels of its accent, so the opacity classes (bg-proxmox-orange/20 ...) are no longer orange.
- A task of a node list says stopped and puts its outcome in exitstatus: OK there is no failure, on
  the task page or in what needs attention on the overview; WARNINGS is a warning.

Drives the built bundle in headless Chromium with the fake server of tests/test_ha_ui.py; skips
where Playwright is not installed.
"""
import time

import pytest

from cloud_nav import cloud_nav
from test_ha_ui import CLUSTER, NODE_METRICS, VM, _read, browser, open_app  # noqa: F401

TASKS = ('GET', '/api/clusters/c1/tasks')


def test_the_shell_titles_the_pages_that_have_none():
    cloud = _read('web', 'src', 'cloud.js')
    assert ("const CLOUD_SHELL_TITLED = new Set(['networks', 'storage', 'clustersettings', 'datacenter', 'ha', 'mappings',\n"
            "            'alertrules', 'tags', 'affinity', 'hardening', 'clusterreport', 'apihealth']);") in cloud
    assert ('<div className="cloud-shell-head" data-cloud-page-title={section}><CloudPageHeader title={sectionLabels[section]} /></div>'
            in cloud)
    # a primary button of Cloud is a button first
    assert 'className="cloud-btn-primary"' not in cloud


def test_the_template_has_no_fixed_orange_left_where_the_accent_belongs():
    html = _read('web', 'index.html.original')
    for start, end in (('.custom-slider::-webkit-slider-thumb {', '/* Status indicator pulse */'),
                       ('.timeline-line {', '/* Toggle switch */'), ('.toggle-switch.active {', '}')):
        block = html[html.index(start):]
        block = block[:block.index(end)]
        assert '#E57000;' not in block.replace('var(--color-primary, #E57000)', '') and '229, 112, 0, 0.' not in block, start
    dark = html[html.index('body[data-layout="cloud"] {'):]
    assert '--color-primary-rgb: 34, 211, 238;' in dark[:dark.index('}')]
    light = html[html.index('body[data-layout="cloud"][data-cloud-theme="light"] {'):]
    assert '--color-primary:#0098c3; --color-primary-rgb: 0, 152, 195;' in light[:light.index('}')]
    dash = _read('web', 'src', 'dashboard.js')
    assert 'bg-orange-500 hover:bg-orange-600 rounded-lg text-sm text-white' not in dash


@pytest.mark.parametrize('label,section,title', [
    ('Affinity Rules', 'affinity', 'Affinity Rules'), ('Networks', 'networks', 'Networks'),
    ('Cluster Settings', 'clustersettings', 'Cluster Settings'),
])
def test_runtime_a_page_without_a_title_gets_one(open_app, label, section, title):
    app = open_app(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM], metrics=NODE_METRICS)
    cloud_nav(app.page, label)
    head = app.page.locator(f'[data-cloud-page-title="{section}"] .cloud-page-title')
    head.wait_for(timeout=5000)
    assert head.inner_text().strip() == title
    assert app.page.locator('[data-cloud-page-title]').count() == 1
    # a page of Cloud with its own header gets no second one
    cloud_nav(app.page, 'Hosts')
    app.page.locator('[data-host-table]').wait_for(timeout=5000)
    assert app.page.locator('[data-cloud-page-title]').count() == 0


def test_runtime_toggles_and_sliders_take_the_accent(open_app):
    app = open_app(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM], metrics=NODE_METRICS)
    colours = app.page.evaluate("""() => {
        const host = document.querySelector('.cloud-mounted') || document.body;
        const make = (cls) => { const d = document.createElement('div'); d.className = cls; host.appendChild(d); return d; };
        const toggle = make('toggle-switch active'), tint = make('bg-proxmox-orange/80');
        const out = [getComputedStyle(toggle).backgroundColor, getComputedStyle(tint).backgroundColor];
        toggle.remove(); tint.remove();
        return out;
    }""")
    assert colours[0] == 'rgb(34, 211, 238)', colours
    assert colours[1] == 'rgba(34, 211, 238, 0.8)', colours


def test_runtime_a_task_that_stopped_ok_is_no_failure(open_app):
    now = int(time.time())
    tasks = [{'upid': 'a', 'type': 'vzdump', 'status': 'stopped', 'exitstatus': 'OK', 'node': 'pve1', 'starttime': now - 600},
             {'upid': 'b', 'type': 'qmstart', 'status': 'stopped', 'exitstatus': 'WARNINGS: 2', 'node': 'pve1', 'starttime': now - 500},
             {'upid': 'c', 'type': 'qmstart', 'status': 'stopped', 'exitstatus': 'command failed', 'node': 'pve1', 'starttime': now - 400}]
    app = open_app(role='standalone', layout='cloud', clusters=[CLUSTER], resources=[VM], metrics=NODE_METRICS,
                   extra={TASKS: (200, tasks)})
    page = app.page
    cloud_nav(page, 'Overview')
    page.locator('[data-attention="tasks"]').wait_for(timeout=8000)
    assert page.locator('[data-attention="tasks"]').inner_text().strip() == 'Failed tasks in the last day: 1'
    dots = page.locator('.cloud-tasklist .cloud-task-dot').evaluate_all('(xs) => xs.map(x => x.className)')
    # newest first
    assert dots == ['cloud-task-dot is-err', 'cloud-task-dot is-warn', 'cloud-task-dot is-ok'], dots
    cloud_nav(page, 'Tasks')
    page.locator('.cloud-table-row').first.wait_for(timeout=5000)
    chips = [x.strip() for x in page.locator('.cloud-table-row td:first-child').all_inner_texts()]
    assert chips == ['command failed', 'WARNINGS: 2', 'OK'], chips
    assert not app.errors, app.errors
