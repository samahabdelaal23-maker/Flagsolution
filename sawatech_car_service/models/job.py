import uuid
from datetime import timedelta
from urllib.parse import quote

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

STATES = [
    ('received', 'Car Received'),
    ('inspection', 'Inspection'),
    ('quotation', 'Waiting Approval'),
    ('in_progress', 'In Repair'),
    ('waiting_parts', 'Waiting Parts'),
    ('quality', 'Quality Check'),
    ('ready', 'Ready for Pickup'),
    ('delivered', 'Delivered'),
    ('cancel', 'Cancelled'),
]
# The customer's journey, in order (shown on the tracking page)
JOURNEY = ['received', 'inspection', 'quotation', 'in_progress', 'quality', 'ready', 'delivered']

STATE_AR = {
    'received': 'تم استلام السيارة', 'inspection': 'الفحص', 'quotation': 'بانتظار موافقتك',
    'in_progress': 'جاري الإصلاح', 'waiting_parts': 'بانتظار قطع الغيار', 'quality': 'فحص الجودة',
    'ready': 'جاهزة للاستلام', 'delivered': 'تم التسليم', 'cancel': 'ملغي',
}

# Customer messages per stage: (English, Arabic). %(...)s keys: name, car, job, total, link, eta, next
MESSAGES = {
    'received': ('Hello %(name)s, we have received your car %(car)s (job %(job)s). Follow its progress here: %(link)s',
                 'مرحبا %(name)s، استلمنا سيارتك %(car)s (أمر شغل %(job)s). تابع حالتها من هنا: %(link)s'),
    'inspection': ('Your car %(car)s is now being inspected by our technician.',
                   'سيارتك %(car)s الآن في مرحلة الفحص عند الفني.'),
    'quotation': ('The estimate for %(car)s is ready: %(total)s. Please review and approve it here: %(link)s',
                  'تكلفة إصلاح سيارتك %(car)s جاهزة: %(total)s. راجعها ووافق عليها من هنا: %(link)s'),
    'in_progress': ('Work has started on your car %(car)s. Expected ready time: %(eta)s.',
                    'بدأنا العمل على سيارتك %(car)s. الموعد المتوقع للتجهيز: %(eta)s.'),
    'waiting_parts': ('We are waiting for spare parts for %(car)s. We will update you as soon as they arrive.',
                      'بانتظار وصول قطع غيار لسيارتك %(car)s، وهنبلغك أول ما توصل.'),
    'quality': ('Repairs on %(car)s are done and it is now in the final quality check.',
                'خلصنا إصلاح سيارتك %(car)s وهي الآن في فحص الجودة النهائي.'),
    'ready': ('Good news %(name)s! Your car %(car)s is ready for pickup. Amount due: %(total)s.',
              'أخبار حلوة يا %(name)s! سيارتك %(car)s جاهزة للاستلام. المبلغ المطلوب: %(total)s.'),
    'delivered': ('Thank you for choosing us. Your car %(car)s has been delivered.%(next)s',
                  'شكرا لاختيارك لنا. تم تسليم سيارتك %(car)s.%(next)s'),
    'cancel': ('Job %(job)s for %(car)s has been cancelled.', 'تم إلغاء أمر الشغل %(job)s لسيارتك %(car)s.'),
}


class CarServiceJob(models.Model):
    _name = 'carservice.job'
    _description = 'Car Service Job Card'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'sawa.dashboard.mixin']
    _order = 'date_in desc, id desc'

    name = fields.Char('Job Card', default=lambda s: _('New'), readonly=True, copy=False)
    state = fields.Selection(STATES, default='received', required=True, tracking=True, copy=False, index=True,
                             group_expand='_expand_states')
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    partner_id = fields.Many2one('res.partner', 'Customer', required=True, tracking=True)
    phone = fields.Char(related='partner_id.phone', readonly=False)
    email = fields.Char(related='partner_id.email', readonly=False)
    vehicle_id = fields.Many2one('carservice.vehicle', 'Car', required=True, tracking=True,
                                 domain="[('partner_id', '=', partner_id)]")
    odometer_in = fields.Integer('Odometer In (km)')
    fuel_level = fields.Selection([('0', 'Empty'), ('25', '1/4'), ('50', '1/2'), ('75', '3/4'), ('100', 'Full')],
                                  'Fuel Level')
    advisor_id = fields.Many2one('res.users', 'Service Advisor', default=lambda s: s.env.user)
    technician_id = fields.Many2one('res.users', 'Technician', tracking=True)
    priority = fields.Selection([('0', 'Normal'), ('1', 'Urgent')], default='0')

    date_in = fields.Datetime('Received On', default=fields.Datetime.now, required=True)
    date_promised = fields.Datetime('Promised For', tracking=True)
    date_started = fields.Datetime('Work Started', copy=False)
    date_ready = fields.Datetime('Ready On', copy=False)
    date_delivered = fields.Datetime('Delivered On', copy=False)
    planned_hours = fields.Float('Planned Time (h)', compute='_compute_amounts', store=True)
    actual_hours = fields.Float('Actual Time (h)', compute='_compute_actual_hours')
    days_in_shop = fields.Integer(compute='_compute_actual_hours')
    is_late = fields.Boolean(compute='_compute_is_late', search='_search_is_late')

    complaint = fields.Text('Customer Request')
    diagnosis = fields.Text('Technician Findings')
    recommendation = fields.Text('Recommended Later', help='Work the customer did not approve now; shown on the job card.')
    check_line_ids = fields.One2many('carservice.job.check', 'job_id', 'Inspection Checklist', copy=True)
    service_line_ids = fields.One2many('carservice.job.service', 'job_id', 'Services', copy=True)
    part_line_ids = fields.One2many('carservice.job.part', 'job_id', 'Spare Parts', copy=True)
    stage_log_ids = fields.One2many('carservice.job.log', 'job_id', 'Journey', readonly=True, copy=False)

    amount_labour = fields.Monetary('Labour', compute='_compute_amounts', store=True)
    amount_parts = fields.Monetary('Parts', compute='_compute_amounts', store=True)
    discount = fields.Monetary()
    amount_total = fields.Monetary('Total', compute='_compute_amounts', store=True, tracking=True)

    approved_on = fields.Datetime(copy=False, readonly=True)
    approved_by = fields.Selection([('link', 'Customer (online link)'), ('counter', 'At the counter'),
                                    ('phone', 'By phone')], copy=False, readonly=True)
    invoice_id = fields.Many2one('account.move', 'Invoice', copy=False, readonly=True)
    payment_state = fields.Selection(related='invoice_id.payment_state', string='Payment')
    picking_id = fields.Many2one('stock.picking', 'Parts Delivery', copy=False, readonly=True)
    access_token = fields.Char(copy=False, default=lambda s: uuid.uuid4().hex, readonly=True)
    tracking_url = fields.Char(compute='_compute_urls')
    whatsapp_url = fields.Char(compute='_compute_urls')
    next_service_date = fields.Date(compute='_compute_next_service', store=True, readonly=False)
    next_service_km = fields.Integer(compute='_compute_next_service', store=True, readonly=False)

    def _expand_states(self, states, domain):
        return [k for k, _v in STATES if k not in ('delivered', 'cancel')]

    def _sel(self, field):
        return dict(self._fields[field]._description_selection(self.env))

    # ---------------------------------------------------------------- compute
    @api.depends('service_line_ids.price', 'service_line_ids.duration', 'part_line_ids.subtotal',
                 'part_line_ids.source', 'discount')
    def _compute_amounts(self):
        for j in self:
            j.amount_labour = sum(j.service_line_ids.mapped('price'))
            j.amount_parts = sum(j.part_line_ids.filtered(lambda p: p.source == 'ours').mapped('subtotal'))
            j.amount_total = j.amount_labour + j.amount_parts - j.discount
            j.planned_hours = sum(j.service_line_ids.mapped('duration'))

    def _compute_actual_hours(self):
        now = fields.Datetime.now()
        for j in self:
            j.actual_hours = ((j.date_ready or now) - j.date_started).total_seconds() / 3600 if j.date_started else 0
            j.days_in_shop = ((j.date_delivered or now) - j.date_in).days if j.date_in else 0

    def _late_domain(self):
        return [('state', 'not in', ('ready', 'delivered', 'cancel')), ('date_promised', '!=', False),
                ('date_promised', '<', fields.Datetime.now())]

    def _compute_is_late(self):
        now = fields.Datetime.now()
        for j in self:
            j.is_late = bool(j.date_promised and j.date_promised < now and
                             j.state not in ('ready', 'delivered', 'cancel'))

    def _search_is_late(self, operator, value):
        ids = self.search(self._late_domain()).ids
        return [('id', 'in' if (operator == '=') == bool(value) else 'not in', ids)]

    def _compute_urls(self):
        base = self.get_base_url()
        for j in self:
            j.tracking_url = '%s/sw/%s/car-status/%s' % (base, self.env.cr.dbname, j.access_token)
            phone = ''.join(ch for ch in (j.partner_id.mobile or j.partner_id.phone or '') if ch.isdigit())
            if phone.startswith('00'):
                phone = phone[2:]
            if len(phone) == 8:  # local Omani number
                phone = '968' + phone
            j.whatsapp_url = 'https://wa.me/%s?text=%s' % (phone, quote(j._customer_message(j.state))) if phone else False

    @api.depends('service_line_ids.service_type_id', 'odometer_in', 'date_in')
    def _compute_next_service(self):
        for j in self:
            types = j.service_line_ids.service_type_id
            months = [m for m in types.mapped('interval_months') if m]
            kms = [k for k in types.mapped('interval_km') if k]
            day = fields.Datetime.to_datetime(j.date_in or fields.Datetime.now()).date()
            j.next_service_date = day + relativedelta(months=min(months)) if months else False
            j.next_service_km = (j.odometer_in + min(kms)) if (kms and j.odometer_in) else 0

    # ---------------------------------------------------------------- onchange / create
    @api.onchange('vehicle_id')
    def _onchange_vehicle(self):
        if self.vehicle_id:
            self.partner_id = self.vehicle_id.partner_id
            self.odometer_in = self.odometer_in or self.vehicle_id.odometer

    @api.onchange('service_line_ids')
    def _onchange_service_parts(self):
        """Bring in the usual parts of each chosen service (once)."""
        have = self.part_line_ids.mapped('product_id')
        for product in self.service_line_ids.service_type_id.part_ids - have:
            self.part_line_ids = [(0, 0, {'product_id': product.id, 'name': product.display_name, 'qty': 1,
                                          'price_unit': product.lst_price, 'source': 'ours'})]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('carservice.job') or _('New')
            if not vals.get('check_line_ids'):
                vals['check_line_ids'] = [(0, 0, {'item_id': c.id}) for c in self.env['carservice.check.item'].search([])]
        jobs = super().create(vals_list)
        for j in jobs:
            j._log_stage()
            j._notify_customer()
        return jobs

    # ---------------------------------------------------------------- journey
    def _log_stage(self):
        for j in self:
            self.env['carservice.job.log'].create({'job_id': j.id, 'state': j.state})

    def _set_state(self, state):
        for j in self:
            if j.state == state:
                continue
            j.state = state
            j._log_stage()
            j._notify_customer()

    def _customer_message(self, state):
        self.ensure_one()
        ar = (self.partner_id.lang or self.env.lang or '').startswith('ar')
        en_text, ar_text = MESSAGES.get(state, ('', ''))
        eta = self.date_promised and fields.Datetime.context_timestamp(
            self.with_context(tz=self.env.user.tz or 'Asia/Muscat'), self.date_promised).strftime('%d/%m %H:%M') or '-'
        nxt = ''
        if state == 'delivered' and self.next_service_date:
            nxt = (' موعد الصيانة القادمة: %s' if ar else ' Next service due: %s') % self.next_service_date
            if self.next_service_km:
                nxt += (' أو عند %s كم.' if ar else ' or at %s km.') % '{:,}'.format(self.next_service_km)
        total = '%.3f %s' % (self.invoice_id.amount_residual if (state == 'ready' and self.invoice_id) else self.amount_total,
                             self.currency_id.symbol or '')
        return (ar_text if ar else en_text) % {
            'name': self.partner_id.name, 'car': self.vehicle_id.display_name, 'job': self.name,
            'total': total, 'link': self.tracking_url, 'eta': eta, 'next': nxt}

    def _notify_customer(self):
        """Post the stage message on the job card; it is emailed to the customer when they have an email."""
        for j in self:
            text = j._customer_message(j.state)
            if not text:
                continue
            send = j.company_id.carservice_notify_email and j.partner_id.email
            j.message_post(body=text, message_type='comment', subtype_xmlid='mail.mt_comment',
                           partner_ids=j.partner_id.ids if send else [],
                           subject='%s – %s' % (j.name, STATE_AR.get(j.state) if (j.partner_id.lang or '').startswith('ar')
                                                else dict(STATES)[j.state]))

    # ---------------------------------------------------------------- buttons
    def action_inspect(self):
        self._set_state('inspection')

    def action_send_estimate(self):
        for j in self:
            if not j.service_line_ids and not j.part_line_ids:
                raise UserError(_('Add the services and parts first, so the customer sees the estimate.'))
        self._set_state('quotation')

    def _approve(self, by):
        for j in self:
            j.write({'approved_on': fields.Datetime.now(), 'approved_by': by})
            j.message_post(body=_('Estimate of %(t).3f approved (%(b)s).', t=j.amount_total,
                                  b=self._sel('approved_by')[by]))
        self.action_start()

    def action_approve_counter(self):
        self._approve('counter')

    def action_approve_phone(self):
        self._approve('phone')

    def action_start(self):
        for j in self:
            if not j.service_line_ids and not j.part_line_ids:
                raise UserError(_('Add at least one service or part before starting the work.'))
            if not j.date_started:
                j.date_started = fields.Datetime.now()
            if not j.date_promised:
                j.date_promised = fields.Datetime.now() + timedelta(hours=max(j.planned_hours, 1.0))
        self._set_state('in_progress')

    def action_wait_parts(self):
        self._set_state('waiting_parts')

    def action_quality(self):
        self._set_state('quality')

    def action_back_to_repair(self):
        self._set_state('in_progress')

    def action_ready(self):
        for j in self:
            j.service_line_ids.write({'done': True})
            j.date_ready = fields.Datetime.now()
            j._consume_parts()
            j._invoice()
        self._set_state('ready')

    def action_pay_cash(self):
        self._register_payment('cash')

    def action_pay_card(self):
        self._register_payment('bank')

    def action_deliver(self):
        for j in self:
            if j.invoice_id and j.invoice_id.payment_state not in ('paid', 'in_payment') \
                    and not self.env.context.get('carservice_force'):
                raise UserError(_('The invoice is not paid yet. Register the payment first, or use '
                                  '"Deliver (unpaid)" for account customers.'))
        self._deliver()

    def action_force_deliver(self):
        self.with_context(carservice_force=True).action_deliver()

    def _deliver(self):
        for j in self:
            j.date_delivered = fields.Datetime.now()
            v = j.vehicle_id
            vals = {'last_service_date': fields.Date.context_today(self)}
            if j.odometer_in and j.odometer_in > v.odometer:
                vals['odometer'] = j.odometer_in
            if j.next_service_date:
                vals['next_service_date'] = j.next_service_date
            if j.next_service_km:
                vals['next_service_km'] = j.next_service_km
            v.write(vals)
        self._set_state('delivered')

    def action_cancel(self):
        for j in self:
            if j.invoice_id and j.invoice_id.state == 'posted':
                raise UserError(_('This job is already invoiced. Cancel or credit the invoice first.'))
        self._set_state('cancel')

    def action_reset(self):
        self._set_state('received')

    def action_whatsapp(self):
        self.ensure_one()
        if not self.whatsapp_url:
            raise UserError(_('Add the customer mobile number first.'))
        return {'type': 'ir.actions.act_url', 'url': self.whatsapp_url, 'target': 'new'}

    def action_notify_again(self):
        self._notify_customer()

    def action_view_invoice(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': self.invoice_id.id,
                'view_mode': 'form'}

    def action_open_tracking(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'url': self.tracking_url, 'target': 'new'}

    # ---------------------------------------------------------------- stock & accounting
    def _consume_parts(self):
        """Take our parts out of stock with one delivery to the customer."""
        for j in self.filtered(lambda r: not r.picking_id):
            parts = j.part_line_ids.filtered(lambda p: p.source == 'ours' and p.product_id.is_storable and p.qty > 0)
            if not parts:
                continue
            ptype = self.env['stock.picking.type'].search(
                [('code', '=', 'outgoing'), ('company_id', '=', j.company_id.id)], limit=1)
            if not ptype:
                continue
            src = ptype.default_location_src_id
            dest = self.env.ref('stock.stock_location_customers')
            picking = self.env['stock.picking'].create({
                'picking_type_id': ptype.id, 'partner_id': j.partner_id.id, 'origin': j.name,
                'location_id': src.id, 'location_dest_id': dest.id,
                'move_ids': [(0, 0, {'name': p.name or p.product_id.display_name, 'product_id': p.product_id.id,
                                     'product_uom_qty': p.qty, 'product_uom': p.product_id.uom_id.id,
                                     'location_id': src.id, 'location_dest_id': dest.id}) for p in parts],
            })
            picking.action_confirm()
            picking.action_assign()
            for move in picking.move_ids:
                move.quantity = move.product_uom_qty
                move.picked = True
            picking.with_context(skip_backorder=True, skip_sms=True, cancel_backorder=True).button_validate()
            j.picking_id = picking

    def _invoice(self):
        taxable = self.env.company.carservice_apply_tax
        for j in self.filtered(lambda r: not r.invoice_id and r.amount_total):
            lines = [{'name': s.name or s.service_type_id.name, 'quantity': 1, 'price_unit': s.price}
                     for s in j.service_line_ids if s.price]
            for p in j.part_line_ids.filtered(lambda r: r.source == 'ours' and r.subtotal):
                lines.append({'name': p.name or p.product_id.display_name, 'product_id': p.product_id.id,
                              'quantity': p.qty, 'price_unit': p.price_unit})
            if j.discount:
                lines.append({'name': _('Discount'), 'quantity': 1, 'price_unit': -j.discount})
            for line in lines:
                line['taxable'] = taxable
            j.invoice_id = self.env['res.company']._sawa_invoice(
                j.partner_id, lines, j.name, {'narration': j.vehicle_id.display_name})
            j.invoice_id.action_post()

    def _register_payment(self, method='cash'):
        for j in self:
            if not j.invoice_id:
                j._invoice()
            inv = j.invoice_id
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
            j.message_post(body=_('Paid %(a).3f by %(j)s.', a=inv.amount_total, j=journal.name))

    # ---------------------------------------------------------------- dashboard
    @api.model
    def _sawa_dashboard_data(self):
        dt = fields.Datetime.to_string
        start, end = self._sawa_day_bounds()
        month_start, prev = self._sawa_month_starts()
        states = self._sel('state')
        counts = {g['state']: g['state_count'] for g in self.read_group([], ['state'], ['state'])}
        colors = {'received': '#9aa9bd', 'inspection': '#7b8cff', 'quotation': '#f0a73a', 'in_progress': '#1e63d6',
                  'waiting_parts': '#c05bd6', 'quality': '#12b5c9', 'ready': '#22b07d'}
        shop = [('state', 'not in', ('delivered', 'cancel'))]
        late = self.search(self._late_domain(), order='date_promised', limit=8)
        waiting = self.search([('state', '=', 'quotation')], order='write_date', limit=8)
        ready_dom = [('state', '=', 'ready')]
        today_dom = [('date_in', '>=', dt(start)), ('date_in', '<', dt(end))]
        rev = self._sawa_invoiced_revenue(month_start)
        rev_prev = self._sawa_invoiced_revenue(prev, month_start)
        due = self.env['carservice.vehicle'].search([('service_due', '=', True)])
        lines = self.env['carservice.job.service'].read_group(
            [('job_id.date_in', '>=', dt(fields.Datetime.to_datetime(month_start))), ('job_id.state', '!=', 'cancel')],
            ['price:sum'], ['service_type_id'], orderby='price desc', limit=6)
        tz = lambda d: fields.Datetime.context_timestamp(self, d).strftime('%d %b %H:%M')
        return {
            'title': _('Car Service'), 'subtitle': _('Every car, every stage of its journey'),
            'quick': [{'label': _('New Job Card'), 'icon': 'fa-plus', 'model': self._name},
                      {'label': _('Vehicles'), 'icon': 'fa-car', 'model': 'carservice.vehicle'}],
            'strip': [{'key': k, 'label': states[k], 'count': counts.get(k, 0), 'color': colors[k],
                       'action': self._sawa_action(self._name, states[k], [('state', '=', k)],
                                                   [[False, 'kanban'], [False, 'list'], [False, 'form']])}
                      for k in ('received', 'inspection', 'quotation', 'in_progress', 'waiting_parts', 'quality', 'ready')],
            'kpis': [
                {'key': 'shop', 'label': _('Cars in Workshop'), 'icon': 'fa-wrench', 'value': self.search_count(shop),
                 'action': self._sawa_action(self._name, _('In Workshop'), shop)},
                {'key': 'today', 'label': _('Received Today'), 'icon': 'fa-sign-in', 'value': self.search_count(today_dom),
                 'action': self._sawa_action(self._name, _('Received Today'), today_dom)},
                {'key': 'late', 'label': _('Late Cars'), 'icon': 'fa-exclamation-circle', 'value': len(late),
                 'alert': bool(late), 'action': self._sawa_action(self._name, _('Late'), self._late_domain())},
                {'key': 'ready', 'label': _('Ready, Not Collected'), 'icon': 'fa-flag-checkered',
                 'value': self.search_count(ready_dom), 'action': self._sawa_action(self._name, _('Ready'), ready_dom)},
                {'key': 'revenue', 'label': _('Revenue This Month'), 'icon': 'fa-line-chart', 'money': True,
                 'value': rev, 'delta': self._sawa_delta(rev, rev_prev),
                 'action': self._sawa_action('account.move', _('Invoices'), [('move_type', '=', 'out_invoice')])},
                {'key': 'due', 'label': _('Services Due Soon'), 'icon': 'fa-bell', 'value': len(due),
                 'action': self._sawa_action('carservice.vehicle', _('Service Due'), [('id', 'in', due.ids)])},
            ],
            'lists': [
                {'title': _('Late'), 'icon': 'fa-exclamation-circle', 'tone': 'danger', 'empty': _('Nothing late'),
                 'rows': [{'id': j.id, 'model': self._name, 'title': j.vehicle_id.display_name,
                           'subtitle': '%s · %s · %s' % (j.name, j.partner_id.name, tz(j.date_promised)),
                           'badge': states[j.state], 'badge_tone': 'danger'} for j in late]},
                {'title': _('Waiting customer approval'), 'icon': 'fa-hourglass-half', 'empty': _('No pending estimates'),
                 'rows': [{'id': j.id, 'model': self._name, 'title': j.vehicle_id.display_name,
                           'subtitle': '%s · %s · %.3f' % (j.name, j.partner_id.name, j.amount_total),
                           'badge': j.phone or ''} for j in waiting]},
            ],
            'bars': {'title': _('Labour revenue by service (this month)'), 'money': True,
                     'rows': [{'name': (g['service_type_id'] and g['service_type_id'][1]) or _('Other'),
                               'amount': g['price'] or 0.0} for g in lines]},
        }


class CarServiceJobService(models.Model):
    _name = 'carservice.job.service'
    _description = 'Job Card Service'
    _order = 'sequence, id'

    job_id = fields.Many2one('carservice.job', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    service_type_id = fields.Many2one('carservice.service.type', 'Service')
    name = fields.Char('Description')
    duration = fields.Float('Hours')
    price = fields.Float('Price')
    done = fields.Boolean()

    @api.onchange('service_type_id')
    def _onchange_type(self):
        t = self.service_type_id
        if t:
            self.name = t.name
            self.duration = t.duration
            self.price = t.price


class CarServiceJobPart(models.Model):
    _name = 'carservice.job.part'
    _description = 'Job Card Spare Part'
    _order = 'id'

    job_id = fields.Many2one('carservice.job', required=True, ondelete='cascade', index=True)
    product_id = fields.Many2one('product.product', 'Part', domain=[('type', '=', 'consu')])
    name = fields.Char('Description', required=True)
    qty = fields.Float('Qty', default=1.0)
    price_unit = fields.Float('Unit Price')
    source = fields.Selection([('ours', 'From our stock'), ('customer', 'Brought by customer')],
                              default='ours', required=True)
    subtotal = fields.Float(compute='_compute_subtotal', store=True)
    qty_available = fields.Float(related='product_id.qty_available', string='In Stock')

    @api.depends('qty', 'price_unit', 'source')
    def _compute_subtotal(self):
        for p in self:
            p.subtotal = p.qty * p.price_unit if p.source == 'ours' else 0.0

    @api.onchange('product_id')
    def _onchange_product(self):
        if self.product_id:
            self.name = self.product_id.display_name
            self.price_unit = self.product_id.lst_price

    @api.onchange('source')
    def _onchange_source(self):
        if self.source == 'customer':
            self.price_unit = 0.0


class CarServiceJobCheck(models.Model):
    _name = 'carservice.job.check'
    _description = 'Job Card Inspection Line'
    _order = 'id'

    job_id = fields.Many2one('carservice.job', required=True, ondelete='cascade', index=True)
    item_id = fields.Many2one('carservice.check.item', 'Item', required=True)
    status = fields.Selection([('ok', 'OK'), ('attention', 'Needs attention'), ('urgent', 'Urgent')])
    note = fields.Char()


class CarServiceJobLog(models.Model):
    _name = 'carservice.job.log'
    _description = 'Job Card Journey Step'
    _order = 'date, id'

    job_id = fields.Many2one('carservice.job', required=True, ondelete='cascade', index=True)
    state = fields.Selection(STATES, required=True)
    date = fields.Datetime(default=fields.Datetime.now, required=True)
    user_id = fields.Many2one('res.users', default=lambda s: s.env.user)
