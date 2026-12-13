from . import models


def post_init_hook(env):
    env['res.company'].search([])._sawa_ensure_accounting()
    cats = env['pos.category'].browse([env.ref('sawatech_beauty.pos_cat_%s' % k).id
                                       for k in ('hair', 'skin', 'nails', 'makeup', 'gifts')])
    env['pos.config']._sawa_setup_shop('Beauty Shop', cats)
