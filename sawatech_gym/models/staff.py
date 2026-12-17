from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class GymTrainerStaff(models.Model):
    _inherit = 'gym.trainer'

    employee_id = fields.Many2one('hr.employee', 'Employee', copy=False)
    job_title = fields.Char(default=lambda s: _('Fitness Trainer'))
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    monthly_salary = fields.Monetary('Monthly Salary')
    membership_commission = fields.Float('Commission on Subscriptions %', default=5.0,
                                         help='Share of every paid membership the trainer sold or is assigned to.')
    joining_date = fields.Date(default=fields.Date.context_today)
    payout_ids = fields.One2many('gym.trainer.payout', 'trainer_id', 'Payouts')
    membership_ids = fields.One2many('gym.membership', 'trainer_id', 'Members')
    member_count = fields.Integer(compute='_compute_member_count')
    workout_plan_ids = fields.One2many('gym.workout.plan', 'trainer_id')

    def _compute_member_count(self):
        data = {g['trainer_id'][0]: g['trainer_id_count'] for g in self.env['gym.membership'].read_group(
            [('trainer_id', 'in', self.ids), ('state', 'in', ('active', 'frozen'))], ['trainer_id'], ['trainer_id'])}
        for t in self:
            t.member_count = data.get(t.id, 0)

    @api.model_create_multi
    def create(self, vals_list):
        trainers = super().create(vals_list)
        trainers._ensure_employee()
        return trainers

    def write(self, vals):
        res = super().write(vals)
        if {'name', 'phone', 'job_title', 'image_128', 'monthly_salary'} & set(vals):
            for t in self.filtered('employee_id'):
                t.employee_id.sudo().write(t._employee_vals())
        return res

    def _employee_vals(self):
        self.ensure_one()
        vals = {'name': self.name, 'job_title': self.job_title, 'mobile_phone': self.phone,
                'company_id': (self.company_id or self.env.company).id}
        if self.user_id:
            vals['user_id'] = self.user_id.id
        if self.image_128:
            vals['image_1920'] = self.image_128
        return vals

    def _ensure_employee(self):
        """Every trainer is a staff member (HR employee)."""
        Employee = self.env['hr.employee'].sudo()
        for t in self.filtered(lambda r: not r.employee_id):
            emp = Employee.search([('name', '=', t.name), ('company_id', '=', (t.company_id or self.env.company).id)],
                                  limit=1)
            t.employee_id = emp or Employee.create(t._employee_vals())

    def action_open_employee(self):
        self._ensure_employee()
        return {'type': 'ir.actions.act_window', 'res_model': 'hr.employee', 'res_id': self.employee_id.id,
                'view_mode': 'form'}


class GymMembershipStaff(models.Model):
    _inherit = 'gym.membership'

    trainer_id = fields.Many2one('gym.trainer', 'Trainer / Sold By', tracking=True)
    commission_amount = fields.Monetary('Trainer Commission', compute='_compute_commission', store=True)
    commission_payout_id = fields.Many2one('gym.trainer.payout', readonly=True, copy=False)

    @api.depends('amount', 'trainer_id.membership_commission')
    def _compute_commission(self):
        for m in self:
            m.commission_amount = m.amount * (m.trainer_id.membership_commission or 0) / 100.0 if m.trainer_id else 0.0


class GymPtSessionStaff(models.Model):
    _inherit = 'gym.pt.session'

    payout_id = fields.Many2one('gym.trainer.payout', readonly=True, copy=False)


class GymClassStaff(models.Model):
    _inherit = 'gym.class'

    payout_id = fields.Many2one('gym.trainer.payout', readonly=True, copy=False)


class GymTrainerPayout(models.Model):
    """Monthly pay of a trainer: salary + commissions, posted to the books and paid."""
    _name = 'gym.trainer.payout'
    _description = 'Trainer Monthly Payout'
    _inherit = ['mail.thread']
    _order = 'date_from desc, trainer_id'

    name = fields.Char(compute='_compute_name', store=True)
    trainer_id = fields.Many2one('gym.trainer', required=True, tracking=True)
    employee_id = fields.Many2one(related='trainer_id.employee_id')
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(required=True, default=lambda s: fields.Date.context_today(s) + relativedelta(day=1))
    date_to = fields.Date(required=True,
                          default=lambda s: fields.Date.context_today(s) + relativedelta(day=1, months=1, days=-1))
    state = fields.Selection([('draft', 'Draft'), ('posted', 'Posted'), ('paid', 'Paid'), ('cancel', 'Cancelled')],
                             default='draft', tracking=True)
    salary = fields.Monetary()
    membership_ids = fields.One2many('gym.membership', 'commission_payout_id', 'Subscriptions')
    pt_session_ids = fields.One2many('gym.pt.session', 'payout_id', 'PT Sessions')
    class_ids = fields.One2many('gym.class', 'payout_id', 'Classes')
    membership_commission = fields.Monetary('Subscriptions Commission', compute='_compute_totals', store=True)
    pt_commission = fields.Monetary('PT Commission', compute='_compute_totals', store=True)
    class_fees = fields.Monetary(compute='_compute_totals', store=True)
    bonus = fields.Monetary()
    deduction = fields.Monetary()
    total = fields.Monetary('Net Pay', compute='_compute_totals', store=True)
    move_id = fields.Many2one('account.move', 'Journal Entry', readonly=True, copy=False)
    payment_move_id = fields.Many2one('account.move', 'Payment Entry', readonly=True, copy=False)
    pay_journal_id = fields.Many2one('account.journal', 'Pay From', domain="[('type', 'in', ('bank', 'cash'))]")
    note = fields.Text()

    _sql_constraints = [('trainer_period_uniq', 'unique(trainer_id, date_from)',
                         'This trainer already has a payout for this month.')]

    @api.depends('trainer_id', 'date_from')
    def _compute_name(self):
        for p in self:
            p.name = '%s – %s' % (p.trainer_id.name or '', p.date_from.strftime('%m/%Y') if p.date_from else '')

    @api.depends('membership_ids.commission_amount', 'pt_session_ids.commission', 'class_ids', 'salary', 'bonus',
                 'deduction', 'trainer_id.class_fee')
    def _compute_totals(self):
        for p in self:
            p.membership_commission = sum(p.membership_ids.mapped('commission_amount'))
            p.pt_commission = sum(p.pt_session_ids.mapped('commission'))
            p.class_fees = len(p.class_ids) * (p.trainer_id.class_fee or 0.0)
            p.total = p.salary + p.membership_commission + p.pt_commission + p.class_fees + p.bonus - p.deduction

    def action_compute(self):
        """Collect this month's paid subscriptions, PT sessions and classes that are not paid out yet."""
        for p in self.filtered(lambda r: r.state == 'draft'):
            p.salary = p.salary or p.trainer_id.monthly_salary
            p.membership_ids.write({'commission_payout_id': False})
            p.pt_session_ids.write({'payout_id': False})
            p.class_ids.write({'payout_id': False})
            mems = self.env['gym.membership'].search([
                ('trainer_id', '=', p.trainer_id.id), ('commission_payout_id', '=', False),
                ('invoice_id.payment_state', 'in', ('paid', 'in_payment')),
                ('invoice_id.invoice_date', '>=', p.date_from), ('invoice_id.invoice_date', '<=', p.date_to)])
            mems.write({'commission_payout_id': p.id})
            start = fields.Datetime.to_datetime(p.date_from)
            stop = fields.Datetime.to_datetime(p.date_to) + relativedelta(days=1)
            self.env['gym.pt.session'].search([
                ('trainer_id', '=', p.trainer_id.id), ('payout_id', '=', False), ('state', 'in', ('done', 'no_show')),
                ('date', '>=', start), ('date', '<', stop)]).write({'payout_id': p.id})
            self.env['gym.class'].search([
                ('trainer_id', '=', p.trainer_id.id), ('payout_id', '=', False), ('state', '=', 'done'),
                ('start', '>=', start), ('start', '<', stop)]).write({'payout_id': p.id})
        return True

    @api.model
    def action_generate_month(self, date_from=None):
        """Create (or refresh) the draft payouts of the current month for all active trainers."""
        date_from = date_from or (fields.Date.context_today(self) + relativedelta(day=1))
        payouts = self.browse()
        for t in self.env['gym.trainer'].search([]):
            p = self.search([('trainer_id', '=', t.id), ('date_from', '=', date_from)], limit=1) or self.create(
                {'trainer_id': t.id, 'date_from': date_from,
                 'date_to': date_from + relativedelta(months=1, days=-1), 'salary': t.monthly_salary})
            payouts |= p
        payouts.action_compute()
        return {'type': 'ir.actions.act_window', 'name': _('Trainer Payouts'), 'res_model': self._name,
                'view_mode': 'list,form', 'domain': [('id', 'in', payouts.ids)]}

    def _accounts(self):
        co = self.company_id
        return (co._sawa_get_account(_('Salaries & Wages'), 'expense'),
                co._sawa_get_account(_('Trainer Commissions'), 'expense'),
                co._sawa_get_account(_('Salaries Payable'), 'liability_current', reconcile=True))

    def action_post(self):
        for p in self.filtered(lambda r: r.state == 'draft'):
            if p.total <= 0:
                raise UserError(_('Nothing to pay for %s.', p.name))
            salary_acc, comm_acc, payable = p._accounts()
            journal = p.company_id._sawa_misc_journal()
            partner = p.trainer_id.employee_id.work_contact_id
            fixed = p.salary + p.bonus - p.deduction
            variable = p.membership_commission + p.pt_commission + p.class_fees
            lines = []
            if fixed:
                lines.append((0, 0, {'name': _('Salary %s', p.name), 'account_id': salary_acc.id,
                                     'debit': max(fixed, 0), 'credit': max(-fixed, 0)}))
            if variable:
                lines.append((0, 0, {'name': _('Commissions %s', p.name), 'account_id': comm_acc.id, 'debit': variable}))
            lines.append((0, 0, {'name': _('Net pay %s', p.name), 'account_id': payable.id, 'credit': p.total,
                                 'partner_id': partner.id}))
            move = self.env['account.move'].create({'move_type': 'entry', 'journal_id': journal.id, 'date': p.date_to,
                                                    'ref': _('Trainer payout %s', p.name), 'line_ids': lines})
            move.action_post()
            p.write({'move_id': move.id, 'state': 'posted'})

    def action_pay(self):
        for p in self.filtered(lambda r: r.state == 'posted'):
            journal = p.pay_journal_id or self.env['account.journal'].search(
                [('type', '=', 'bank'), ('company_id', '=', p.company_id.id)], limit=1)
            _s, _c, payable = p._accounts()
            partner = p.trainer_id.employee_id.work_contact_id
            move = self.env['account.move'].create({
                'move_type': 'entry', 'journal_id': journal.id, 'date': fields.Date.context_today(p),
                'ref': _('Payment of %s', p.name), 'line_ids': [
                    (0, 0, {'name': _('Payment %s', p.name), 'account_id': payable.id, 'debit': p.total,
                            'partner_id': partner.id}),
                    (0, 0, {'name': _('Payment %s', p.name), 'account_id': journal.default_account_id.id,
                            'credit': p.total})]})
            move.action_post()
            (p.move_id.line_ids | move.line_ids).filtered(lambda l: l.account_id == payable).reconcile()
            p.write({'payment_move_id': move.id, 'state': 'paid'})

    def action_cancel(self):
        for p in self:
            if p.payment_move_id:
                raise UserError(_('This payout is already paid.'))
            if p.move_id:
                p.move_id.button_draft()
                p.move_id.button_cancel()
            p.membership_ids.write({'commission_payout_id': False})
            p.pt_session_ids.write({'payout_id': False})
            p.class_ids.write({'payout_id': False})
            p.state = 'cancel'
