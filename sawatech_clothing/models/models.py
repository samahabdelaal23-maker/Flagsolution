from datetime import timedelta

from odoo import _, api, fields, models


class ClothingBrand(models.Model):
    _name = 'clothing.brand'
    _description = 'Brand'
    _order = 'name'

    name = fields.Char(required=True)
    logo = fields.Image(max_width=256, max_height=256)
    product_count = fields.Integer(compute='_compute_count')

    def _compute_count(self):
        for b in self:
            b.product_count = self.env['product.template'].search_count([('cloth_brand_id', '=', b.id)])


class ClothingSizeGuide(models.Model):
    _name = 'clothing.size.guide'
    _description = 'Size Guide'

    name = fields.Char(required=True)
    department = fields.Selection([('men', 'Men'), ('women', 'Women'), ('kids', 'Kids'), ('unisex', 'Unisex')])
    table = fields.Html('Measurements')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    cloth_brand_id = fields.Many2one('clothing.brand', string='Brand')
    cloth_department = fields.Selection([('men', 'Men'), ('women', 'Women'), ('kids', 'Kids'), ('unisex', 'Unisex')],
                                        string='Department')
    cloth_season = fields.Selection([('all', 'All Year'), ('summer', 'Summer'), ('winter', 'Winter'),
                                     ('eid', 'Eid / Ramadan'), ('school', 'Back to School')], string='Season')
    cloth_material = fields.Char('Material')
    cloth_size_guide_id = fields.Many2one('clothing.size.guide', string='Size Guide')
    cloth_min_qty = fields.Float('Low Stock Alert (per variant)', default=2)

    def action_stock_by_branch(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _('Where is it? – %s', self.name), 'res_model': 'stock.quant',
            'view_mode': 'list', 'views': [(self.env.ref('sawatech_clothing.view_quant_where_list').id, 'list')],
            'domain': [('product_tmpl_id', '=', self.id), ('location_id.usage', '=', 'internal')],
            'context': {'group_by': ['location_id', 'product_id']},
        }


class PosOrder(models.Model):
    _name = 'pos.order'
    _inherit = ['pos.order', 'sawa.dashboard.mixin']

    @api.model
    def _sawa_dashboard_data(self):
        dt = fields.Datetime.to_string
        start, end = self._sawa_day_bounds()
        month_start, prev = self._sawa_month_starts()
        paid = ('paid', 'done', 'invoiced')
        today_dom = [('state', 'in', paid), ('date_order', '>=', dt(start)), ('date_order', '<', dt(end))]
        today = self.search(today_dom)
        rev = self._sawa_pos_revenue(month_start)
        rev_prev = self._sawa_pos_revenue(prev, month_start)
        Line = self.env['pos.order.line']
        since = dt(start - timedelta(days=30))
        top = Line.read_group([('order_id.state', 'in', paid), ('order_id.date_order', '>=', since), ('qty', '>', 0)],
                              ['price_subtotal_incl:sum', 'qty:sum'], ['product_id'], orderby='price_subtotal_incl desc', limit=6)
        returns_dom = [('order_id.state', 'in', paid), ('order_id.date_order', '>=', dt(self._sawa_day_bounds(month_start)[0])),
                       ('qty', '<', 0)]
        returns = Line.read_group(returns_dom, ['price_subtotal_incl:sum'], [])
        Product = self.env['product.product']
        stocked = Product.search([('is_storable', '=', True), ('sale_ok', '=', True)])
        low = stocked.filtered(lambda p: p.qty_available <= (p.product_tmpl_id.cloth_min_qty or 0))
        sold_ids = set(Line.search([('order_id.date_order', '>=', dt(start - timedelta(days=60)))]).product_id.ids)
        slow = stocked.filtered(lambda p: p.qty_available > 0 and p.id not in sold_ids)
        avg = sum(today.mapped('amount_total')) / len(today) if today else 0.0
        return {
            'title': _('Clothing Store'), 'subtitle': _('Sales, stock and best sellers'),
            'quick': [{'label': _('Open POS'), 'icon': 'fa-shopping-bag', 'action': 'point_of_sale.action_pos_config_kanban'},
                      {'label': _('New Model'), 'icon': 'fa-plus', 'model': 'product.template',
                       'context': {'default_is_storable': True, 'default_available_in_pos': True}},
                      {'label': _('Branch Transfer'), 'icon': 'fa-exchange', 'action': 'stock.action_picking_tree_all'}],
            'kpis': [
                {'key': 'today', 'label': _('Sales Today'), 'icon': 'fa-shopping-bag', 'money': True,
                 'value': sum(today.mapped('amount_total')), 'sub': _('%s receipts · avg %.3f', len(today), avg),
                 'action': self._sawa_action(self._name, _('Sales Today'), today_dom)},
                {'key': 'month', 'label': _('Sales This Month'), 'icon': 'fa-line-chart', 'money': True, 'value': rev,
                 'delta': self._sawa_delta(rev, rev_prev),
                 'action': self._sawa_action(self._name, _('This Month'), [('state', 'in', paid),
                                             ('date_order', '>=', dt(self._sawa_day_bounds(month_start)[0]))])},
                {'key': 'returns', 'label': _('Returns This Month'), 'icon': 'fa-undo', 'money': True,
                 'value': abs((returns[0]['price_subtotal_incl'] or 0.0) if returns else 0.0),
                 'action': self._sawa_action('pos.order.line', _('Returns'), returns_dom)},
                {'key': 'low', 'label': _('Low Stock Variants'), 'icon': 'fa-exclamation-triangle', 'value': len(low),
                 'alert': bool(low), 'action': self._sawa_action('product.product', _('Low Stock'), [('id', 'in', low.ids)])},
                {'key': 'slow', 'label': _('No Sale in 60 Days'), 'icon': 'fa-snowflake-o', 'value': len(slow),
                 'action': self._sawa_action('product.product', _('Slow Movers'), [('id', 'in', slow.ids)])},
            ],
            'lists': [
                {'title': _('Low stock'), 'icon': 'fa-exclamation-triangle', 'tone': 'danger', 'empty': _('Stock is healthy'),
                 'rows': [{'id': p.id, 'model': 'product.product', 'title': p.display_name,
                           'subtitle': p.default_code or p.barcode or '', 'badge': '%g' % p.qty_available,
                           'badge_tone': 'danger'} for p in low[:8]]},
                {'title': _('Slow movers'), 'icon': 'fa-snowflake-o', 'empty': _('Everything is selling'),
                 'rows': [{'id': p.id, 'model': 'product.product', 'title': p.display_name,
                           'subtitle': _('%g in stock', p.qty_available)} for p in slow[:8]]},
            ],
            'bars': {'title': _('Best sellers (30 days)'), 'money': True,
                     'rows': [{'name': g['product_id'][1], 'amount': g['price_subtotal_incl']} for g in top if g['product_id']]},
        }
