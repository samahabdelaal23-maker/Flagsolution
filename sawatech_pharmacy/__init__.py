from . import models


def post_init_hook(env):
    env['res.company'].search([])._sawa_ensure_accounting()
    fefo = env.ref('product_expiry.removal_fefo')
    for wh in env['stock.warehouse'].search([]):
        wh.lot_stock_id.removal_strategy_id = fefo
    cats = env['pos.category'].browse([env.ref('sawatech_pharmacy.pos_cat_%s' % k).id
                                       for k in ('otc', 'vitamins', 'care', 'baby', 'devices')])
    env['pos.config']._sawa_setup_shop('Pharmacy Counter', cats)
