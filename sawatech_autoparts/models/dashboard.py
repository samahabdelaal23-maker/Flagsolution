from datetime import timedelta

from odoo import _, api, fields, models


class SaleOrder(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'sawa.dashboard.mixin']

    @api.model
    def _sawa_dashboard_data(self):
        dt = fields.Datetime.to_string
        start, end = self._sawa_day_bounds()
        month_start, prev = self._sawa_month_starts()
        now = fields.Datetime.now()
        paid = ('paid', 'done', 'invoiced')
        Pos = self.env['pos.order']
        pos_today_dom = [('state', 'in', paid), ('date_order', '>=', dt(start)), ('date_order', '<', dt(end))]
        pos_today = Pos.search(pos_today_dom)
        so_today_dom = [('state', '=', 'sale'), ('date_order', '>=', dt(start)), ('date_order', '<', dt(end))]
        so_today = self.search(so_today_dom)
        def month_rev(a, b=None):
            dom = [('state', '=', 'sale'), ('date_order', '>=', dt(self._sawa_day_bounds(a)[0]))]
            if b:
                dom.append(('date_order', '<', dt(self._sawa_day_bounds(b)[0])))
            return self._sawa_sum('sale.order', dom, 'amount_total') + self._sawa_pos_revenue(a, b)
        rev, rev_prev = month_rev(month_start), month_rev(prev, month_start)
        quote_dom = [('state', 'in', ('draft', 'sent'))]
        quotes = self.search(quote_dom, order='date_order desc', limit=8)
        workshops = self.env['res.partner'].search([('part_customer_type', 'in', ('workshop', 'fleet'))])
        rec_dom = [('move_type', '=', 'out_invoice'), ('state', '=', 'posted'), ('partner_id', 'child_of', workshops.ids),
                   ('payment_state', 'not in', ('paid', 'reversed', 'in_payment'))]
        Lost = self.env['parts.lost.sale']
        lost_dom = [('state', '=', 'open')]
        lost_top = Lost.read_group([('date', '>=', month_start - timedelta(days=60))], ['quantity:sum'], ['part_request'],
                                   orderby='quantity desc', limit=8)
        stocked = self.env['product.product'].search([('is_storable', '=', True), ('sale_ok', '=', True)])
        low = stocked.filtered(lambda p: p.qty_available <= 2)
        top = self.env['sale.order.line'].read_group(
            [('order_id.state', '=', 'sale'), ('order_id.date_order', '>=', dt(now - timedelta(days=30))),
             ('display_type', '=', False)], ['price_subtotal:sum'], ['product_id'], orderby='price_subtotal desc', limit=6)
        return {
            'title': _('Spare Parts'), 'subtitle': _('Counter, workshop orders and stock'),
            'quick': [{'label': _('Open Counter (POS)'), 'icon': 'fa-shopping-basket', 'action': 'point_of_sale.action_pos_config_kanban'},
                      {'label': _('Find by Vehicle'), 'icon': 'fa-car', 'action': 'sawatech_autoparts.action_parts_finder'},
                      {'label': _('New Quotation'), 'icon': 'fa-file-text-o', 'model': 'sale.order'},
                      {'label': _('Log Lost Sale'), 'icon': 'fa-question-circle', 'model': 'parts.lost.sale'}],
            'strip': [],
            'kpis': [
                {'key': 'today', 'label': _('Sales Today'), 'icon': 'fa-shopping-basket', 'money': True,
                 'value': sum(pos_today.mapped('amount_total')) + sum(so_today.mapped('amount_total')),
                 'sub': _('%(p)s counter · %(s)s orders', p=len(pos_today), s=len(so_today)),
                 'action': self._sawa_action('pos.order', _('Counter Sales Today'), pos_today_dom)},
                {'key': 'month', 'label': _('Sales This Month'), 'icon': 'fa-line-chart', 'money': True, 'value': rev,
                 'delta': self._sawa_delta(rev, rev_prev),
                 'action': self._sawa_action(self._name, _('Orders'), [('state', '=', 'sale')])},
                {'key': 'quotes', 'label': _('Open Quotations'), 'icon': 'fa-file-text-o', 'money': True,
                 'value': self._sawa_sum('sale.order', quote_dom, 'amount_total'), 'sub': _('%s quotes', self.search_count(quote_dom)),
                 'action': self._sawa_action(self._name, _('Open Quotations'), quote_dom)},
                {'key': 'rec', 'label': _('Due from Workshops'), 'icon': 'fa-wrench', 'money': True,
                 'value': self._sawa_sum('account.move', rec_dom, 'amount_residual'),
                 'action': self._sawa_action('account.move', _('Workshop Invoices'), rec_dom)},
                {'key': 'low', 'label': _('Low Stock Parts'), 'icon': 'fa-exclamation-triangle', 'value': len(low),
                 'alert': bool(low), 'action': self._sawa_action('product.product', _('Low Stock'), [('id', 'in', low.ids)])},
                {'key': 'lost', 'label': _('Open Part Requests'), 'icon': 'fa-question-circle', 'value': Lost.search_count(lost_dom),
                 'sub': _('lost sales to follow up'), 'action': self._sawa_action('parts.lost.sale', _('Part Requests'), lost_dom)},
            ],
            'lists': [
                {'title': _('Open quotations'), 'icon': 'fa-file-text-o', 'empty': _('No open quotations'),
                 'rows': [{'id': q.id, 'model': self._name, 'title': q.partner_id.name,
                           'subtitle': '%s · %s' % (q.name, q.part_vehicle_id.display_name or q.part_plate or ''),
                           'badge': '%.3f' % q.amount_total} for q in quotes]},
                {'title': _('Most requested missing parts (90 days)'), 'icon': 'fa-question-circle', 'tone': 'danger',
                 'empty': _('No lost sales logged'),
                 'rows': [{'id': False, 'model': 'parts.lost.sale', 'title': g['part_request'],
                           'subtitle': _('%s asked', int(g['quantity'] or 0)), 'badge': ''} for g in lost_top]},
            ],
            'bars': {'title': _('Top selling parts (30 days)'), 'money': True,
                     'rows': [{'name': g['product_id'][1], 'amount': g['price_subtotal']} for g in top if g['product_id']]},
        }
