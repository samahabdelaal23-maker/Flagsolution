from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

SLOTS = [('morning', '09:00 – 12:00'), ('afternoon', '12:00 – 16:00'), ('evening', '16:00 – 20:00'),
         ('night', '20:00 – 23:00'), ('exact', 'Exact time')]


class FlowerZone(models.Model):
    _name = 'flower.zone'
    _description = 'Delivery Zone'
    _order = 'sequence, name'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    fee = fields.Float('Delivery Fee')


class FlowerOrder(models.Model):
    _name = 'flower.order'
    _description = 'Flower Order'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'sawa.dashboard.mixin']
    _order = 'date_due asc, id desc'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('confirmed', 'Confirmed'), ('preparing', 'Preparing'),
                              ('ready', 'Ready'), ('out', 'Out for Delivery'), ('done', 'Delivered / Collected'),
                              ('cancel', 'Cancelled')], default='draft', required=True, tracking=True, group_expand=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    partner_id = fields.Many2one('res.partner', string='Buyer', required=True, tracking=True)
    phone = fields.Char(related='partner_id.phone', readonly=False)
    channel = fields.Selection([('shop', 'Shop'), ('phone', 'Phone'), ('whatsapp', 'WhatsApp'),
                                ('instagram', 'Instagram'), ('website', 'Website')], default='shop')
    order_type = fields.Selection([('instant', 'Instant'), ('preorder', 'Pre-order'), ('custom', 'Custom Design'),
                                   ('event', 'Event / Corporate')], default='preorder', required=True)
    date_due = fields.Datetime('Needed On', required=True, default=lambda s: fields.Datetime.now() + timedelta(hours=3),
                               tracking=True)
    line_ids = fields.One2many('flower.order.line', 'order_id', string='Products')
    # customisation
    custom_colors = fields.Char('Colours')
    custom_budget = fields.Monetary('Budget')
    custom_reference = fields.Image('Reference Photo', max_width=1024, max_height=1024)
    custom_notes = fields.Text('Design Notes')
    # card
    card_text = fields.Text('Card Message')
    card_from = fields.Char('From')
    card_anonymous = fields.Boolean('Hide Sender')
    card_type = fields.Selection([('none', 'No Card'), ('small', 'Small Card'), ('large', 'Large Card')], default='small')
    # delivery
    fulfilment = fields.Selection([('pickup', 'Pick-up'), ('delivery', 'Delivery')], default='delivery', required=True)
    recipient_name = fields.Char()
    recipient_phone = fields.Char()
    address = fields.Text('Delivery Address')
    location_url = fields.Char('Map Link')
    zone_id = fields.Many2one('flower.zone')
    time_slot = fields.Selection(SLOTS, default='afternoon')
    delivery_fee = fields.Monetary(compute='_compute_fee', store=True, readonly=False)
    driver_id = fields.Many2one('res.users', string='Driver')
    delivered_at = fields.Datetime(readonly=True)
    proof_photo = fields.Image('Proof of Delivery', max_width=1024, max_height=1024)
    # money
    amount_products = fields.Monetary(compute='_compute_amounts', store=True)
    amount_total = fields.Monetary(compute='_compute_amounts', store=True, string='Total')
    material_cost = fields.Monetary(readonly=True, copy=False)
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    payment_state = fields.Selection(related='invoice_id.payment_state', string='Payment')
    subscription_id = fields.Many2one('flower.subscription', readonly=True)
    is_late = fields.Boolean(compute='_compute_late')
    color = fields.Integer(compute='_compute_late')

    @api.depends('zone_id', 'fulfilment')
    def _compute_fee(self):
        for o in self:
            o.delivery_fee = o.zone_id.fee if o.fulfilment == 'delivery' else 0.0

    @api.depends('line_ids.subtotal', 'delivery_fee')
    def _compute_amounts(self):
        for o in self:
            o.amount_products = sum(o.line_ids.mapped('subtotal'))
            o.amount_total = o.amount_products + (o.delivery_fee or 0.0)

    def _compute_late(self):
        now = fields.Datetime.now()
        for o in self:
            o.is_late = o.state in ('draft', 'confirmed', 'preparing', 'ready', 'out') and o.date_due and o.date_due < now
            o.color = 1 if o.is_late else (10 if o.state == 'ready' else 0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('flower.order') or _('New')
        return super().create(vals_list)

    # ----------------------------------------------------------------- actions
    def action_confirm(self):
        for o in self.filtered(lambda r: r.state == 'draft'):
            if not o.line_ids:
                raise UserError(_('Add at least one product.'))
            if o.fulfilment == 'delivery' and not (o.address or o.location_url):
                raise UserError(_('Add the delivery address.'))
            lines = [{'name': l.product_id.display_name, 'quantity': l.qty, 'price_unit': l.price_unit,
                      'product_id': l.product_id.id} for l in o.line_ids]
            if o.delivery_fee:
                lines.append({'name': _('Delivery – %s', o.zone_id.name or ''), 'quantity': 1,
                              'price_unit': o.delivery_fee})
            o.invoice_id = self.env['res.company']._sawa_invoice(o.partner_id, lines, o.name)
            o.state = 'confirmed'

    def action_prepare(self):
        for o in self.filtered(lambda r: r.state == 'confirmed'):
            cost = 0.0
            for line in o.line_ids:
                for r in line.product_id.product_tmpl_id.flower_recipe_ids:
                    cost += r.material_id._consume(r.qty * line.qty, o.name)
            o.write({'state': 'preparing', 'material_cost': cost})

    def action_ready(self):
        self.filtered(lambda r: r.state == 'preparing').write({'state': 'ready'})

    def action_out(self):
        for o in self.filtered(lambda r: r.state == 'ready'):
            if o.fulfilment != 'delivery':
                raise UserError(_('This order is for pick-up.'))
            o.state = 'out'

    def action_done(self):
        self.filtered(lambda r: r.state in ('ready', 'out')).write(
            {'state': 'done', 'delivered_at': fields.Datetime.now()})

    def action_cancel(self):
        for o in self:
            if o.invoice_id and o.invoice_id.state == 'draft':
                o.invoice_id.button_cancel()
        self.write({'state': 'cancel'})

    def action_view_invoice(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': self.invoice_id.id,
                'view_mode': 'form', 'views': [(False, 'form')]}

    # --------------------------------------------------------------- dashboard
    @api.model
    def _sawa_dashboard_data(self):
        dt = fields.Datetime.to_string
        start, end = self._sawa_day_bounds()
        month_start, prev = self._sawa_month_starts()
        today_dom = [('date_due', '>=', dt(start)), ('date_due', '<', dt(end)), ('state', '!=', 'cancel')]
        open_states = ('confirmed', 'preparing', 'ready', 'out')
        states = dict(self._fields['state'].selection)
        counts = {g['state']: g['state_count'] for g in self.read_group(
            [('state', 'in', open_states)], ['state'], ['state'])}
        colors = {'confirmed': '#9aa9bd', 'preparing': '#f0a73a', 'ready': '#22b07d', 'out': '#1e63d6'}
        late = self.search([('state', 'in', open_states), ('date_due', '<', dt(fields.Datetime.now()))],
                           order='date_due', limit=8)
        upcoming = self.search([('state', 'in', open_states), ('date_due', '>=', dt(fields.Datetime.now()))],
                               order='date_due', limit=8)
        Batch = self.env['flower.batch']
        exp_dom = [('state', '=', 'expiring')]
        expiring = Batch.search(exp_dom, order='date_expiry', limit=8)
        waste = self._sawa_sum('flower.waste', [('date', '>=', month_start)], 'cost')
        rev = self._sawa_invoiced_revenue(month_start) + self._sawa_pos_revenue(month_start)
        rev_prev = self._sawa_invoiced_revenue(prev, month_start) + self._sawa_pos_revenue(prev, month_start)
        low = self.env['flower.material'].search([('low_stock', '=', True)])
        by_occ = {}
        for line in self.env['flower.order.line'].search([('order_id.state', 'not in', ('draft', 'cancel')),
                                                          ('order_id.date_due', '>=', dt(start - timedelta(days=30)))]):
            for occ in line.product_id.product_tmpl_id.flower_occasion_ids or [False]:
                key = occ.name if occ else _('Other')
                by_occ[key] = by_occ.get(key, 0.0) + line.subtotal
        tz = lambda d: fields.Datetime.context_timestamp(self, d).strftime('%d %b %H:%M')
        return {
            'title': _('Flower Shop'), 'subtitle': _('Orders, fresh stock and deliveries'),
            'quick': [{'label': _('New Order'), 'icon': 'fa-plus', 'model': self._name},
                      {'label': _('Receive Flowers'), 'icon': 'fa-truck', 'model': 'flower.batch'},
                      {'label': _('Record Waste'), 'icon': 'fa-trash', 'model': 'flower.waste'}],
            'strip': [{'key': k, 'label': states[k], 'count': counts.get(k, 0), 'color': colors[k],
                       'action': self._sawa_action(self._name, states[k], [('state', '=', k)],
                                                   [[False, 'kanban'], [False, 'list'], [False, 'form']])}
                      for k in open_states],
            'kpis': [
                {'key': 'today', 'label': _('Orders Due Today'), 'icon': 'fa-calendar-check-o',
                 'value': self.search_count(today_dom), 'action': self._sawa_action(self._name, _('Due Today'), today_dom)},
                {'key': 'late', 'label': _('Late Orders'), 'icon': 'fa-clock-o', 'value': len(late), 'alert': bool(late),
                 'action': self._sawa_action(self._name, _('Late'), [('id', 'in', late.ids)])},
                {'key': 'revenue', 'label': _('Revenue This Month'), 'icon': 'fa-line-chart', 'money': True,
                 'value': rev, 'delta': self._sawa_delta(rev, rev_prev),
                 'action': self._sawa_action('account.move', _('Invoices'), [('move_type', '=', 'out_invoice')])},
                {'key': 'expiring', 'label': _('Batches Expiring'), 'icon': 'fa-hourglass-end',
                 'value': Batch.search_count(exp_dom), 'alert': bool(expiring),
                 'action': self._sawa_action('flower.batch', _('Expiring'), exp_dom)},
                {'key': 'waste', 'label': _('Wastage This Month'), 'icon': 'fa-trash', 'money': True, 'value': waste,
                 'action': self._sawa_action('flower.waste', _('Wastage'),
                                             [('date', '>=', fields.Date.to_string(month_start))])},
                {'key': 'low', 'label': _('Low Stock Items'), 'icon': 'fa-exclamation-triangle', 'value': len(low),
                 'alert': bool(low), 'action': self._sawa_action('flower.material', _('Low Stock'), [('id', 'in', low.ids)])},
            ],
            'lists': [
                {'title': _('Late'), 'icon': 'fa-clock-o', 'tone': 'danger', 'empty': _('Nothing late'),
                 'rows': [{'id': o.id, 'model': self._name, 'title': o.recipient_name or o.partner_id.name,
                           'subtitle': '%s · %s' % (o.name, tz(o.date_due)), 'badge': states[o.state],
                           'badge_tone': 'danger'} for o in late]},
                {'title': _('Next up'), 'icon': 'fa-truck', 'empty': _('No upcoming orders'),
                 'rows': [{'id': o.id, 'model': self._name, 'title': o.recipient_name or o.partner_id.name,
                           'subtitle': '%s · %s' % (o.name, tz(o.date_due)), 'badge': states[o.state],
                           'badge_tone': 'info'} for o in upcoming]},
                {'title': _('Use first (expiring)'), 'icon': 'fa-leaf', 'tone': 'warning', 'empty': _('All fresh'),
                 'rows': [{'id': b.id, 'model': 'flower.batch', 'title': b.material_id.name,
                           'subtitle': '%s left · %s' % (b.qty_left, b.date_expiry), 'badge': b.name}
                          for b in expiring]},
            ],
            'bars': {'title': _('Sales by occasion (30 days)'), 'money': True,
                     'rows': sorted([{'name': k, 'amount': v} for k, v in by_occ.items()],
                                    key=lambda r: -r['amount'])[:6]},
        }


class FlowerOrderLine(models.Model):
    _name = 'flower.order.line'
    _description = 'Flower Order Line'

    order_id = fields.Many2one('flower.order', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', required=True, domain=[('sale_ok', '=', True)])
    qty = fields.Float(default=1.0)
    currency_id = fields.Many2one(related='order_id.currency_id')
    price_unit = fields.Monetary(compute='_compute_price', store=True, readonly=False)
    subtotal = fields.Monetary(compute='_compute_subtotal', store=True)
    note = fields.Char()

    @api.depends('product_id')
    def _compute_price(self):
        for l in self:
            l.price_unit = l.product_id.lst_price if l.product_id else l.price_unit

    @api.depends('qty', 'price_unit')
    def _compute_subtotal(self):
        for l in self:
            l.subtotal = l.qty * l.price_unit
