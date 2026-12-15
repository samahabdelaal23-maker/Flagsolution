from . import models
from . import wizards


def post_init_hook(env):
    env['res.company'].search([])._sawa_ensure_accounting()
    cats = env['pos.category'].browse([env.ref('sawatech_autoparts.pos_cat_%s' % k).id
                                       for k in ('engine', 'brakes', 'suspension', 'electrical', 'oils', 'body', 'acc')])
    env['pos.config']._sawa_setup_shop('Parts Counter', cats)
