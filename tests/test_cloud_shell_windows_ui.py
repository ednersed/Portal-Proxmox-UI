"""The windows and banners of Modern that are not of a page, in the Cloud layout.

Ctrl/Cmd+K, ? and the g chords set state that only Modern drew: in Cloud the keys did nothing,
while a toast told the user to press ?. The password expiry, a node gone down and a lost
connection had banners in Modern alone. The dashboard now draws the palette through
renderCommandPalette, which both layouts call, and mounts the shortcuts, the node alert and the
connection banner beside the Cloud shell too; the password banner goes into the shell under
its HA banners. The shell hands the dashboard a handle (cloudNavRef: go, openGuest,
toggleTheme) while it is mounted, so a pick in the palette, a g chord and t lead to the pages
and the theme of Cloud instead of the tabs of Modern. LW
"""
from test_ha_ui import _read


def _dash():
    return _read('web', 'src', 'dashboard.js')


def _cloud_block(dash):
    start = dash.index('            if (isCloud) {')
    return dash[start:dash.index('\n            }\n', start)]


def test_the_palette_is_drawn_by_one_helper_for_both_layouts():
    dash = _dash()
    cloud_at = dash.index('            if (isCloud) {')
    helper = dash.index('const renderCommandPalette = () => {')
    assert helper < cloud_at and dash.count('<CommandPalette') == 1
    body = dash[helper:cloud_at]
    assert 'const cloud = cloudNavRef.current;' in body
    for marker in ("cloud.openGuest(vm._clusterId, vm)", "if (cloud) cloud.go('overview'); else setActiveTab('overview');",
                   "else if (cloud && id.startsWith('cloud:')) cloud.go(id.slice(6));", "cloud.go('templates')",
                   "navActions={cloud ? CLOUD_PALETTE_PAGES.map("):
        assert marker in body, marker
    # the blueprints of Modern are declared after the Cloud shell: Cloud takes its own branch first
    assert body.index("cloud && id === 'cr-blueprints'") < body.index("id === 'cr-blueprints' && (mdBpNav)")
    assert '{renderCommandPalette()}' in _cloud_block(dash)
    modern = dash[dash.index('\n            }\n', cloud_at):]
    assert modern.count('{renderCommandPalette()}') == 1


def test_the_pages_the_palette_offers_are_pages_of_the_shell():
    dash = _dash()
    pages = dash[dash.index('const CLOUD_PALETTE_PAGES = ['):]
    pages = pages[:pages.index('];')]
    cloud = _read('web', 'src', 'cloud.js')
    nav = cloud[cloud.index('function CloudSideNav('):cloud.index('function CloudTopbar(')]
    ids = [line.split("'")[1] for line in pages.splitlines()[1:] if line.strip().startswith("['")]
    assert ids and 'overview' in ids and 'vms' in ids
    for sid in ids:
        assert "{ id: '%s'," % sid in nav, sid
    assert 'navActions }) {' in dash and '...(navActions || [' in dash


def test_the_keys_lead_to_the_shell_while_it_is_mounted():
    dash = _dash()
    assert 'const cloudNavRef = useRef(null);' in dash
    assert "{ d: 'overview', r: 'vms', s: 'datacenter', a: 'alertrules', p: 'clusterreport' }" in dash
    assert 'if (cloudNav) cloudNav.go(map[e.key]); else setActiveTab(map[e.key]);' in dash
    assert 'if (cloudNavRef.current) { cloudNavRef.current.toggleTheme(); return; }' in dash
    cloud = _read('web', 'src', 'cloud.js')
    shell = cloud[cloud.index('function CloudShell('):]
    assert shell[:shell.index('\n')].rstrip().endswith('navRef, renderBanners }) {')
    assert "navRef.current = { go: selectSection, openGuest: bpNav.openGuest, toggleTheme: " in shell
    assert 'React.useEffect(() => () => { if (navRef) navRef.current = null; }, []);' in shell


def test_the_shortcuts_and_the_banners_are_there_in_cloud():
    block = _cloud_block(_dash())
    for marker in ('<KeyboardShortcutsModal cloud open={showShortcutsModal} onClose={() => setShowShortcutsModal(false)} />',
                   '<NodeAlertBanner', '<ConnectionLostBanner connected={wsConnected} />', 'navRef={cloudNavRef}',
                   'renderBanners={() => <PasswordExpiryBanner onChangePassword={() => setShowProfile(true)} />}'):
        assert marker in block, marker
    cloud = _read('web', 'src', 'cloud.js')
    shell = cloud[cloud.index('function CloudShell('):]
    assert shell.index('<HaLeaderBanner cloud') < shell.index('{renderBanners && renderBanners()}') < shell.index('<div className="cloud-content-scroll">')


def test_the_shortcuts_list_says_what_the_keys_do_in_both_languages():
    ui = _read('web', 'src', 'ui.js')
    table = ui[ui.index('const KEYBOARD_SHORTCUTS = ['):]
    table = table[:table.index('];')]
    # no key that nothing handles: n and Shift+N made no VM and no container (and Portal has no containers)
    assert "['n']" not in table and "'Shift', 'N'" not in table
    assert "{ keys: ['/'],                              desc: 'kbsFocusSearch', modernOnly: true }," in table
    modal = ui[ui.index('function KeyboardShortcutsModal('):ui.index('const API_REF_METHODS')]
    assert 'Keyboard Shortcuts' not in modal and '>then<' not in modal and 'to close' not in modal
    assert 'KEYBOARD_SHORTCUTS.filter(sc => !(cloud && sc.modernOnly))' in modal
    tr = _read('web', 'src', 'translations.js')
    import re
    keys = set(re.findall(r"(?:desc|cloudDesc): '(\w+)'", table)) | {'kbsTitle', 'kbsThen', 'kbsEscBefore', 'kbsEscAfter'}
    for key in keys:
        assert tr.count('                %s: ' % key) == 2, key
