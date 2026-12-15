from . import models
from . import wizards


def post_init_hook(env):
    env['res.company'].search([])._sawa_ensure_accounting()
    cats = env['pos.category'].browse([env.ref('sawatech_autoparts.pos_cat_%s' % k).id
                                       for k in ('engine', 'brakes', 'suspension', 'electrical', 'oils', 'body', 'acc')])
    pos = env['pos.config']._sawa_setup_shop('Parts Counter', cats)
    _setup_pos_pricelists(env, pos)


def _setup_pos_pricelists(env, pos):
    """Let the counter switch to the workshop / fleet price when such a customer is selected."""
    if not pos:
        return
    special = env.ref('sawatech_autoparts.pricelist_workshop') | env.ref('sawatech_autoparts.pricelist_fleet')
    currency = pos.currency_id or pos.company_id.currency_id
    special.filtered(lambda p: p.currency_id != currency).write({'currency_id': currency.id})
    base = pos.pricelist_id or env['product.pricelist'].search(
        [('company_id', 'in', (False, pos.company_id.id)), ('id', 'not in', special.ids),
         ('currency_id', '=', currency.id)], limit=1) \
        or env['product.pricelist'].create({'name': 'Retail Price', 'currency_id': currency.id})
    try:
        with env.cr.savepoint():
            pos.write({'use_pricelist': True, 'pricelist_id': base.id,
                       'available_pricelist_ids': [(6, 0, (base | special).ids)]})
    except Exception:  # noqa: BLE001 - never block the install on POS pricing
        pass
