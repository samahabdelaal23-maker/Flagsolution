from . import models


def uninstall_hook(env):
    env['sawa.app.dashboard']._sawa_unlink_menus()
