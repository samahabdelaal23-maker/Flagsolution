from . import models
from . import wizards


def post_init_hook(env):
    env['res.company'].search([])._sawa_ensure_accounting()
