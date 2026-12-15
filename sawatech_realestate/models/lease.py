from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

FREQ_MONTHS = {'monthly': 1, 'quarterly': 3, 'semiannual': 6, 'annual': 12}


def months_between(d1, d2):
    """Months from d1 to d2 (d2 exclusive): whole months + remaining days / 30."""
    rd = relativedelta(d2, d1)
    whole = rd.years * 12 + rd.months
    rest = (d2 - (d1 + relativedelta(months=whole))).days
    return whole + rest / 30.0


class ReLease(models.Model):
    _name = 're.lease'
    _description = 'Lease Contract'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_start desc, id desc'

    name = fields.Char(default=lambda s: _('New'), copy=False, readonly=True)
    state = fields.Selection([('draft', 'Draft'), ('active', 'Active'), ('expired', 'Ended'), ('renewed', 'Renewed'),
                              ('terminated', 'Terminated'), ('cancel', 'Cancelled')],
                             default='draft', required=True, tracking=True, copy=False)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    tenant_id = fields.Many2one('res.partner', string='Tenant', required=True, tracking=True)
    unit_id = fields.Many2one('re.unit', required=True, tracking=True)
    property_id = fields.Many2one(related='unit_id.property_id', store=True)
    owner_id = fields.Many2one(related='unit_id.owner_id', store=True)
    is_commercial = fields.Boolean(related='unit_id.is_commercial', store=True)
    user_id = fields.Many2one('res.users', string='Responsible', default=lambda s: s.env.user)
    date_start = fields.Date('Start', required=True, default=fields.Date.context_today, tracking=True)
    date_end = fields.Date('End', required=True, tracking=True,
                           default=lambda s: fields.Date.context_today(s) + relativedelta(years=1, days=-1))
    duration_months = fields.Float(compute='_compute_duration', string='Months')
    rent_amount = fields.Monetary('Rent / Month', required=True, tracking=True)
    payment_frequency = fields.Selection([('monthly', 'Monthly'), ('quarterly', 'Every 3 Months'),
                                          ('semiannual', 'Every 6 Months'), ('annual', 'Yearly')],
                                         default='monthly', required=True)
    total_rent = fields.Monetary(compute='_compute_duration', string='Total Rent')
    deposit_amount = fields.Monetary('Security Deposit')
    deposit_state = fields.Selection([('none', 'Not Taken'), ('held', 'Held'), ('refunded', 'Refunded'),
                                      ('partial', 'Partly Deducted'), ('forfeited', 'Fully Deducted')],
                                     default='none', tracking=True, copy=False)
    deposit_deduction = fields.Monetary('Deducted from Deposit', copy=False)
    deposit_note = fields.Char('Deduction Reason', copy=False)
    municipality_reg_no = fields.Char('Municipality Registration No.')
    municipality_fee = fields.Monetary('Municipality Fee', compute='_compute_municipality_fee', store=True, readonly=False)
    bill_municipality_fee = fields.Boolean('Charge Fee to Tenant')
    notice_days = fields.Integer('Renewal Notice (days)', default=lambda s: s.env.company.re_notice_days)
    annual_increase_percent = fields.Float('Rent Increase on Renewal (%)',
                                           default=lambda s: s.env.company.re_annual_increase_percent)
    installment_ids = fields.One2many('re.installment', 'lease_id', string='Rent Schedule')
    amount_invoiced = fields.Monetary(compute='_compute_amounts')
    amount_paid = fields.Monetary(compute='_compute_amounts')
    amount_due = fields.Monetary(compute='_compute_amounts', string='Balance Due')
    amount_overdue = fields.Monetary(compute='_compute_amounts', string='Overdue')
    previous_lease_id = fields.Many2one('re.lease', readonly=True, copy=False, string='Renewed From')
    next_lease_id = fields.Many2one('re.lease', readonly=True, copy=False, string='Renewed As')
    termination_date = fields.Date(readonly=True, copy=False)
    termination_reason = fields.Char(readonly=True, copy=False)
    extra_invoice_ids = fields.Many2many('account.move', readonly=True, copy=False, string='Other Invoices')
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('re.lease') or _('New')
        return super().create(vals_list)

    @api.onchange('unit_id')
    def _onchange_unit(self):
        if self.unit_id.asking_rent and not self.rent_amount:
            self.rent_amount = self.unit_id.asking_rent

    @api.depends('date_start', 'date_end', 'rent_amount')
    def _compute_duration(self):
        for l in self:
            if l.date_start and l.date_end and l.date_end >= l.date_start:
                l.duration_months = round(months_between(l.date_start, l.date_end + timedelta(days=1)), 2)
            else:
                l.duration_months = 0.0
            l.total_rent = l.duration_months * l.rent_amount

    @api.depends('rent_amount', 'company_id.re_municipality_fee_percent')
    def _compute_municipality_fee(self):
        for l in self:
            l.municipality_fee = l.rent_amount * 12 * (l.company_id.re_municipality_fee_percent or 0.0) / 100.0

    @api.depends('installment_ids.state', 'installment_ids.amount', 'installment_ids.amount_due')
    def _compute_amounts(self):
        for l in self:
            inst = l.installment_ids.filtered(lambda i: i.state != 'cancel')
            invoiced = inst.filtered(lambda i: i.state in ('invoiced', 'overdue', 'paid'))
            l.amount_invoiced = sum(invoiced.mapped('amount'))
            l.amount_due = sum(invoiced.mapped('amount_due'))
            l.amount_paid = l.amount_invoiced - l.amount_due
            l.amount_overdue = sum(inst.filtered(lambda i: i.state == 'overdue').mapped('amount_due'))

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for l in self:
            if l.date_end < l.date_start:
                raise ValidationError(_('The lease end must be after its start.'))

    # ------------------------------------------------------------ schedule
    def _build_schedule(self):
        self.ensure_one()
        step = FREQ_MONTHS[self.payment_frequency]
        end_excl = self.date_end + timedelta(days=1)
        rows, start = [], self.date_start
        while start < end_excl:
            stop = min(start + relativedelta(months=step), end_excl)
            months = months_between(start, stop)
            rows.append({'lease_id': self.id, 'due_date': start, 'period_from': start,
                         'period_to': stop - timedelta(days=1), 'months': round(months, 2),
                         'amount': self.currency_id.round(self.rent_amount * months)})
            start = stop
        return rows

    def action_activate(self):
        Inst = self.env['re.installment']
        for l in self:
            if l.state != 'draft':
                continue
            clash = self.search([('id', '!=', l.id), ('unit_id', '=', l.unit_id.id), ('state', '=', 'active'),
                                 ('date_start', '<=', l.date_end), ('date_end', '>=', l.date_start)], limit=1)
            if clash:
                raise UserError(_('%(u)s is already leased to %(t)s until %(d)s (%(n)s).', u=l.unit_id.display_name,
                                  t=clash.tenant_id.name, d=clash.date_end, n=clash.name))
            if l.unit_id.state == 'maintenance':
                raise UserError(_('%s is under maintenance.', l.unit_id.display_name))
            if not l.rent_amount:
                raise UserError(_('Set the monthly rent.'))
            l.installment_ids.unlink()
            Inst.create(l._build_schedule())
            vals = {'state': 'active'}
            if l.deposit_amount:
                vals['deposit_state'] = 'held'
            l.write(vals)
            l.tenant_id.re_tenant = True
            if l.unit_id.state != 'occupied':
                l.unit_id.state = 'occupied' if l.date_start <= fields.Date.context_today(self) else 'reserved'
            if l.bill_municipality_fee and l.municipality_fee:
                l._extra_invoice([{'name': _('%s – Municipality lease registration fee', l.name), 'quantity': 1,
                                   'price_unit': l.municipality_fee, 'taxable': False}])
            l.message_post(body=_('Lease activated: %s rent installments scheduled.', len(l.installment_ids)))
        self.env['re.installment']._cron_invoice_due()
        return True

    def _extra_invoice(self, lines):
        self.ensure_one()
        inv = self.env['res.company']._sawa_invoice(self.tenant_id, lines, self.name)
        inv.action_post()
        self.extra_invoice_ids = [(4, inv.id)]
        return inv

    def action_invoice_due(self):
        self.mapped('installment_ids').filtered(
            lambda i: i.state == 'planned' and i.due_date <= fields.Date.context_today(self) + timedelta(
                days=i.lease_id.company_id.re_invoice_days_before or 0)).action_create_invoice()
        return True

    def action_cancel(self):
        if self.filtered(lambda l: l.state != 'draft'):
            raise UserError(_('Only draft leases can be cancelled. Terminate an active lease instead.'))
        self.write({'state': 'cancel'})

    def action_reset_draft(self):
        self.filtered(lambda l: l.state == 'cancel').write({'state': 'draft'})

    def action_open_renew(self):
        return self._wizard('re.lease.renew.wizard', _('Renew Lease'))

    def action_open_terminate(self):
        return self._wizard('re.lease.terminate.wizard', _('Terminate Lease'))

    def action_open_deposit(self):
        return self._wizard('re.deposit.wizard', _('Settle Deposit'))

    def _wizard(self, model, name):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': name, 'res_model': model, 'view_mode': 'form',
                'target': 'new', 'context': {'default_lease_id': self.id}}

    def _end(self, state):
        for l in self:
            l.state = state
            if l.unit_id.current_lease_id in (l, self.env['re.lease']) and not self.search_count(
                    [('unit_id', '=', l.unit_id.id), ('state', '=', 'active'), ('id', '!=', l.id)]):
                if l.unit_id.state in ('occupied', 'reserved'):
                    l.unit_id.state = 'vacant'

    def action_view_invoices(self):
        self.ensure_one()
        moves = self.installment_ids.mapped('invoice_id') | self.extra_invoice_ids
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_move_out_invoice_type')
        action.update(domain=[('id', 'in', moves.ids)], context={'create': False})
        return action

    # ------------------------------------------------------------------ cron
    @api.model
    def _cron_leases(self):
        today = fields.Date.context_today(self)
        for l in self.search([('state', '=', 'active'), ('date_end', '<', today)]):
            l._end('renewed' if l.next_lease_id else 'expired')
            l.message_post(body=_('Lease ended on %s.', l.date_end))
        for u in self.search([('state', '=', 'active'), ('date_start', '<=', today)]).mapped('unit_id'):
            if u.state == 'reserved':
                u.state = 'occupied'
        for l in self.search([('state', '=', 'active'), ('next_lease_id', '=', False)]):
            if l.date_end <= today + timedelta(days=l.notice_days or 0) and not l.activity_ids.filtered(
                    lambda a: a.summary == _('Renewal due')):
                l.activity_schedule('mail.mail_activity_data_todo', summary=_('Renewal due'),
                                    note=_('Lease ends on %s: renew or give notice.', l.date_end),
                                    user_id=(l.property_id.manager_id or l.user_id or self.env.user).id)


class ReInstallment(models.Model):
    _name = 're.installment'
    _description = 'Rent Installment'
    _order = 'due_date, id'

    lease_id = fields.Many2one('re.lease', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='lease_id.company_id', store=True)
    currency_id = fields.Many2one(related='lease_id.currency_id')
    tenant_id = fields.Many2one(related='lease_id.tenant_id', store=True)
    unit_id = fields.Many2one(related='lease_id.unit_id', store=True)
    property_id = fields.Many2one(related='lease_id.property_id', store=True)
    due_date = fields.Date(required=True)
    period_from = fields.Date()
    period_to = fields.Date()
    months = fields.Float(digits=(16, 2))
    amount = fields.Monetary(required=True)
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)
    amount_due = fields.Monetary(compute='_compute_state', store=True)
    paid_date = fields.Date(compute='_compute_state', store=True)
    cancelled = fields.Boolean(readonly=True)
    state = fields.Selection([('planned', 'Planned'), ('invoiced', 'Invoiced'), ('overdue', 'Overdue'),
                              ('paid', 'Paid'), ('cancel', 'Cancelled')], compute='_compute_state', store=True)

    @api.depends('cancelled', 'invoice_id.state', 'invoice_id.payment_state', 'invoice_id.amount_residual', 'due_date')
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for i in self:
            inv = i.invoice_id
            if i.cancelled:
                i.state, i.amount_due, i.paid_date = 'cancel', 0.0, False
            elif not inv or inv.state == 'cancel':
                i.state, i.amount_due, i.paid_date = 'planned', 0.0, False
            elif inv.payment_state in ('paid', 'in_payment', 'reversed'):
                i.state, i.amount_due = 'paid', 0.0
                pay_dates = [p['date'] for p in (inv.invoice_payments_widget or {}).get('content', []) if p.get('date')]
                i.paid_date = max(pay_dates) if pay_dates else today
            else:
                i.amount_due = inv.amount_residual if inv.state == 'posted' else inv.amount_total
                i.state = 'overdue' if i.due_date < today else 'invoiced'
                i.paid_date = False

    def action_create_invoice(self):
        Company = self.env['res.company']
        for i in self.filtered(lambda r: r.state == 'planned'):
            l = i.lease_id
            label = _('%(n)s – Rent %(u)s, %(a)s to %(b)s', n=l.name, u=l.unit_id.display_name,
                      a=i.period_from, b=i.period_to)
            inv = Company._sawa_invoice(l.tenant_id, [{'name': label, 'quantity': 1, 'price_unit': i.amount,
                                                       'taxable': l.is_commercial}],
                                        l.name, {'invoice_date_due': i.due_date})
            inv.action_post()
            i.invoice_id = inv
        return True

    def action_open_invoice(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': self.invoice_id.id,
                'view_mode': 'form', 'target': 'current'}

    @api.model
    def _cron_invoice_due(self):
        today = fields.Date.context_today(self)
        for i in self.search([('state', '=', 'planned'), ('lease_id.state', '=', 'active')]):
            if i.due_date <= today + timedelta(days=i.company_id.re_invoice_days_before or 0):
                i.action_create_invoice()

    @api.model
    def _cron_overdue(self):
        today = fields.Date.context_today(self)
        self.search([('state', '=', 'invoiced'), ('due_date', '<', today)])._compute_state()
        for i in self.search([('state', '=', 'overdue')]):
            l = i.lease_id
            if not l.activity_ids.filtered(lambda a: a.summary == _('Rent overdue')):
                l.activity_schedule('mail.mail_activity_data_todo', summary=_('Rent overdue'),
                                    note=_('%(a)s due on %(d)s is not paid.', a=i.amount, d=i.due_date),
                                    user_id=(l.property_id.manager_id or l.user_id or self.env.user).id)
