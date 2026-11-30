"""Opening a page in the Cloud menu, for the browser tests.

Since the redesign the menu has one entry for pages that belong together (all guests and this
cluster's, a store and its configuration, backups and their servers, ...): the others are tabs
above the page of that entry. A test names the page as the user sees it; this finds the entry, or
the entry whose tab it is.
"""

# the entries that hold more than one page (cloudNavGroups in web/src/cloud.js)
TAB_ENTRIES = ('overview', 'vms', 'datastores', 'backups', 'snapshots', 'replication', 'sdn',
               'topology', 'alerts', 'clusterreport', 'clusters')


def cloud_nav(page, label, timeout=5000):
    """Click the menu entry `label` (text or compiled regex), or the tab of that name."""
    entry = page.locator('.cloud-nav-item', has_text=label)
    if entry.count():
        entry.first.click()
        return
    tab = page.locator('.cloud-subtab', has_text=label)
    if tab.count():
        tab.first.click()
        return
    for nav_id in TAB_ENTRIES:
        parent = page.locator(f'[data-nav-entry="{nav_id}"]')
        if not parent.count():
            continue
        parent.first.click()
        tab = page.locator('.cloud-subtab', has_text=label)
        try:
            tab.first.wait_for(timeout=300)
        except Exception:
            continue
        tab.first.click()
        return
    # nothing of that name: let the click say so, as before
    page.locator('.cloud-nav-item', has_text=label).first.click(timeout=timeout)


def cloud_user_menu(page, title):
    """Pick an item of the profile menu of the top bar by its title (Settings, Refresh, the theme,
    a language): since the redesign the bar keeps only search, the cluster and the task bar."""
    page.locator('.cloud-topbar-actions .cloud-user-btn').first.click()
    page.locator(f'.cloud-menu button[title="{title}"]').first.click()
