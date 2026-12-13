from datetime import datetime, time, timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models


class FlowerSubscription(models.Model):
    _name = 'flower.subscription'
    _description = 'Flower Subscription'
    _inherit = ['mail.thread']

    name = fields.Char(compute='_compute_name', store=True)
    partner_id = fields.Many2one('res.partner', required=True, string='Customer')
    product_id = fields.Many2one('product.product', required=True)
    qty = fields.Float(default=1.0)
    frequency = fields.Selection([('weekly', 'Weekly'), ('biweekly', 'Every 2 Weeks'), ('monthly', 'Monthly')],
                                 default='weekly', required=True)
    next_date = fields.Date(required=True, default=fields.Date.context_today)
    order_template_slot = fields.Selection([('morning', 'Morning'), ('afternoon', 'Afternoon'), ('evening', 'Evening')],
                                           default='morning')
    recipient_name = fields.Char()
    recipient_phone = fields.Char()
    address = fields.Text()
    zone_id = fields.Many2one('flower.zone')
    card_text = fields.Text()
    active = fields.Boolean(default=True)
    order_ids = fields.One2many('flower.order', 'subscription_id')

    @api.depends('partner_id', 'product_id', 'frequency')
    def _compute_name(self):
        for s in self:
            s.name = '%s – %s (%s)' % (s.partner_id.name or '', s.product_id.name or '',
                                       dict(self._fields['frequency'].selection).get(s.frequency, ''))

    def _step(self):
        return {'weekly': relativedelta(weeks=1), 'biweekly': relativedelta(weeks=2),
                'monthly': relativedelta(months=1)}[self.frequency]

    def action_generate_next(self):
        Order = self.env['flower.order']
        hours = {'morning': 9, 'afternoon': 13, 'evening': 17}
        for s in self:
            due = datetime.combine(s.next_date, time(hours.get(s.order_template_slot, 9)))
            order = Order.create({
                'partner_id': s.partner_id.id, 'order_type': 'preorder', 'date_due': due, 'subscription_id': s.id,
                'recipient_name': s.recipient_name, 'recipient_phone': s.recipient_phone, 'address': s.address,
                'zone_id': s.zone_id.id, 'fulfilment': 'delivery' if s.address else 'pickup',
                'time_slot': s.order_template_slot, 'card_text': s.card_text,
                'line_ids': [(0, 0, {'product_id': s.product_id.id, 'qty': s.qty})],
            })
            order.action_confirm()
            s.next_date = s.next_date + s._step()

    @api.model
    def _cron_generate(self):
        limit = fields.Date.context_today(self) + timedelta(days=1)
        self.search([('next_date', '<=', limit)]).action_generate_next()
