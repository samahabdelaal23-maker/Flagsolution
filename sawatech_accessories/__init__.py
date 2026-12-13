from . import models


def post_init_hook(env):
    env['res.company'].search([])._sawa_ensure_accounting()
    cats = env['pos.category'].browse([env.ref('sawatech_accessories.pos_cat_%s' % k).id
                                       for k in ('watches', 'jewellery', 'bags', 'sunglasses', 'gifts')])
    env['pos.config']._sawa_setup_shop('Accessories Store', cats)
