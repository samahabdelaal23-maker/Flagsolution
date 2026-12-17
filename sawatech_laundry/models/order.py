from datetime import datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import UserError

ITEM_STATES = [('received', 'Received'), ('washing', 'Washing'), ('drying', 'Drying'), ('ironing', 'Ironing'),
               ('ready', 'Ready'), ('delivered', 'Delivered'), ('issue', 'Issue')]


class LaundryOrder(models.Model):
    _name = 'laundry.order'
    _description = 'Laundry Order'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'sawa.dashboard.mixin']
    _order = 'date_due asc, id desc'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    state = fields.Selection([('received', 'Received'), ('processing', 'Processing'), ('ready', 'Ready'),
                              ('delivered', 'Delivered'), ('cancel', 'Cancelled')], default='received',
                             required=True, tracking=True, group_expand=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    partner_id = fields.Many2one('res.partner', string='Customer', required=True, tracking=True)
    phone = fields.Char(related='partner_id.phone', readonly=False)
    preferences = fields.Text(compute='_compute_preferences')
    date_received = fields.Datetime(default=fields.Datetime.now, required=True)
    speed = fields.Selection([('normal', 'Normal (48h)'), ('express', 'Express (24h)'), ('same_day', 'Same Day')],
                             default='normal', required=True, tracking=True)
    date_due = fields.Datetime('Ready By', compute='_compute_due', store=True, readonly=False, tracking=True)
    item_ids = fields.One2many('laundry.item', 'order_id', string='Items')
    item_count = fields.Integer(compute='_compute_amounts', store=True)
    weight_kg = fields.Float('Weight (kg)', help='For by-kg services')
    kg_service_id = fields.Many2one('laundry.service', string='By-kg Service', domain=[('by_kg', '=', True)])
    rack_id = fields.Many2one('laundry.rack', tracking=True)
    bags = fields.Integer('Bags', default=1)
    # pickup / delivery
    pickup = fields.Boolean('Picked up from Home')
    delivery = fields.Boolean('Deliver to Home')
    address = fields.Text()
    slot = fields.Selection([('morning', 'Morning'), ('afternoon', 'Afternoon'), ('evening', 'Evening')])
    driver_id = fields.Many2one('res.users', string='Driver')
    delivery_fee = fields.Monetary()
    # money
    payment_timing = fields.Selection([('prepaid', 'Paid at Drop-off'), ('on_collect', 'Pay on Collection'),
                                       ('credit', 'Monthly Account')], default='on_collect', required=True)
    amount_items = fields.Monetary(compute='_compute_amounts', store=True)
    amount_kg = fields.Monetary(compute='_compute_amounts', store=True)
    discount = fields.Monetary()
    amount_total = fields.Monetary(compute='_compute_amounts', store=True, string='Total')
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    payment_state = fields.Selection(related='invoice_id.payment_state', string='Payment')
    claim_ids = fields.One2many('laundry.claim', 'order_id')
    is_late = fields.Boolean(compute='_compute_late')
    days_waiting = fields.Integer(compute='_compute_late', string='Days on Rack')
    notes = fields.Text()

    @api.depends('partner_id')
    def _compute_preferences(self):
        for o in self:
            p = o.partner_id
            bits = [dict(p._fields['laundry_starch'].selection).get(p.laundry_starch) if p.laundry_starch else '',
                    dict(p._fields['laundry_finish'].selection).get(p.laundry_finish) if p.laundry_finish else '',
                    _('Perfume') if p.laundry_perfume else '', p.laundry_notes or '']
            o.preferences = ' · '.join(b for b in bits if b)

    @api.depends('date_received', 'speed')
    def _compute_due(self):
        for o in self:
            if not o.date_received:
                o.date_due = o.date_due
                continue
            if o.speed == 'same_day':
                tz = pytz.timezone(self.env.user.tz or 'Asia/Muscat')
                local = pytz.utc.localize(o.date_received).astimezone(tz)
                ready = tz.localize(datetime.combine(local.date(), time(20, 0)))
                if local.hour >= 14:
                    ready += timedelta(days=1)
                o.date_due = ready.astimezone(pytz.utc).replace(tzinfo=None)
            else:
                o.date_due = o.date_received + timedelta(hours=24 if o.speed == 'express' else 48)

    @api.depends('item_ids.price', 'item_ids.state', 'weight_kg', 'kg_service_id', 'speed', 'delivery_fee', 'discount')
    def _compute_amounts(self):
        for o in self:
            items = o.item_ids.filtered(lambda i: i.state != 'issue' or i.price)
            o.item_count = len(o.item_ids)
            o.amount_items = sum(items.mapped('price'))
            kg_price = (o.kg_service_id.express_per_kg if o.speed != 'normal' and o.kg_service_id.express_per_kg
                        else o.kg_service_id.price_per_kg)
            o.amount_kg = (o.weight_kg or 0.0) * (kg_price or 0.0)
            o.amount_total = o.amount_items + o.amount_kg + (o.delivery_fee or 0.0) - (o.discount or 0.0)

    def _compute_late(self):
        now = fields.Datetime.now()
        for o in self:
            o.is_late = o.state in ('received', 'processing') and o.date_due and o.date_due < now
            ready_since = o.item_ids.mapped('ready_at')
            o.days_waiting = (now - max(ready_since)).days if o.state == 'ready' and ready_since and all(ready_since) else 0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('laundry.order') or _('New')
        return super().create(vals_list)

    # ----------------------------------------------------------------- actions
    def _invoice(self):
        taxable = self.env.company.laundry_apply_tax
        for o in self.filtered(lambda r: not r.invoice_id and r.amount_total):
            lines = []
            for (t, s), items in o.item_ids.grouped(lambda i: (i.type_id, i.service_id)).items():
                lines.append({'name': '%s – %s' % (t.name, s.name), 'quantity': len(items),
                              'price_unit': sum(items.mapped('price')) / len(items)})
            if o.amount_kg:
                lines.append({'name': _('%s by kg (%s kg)', o.kg_service_id.name, o.weight_kg), 'quantity': 1,
                              'price_unit': o.amount_kg})
            if o.delivery_fee:
                lines.append({'name': _('Pickup / delivery'), 'quantity': 1, 'price_unit': o.delivery_fee})
            if o.discount:
                lines.append({'name': _('Discount'), 'quantity': 1, 'price_unit': -o.discount})
            for line in lines:
                line['taxable'] = taxable  # no VAT unless the company switched it on
            o.invoice_id = self.env['res.company']._sawa_invoice(o.partner_id, lines, o.name)
            o.invoice_id.action_post()
            if o.payment_timing == 'prepaid':
                o._register_payment(self.env.context.get('laundry_pay_method', 'cash'))

    def _register_payment(self, method='cash'):
        """Pay the order's invoice in full (cash drawer by default, or the bank journal for cards)."""
        for o in self:
            inv = o.invoice_id
            if not inv or inv.state != 'posted' or inv.payment_state in ('paid', 'in_payment', 'reversed'):
                continue
            journal = self.env['account.journal'].search(
                [('type', '=', 'bank' if method == 'bank' else 'cash'), ('company_id', '=', inv.company_id.id)],
                limit=1) or self.env['account.journal'].search(
                [('type', 'in', ('cash', 'bank')), ('company_id', '=', inv.company_id.id)], limit=1)
            if not journal:
                raise UserError(_('Create a cash or bank journal first.'))
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=inv.ids).create({'journal_id': journal.id})._create_payments()
            o.message_post(body=_('Paid %s by %s.', inv.amount_total, journal.name))

    def _laundry_fix_draft_invoices(self):
        """Orders saved before invoices were posted automatically: post them (without VAT when it is off)
        and pay the ones marked as paid at drop-off."""
        for o in self.search([('invoice_id.state', '=', 'draft')]):
            inv = o.invoice_id
            if not o.company_id.laundry_apply_tax:
                inv.invoice_line_ids.write({'tax_ids': [(5, 0, 0)]})
            inv.action_post()
            if o.payment_timing == 'prepaid':
                o._register_payment('cash')

    def action_pay_cash(self):
        self._register_payment('cash')

    def action_pay_card(self):
        self._register_payment('bank')

    def action_confirm_intake(self):
        for o in self:
            if not o.item_ids and not o.weight_kg:
                raise UserError(_('Add the items (or the weight for by-kg orders).'))
            o._invoice()
        return self.env.ref('sawatech_laundry.report_laundry_receipt').report_action(self)

    def action_start(self):
        for o in self.filtered(lambda r: r.state == 'received'):
            o.item_ids.filtered(lambda i: i.state == 'received').action_next_stage()
            o.state = 'processing'

    def action_ready(self):
        for o in self:
            pending = o.item_ids.filtered(lambda i: i.state not in ('ready', 'issue'))
            if pending:
                pending.write({'state': 'ready', 'ready_at': fields.Datetime.now()})
            if not o.rack_id:
                o.rack_id = self.env['laundry.rack']._free_rack()
            o.state = 'ready'
            o._invoice()
            o.message_post(body=_('Ready on rack %s.', o.rack_id.name or '-'))

    def action_deliver(self):
        for o in self:
            if o.state != 'ready':
                raise UserError(_('%s is not ready yet.', o.name))
            pending = o.item_ids.filtered(lambda i: i.state not in ('ready', 'delivered', 'issue'))
            if pending:
                raise UserError(_('Items still in work: %s', ', '.join(pending.mapped('tag'))))
            if o.payment_timing == 'on_collect' and o.invoice_id and o.payment_state not in ('paid', 'in_payment') \
                    and not self.env.context.get('force_deliver'):
                raise UserError(_('%s is not paid yet. Register the payment on the invoice first.', o.name))
            o.item_ids.filtered(lambda i: i.state == 'ready').write({'state': 'delivered'})
            o.write({'state': 'delivered', 'rack_id': False})

    def action_force_deliver(self):
        return self.with_context(force_deliver=True).action_deliver()

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_view_invoice(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': self.invoice_id.id,
                'view_mode': 'form', 'views': [(False, 'form')]}

    def action_print_tags(self):
        return self.env.ref('sawatech_laundry.report_laundry_tags').report_action(self.item_ids)

    # --------------------------------------------------------------- dashboard
    @api.model
    def _sawa_dashboard_data(self):
        dt = fields.Datetime.to_string
        start, end = self._sawa_day_bounds()
        now = fields.Datetime.now()
        month_start, prev = self._sawa_month_starts()
        states = dict(self._fields['state'].selection)
        counts = {g['state']: g['state_count'] for g in self.read_group([], ['state'], ['state'])}
        colors = {'received': '#9aa9bd', 'processing': '#f0a73a', 'ready': '#22b07d', 'delivered': '#1e63d6'}
        late = self.search([('state', 'in', ('received', 'processing')), ('date_due', '<', dt(now))], order='date_due', limit=8)
        due_dom = [('state', 'in', ('received', 'processing')), ('date_due', '>=', dt(now)), ('date_due', '<', dt(end))]
        waiting_dom = [('state', '=', 'ready'), ('write_date', '<', dt(now - timedelta(days=3)))]
        waiting = self.search(waiting_dom, limit=8)
        recv_dom = [('date_received', '>=', dt(start)), ('date_received', '<', dt(end))]
        rev = self._sawa_invoiced_revenue(month_start)
        rev_prev = self._sawa_invoiced_revenue(prev, month_start)
        claims = self.env['laundry.claim'].search([('state', 'in', ('open', 'investigating'))])
        items = self.env['laundry.item']
        stage_counts = {g['state']: g['state_count'] for g in items.read_group(
            [('state', 'in', ('received', 'washing', 'drying', 'ironing'))], ['state'], ['state'])}
        tz = lambda d: fields.Datetime.context_timestamp(self, d).strftime('%d %b %H:%M')
        return {
            'title': _('Laundry'), 'subtitle': _('Every garment, every stage'),
            'quick': [{'label': _('Counter'), 'icon': 'fa-th-large', 'action': 'sawatech_laundry.action_laundry_counter'},
                      {'label': _('New Order'), 'icon': 'fa-plus', 'model': self._name},
                      {'label': _('Scan Station'), 'icon': 'fa-barcode', 'action': 'sawatech_laundry.action_laundry_scan'}],
            'strip': [{'key': k, 'label': states[k], 'count': counts.get(k, 0), 'color': colors[k],
                       'action': self._sawa_action(self._name, states[k], [('state', '=', k)],
                                                   [[False, 'kanban'], [False, 'list'], [False, 'form']])}
                      for k in ('received', 'processing', 'ready', 'delivered')],
            'kpis': [
                {'key': 'in', 'label': _('Received Today'), 'icon': 'fa-inbox', 'value': self.search_count(recv_dom),
                 'action': self._sawa_action(self._name, _('Received Today'), recv_dom)},
                {'key': 'due', 'label': _('Due Later Today'), 'icon': 'fa-clock-o', 'value': self.search_count(due_dom),
                 'action': self._sawa_action(self._name, _('Due Today'), due_dom)},
                {'key': 'late', 'label': _('Late Orders'), 'icon': 'fa-exclamation-circle', 'value': len(late),
                 'alert': bool(late), 'action': self._sawa_action(self._name, _('Late'), [('id', 'in', late.ids)])},
                {'key': 'waiting', 'label': _('Ready > 3 Days'), 'icon': 'fa-archive',
                 'value': self.search_count(waiting_dom),
                 'action': self._sawa_action(self._name, _('Not Collected'), waiting_dom)},
                {'key': 'revenue', 'label': _('Revenue This Month'), 'icon': 'fa-line-chart', 'money': True, 'value': rev,
                 'delta': self._sawa_delta(rev, rev_prev),
                 'action': self._sawa_action('account.move', _('Invoices'), [('move_type', '=', 'out_invoice')])},
                {'key': 'claims', 'label': _('Open Claims'), 'icon': 'fa-life-ring', 'value': len(claims),
                 'alert': bool(claims), 'action': self._sawa_action('laundry.claim', _('Claims'), [('id', 'in', claims.ids)])},
            ],
            'lists': [
                {'title': _('Late'), 'icon': 'fa-exclamation-circle', 'tone': 'danger', 'empty': _('Nothing late'),
                 'rows': [{'id': o.id, 'model': self._name, 'title': o.partner_id.name,
                           'subtitle': '%s · %s items · due %s' % (o.name, o.item_count, tz(o.date_due)),
                           'badge': states[o.state], 'badge_tone': 'danger'} for o in late]},
                {'title': _('Waiting on racks'), 'icon': 'fa-archive', 'empty': _('Racks are clear'),
                 'rows': [{'id': o.id, 'model': self._name, 'title': o.partner_id.name,
                           'subtitle': '%s · %s' % (o.name, o.phone or ''), 'badge': o.rack_id.name or '-'}
                          for o in waiting]},
            ],
            'bars': {'title': _('Items in each stage'), 'money': False,
                     'rows': [{'name': dict(ITEM_STATES)[k], 'amount': stage_counts.get(k, 0)}
                              for k in ('received', 'washing', 'drying', 'ironing')]},
        }


class LaundryItem(models.Model):
    _name = 'laundry.item'
    _description = 'Laundry Item'
    _inherit = ['mail.thread']
    _order = 'order_id desc, id'
    _rec_name = 'tag'

    tag = fields.Char(default=lambda s: _('New'), readonly=True, copy=False, index=True)
    order_id = fields.Many2one('laundry.order', required=True, ondelete='cascade', index=True)
    partner_id = fields.Many2one(related='order_id.partner_id', store=True)
    type_id = fields.Many2one('laundry.item.type', required=True, string='Item')
    service_id = fields.Many2one('laundry.service', required=True, domain=[('by_kg', '=', False)])
    color = fields.Char()
    brand = fields.Char()
    defect_ids = fields.Many2many('laundry.defect', string='Condition on Arrival')
    note = fields.Char()
    photo = fields.Image(max_width=1024, max_height=1024)
    price = fields.Float(compute='_compute_price', store=True, readonly=False)
    state = fields.Selection(ITEM_STATES, default='received', required=True, tracking=True)
    ready_at = fields.Datetime(readonly=True)

    @api.depends('type_id', 'service_id', 'order_id.speed')
    def _compute_price(self):
        Price = self.env['laundry.price']
        for i in self:
            if i.type_id and i.service_id:
                i.price = Price._lookup(i.type_id, i.service_id, i.order_id.speed)
            else:
                i.price = i.price

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('tag', _('New')) == _('New'):
                vals['tag'] = self.env['ir.sequence'].next_by_code('laundry.item') or _('New')
        return super().create(vals_list)

    def _stages(self):
        stages = [s.strip() for s in (self.service_id.stages or '').split(',') if s.strip()]
        return [s for s in stages if s in dict(ITEM_STATES)] + ['ready']

    def action_next_stage(self):
        for i in self:
            if i.state in ('ready', 'delivered', 'issue'):
                continue
            path = i._stages()
            nxt = path[0] if i.state == 'received' else (path[path.index(i.state) + 1] if i.state in path[:-1] else 'ready')
            vals = {'state': nxt}
            if nxt == 'ready':
                vals['ready_at'] = fields.Datetime.now()
            i.write(vals)
            o = i.order_id
            if o.state == 'received':
                o.state = 'processing'
            if all(x.state in ('ready', 'issue') for x in o.item_ids) and o.state == 'processing':
                o.action_ready()

    def action_issue(self):
        self.write({'state': 'issue'})

    @api.model
    def scan(self, tag):
        item = self.search([('tag', '=', (tag or '').strip())], limit=1)
        if not item:
            return {'ok': False, 'message': _('Tag %s not found', tag)}
        before = dict(ITEM_STATES)[item.state]
        item.action_next_stage()
        o = item.order_id
        return {'ok': True, 'tag': item.tag, 'item': '%s – %s' % (item.type_id.name, item.service_id.name),
                'customer': item.partner_id.name, 'order': o.name, 'before': before,
                'after': dict(ITEM_STATES)[item.state], 'order_state': dict(o._fields['state'].selection)[o.state],
                'rack': o.rack_id.name or '',
                'progress': '%s/%s' % (len(o.item_ids.filtered(lambda x: x.state in ('ready', 'delivered'))),
                                       len(o.item_ids))}


class LaundryClaim(models.Model):
    _name = 'laundry.claim'
    _description = 'Claim / Complaint'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    order_id = fields.Many2one('laundry.order', required=True)
    partner_id = fields.Many2one(related='order_id.partner_id', store=True)
    item_id = fields.Many2one('laundry.item', domain="[('order_id', '=', order_id)]")
    claim_type = fields.Selection([('damage', 'Damage'), ('lost', 'Lost Item'), ('stain', 'Stain Not Removed'),
                                   ('late', 'Late'), ('other', 'Other')], required=True, default='damage')
    description = fields.Text(required=True)
    currency_id = fields.Many2one(related='order_id.currency_id')
    compensation = fields.Monetary()
    resolution = fields.Selection([('rewash', 'Re-wash Free'), ('refund', 'Refund'), ('compensate', 'Compensation'),
                                   ('rejected', 'Rejected')])
    state = fields.Selection([('open', 'Open'), ('investigating', 'Investigating'), ('resolved', 'Resolved')],
                             default='open', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('laundry.claim') or _('New')
        claims = super().create(vals_list)
        claims.filtered('item_id').item_id.write({'state': 'issue'})
        return claims

    def action_investigate(self):
        self.write({'state': 'investigating'})

    def action_resolve(self):
        for c in self:
            if not c.resolution:
                raise UserError(_('Choose a resolution first.'))
        self.write({'state': 'resolved'})
