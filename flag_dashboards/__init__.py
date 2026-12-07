from . import models


def uninstall_hook(env):
    env['flag.app.dashboard']._flag_unlink_menus()
