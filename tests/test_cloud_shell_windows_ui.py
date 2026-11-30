"""The windows and banners of Modern that are not of a page, in the Cloud layout.

Ctrl/Cmd+K, ? and the g chords set state that only Modern drew: in Cloud the keys did nothing,
while a toast told the user to press ?. The password expiry, a node gone down and a lost
connection had banners in Modern alone. The dashboard now draws the palette through
renderCommandPalette (with Modern gone, only while the shell is mounted), and mounts the shortcuts, the node alert and the
connection banner beside the Cloud shell too; the password banner goes into the shell under
its HA banners. The shell hands the dashboard a handle (cloudNavRef: go, openGuest,
toggleTheme) while it is mounted, so a pick in the palette, a g chord and t lead to the pages
and the theme of Cloud instead of the tabs of Modern. LW
"""
from test_ha_ui import _read


def _dash():
    return _read('web', 'src', 'dashboard.js')


def _cloud_block(dash):
    """The bundle handed to the shell and the return that mounts it."""
    start = dash.index('            const cloudActions = {')
    return dash[start:dash.index('\n            );\n', dash.index('\n            return (\n', start))]


def test_the_palette_leads_to_the_pages_of_the_shell():
    dash = _dash()
    helper = dash.index('const renderCommandPalette = () => {')
    assert helper < dash.index('            const cloudActions = {') and dash.count('<CommandPalette') == 1
    body = dash[helper:dash.index('\n            };\n', helper)]
    assert 'const cloud = cloudNavRef.current;' in body
    assert 'if (!showCommandPalette || !cloud) return null;' in body
    for marker in ("cloud.openGuest(vm._clusterId, vm)", "cloud.go('overview')",
                   "else if (id.startsWith('cloud:')) cloud.go(id.slice(6));", "cloud.go('templates')",
                   "navActions={(cloud.pages || []).map("):
        assert marker in body, marker
    assert 'setActiveTab' not in body
    assert _cloud_block(dash).count('{renderCommandPalette()}') == 1


def test_the_pages_the_palette_offers_are_the_pages_of_the_menu():
    """Every entry of the side menu and every tab of one, with the group it is under; Settings is
    an action of the palette of its own."""
    dash = _dash()
    assert 'CLOUD_PALETTE_PAGES' not in dash
    assert "navActions={(cloud.pages || []).map(([id, label, icon, group]) => ['cloud:' + id, label, icon, group])}" in dash
    assert 'nav.forEach(([id, title, icon, where]) => {' in dash and "subtitle: where || t('action')" in dash
    cloud = _read('web', 'src', 'cloud.js')
    pages = cloud[cloud.index('function cloudNavPages(groups) {'):]
    pages = pages[:pages.index('\n        }\n')]
    assert "[e, ...(e.tabs || [])]" in pages and "if (p.id !== 'settings') out.push([p.id, p.label, p.icon, g.label]);" in pages
    shell = cloud[cloud.index('function CloudShell('):]
    assert 'pages: cloudNavPages(navGroups) };' in shell
    assert 'navActions }) {' in dash and '...(navActions || [' in dash


def test_the_keys_lead_to_the_shell_while_it_is_mounted():
    dash = _dash()
    assert 'const cloudNavRef = useRef(null);' in dash
    assert "{ d: 'overview', r: 'vms', s: 'datacenter', a: 'alertrules', p: 'clusterreport' }" in dash
    assert 'if (map[e.key] && cloudNav) { e.preventDefault(); cloudNav.go(map[e.key]); return; }' in dash
    assert 'if (cloudNavRef.current) cloudNavRef.current.toggleTheme();' in dash
    cloud = _read('web', 'src', 'cloud.js')
    shell = cloud[cloud.index('function CloudShell('):]
    assert 'navRef, renderBanners' in shell[:shell.index('\n')]
    assert "navRef.current = { go: selectSection, openGuest: bpNav.openGuest, toggleTheme: " in shell
    assert 'React.useEffect(() => () => { if (navRef) navRef.current = null; }, []);' in shell


def test_the_shortcuts_and_the_banners_are_there_in_cloud():
    block = _cloud_block(_dash())
    for marker in ('<KeyboardShortcutsModal open={showShortcutsModal} onClose={() => setShowShortcutsModal(false)} />',
                   '<NodeAlertBanner', '<ConnectionLostBanner connected={wsConnected} />', 'navRef={cloudNavRef}',
                   'renderBanners={() => <PasswordExpiryBanner onChangePassword={() => setShowProfile(true)} />}'):
        assert marker in block, marker
    cloud = _read('web', 'src', 'cloud.js')
    shell = cloud[cloud.index('function CloudShell('):]
    assert shell.index('<HaLeaderBanner onOpenHa') < shell.index('{renderBanners && renderBanners()}') < shell.index('<div className="cloud-content-scroll">')


def test_the_shortcuts_list_says_what_the_keys_do_in_both_languages():
    ui = _read('web', 'src', 'ui.js')
    table = ui[ui.index('const KEYBOARD_SHORTCUTS = ['):]
    table = table[:table.index('];')]
    # no key that nothing handles: n and Shift+N made no VM, / focused the search of the Modern header
    assert "['n']" not in table and "'Shift', 'N'" not in table and "['/']" not in table
    assert "{ keys: ['g', 'r'],                         desc: 'kbsGoVms' }," in table
    modal = ui[ui.index('function KeyboardShortcutsModal('):ui.index('const API_REF_METHODS')]
    assert 'Keyboard Shortcuts' not in modal and '>then<' not in modal and 'to close' not in modal
    assert '{KEYBOARD_SHORTCUTS.map((sc, i) => {' in modal and 'cloud' not in modal
    tr = _read('web', 'src', 'translations.js')
    import re
    keys = set(re.findall(r"desc: '(\w+)'", table)) | {'kbsTitle', 'kbsThen', 'kbsEscBefore', 'kbsEscAfter'}
    for key in keys:
        assert tr.count('                %s: ' % key) == 2, key
    for gone in ('kbsFocusSearch', 'kbsGoResources', 'kbsGoAutomation', 'kbsGoReports'):
        assert gone not in tr, gone
