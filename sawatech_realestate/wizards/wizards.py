from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ReLeaseRenewWizard(models.TransientModel):
    _name = 're.lease.renew.wizard'
    _description = 'Renew Lease'

    lease_id = fields.Many2one('re.lease', required=True)
    currency_id = fields.Many2one(related='lease_id.currency_id')
    old_rent = fields.Monetary(related='lease_id.rent_amount', string='Current Rent')
    date_start = fields.Date(compute='_compute_date_start', store=True, readonly=False, precompute=True)
    months = fields.Integer('Duration (months)', default=12, required=True)
    increase_percent = fields.Float('Increase (%)', compute='_compute_defaults', store=True, readonly=False)
    new_rent = fields.Monetary('New Rent / Month', compute='_compute_rent', store=True, readonly=False)
    activate = fields.Boolean('Activate Now', default=True)

    @api.depends('lease_id')
    def _compute_date_start(self):
        for w in self:
            w.date_start = w.lease_id.date_end + timedelta(days=1) if w.lease_id.date_end else False

    @api.depends('lease_id')
    def _compute_defaults(self):
        for w in self:
            w.increase_percent = w.lease_id.annual_increase_percent

    @api.depends('increase_percent', 'old_rent')
    def _compute_rent(self):
        for w in self:
            w.new_rent = w.currency_id.round(w.old_rent * (1 + w.increase_percent / 100.0)) if w.currency_id else w.old_rent

    def action_confirm(self):
        self.ensure_one()
        old = self.lease_id
        if old.state not in ('active', 'expired'):
            raise UserError(_('Only active or ended leases can be renewed.'))
        if old.next_lease_id:
            raise UserError(_('This lease was already renewed as %s.', old.next_lease_id.name))
        new = old.copy({'date_start': self.date_start,
                        'date_end': self.date_start + relativedelta(months=self.months, days=-1),
                        'rent_amount': self.new_rent, 'previous_lease_id': old.id,
                        'deposit_state': old.deposit_state, 'bill_municipality_fee': False})
        old.write({'next_lease_id': new.id, 'deposit_state': 'none' if old.deposit_state == 'held' else old.deposit_state})
        old.message_post(body=_('Renewed as %(n)s at %(r).3f / month.', n=new.name, r=self.new_rent))
        if old.state == 'active' and old.date_end < fields.Date.context_today(self):
            old._end('renewed')
        elif old.state == 'expired':
            old.state = 'renewed'
        old.activity_ids.filtered(lambda a: a.summary == _('Renewal due')).unlink()
        if self.activate:
            new.action_activate()
        return {'type': 'ir.actions.act_window', 'res_model': 're.lease', 'res_id': new.id, 'view_mode': 'form'}


class ReLeaseTerminateWizard(models.TransientModel):
    _name = 're.lease.terminate.wizard'
    _description = 'Terminate Lease'

    lease_id = fields.Many2one('re.lease', required=True)
    currency_id = fields.Many2one(related='lease_id.currency_id')
    termination_date = fields.Date(required=True, default=fields.Date.context_today, string='Last Day')
    reason = fields.Char(required=True)
    penalty_months = fields.Float('Penalty (months of rent)')
    penalty_amount = fields.Monetary(compute='_compute_penalty', store=True, readonly=False)
    unit_state = fields.Selection([('vacant', 'Vacant – ready to rent'), ('maintenance', 'Needs Maintenance')],
                                  default='vacant', required=True, string='Unit Goes To')

    @api.depends('penalty_months', 'lease_id.rent_amount')
    def _compute_penalty(self):
        for w in self:
            w.penalty_amount = w.penalty_months * w.lease_id.rent_amount

    def action_confirm(self):
        self.ensure_one()
        l = self.lease_id
        if l.state != 'active':
            raise UserError(_('Only active leases can be terminated.'))
        if self.termination_date < l.date_start:
            raise UserError(_('The last day is before the lease start.'))
        future = l.installment_ids.filtered(lambda i: i.state == 'planned' and i.period_from > self.termination_date)
        future.write({'cancelled': True})
        if self.penalty_amount:
            l._extra_invoice([{'name': _('%(n)s – Early termination penalty', n=l.name), 'quantity': 1,
                               'price_unit': self.penalty_amount, 'taxable': l.is_commercial}])
        l.write({'termination_date': self.termination_date, 'termination_reason': self.reason,
                 'date_end': max(self.termination_date, l.date_start)})
        l._end('terminated')
        l.unit_id.state = self.unit_state
        l.message_post(body=_('Terminated on %(d)s: %(r)s. %(c)s future installments cancelled.',
                              d=self.termination_date, r=self.reason, c=len(future)))
        return True


class ReDepositWizard(models.TransientModel):
    _name = 're.deposit.wizard'
    _description = 'Settle Lease Deposit'

    lease_id = fields.Many2one('re.lease', required=True)
    currency_id = fields.Many2one(related='lease_id.currency_id')
    deposit_amount = fields.Monetary(related='lease_id.deposit_amount')
    balance_due = fields.Monetary(related='lease_id.amount_due', string='Unpaid Rent')
    damages = fields.Monetary('Damages / Other Deductions')
    note = fields.Char('Reason')
    deduct_rent = fields.Boolean('Deduct Unpaid Rent', default=True)
    deduction = fields.Monetary(compute='_compute_deduction')
    refund = fields.Monetary(compute='_compute_deduction', string='Refund to Tenant')

    @api.depends('damages', 'deduct_rent', 'balance_due', 'deposit_amount')
    def _compute_deduction(self):
        for w in self:
            ded = w.damages + (w.balance_due if w.deduct_rent else 0.0)
            w.deduction = min(ded, w.deposit_amount)
            w.refund = w.deposit_amount - w.deduction

    def action_confirm(self):
        self.ensure_one()
        l = self.lease_id
        if l.deposit_state != 'held':
            raise UserError(_('No deposit is held on this lease.'))
        if l.next_lease_id and l.next_lease_id.deposit_state == 'held':
            raise UserError(_('The deposit moved to the renewed lease %s. Settle it there.', l.next_lease_id.name))
        if self.damages:
            l._extra_invoice([{'name': _('%(n)s – %(r)s', n=l.name, r=self.note or _('Damages')), 'quantity': 1,
                               'price_unit': self.damages, 'taxable': False}])
        state = 'refunded' if not self.deduction else ('forfeited' if not self.refund else 'partial')
        l.write({'deposit_state': state, 'deposit_deduction': self.deduction, 'deposit_note': self.note})
        l.message_post(body=_('Deposit settled: %(d).3f kept, %(r).3f to refund to the tenant.',
                              d=self.deduction, r=self.refund))
        return True


class ReOwnerStatement(models.TransientModel):
    _name = 're.owner.statement'
    _description = 'Owner Statement'

    owner_id = fields.Many2one('res.partner', required=True, domain=[('re_owner', '=', True)])
    date_from = fields.Date(required=True, default=lambda s: fields.Date.context_today(s).replace(day=1))
    date_to = fields.Date(required=True, default=fields.Date.context_today)
    currency_id = fields.Many2one('res.currency', default=lambda s: s.env.company.currency_id)
    line_ids = fields.One2many('re.owner.statement.line', 'statement_id')
    rent_collected = fields.Monetary(compute='_compute_totals')
    management_fee = fields.Monetary(compute='_compute_totals')
    maintenance_cost = fields.Monetary(compute='_compute_totals')
    net_to_owner = fields.Monetary(compute='_compute_totals')

    @api.depends('line_ids')
    def _compute_totals(self):
        for s in self:
            s.rent_collected = sum(s.line_ids.mapped('rent_collected'))
            s.management_fee = sum(s.line_ids.mapped('management_fee'))
            s.maintenance_cost = sum(s.line_ids.mapped('maintenance_cost'))
            s.net_to_owner = s.rent_collected - s.management_fee - s.maintenance_cost

    def action_compute(self):
        self.ensure_one()
        self.line_ids.unlink()
        Inst, Maint = self.env['re.installment'], self.env['re.maintenance']
        rows = []
        for prop in self.env['re.property'].search([('owner_id', '=', self.owner_id.id)]):
            paid = Inst.search([('property_id', '=', prop.id), ('state', '=', 'paid'),
                                ('paid_date', '>=', self.date_from), ('paid_date', '<=', self.date_to)])
            collected = sum(paid.mapped('amount'))
            fee = collected * prop.management_fee_percent / 100.0 if prop.managed_for_owner else 0.0
            maint = sum(Maint.search([('property_id', '=', prop.id), ('state', '=', 'done'), ('paid_by', '=', 'owner'),
                                      ('date_done', '>=', self.date_from), ('date_done', '<=', self.date_to)]).mapped('cost'))
            rows.append((0, 0, {'property_id': prop.id, 'rent_collected': collected, 'management_fee': fee,
                                'maintenance_cost': maint, 'occupancy': prop.occupancy_rate}))
        self.line_ids = rows
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'target': 'new', 'name': _('Owner Statement')}

    def action_print(self):
        if not self.line_ids:
            self.action_compute()
        return self.env.ref('sawatech_realestate.report_owner_statement').report_action(self)


class ReOwnerStatementLine(models.TransientModel):
    _name = 're.owner.statement.line'
    _description = 'Owner Statement Line'

    statement_id = fields.Many2one('re.owner.statement', ondelete='cascade')
    currency_id = fields.Many2one(related='statement_id.currency_id')
    property_id = fields.Many2one('re.property')
    occupancy = fields.Float('Occupancy (%)')
    rent_collected = fields.Monetary()
    management_fee = fields.Monetary()
    maintenance_cost = fields.Monetary('Maintenance')
    net = fields.Monetary(compute='_compute_net')

    @api.depends('rent_collected', 'management_fee', 'maintenance_cost')
    def _compute_net(self):
        for l in self:
            l.net = l.rent_collected - l.management_fee - l.maintenance_cost
