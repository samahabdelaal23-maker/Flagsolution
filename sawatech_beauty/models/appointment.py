from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class BeautyAppointment(models.Model):
    _name = 'beauty.appointment'
    _description = 'Appointment'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'sawa.dashboard.mixin']
    _order = 'start desc'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    partner_id = fields.Many2one('res.partner', string='Client', required=True, tracking=True)
    phone = fields.Char(related='partner_id.phone', readonly=False)
    client_warning = fields.Text(related='partner_id.beauty_warning', string='Client Warnings')
    start = fields.Datetime(compute='_compute_span', store=True)
    stop = fields.Datetime(compute='_compute_span', store=True)
    line_ids = fields.One2many('beauty.appointment.line', 'appointment_id', string='Services')
    state = fields.Selection([('draft', 'Booked'), ('confirmed', 'Confirmed'), ('arrived', 'Arrived'),
                              ('in_service', 'In Service'), ('done', 'Done'), ('no_show', 'No Show'),
                              ('cancel', 'Cancelled')], default='draft', required=True, tracking=True)
    source = fields.Selection([('walk_in', 'Walk-in'), ('phone', 'Phone'), ('whatsapp', 'WhatsApp'),
                               ('instagram', 'Instagram'), ('online', 'Online')], default='phone')
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    deposit = fields.Monetary('Deposit Received')
    amount_total = fields.Monetary(compute='_compute_total', store=True)
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    payment_state = fields.Selection(related='invoice_id.payment_state')
    consent_ids = fields.One2many('beauty.consent', 'appointment_id')
    consent_missing = fields.Boolean(compute='_compute_consent_missing')
    group_name = fields.Char('Group / Bridal Party')
    notes = fields.Text()

    @api.depends('line_ids.start', 'line_ids.stop')
    def _compute_span(self):
        for a in self:
            starts = [s for s in a.line_ids.mapped('start') if s]
            stops = [s for s in a.line_ids.mapped('stop') if s]
            a.start = min(starts) if starts else False
            a.stop = max(stops) if stops else False

    @api.depends('line_ids.price', 'line_ids.package_id')
    def _compute_total(self):
        for a in self:
            a.amount_total = sum(a.line_ids.filtered(lambda l: not l.package_id).mapped('price'))

    @api.depends('consent_ids.signed', 'line_ids.service_id')
    def _compute_consent_missing(self):
        for a in self:
            needed = a.line_ids.service_id.filtered('needs_consent')
            signed = a.consent_ids.filtered('signed').service_id
            a.consent_missing = bool(needed - signed)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('beauty.appointment') or _('New')
        return super().create(vals_list)

    # ----------------------------------------------------------------- actions
    def action_confirm(self):
        for a in self:
            if not a.line_ids:
                raise UserError(_('Add at least one service.'))
            a.line_ids._check_availability()
        self.write({'state': 'confirmed'})

    def action_arrived(self):
        self.write({'state': 'arrived'})

    def action_start(self):
        for a in self:
            if a.consent_missing:
                raise UserError(_('A signed consent form is required before starting.'))
        self.write({'state': 'in_service'})

    def action_prepare_consents(self):
        for a in self:
            for svc in a.line_ids.service_id.filtered('needs_consent'):
                if not a.consent_ids.filtered(lambda c: c.service_id == svc):
                    self.env['beauty.consent'].create({'appointment_id': a.id, 'partner_id': a.partner_id.id,
                                                       'service_id': svc.id, 'questions': svc.consent_questions})
        return True

    def action_done(self):
        for a in self:
            for line in a.line_ids.filtered('package_id'):
                line.package_id._consume()
            lines = [{'name': '%s – %s' % (l.service_id.name, l.staff_id.name or ''), 'quantity': 1, 'price_unit': l.price}
                     for l in a.line_ids.filtered(lambda x: not x.package_id)]
            if lines and not a.invoice_id:
                a.invoice_id = self.env['res.company']._sawa_invoice(a.partner_id, lines, a.name)
            a.line_ids.write({'done': True})
            a.state = 'done'

    def action_no_show(self):
        self.write({'state': 'no_show'})

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_view_invoice(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': self.invoice_id.id,
                'view_mode': 'form', 'views': [(False, 'form')]}

    # --------------------------------------------------------------- dashboard
    @api.model
    def _sawa_dashboard_data(self):
        dt = fields.Datetime.to_string
        now = fields.Datetime.now()
        start, end = self._sawa_day_bounds()
        month_start, prev = self._sawa_month_starts()
        m_start = self._sawa_day_bounds(month_start)[0]
        today_dom = [('start', '>=', dt(start)), ('start', '<', dt(end)), ('state', 'not in', ('cancel',))]
        states = dict(self._fields['state'].selection)
        counts = {g['state']: g['state_count'] for g in self.read_group(today_dom, ['state'], ['state'])}
        colors = {'draft': '#9aa9bd', 'confirmed': '#1e63d6', 'arrived': '#f0a73a', 'in_service': '#8e6ae0',
                  'done': '#22b07d', 'no_show': '#e2525c'}
        nxt = self.env['beauty.appointment.line'].search(
            [('start', '>=', dt(now)), ('start', '<', dt(now + timedelta(hours=3))),
             ('appointment_id.state', 'in', ('draft', 'confirmed'))], order='start', limit=8)
        noshow_dom = [('state', '=', 'no_show'), ('start', '>=', dt(m_start))]
        rev = self._sawa_invoiced_revenue(month_start) + self._sawa_pos_revenue(month_start)
        rev_prev = self._sawa_invoiced_revenue(prev, month_start) + self._sawa_pos_revenue(prev, month_start)
        by_staff = self.env['beauty.appointment.line'].read_group(
            [('done', '=', True), ('start', '>=', dt(m_start))], ['price:sum'], ['staff_id'], orderby='price desc', limit=6)
        today_date = fields.Date.context_today(self)
        clients = self.env['res.partner'].search([('beauty_birthdate', '!=', False)])
        bdays = clients.filtered(lambda p: 0 <= (p.beauty_birthdate.replace(year=today_date.year) - today_date).days <= 7
                                 if not (p.beauty_birthdate.month == 2 and p.beauty_birthdate.day == 29) else False)
        tz = lambda d: fields.Datetime.context_timestamp(self, d).strftime('%H:%M')
        return {
            'title': _('Beauty Center'), 'subtitle': _("Today's book, team and revenue"),
            'quick': [{'label': _('New Appointment'), 'icon': 'fa-calendar-plus-o', 'model': self._name},
                      {'label': _('Calendar'), 'icon': 'fa-calendar', 'action': 'sawatech_beauty.action_beauty_calendar'},
                      {'label': _('Open POS'), 'icon': 'fa-shopping-bag', 'action': 'point_of_sale.action_pos_config_kanban'}],
            'strip': [{'key': k, 'label': states[k], 'count': counts.get(k, 0), 'color': colors[k],
                       'action': self._sawa_action(self._name, states[k], today_dom + [('state', '=', k)])}
                      for k in ('draft', 'confirmed', 'arrived', 'in_service', 'done', 'no_show')],
            'kpis': [
                {'key': 'today', 'label': _('Appointments Today'), 'icon': 'fa-calendar-check-o',
                 'value': self.search_count(today_dom), 'action': self._sawa_action(self._name, _('Today'), today_dom)},
                {'key': 'revenue', 'label': _('Revenue This Month'), 'icon': 'fa-line-chart', 'money': True, 'value': rev,
                 'delta': self._sawa_delta(rev, rev_prev),
                 'action': self._sawa_action('account.move', _('Invoices'), [('move_type', '=', 'out_invoice')])},
                {'key': 'noshow', 'label': _('No-shows This Month'), 'icon': 'fa-user-times',
                 'value': self.search_count(noshow_dom), 'action': self._sawa_action(self._name, _('No-shows'), noshow_dom)},
                {'key': 'packages', 'label': _('Active Packages'), 'icon': 'fa-ticket',
                 'value': self.env['beauty.package'].search_count([('state', '=', 'active')]),
                 'action': self._sawa_action('beauty.package', _('Packages'), [('state', '=', 'active')])},
                {'key': 'commission', 'label': _('Commissions This Month'), 'icon': 'fa-percent', 'money': True,
                 'value': self._sawa_sum('beauty.appointment.line', [('done', '=', True), ('start', '>=', dt(m_start))],
                                         'commission'),
                 'action': self._sawa_action('beauty.appointment.line', _('Commissions'),
                                             [('done', '=', True), ('start', '>=', dt(m_start))],
                                             [[False, 'pivot'], [False, 'list']])},
            ],
            'lists': [
                {'title': _('Next 3 hours'), 'icon': 'fa-clock-o', 'empty': _('Nothing coming up'),
                 'rows': [{'id': l.appointment_id.id, 'model': self._name, 'title': l.appointment_id.partner_id.name,
                           'subtitle': '%s · %s' % (l.service_id.name, l.staff_id.name or ''), 'badge': tz(l.start),
                           'badge_tone': 'info'} for l in nxt]},
                {'title': _('Birthdays this week'), 'icon': 'fa-birthday-cake', 'empty': _('No birthdays'),
                 'rows': [{'id': p.id, 'model': 'res.partner', 'title': p.name, 'subtitle': p.phone or '',
                           'badge': p.beauty_birthdate.strftime('%d %b')} for p in bdays[:8]]},
            ],
            'bars': {'title': _('Revenue by staff (month)'), 'money': True,
                     'rows': [{'name': g['staff_id'][1], 'amount': g['price']} for g in by_staff if g['staff_id']]},
        }


class BeautyAppointmentLine(models.Model):
    _name = 'beauty.appointment.line'
    _description = 'Appointment Service'
    _order = 'start'

    appointment_id = fields.Many2one('beauty.appointment', required=True, ondelete='cascade', index=True)
    name = fields.Char(compute='_compute_name', store=True)
    partner_id = fields.Many2one(related='appointment_id.partner_id', store=True, string='Client')
    state = fields.Selection(related='appointment_id.state', store=True)
    service_id = fields.Many2one('beauty.service', required=True)
    staff_id = fields.Many2one('beauty.staff', string='Staff')
    resource_id = fields.Many2one('beauty.resource', string='Room / Chair / Device')
    start = fields.Datetime(required=True, default=fields.Datetime.now)
    stop = fields.Datetime(compute='_compute_stop', store=True, readonly=False)
    currency_id = fields.Many2one(related='appointment_id.currency_id')
    price = fields.Monetary(compute='_compute_price', store=True, readonly=False)
    package_id = fields.Many2one('beauty.package', string='Paid by Package',
                                 domain="[('partner_id', '=', partner_id), ('service_id', '=', service_id), ('state', '=', 'active')]")
    done = fields.Boolean(readonly=True)
    commission = fields.Monetary(compute='_compute_commission', store=True)
    color = fields.Integer(related='staff_id.color')

    @api.depends('service_id', 'partner_id', 'staff_id')
    def _compute_name(self):
        for l in self:
            l.name = '%s · %s%s' % (l.partner_id.name or '', l.service_id.name or '',
                                    (' (%s)' % l.staff_id.name) if l.staff_id else '')

    @api.depends('start', 'service_id.duration')
    def _compute_stop(self):
        for l in self:
            l.stop = l.start + timedelta(hours=l.service_id.duration or 1.0) if l.start else False

    @api.depends('service_id', 'staff_id.level')
    def _compute_price(self):
        for l in self:
            extra = l.service_id.senior_extra if l.staff_id.level in ('senior', 'expert') else 0.0
            l.price = (l.service_id.price or 0.0) + (extra or 0.0)

    @api.depends('price', 'done', 'staff_id.commission', 'package_id')
    def _compute_commission(self):
        for l in self:
            base = l.price if not l.package_id else (l.package_id.price / l.package_id.sessions_total
                                                     if l.package_id.sessions_total else 0.0)
            l.commission = base * (l.staff_id.commission or 0.0) / 100.0 if l.done else 0.0

    @api.onchange('service_id', 'partner_id')
    def _onchange_package(self):
        if self.service_id and self.partner_id and not self.package_id:
            self.package_id = self.env['beauty.package'].search([
                ('partner_id', '=', self.partner_id.id), ('service_id', '=', self.service_id.id),
                ('state', '=', 'active')], limit=1)
        if self.service_id and not self.staff_id and self.partner_id.beauty_staff_id:
            self.staff_id = self.partner_id.beauty_staff_id

    def _check_availability(self):
        Line = self.env['beauty.appointment.line']
        for l in self:
            if l.service_id.skill_id and l.staff_id and l.service_id.skill_id not in l.staff_id.skill_ids:
                raise ValidationError(_('%(s)s does not have the skill “%(k)s”.', s=l.staff_id.name, k=l.service_id.skill_id.name))
            if l.staff_id:
                local = fields.Datetime.context_timestamp(self, l.start)
                local_end = fields.Datetime.context_timestamp(self, l.stop)
                if l.staff_id.day_off and str(local.weekday()) == l.staff_id.day_off:
                    raise ValidationError(_('%s is off on this day.', l.staff_id.name))
                h_from = local.hour + local.minute / 60.0
                h_to = local_end.hour + local_end.minute / 60.0 if local_end.date() == local.date() else 24
                if h_from < l.staff_id.work_from or h_to > l.staff_id.work_to:
                    raise ValidationError(_('%s works %s–%s.', l.staff_id.name, '%02d:%02d' % divmod(int(l.staff_id.work_from * 60), 60),
                                            '%02d:%02d' % divmod(int(l.staff_id.work_to * 60), 60)))
                if l.staff_id.leave_ids.filtered(lambda v: v.date_from <= local.date() <= v.date_to):
                    raise ValidationError(_('%s is on leave.', l.staff_id.name))
            buffer = timedelta(minutes=l.service_id.buffer or 0)
            for field, label in (('staff_id', _('staff member')), ('resource_id', _('room / device'))):
                if not l[field]:
                    continue
                clash = Line.search([('id', '!=', l.id), (field, '=', l[field].id),
                                     ('state', 'not in', ('cancel', 'no_show', 'done')),
                                     ('start', '<', l.stop + buffer), ('stop', '>', l.start - buffer)], limit=1)
                if clash:
                    raise ValidationError(_('The %(what)s %(name)s is already booked %(a)s – %(b)s (%(c)s).',
                                            what=label, name=l[field].name,
                                            a=fields.Datetime.context_timestamp(self, clash.start).strftime('%H:%M'),
                                            b=fields.Datetime.context_timestamp(self, clash.stop).strftime('%H:%M'),
                                            c=clash.partner_id.name))

    @api.constrains('start', 'stop', 'staff_id', 'resource_id', 'service_id')
    def _constrain_availability(self):
        self.filtered(lambda l: l.state not in ('cancel', 'no_show', 'done'))._check_availability()


class BeautyPackage(models.Model):
    _name = 'beauty.package'
    _description = 'Session Package'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(default=lambda s: _('New'), readonly=True, copy=False)
    partner_id = fields.Many2one('res.partner', string='Client', required=True)
    service_id = fields.Many2one('beauty.service', required=True)
    sessions_total = fields.Integer(default=6, required=True)
    sessions_used = fields.Integer(readonly=True)
    sessions_left = fields.Integer(compute='_compute_left', store=True)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    price = fields.Monetary(required=True)
    date_expiry = fields.Date('Valid Until')
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('used', 'Used Up'), ('expired', 'Expired')],
                             default='draft', tracking=True)

    @api.depends('sessions_total', 'sessions_used')
    def _compute_left(self):
        for p in self:
            p.sessions_left = max(p.sessions_total - p.sessions_used, 0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('beauty.package') or _('New')
        return super().create(vals_list)

    def action_activate(self):
        for p in self.filtered(lambda r: r.state == 'draft'):
            p.invoice_id = self.env['res.company']._sawa_invoice(
                p.partner_id, [{'name': _('Package: %s × %s', p.sessions_total, p.service_id.name), 'quantity': 1,
                                'price_unit': p.price}], p.name)
            p.state = 'active'

    def _consume(self):
        for p in self:
            if p.state != 'active' or not p.sessions_left:
                raise UserError(_('Package %s has no sessions left.', p.name))
            p.sessions_used += 1
            if not p.sessions_left:
                p.state = 'used'

    @api.model
    def _cron_expire(self):
        self.search([('state', '=', 'active'), ('date_expiry', '<', fields.Date.context_today(self))]).write(
            {'state': 'expired'})


class BeautyConsent(models.Model):
    _name = 'beauty.consent'
    _description = 'Consent Form'
    _order = 'id desc'

    appointment_id = fields.Many2one('beauty.appointment', ondelete='cascade')
    partner_id = fields.Many2one('res.partner', string='Client', required=True)
    service_id = fields.Many2one('beauty.service', required=True)
    date = fields.Datetime(default=fields.Datetime.now)
    questions = fields.Text()
    answers = fields.Text('Client Answers')
    signature = fields.Binary('Client Signature')
    signed = fields.Boolean(compute='_compute_signed', store=True)

    @api.depends('signature')
    def _compute_signed(self):
        for c in self:
            c.signed = bool(c.signature)
