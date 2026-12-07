from . import models


def uninstall_hook(env):
    """Give the Chart of Accounts menu back its standard list view."""
    menu = env.ref('account.menu_action_account_form', raise_if_not_found=False)
    action = env.ref('account.action_account_form', raise_if_not_found=False)
    if menu and action:
        menu.action = action
