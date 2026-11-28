"""The floating task bar in the Cloud layout.

Modern had a task bar at the bottom of the screen, as Proxmox has its task log: it opens by a
click or by itself when a task starts, filters by state and by text, can be dragged taller or
shorter and closed. Cloud had only the Tasks page. The dashboard now hands the same TaskBar to
CloudShell, which docks it under the page inside the content column (not fixed over the side
navigation). The bar carries a checkbox for the auto-expand of the profile, and a closed bar
comes back from a button in the top bar that shows how many tasks run. Whether it is shown is
kept in the browser. LW
"""
from test_ha_ui import _read


def _dash():
    return _read('web', 'src', 'dashboard.js')


def _cloud():
    return _read('web', 'src', 'cloud.js')


def _taskbar(dash):
    start = dash.index('function TaskBar(')
    return dash[start:dash.index('\n        }\n', start)]


def test_the_bar_docks_filters_and_toggles_auto_expand():
    bar = _taskbar(_dash())
    assert "docked = false, onToggleAutoExpand }) {" in bar
    assert "${docked ? 'relative flex-none' : 'fixed bottom-0 left-0 right-0'}" in bar
    # the state filter and the free text over type, guest, node, user and result
    assert "<option value=\"running\">{t('runningTasks')}</option>" in bar
    assert 'data-taskbar-search' in bar and "placeholder={t('taskbarSearch')}" in bar
    assert '[formatTaskType(task.type), task.type, task.vmid, task.node, task.user, task.pegaprox_user, task.status, task.exitstatus]' in bar
    assert bar.index('const formatTaskType') < bar.index('const shownTasks')
    assert 'shownTasks.map((task, idx) =>' in bar and 'filteredTasks.map(' not in bar
    # the drag handle and the height it remembers
    assert 'cursor-ns-resize' in bar and "localStorage.setItem('pegaprox-taskbar-height'" in bar
    # auto-expand only while the profile allows it, switched from the bar
    assert 'if (autoExpandEnabled) {' in bar
    assert "{isRunning ? t('cloud.taskRunning') : (_ex || task.status || '-')}" in bar
    assert 'data-taskbar-autoexpand' in bar and 'onChange={() => onToggleAutoExpand()}' in bar


def test_the_dashboard_hands_the_bar_to_the_shell():
    dash = _dash()
    shell = dash[dash.index('<CloudShell'):]
    shell = shell[:shell.index('/>\n', shell.index('taskBar={{'))]
    assert 'shown: showTaskBar,\n' in shell and 'show: () => setShowTaskBar(true),\n' in shell
    assert '<TaskBar docked tasks={tasks}' in shell
    assert 'autoExpandEnabled={user?.taskbar_auto_expand !== false}' in shell
    assert 'updatePreferences({ taskbar_auto_expand: user?.taskbar_auto_expand === false })' in shell
    assert "localStorage.getItem('pegaprox-taskbar-shown') !== 'false'" in dash


def test_the_shell_docks_it_and_the_top_bar_brings_it_back():
    cloud = _cloud()
    shell = cloud[cloud.index('function CloudShell('):]
    assert 'navRef, renderBanners, taskBar, onOpenSearch, backupStatus }) {' in shell
    scroll = shell.index('<div className="cloud-content-scroll">')
    docked = shell.index('{taskBar && taskBar.shown && <div className="cloud-mounted cloud-taskbar" data-cloud-taskbar>{taskBar.render()}</div>}')
    assert scroll < docked
    assert 'taskBar={taskBar}' in shell
    top = cloud[cloud.index('function CloudTopbar('):cloud.index('function CloudDashboard(')]
    assert '{taskBar && !taskBar.shown && (' in top and 'onClick={taskBar.show} data-cloud-show-taskbar' in top
    assert "title={t('cloudShowTaskBar')}" in top
    assert '{taskBar.running > 0 && <span className="cloud-taskbar-count">{taskBar.running}</span>}' in top
    html = _read('web', 'index.html.original')
    assert '.cloud-taskbar { flex:0 0 auto; }' in html


def test_the_tasks_page_and_the_bar_speak_russian():
    tr = _read('web', 'src', 'translations.js')
    ru = tr[tr.index('            ru: {'):]
    for key in ("'cloud.tasks': 'Задачи'", "'cloud.colType': 'Тип'", "'cloud.colTarget': 'Объект'",
                "'cloud.colTime': 'Начало'", "'cloud.taskRunning': 'Выполняется'", "cloudShowTaskBar: 'Показать панель задач'",
                "taskbarSearch: 'Фильтр: тип, ВМ, нода, пользователь'"):
        assert key in ru, key
    page = _cloud()
    page = page[page.index('function CloudTasks('):page.index('function useCloudData(')]
    assert "{t('cloud.taskRunning') || 'Running'}" in page
