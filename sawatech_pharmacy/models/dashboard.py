from datetime import timedelta

from odoo import _, api, fields, models


class PharmaPrescription(models.Model):
    _name = 'pharma.prescription'
    _inherit = ['pharma.prescription', 'sawa.dashboard.mixin']

    @api.model
    def _sawa_dashboard_data(self):
        dt = fields.Datetime.to_string
        now = fields.Datetime.now()
        start, end = self._sawa_day_bounds()
        month_start, prev = self._sawa_month_starts()
        Quant = self.env['stock.quant']
        base_q = [('location_id.usage', '=', 'internal'), ('quantity', '>', 0), ('lot_id.expiration_date', '!=', False)]
        expired_dom = base_q + [('expiration_date', '<', dt(now))]
        soon_dom = base_q + [('expiration_date', '>=', dt(now)), ('expiration_date', '<', dt(now + timedelta(days=90)))]
        expired = Quant.search(expired_dom)
        soon = Quant.search(soon_dom, order='expiration_date asc')
        rx_today_dom = [('state', '=', 'dispensed'), ('date', '>=', dt(start)), ('date', '<', dt(end))]
        todo_dom = [('state', '=', 'draft')]
        todo = self.search(todo_dom, order='date asc', limit=8)
        pos_rev = self._sawa_pos_revenue(month_start)
        rx_rev = self._sawa_sum('pharma.prescription', [('state', '=', 'dispensed'), ('date', '>=', dt(month_start))], 'amount_total')
        prev_rev = self._sawa_pos_revenue(prev, month_start) + self._sawa_sum(
            'pharma.prescription', [('state', '=', 'dispensed'), ('date', '>=', dt(prev)), ('date', '<', dt(month_start))], 'amount_total')
        insurers = self.env['pharma.insurance'].search([]).mapped('partner_id')
        ins_dom = [('move_type', '=', 'out_invoice'), ('state', '=', 'posted'), ('partner_id', 'in', insurers.ids),
                   ('payment_state', 'not in', ('paid', 'reversed', 'in_payment'))]
        ins_due = self._sawa_sum('account.move', ins_dom, 'amount_residual')
        meds = self.env['product.product'].search([('pharma_is_medicine', '=', True), ('is_storable', '=', True)])
        low = meds.filtered(lambda p: p.qty_available <= 5)
        top = self.env['pharma.prescription.line'].read_group(
            [('prescription_id.state', '=', 'dispensed'), ('prescription_id.date', '>=', dt(now - timedelta(days=30)))],
            ['subtotal:sum'], ['product_id'], orderby='subtotal desc', limit=6)
        quant_views = [[False, 'list']]
        strip = []
        for key, label, days, color in (('d30', _('Expire ≤ 30 days'), 30, '#e2525c'), ('d60', _('31–60 days'), 60, '#f0a73a'),
                                        ('d90', _('61–90 days'), 90, '#22b07d')):
            lo = now + timedelta(days={30: 0, 60: 30, 90: 60}[days])
            dom = base_q + [('expiration_date', '>=', dt(lo)), ('expiration_date', '<', dt(now + timedelta(days=days)))]
            strip.append({'key': key, 'label': label, 'count': Quant.search_count(dom), 'color': color,
                          'action': self._sawa_action('stock.quant', label, dom, quant_views)})
        return {
            'title': _('Pharmacy'), 'subtitle': _('Prescriptions, stock expiry and insurance'),
            'quick': [{'label': _('Open Counter (POS)'), 'icon': 'fa-shopping-basket', 'action': 'point_of_sale.action_pos_config_kanban'},
                      {'label': _('New Prescription'), 'icon': 'fa-file-text-o', 'model': 'pharma.prescription'},
                      {'label': _('Expiry Watch'), 'icon': 'fa-hourglass-half', 'action': 'sawatech_pharmacy.action_pharma_expiry'}],
            'strip': strip,
            'kpis': [
                {'key': 'rx', 'label': _('Prescriptions Today'), 'icon': 'fa-file-text-o',
                 'value': self.search_count(rx_today_dom), 'sub': _('%s waiting', self.search_count(todo_dom)),
                 'action': self._sawa_action(self._name, _('Dispensed Today'), rx_today_dom)},
                {'key': 'sales', 'label': _('Sales This Month'), 'icon': 'fa-line-chart', 'money': True,
                 'value': pos_rev + rx_rev, 'delta': self._sawa_delta(pos_rev + rx_rev, prev_rev),
                 'action': self._sawa_action(self._name, _('Prescriptions'), [('state', '=', 'dispensed')])},
                {'key': 'ins', 'label': _('Due from Insurers'), 'icon': 'fa-shield', 'money': True, 'value': ins_due,
                 'action': self._sawa_action('account.move', _('Insurance Claims'), ins_dom)},
                {'key': 'expired', 'label': _('Expired on Shelf'), 'icon': 'fa-ban', 'value': len(expired),
                 'alert': bool(expired), 'sub': _('batches to remove'),
                 'action': self._sawa_action('stock.quant', _('Expired Stock'), expired_dom, quant_views)},
                {'key': 'low', 'label': _('Low Stock Medicines'), 'icon': 'fa-exclamation-triangle', 'value': len(low),
                 'alert': bool(low), 'action': self._sawa_action('product.product', _('Low Stock'), [('id', 'in', low.ids)])},
            ],
            'lists': [
                {'title': _('Waiting to dispense'), 'icon': 'fa-clock-o', 'empty': _('No prescriptions waiting'),
                 'rows': [{'id': r.id, 'model': self._name, 'title': r.patient_id.name,
                           'subtitle': '%s · %s' % (r.name, r.doctor or ''),
                           'badge': dict(r._fields['warning_level'].selection)[r.warning_level] if r.warning_level != 'none' else '',
                           'badge_tone': 'danger'} for r in todo]},
                {'title': _('Expiring soon'), 'icon': 'fa-hourglass-half', 'tone': 'danger', 'empty': _('Nothing expiring in 90 days'),
                 'rows': [{'id': q.lot_id.id, 'model': 'stock.lot', 'title': q.product_id.display_name,
                           'subtitle': _('Batch %(b)s · qty %(q)s', b=q.lot_id.name, q=q.quantity),
                           'badge': fields.Date.to_string(q.expiration_date.date())} for q in soon[:8]]},
            ],
            'bars': {'title': _('Top prescribed (30 days)'), 'money': True,
                     'rows': [{'name': g['product_id'][1], 'amount': g['subtotal']} for g in top if g['product_id']]},
        }
