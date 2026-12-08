from . import controllers
from . import models


def uninstall_hook(env):
    """Give the usual menus their standard screens back."""
    env['flag.financial.report']._flag_unlink_menus()
    menu = env.ref('account.menu_action_account_form', raise_if_not_found=False)
    action = env.ref('account.action_account_form', raise_if_not_found=False)
    if menu and action and (not menu.action or menu.action._name == 'ir.actions.client'):
        menu.action = action
