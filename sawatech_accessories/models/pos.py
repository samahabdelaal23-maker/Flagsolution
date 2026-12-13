from datetime import timedelta

from odoo import _, api, fields, models


class PosOrder(models.Model):
    _name = 'pos.order'
    _inherit = ['pos.order', 'sawa.dashboard.mixin']

    warranty_ids = fields.One2many('acc.warranty', 'pos_order_id')

    def _process_saved_order(self, draft):
        res = super()._process_saved_order(draft)
        if not draft and self.state in ('paid', 'done', 'invoiced') and not self.warranty_ids:
            self.env['acc.warranty'].sudo()._create_for_pos_order(self)
        return res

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
        Repair = self.env['acc.repair']
        states = dict(Repair._fields['state'].selection)
        open_states = ('received', 'diagnosing', 'waiting_approval', 'repairing', 'ready')
        counts = {g['state']: g['state_count'] for g in Repair.read_group([('state', 'in', open_states)], ['state'], ['state'])}
        colors = {'received': '#9aa9bd', 'diagnosing': '#f0a73a', 'waiting_approval': '#e2525c', 'repairing': '#8e6ae0',
                  'ready': '#22b07d'}
        today_d = fields.Date.context_today(self)
        exp_dom = [('state', '=', 'active'), ('date_end', '<=', today_d + timedelta(days=30))]
        waiting = Repair.search([('state', '=', 'waiting_approval')], limit=8)
        ready = Repair.search([('state', '=', 'ready')], limit=8)
        stocked = self.env['product.product'].search([('is_storable', '=', True), ('sale_ok', '=', True)])
        low = stocked.filtered(lambda p: p.qty_available <= 1)
        rates = self.env['acc.metal.rate'].search([], order='date desc', limit=1)
        top = self.env['pos.order.line'].read_group(
            [('order_id.state', 'in', paid), ('order_id.date_order', '>=', dt(start - timedelta(days=30))), ('qty', '>', 0)],
            ['price_subtotal_incl:sum'], ['product_id'], orderby='price_subtotal_incl desc', limit=6)
        return {
            'title': _('Accessories Store'), 'subtitle': _('Sales, repairs and warranties'),
            'quick': [{'label': _('Open POS'), 'icon': 'fa-shopping-bag', 'action': 'point_of_sale.action_pos_config_kanban'},
                      {'label': _('New Repair'), 'icon': 'fa-wrench', 'model': 'acc.repair'},
                      {'label': _('Metal Rates'), 'icon': 'fa-diamond', 'action': 'sawatech_accessories.action_acc_rate'}],
            'strip': [{'key': k, 'label': states[k], 'count': counts.get(k, 0), 'color': colors[k],
                       'action': self._sawa_action('acc.repair', states[k], [('state', '=', k)])} for k in open_states],
            'kpis': [
                {'key': 'today', 'label': _('Sales Today'), 'icon': 'fa-shopping-bag', 'money': True,
                 'value': sum(today.mapped('amount_total')), 'sub': _('%s receipts', len(today)),
                 'action': self._sawa_action(self._name, _('Sales Today'), today_dom)},
                {'key': 'month', 'label': _('Sales This Month'), 'icon': 'fa-line-chart', 'money': True, 'value': rev,
                 'delta': self._sawa_delta(rev, rev_prev), 'action': self._sawa_action(self._name, _('Receipts'), [('state', 'in', paid)])},
                {'key': 'warranty', 'label': _('Warranties Ending (30d)'), 'icon': 'fa-shield',
                 'value': self.env['acc.warranty'].search_count(exp_dom),
                 'action': self._sawa_action('acc.warranty', _('Ending Soon'), exp_dom)},
                {'key': 'low', 'label': _('Last Piece / Out'), 'icon': 'fa-exclamation-triangle', 'value': len(low),
                 'alert': bool(low), 'action': self._sawa_action('product.product', _('Low Stock'), [('id', 'in', low.ids)])},
                {'key': 'rates', 'label': _('Metal Rates Updated'), 'icon': 'fa-diamond',
                 'value': fields.Datetime.context_timestamp(self, rates.date).strftime('%d %b %H:%M') if rates.date else '-',
                 'action': self._sawa_action('acc.metal.rate', _('Metal Rates'), [])},
            ],
            'lists': [
                {'title': _('Waiting for customer approval'), 'icon': 'fa-phone', 'tone': 'danger', 'empty': _('None waiting'),
                 'rows': [{'id': r.id, 'model': 'acc.repair', 'title': r.partner_id.name,
                           'subtitle': '%s · %s' % (r.name, r.product_id.display_name or r.item_description or ''),
                           'badge': '%.3f' % r.estimate} for r in waiting]},
                {'title': _('Ready to collect'), 'icon': 'fa-check', 'empty': _('Nothing ready'),
                 'rows': [{'id': r.id, 'model': 'acc.repair', 'title': r.partner_id.name,
                           'subtitle': '%s · %s' % (r.name, r.partner_id.phone or ''), 'badge': _('Ready'),
                           'badge_tone': 'success'} for r in ready]},
            ],
            'bars': {'title': _('Best sellers (30 days)'), 'money': True,
                     'rows': [{'name': g['product_id'][1], 'amount': g['price_subtotal_incl']} for g in top if g['product_id']]},
        }
